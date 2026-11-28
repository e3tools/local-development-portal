"""
Partner management, for the moderator (superuser for now): access requests,
organizations (approved list + proposals), partner accounts, and creation of
a partner account directly (e.g. a demo account to show the partner view).
"""

from django import forms
from django.contrib import messages
from django.contrib.auth import password_validation
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import generic

from cosomis.mixins import LoginRequiredApproveRequiredMixin, PageMixin
from administrativelevels.models import Project
from investments.models import Package
from usermanager.emails import send_partner_decision
from usermanager.models import Organization, User
from usermanager.roles import PARTNER_GROUP, can_moderate


def partner_group():
    return Group.objects.get_or_create(name=PARTNER_GROUP)[0]


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ("name", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        clash = Organization.objects.filter(name__iexact=name, status=Organization.APPROVED)
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError(_("An organization with this name already exists."))
        return name


class PartnerAccountForm(forms.Form):
    first_name = forms.CharField(label=gettext_lazy("First name"), max_length=150)
    last_name = forms.CharField(label=gettext_lazy("Last name"), max_length=150)
    email = forms.EmailField(label=gettext_lazy("Email"))
    password = forms.CharField(
        label=gettext_lazy("Password"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=gettext_lazy("Give it to the person yourself; no email is sent."),
    )
    password2 = forms.CharField(
        label=gettext_lazy("Password confirmation"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    organization = forms.ModelChoiceField(
        label=gettext_lazy("Organization"), required=False,
        queryset=Organization.objects.approved(), empty_label=gettext_lazy("No organization"),
    )

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"]).lower()
        if User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
            raise ValidationError(_("A user with this email already exists."))
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") and cleaned.get("password2") and cleaned["password"] != cleaned["password2"]:
            self.add_error("password2", _("The two password fields didn’t match."))
        if cleaned.get("password") and cleaned.get("email"):
            try:
                password_validation.validate_password(cleaned["password"], User(email=cleaned["email"]))
            except ValidationError as error:
                self.add_error("password", error)
        return cleaned

    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            email=data["email"], username=data["email"], password=data["password"],
            first_name=data["first_name"], last_name=data["last_name"],
            organization=data["organization"], is_approved=True, is_active=True,
        )
        user.groups.add(partner_group())
        return user


class PartnerManagementView(LoginRequiredApproveRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "partners/page.html"
    title = gettext_lazy("Partner management")
    active_level1 = "partners"
    TABS = ("requests", "users", "organizations", "projects", "create")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_approved and not can_moderate(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    # --- POST actions ----------------------------------------------------------

    def post(self, request, *args, **kwargs):
        action = request.POST.get("action", "")
        handler = getattr(self, f"_do_{action}", None)
        if handler is None:
            return redirect("usermanager:partners")
        response = handler(request)
        if response is not None:
            return response
        return redirect(f"{request.path}?tab={request.POST.get('tab', 'requests')}")

    def _user(self, request, partners_only=True):
        users = User.objects.filter(groups__name=PARTNER_GROUP) if partners_only \
            else User.objects.filter(is_superuser=False)
        return get_object_or_404(users, pk=request.POST.get("user"))

    def _organization(self, request, key="organization"):
        return get_object_or_404(Organization, pk=request.POST.get(key))

    @transaction.atomic
    def _do_approve_user(self, request):
        user = self._user(request)
        if request.POST.get("approve_organization") and user.organization \
                and user.organization.status == Organization.PENDING:
            Organization.objects.filter(pk=user.organization_id).update(status=Organization.APPROVED)
        user.is_approved, user.is_active = True, True
        user.save(update_fields=["is_approved", "is_active"])
        transaction.on_commit(lambda: send_partner_decision(user, approved=True))
        messages.success(request, _("%(name)s can now sign in as a partner.") % {"name": user.email})

    def _do_reject_user(self, request):
        user = self._user(request)
        user.is_approved, user.is_active = False, False
        user.save(update_fields=["is_approved", "is_active"])
        if request.POST.get("notify") != "no":
            send_partner_decision(user, approved=False)
        messages.success(request, _("The request of %(name)s was declined.") % {"name": user.email})

    def _do_toggle_active(self, request):
        user = self._user(request, partners_only=False)
        user.is_active = not user.is_active
        if user.is_active and not user.is_approved:
            user.is_approved = True
        user.save(update_fields=["is_active", "is_approved"])
        messages.success(request, (_("%(name)s is active again.") if user.is_active
                                   else _("%(name)s can no longer sign in.")) % {"name": user.email})

    def _do_set_organization(self, request):
        """Attach any account to an approved organization, or to a new one
        created on the fly (`new_organization`)."""
        user = self._user(request, partners_only=False)
        org_id = request.POST.get("organization", "")
        new_name = " ".join(request.POST.get("new_organization", "").split())
        if org_id == "__new__":
            if not new_name:
                messages.error(request, _("Give the name of the new organization."))
                return None
            organization = Organization.objects.filter(name__iexact=new_name).first()
            if organization is None:
                organization = Organization.objects.create(name=new_name, status=Organization.APPROVED)
            elif organization.status != Organization.APPROVED:
                organization.status = Organization.APPROVED
                organization.save(update_fields=["status"])
        else:
            organization = Organization.objects.approved().filter(pk=org_id).first() if org_id.isdigit() else None
        if user.organization_id != (organization.id if organization else None):
            user.is_focal_point = False
        user.organization = organization
        user.save(update_fields=["organization", "is_focal_point"])
        messages.success(request, _("Organization of %(name)s updated.") % {"name": user.email})

    @transaction.atomic
    def _do_toggle_focal_point(self, request):
        """One focal point per organization: giving the tag removes it from the others."""
        user = self._user(request, partners_only=False)
        if not user.organization_id:
            messages.error(request, _("Link the person to an organization first."))
            return None
        if not user.is_focal_point:
            User.objects.filter(organization_id=user.organization_id, is_focal_point=True).update(
                is_focal_point=False)
        user.is_focal_point = not user.is_focal_point
        user.save(update_fields=["is_focal_point"])
        messages.success(request, (_("%(name)s is now the focal point of %(org)s.") if user.is_focal_point
                                   else _("%(name)s is no longer the focal point of %(org)s."))
                         % {"name": user.get_full_name() or user.email, "org": user.organization.name})

    # --- projects and funding sources --------------------------------------------

    def _project(self, request):
        return get_object_or_404(Project, pk=request.POST.get("project"))

    def _do_approve_project(self, request):
        project = self._project(request)
        project.status = Project.APPROVED
        project.save(update_fields=["status"])
        messages.success(request, _("“%(name)s” approved.") % {"name": project.name})

    def _do_reject_project(self, request):
        project = self._project(request)
        project.status = Project.REJECTED
        project.save(update_fields=["status"])
        messages.success(request, _("“%(name)s” declined.") % {"name": project.name})

    def _do_update_project(self, request):
        """Organization and type of a project / funding source (from the list)."""
        project = self._project(request)
        org_id = request.POST.get("organization", "")
        project.organization = Organization.objects.filter(pk=org_id).first() if org_id.isdigit() else None
        if request.POST.get("kind") in dict(Project.KIND_CHOICES):
            project.kind = request.POST["kind"]
        project.save(update_fields=["organization", "kind"])
        messages.success(request, _("“%(name)s” updated.") % {"name": project.name})

    def _do_approve_organization(self, request):
        organization = self._organization(request)
        organization.status = Organization.APPROVED
        organization.save(update_fields=["status"])
        messages.success(request, _("“%(name)s” added to the list of organizations.") % {"name": organization.name})

    def _do_reject_organization(self, request):
        organization = self._organization(request)
        organization.status = Organization.REJECTED
        organization.save(update_fields=["status"])
        organization.users.update(organization=None)
        messages.success(request, _("“%(name)s” was declined; its members no longer have an organization.")
                         % {"name": organization.name})

    @transaction.atomic
    def _do_merge_organization(self, request):
        organization = self._organization(request)
        target = Organization.objects.approved().filter(pk=request.POST.get("into", "")).first() \
            if request.POST.get("into", "").isdigit() else None
        if target is None or target.pk == organization.pk:
            messages.error(request, _("Choose the organization to merge into."))
            return None
        organization.users.update(organization=target)
        organization.projects.update(organization=target)
        name = organization.name
        organization.delete()
        messages.success(request, _("“%(name)s” merged into “%(target)s”.") % {"name": name, "target": target.name})

    def _do_save_organization(self, request):
        instance = Organization.objects.filter(pk=request.POST.get("organization", "")).first() \
            if request.POST.get("organization", "").isdigit() else None
        form = OrganizationForm(request.POST, instance=instance)
        if form.is_valid():
            organization = form.save(commit=False)
            if instance is None:
                organization.status = Organization.APPROVED
            organization.save()
            # Existing projects attached on the fly (projects created before the organization).
            project_ids = [i for i in request.POST.getlist("projects") if i.isdigit()]
            if project_ids:
                Project.objects.filter(id__in=project_ids).update(organization=organization)
            messages.success(request, _("Organization “%(name)s” saved.") % {"name": organization.name})
        else:
            messages.error(request, "; ".join(e for errors in form.errors.values() for e in errors))

    def _do_delete_organization(self, request):
        organization = self._organization(request)
        if organization.users.exists() or organization.projects.exists():
            messages.error(request, _("This organization still has members or projects."))
            return None
        name = organization.name
        organization.delete()
        messages.success(request, _("Organization “%(name)s” deleted.") % {"name": name})

    def _do_create_partner(self, request):
        form = PartnerAccountForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, _("Partner account %(email)s created: it can sign in right away.")
                             % {"email": user.email})
            return redirect(f"{request.path}?tab=users&role=partners")
        self.create_form = form
        return self.render_to_response(self.get_context_data(tab="create"))

    # --- page ------------------------------------------------------------------------

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        tab = kwargs.get("tab") or params.get("tab")
        partners = User.objects.filter(groups__name=PARTNER_GROUP)
        pending_accounts = partners.filter(is_approved=None).select_related("organization").order_by("date_joined")
        pending_organizations = Organization.objects.filter(status=Organization.PENDING).annotate(
            members=Count("users")).select_related("submitted_by").order_by("created_date")
        pending_projects = Project.objects.filter(status=Project.PENDING).select_related(
            "organization", "submitted_by").order_by("created_date")

        role = params.get("role", "all")
        users = User.objects.filter(is_superuser=False).select_related("organization").prefetch_related("groups")
        if role == "partners":
            users = users.filter(groups__name=PARTNER_GROUP)
        elif role == "staff":
            users = users.exclude(groups__name=PARTNER_GROUP)
        search = params.get("q", "").strip()
        if search:
            users = users.filter(Q(email__icontains=search) | Q(first_name__icontains=search)
                                 | Q(last_name__icontains=search) | Q(organization__name__icontains=search))
        partner_ids = set(partners.values_list("id", flat=True))

        context.update({
            "tab": tab if tab in self.TABS else "requests",
            "params": params,
            "role": role,
            "pending_accounts": pending_accounts,
            "pending_organizations": pending_organizations,
            "pending_projects": pending_projects,
            "pending_positionings": Package.objects.submitted_positionings().count(),
            "users": users.distinct().order_by("-is_active", "organization__name", "last_name", "email"),
            "partner_ids": partner_ids,
            "organizations": Organization.objects.approved().annotate(
                members=Count("users", distinct=True), project_count=Count("projects", distinct=True)
            ).prefetch_related("projects"),
            "approved_organizations": Organization.objects.approved(),
            "projects": Project.objects.select_related("organization", "submitted_by", "owner").order_by(
                "organization__name", "kind", "name"),
            "unattached_projects": Project.objects.filter(organization__isnull=True).order_by("name"),
            "project_kinds": Project.KIND_CHOICES,
            "create_form": getattr(self, "create_form", None) or PartnerAccountForm(),
            "counts": {"requests": pending_accounts.count() + pending_organizations.count()
                       + pending_projects.count()},
        })
        return context

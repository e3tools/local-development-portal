"""
Partner pages: the cart (needs of interest, before submission) and the
positionings (submitted carts and the moderator's answers).
Access is restricted to partner accounts.
"""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import generic

from administrativelevels.models import AdministrativeLevel, Category, Project
from cosomis.mixins import LoginRequiredApproveRequiredMixin, PageMixin
from investments import cart as partner_cart
from investments.models import Investment, Package, PackageFundedInvestment
from usermanager.emails import notify_moderators_of_positioning, send_positioning_submitted
from usermanager.roles import is_partner
from utils.mixpanel.utils import track_user_activity

PAGE_SIZE = 25


class PartnerRequiredMixin(LoginRequiredApproveRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_approved and not is_partner(request.user):
            raise PermissionDenied(_("This page is for partner accounts."))
        return super().dispatch(request, *args, **kwargs)


def needs_queryset(qs):
    return qs.select_related(
        "administrative_level__parent__parent__parent", "sector__category", "funded_by",
    ).order_by("administrative_level__parent__parent__parent__name",
               "administrative_level__parent__parent__name", "administrative_level__name", "ranking")


def filter_needs(qs, params):
    """Filters shared by the partner cart and the staff pages."""
    search = params.get("q", "").strip()
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(administrative_level__name__icontains=search))
    for key, path in (("department", "administrative_level__parent__parent__parent_id"),
                      ("commune", "administrative_level__parent__parent_id")):
        value = params.get(key, "")
        if value.isdigit():
            qs = qs.filter(**{path: int(value)})
    category = params.get("category", "")
    if category.isdigit():
        qs = qs.filter(sector__category_id=int(category))
    funding = params.get("funding", "")
    if funding == "not_funded":
        qs = qs.filter(project_status=Investment.NOT_FUNDED)
    elif funding == "funded":
        qs = qs.exclude(project_status=Investment.NOT_FUNDED)
    return qs


def needs_filter_choices(qs, params):
    """Departments / communes / categories present in `qs`, for the filter selects."""
    department_ids = qs.values_list("administrative_level__parent__parent__parent_id", flat=True)
    commune_filter = Q(id__in=qs.values_list("administrative_level__parent__parent_id", flat=True))
    department = params.get("department", "")
    if department.isdigit():
        commune_filter &= Q(parent_id=int(department))
    return {
        "departments": AdministrativeLevel.objects.filter(id__in=department_ids).order_by("name"),
        "communes": AdministrativeLevel.objects.filter(commune_filter).order_by("name"),
        "categories": Category.objects.filter(
            id__in=qs.values_list("sector__category_id", flat=True)).order_by("name"),
    }


def needs_totals(qs):
    return qs.aggregate(
        count=Count("id", distinct=True),
        cost=Sum("estimated_cost"),
        villages=Count("administrative_level", distinct=True),
        funded=Count("id", filter=~Q(project_status=Investment.NOT_FUNDED), distinct=True),
    )


def colleague_investment_ids(user):
    """Needs that colleagues of the same organization have in their cart or in
    a positioning (to avoid positioning twice without knowing it)."""
    if not user.organization_id:
        return set()
    return set(
        PackageFundedInvestment.objects.filter(
            Q(package__organization_id=user.organization_id)
            | Q(package__status=Package.PENDING_SUBMISSION, package__user__organization_id=user.organization_id))
        .exclude(package__user=user).values_list("investment_id", flat=True))


class PartnerCartView(PartnerRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "investments/partner/cart.html"
    title = gettext_lazy("My cart")
    active_level1 = "partner_cart"

    def post(self, request, *args, **kwargs):
        cart = partner_cart.active_cart(request.user, create=False)
        action = request.POST.get("action", "")
        if cart is None:
            return redirect("investments:partner_cart")
        items = PackageFundedInvestment.objects.filter(package=cart)
        selected = items.filter(id__in=[i for i in request.POST.getlist("item") if i.isdigit()])
        if action == "remove":
            selected.delete()
            messages.success(request, _("Need(s) removed from your cart."))
            track_user_activity(request, "RemoveInvestmentInPackage")
        elif action == "clear":
            items.delete()
            messages.success(request, _("Your cart has been emptied."))
            track_user_activity(request, "RemoveAllInvestmentsInPackage")
        elif action in ("set_project", "assign_selected"):
            project_id = request.POST.get("project" if action == "set_project" else "bulk_project", "")
            project = Project.objects.usable_by(request.user).filter(id=project_id).first() \
                if project_id.isdigit() else None
            if action == "set_project":
                selected = items.filter(id=request.POST.get("set_item", "0"))
            updated = selected.update(project=project)
            if updated:
                messages.success(request, _("Project or funding source updated for %(count)s need(s).")
                                 % {"count": updated})
        elif action == "submit":
            positioning, removed = partner_cart.submit(request.user, request.POST.get("note", ""))
            if removed:
                messages.warning(request, _(
                    "%(count)s need(s) funded in the meantime were taken out of your cart.") % {"count": removed})
            if positioning is None:
                messages.error(request, _("Your cart is empty: nothing to submit."))
                return redirect("investments:partner_cart")
            send_positioning_submitted(positioning)
            notify_moderators_of_positioning(positioning)
            track_user_activity(request, "PackageSubmitted")
            messages.success(request, _("Your positioning has been submitted to the programme team."))
            return redirect("investments:partner_positioning_detail", pk=positioning.pk)
        querystring = request.POST.get("querystring", "")
        return redirect(f"{request.path}?{querystring}" if querystring else request.path)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        cart = partner_cart.active_cart(user, create=False)
        base = cart.funded_investments.all() if cart else Investment.objects.none()
        params = self.request.GET
        filtered = filter_needs(base, params)
        items = (
            PackageFundedInvestment.objects.filter(package=cart, investment__in=filtered)
            .select_related("investment__administrative_level__parent__parent__parent",
                            "investment__sector__category", "project")
            .order_by("investment__administrative_level__parent__parent__parent__name",
                      "investment__administrative_level__parent__parent__name",
                      "investment__administrative_level__name", "investment__ranking")
        ) if cart else PackageFundedInvestment.objects.none()
        querystring = params.copy()
        querystring.pop("page", None)
        context.update({
            "cart": cart,
            "page_obj": Paginator(items, PAGE_SIZE).get_page(params.get("page")),
            "totals": needs_totals(filtered),
            "cart_totals": needs_totals(base),
            "params": params,
            "querystring": querystring.urlencode(),
            "projects": Project.objects.usable_by(user).order_by("kind", "name"),
            "budget_warnings": budget_warnings(cart) if cart else [],
            "colleague_ids": colleague_investment_ids(user),
            **needs_filter_choices(base, params),
        })
        return context


def budget_warnings(package):
    """Projects / funding sources whose amount is lower than the needs attached
    to them in the package (a warning, not a block)."""
    rows = (
        PackageFundedInvestment.objects.filter(package=package, project__isnull=False, project__total_amount__gt=0)
        .values("project_id", "project__name", "project__total_amount")
        .annotate(cost=Sum("investment__estimated_cost"))
    )
    return [row for row in rows if (row["cost"] or 0) > row["project__total_amount"]]


class PartnerPositioningsView(PartnerRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "investments/partner/positionings.html"
    title = gettext_lazy("My positionings")
    active_level1 = "partner_positionings"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        positionings = Package.objects.positionings().filter(user=self.request.user).annotate(
            needs=Count("funded_investments", distinct=True),
            cost=Sum("funded_investments__estimated_cost"),
        ).order_by("-submitted_at", "-id")
        context["positionings"] = positionings
        context["unread_ids"] = set(
            positionings.filter(status__in=[Package.APPROVED, Package.REJECTED, Package.PARTIALLY_APPROVED],
                                acknowledge_by_investor=False).values_list("id", flat=True))
        return context


class PartnerPositioningDetailView(PartnerRequiredMixin, PageMixin, generic.DetailView):
    template_name = "investments/partner/positioning_detail.html"
    title = gettext_lazy("My positioning")
    active_level1 = "partner_positionings"

    def get_object(self, queryset=None):
        """Own positionings, and (read-only) those of colleagues of the same organization."""
        user = self.request.user
        visible = Q(user=user)
        if user.organization_id:
            visible |= Q(organization_id=user.organization_id)
        package = get_object_or_404(
            Package.objects.positionings().filter(visible).select_related("user", "organization"),
            pk=self.kwargs["pk"])
        if package.user_id == user.id and not package.acknowledge_by_investor \
                and package.status != Package.PENDING_APPROVAL:
            Package.objects.filter(pk=package.pk).update(acknowledge_by_investor=True)
        return package

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        items = PackageFundedInvestment.objects.filter(package=self.object).select_related(
            "investment__administrative_level__parent__parent", "investment__sector__category", "project",
        ).order_by("investment__administrative_level__name")
        context["items"] = items
        context["totals"] = needs_totals(self.object.funded_investments.all())
        context["is_own"] = self.object.user_id == self.request.user.id
        context["budget_warnings"] = budget_warnings(self.object)
        return context


class ProjectProposalForm(forms.ModelForm):
    """A partner proposes a project or a funding source of their organization."""

    class Meta:
        model = Project
        fields = ("kind", "name", "description", "total_amount", "start_date", "end_date",
                  "implementation_partner", "source_of_financing", "sectors")
        labels = {
            "name": gettext_lazy("Name"),
            "total_amount": gettext_lazy("Amount (FCFA, optional)"),
            "implementation_partner": gettext_lazy("Donor / implementing partners"),
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "implementation_partner": forms.TextInput(),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].widget = forms.RadioSelect(choices=Project.KIND_CHOICES)
        self.fields["kind"].help_text = gettext_lazy(
            "A funding source is financing that belongs to no project.")
        self.fields["total_amount"].required = False
        self.fields["sectors"].required = False
        self.fields["sectors"].queryset = Category.objects.order_by("name")

    def clean_total_amount(self):
        return self.cleaned_data.get("total_amount") or 0


class PartnerOrganizationView(PartnerRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "investments/partner/organization.html"
    title = gettext_lazy("My organization")
    active_level1 = "partner_organization"

    def post(self, request, *args, **kwargs):
        organization = request.user.organization
        if organization is None or organization.status != organization.APPROVED:
            messages.error(request, _("Your organization must be approved before you can propose projects."))
            return redirect("investments:partner_organization")
        form = ProjectProposalForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.organization = organization
            project.owner = project.submitted_by = request.user
            project.status = Project.PENDING
            project.save()
            form.save_m2m()
            messages.success(request, _("“%(name)s” has been proposed: the programme team will review it.")
                             % {"name": project.name})
            return redirect("investments:partner_organization")
        return self.render_to_response(self.get_context_data(form=form))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        organization = user.organization
        context["organization"] = organization
        context["form"] = kwargs.get("form") or ProjectProposalForm()
        if organization is not None:
            context["members"] = organization.users.filter(is_active=True).order_by(
                "-is_focal_point", "last_name", "email")
            context["projects"] = Project.objects.filter(organization=organization).exclude(
                Q(status=Project.REJECTED) & ~Q(submitted_by=user)).select_related("submitted_by").order_by(
                "status", "kind", "name")
            context["colleague_positionings"] = (
                Package.objects.positionings().filter(organization=organization).exclude(user=user)
                .select_related("user").annotate(needs=Count("funded_investments", distinct=True),
                                                 cost=Sum("funded_investments__estimated_cost"))
                .order_by("-submitted_at"))
        return context

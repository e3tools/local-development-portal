"""Projects (investor side) and bulk upload of needs."""

import logging

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Sum, Count, Subquery
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import DetailView, ListView, CreateView, FormView
from django.views.generic.detail import SingleObjectMixin
from django.views.generic.edit import BaseFormView

from administrativelevels.forms import BulkUploadInvestmentsForm, ProjectForm, UpdateInvestmentForm
from administrativelevels.models import Project
from cosomis.mixins import PageMixin
from investments.models import Attachment, Investment, Package
from static.config.datatable import get_datatable_config
from usermanager.permissions import AdminPermissionRequiredMixin, IsInvestorMixin
from utils.mixpanel.utils import track_user_activity

logger = logging.getLogger(__name__)


class ProjectListView(PageMixin, IsInvestorMixin, ListView):
    queryset = Project.objects.all()
    template_name = 'project/list.html'
    context_object_name = "projects"
    title = _("Projects")
    paginate_by = 25
    breadcrumb = [
        {"url": "", "title": title},
    ]

    def get_context_data(self, *args, object_list=None, **kwargs):
        context = super().get_context_data(object_list=object_list, **kwargs)
        # Grand total across the whole (filtered) result set, not just this page —
        # the annotation lives in get_queryset() so it survives pagination slicing.
        context['total_mount_invested'] = self.get_queryset().aggregate(
            total=Sum('investments_total'))['total'] or 0
        context['search'] = self.request.GET.get('search', '')
        return context

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = queryset.filter(organization=self.request.user.organization)
        # Wire the search box (it previously submitted nowhere useful — §3.6).
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(name__icontains=search)
        # Annotate before any pagination slice; chained to preserve the prior
        # aggregation behaviour.
        queryset = queryset.annotate(
            investments_count=Count('packages__funded_investments'))
        queryset = queryset.annotate(
            investments_total=Sum('packages__funded_investments__estimated_cost'))
        return queryset


class ProjectDetailView(PageMixin, IsInvestorMixin, BaseFormView, DetailView):
    queryset = Project.objects.all()
    template_name = 'project/detail.html'
    context_object_name = "project"
    form_class = ProjectForm
    investment_form_class = UpdateInvestmentForm

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()

        if 'image_input' in request.FILES:
            investment = Investment.objects.filter(
                funded_by__id=self.object.id,
            ).exclude(project_status=Investment.NOT_FUNDED).get(id=request.POST['investment'])
            succeeded, new_attachment = Attachment.investment_upload(investment=investment,
                                                                     image=request.FILES.get('image_input'))
            if succeeded:
                messages.add_message(request, messages.SUCCESS, _("Investment image uploaded."), extra_tags='success')
                track_user_activity(request, 'UploadInvestmentFile')
            else:
                # Don't 500 on an upload failure — surface a clear, actionable
                # message instead (§3.8). `new_attachment` holds the technical cause.
                messages.add_message(
                    request,
                    messages.ERROR,
                    _("The image could not be uploaded. Please use a JPG or PNG under 5 MB and "
                      "try again. (Technical detail: %(reason)s)") % {'reason': new_attachment},
                    extra_tags='danger',
                )
            return super().get(request, *args, **kwargs)

        if 'investment' in request.POST:
            logger.debug("Updating investment id=%s", request.POST['investment'])
            investment = Investment.objects.get(id=request.POST['investment'])
            investment_form = self.investment_form_class(
                instance=investment, data=request.POST, files=request.FILES
            )
            if investment_form.is_valid():
                investment_form.save()
                messages.add_message(request, messages.SUCCESS, _("Investment updated."))
                track_user_activity(request, 'InvestmentUpdated')
            else:
                messages.add_message(request, messages.ERROR, _("Investment could not be updated."))
            return super().get(request, *args, **kwargs)

        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        self.title = self.object.name
        context = super(ProjectDetailView, self).get_context_data(**kwargs)
        project = self.object
        context["packages"] = project.packages.all().order_by("created_date")
        inv_ids = list()
        for package in context["packages"]:
            inv_ids += package.funded_investments.all().values_list("id", flat=True)
        context["investments"] = Investment.objects.filter(funded_by__id=self.object.id).exclude(
            packages__in=Subquery(
                Package.objects.filter(
                    user=self.request.user,
                    status__in=[Package.PENDING_SUBMISSION]
                ).values_list("id")
            )
        )
        context["project_status"] = Investment.PROJECT_STATUS_CHOICES
        context["organization"] = project.owner.organization
        context["project"] = project

        if context["organization"] is not None:
            user_qs = context["organization"].users.all().values_list("id")
            investments_qs = Investment.objects.filter(
                packages__user__id__in=Subquery(user_qs)
            ).exclude(
                packages__in=Subquery(
                    Package.objects.filter(
                        user=self.request.user,
                        status__in=[Package.PENDING_SUBMISSION]
                    ).values_list("id")
                )
            )
            context["organization"].total_investments = investments_qs.count()
            context["organization"].total_investments_amount = investments_qs.aggregate(
                Sum("estimated_cost")
            )["estimated_cost__sum"]

        context["datatable_config"] = get_datatable_config()
        context["datatable_config"]["responsive"] = "true"

        context["investments_datatable_config"] = context["datatable_config"].copy()
        context["investments_datatable_config"]["pageLength"] = 500
        context["investments_datatable_config"]["columnDefs"] = [
            {"responsivePriority": 1, "targets": 0},
            {"responsivePriority": 2, "targets": 1},
            {"responsivePriority": 3, "targets": 2},
            {"responsivePriority": 4, "targets": 3},
            {"responsivePriority": 5, "targets": 4},
            {"responsivePriority": 6, "targets": 5},
            {"responsivePriority": 7, "targets": 6},
            {"responsivePriority": 8, "targets": 7},
            {"responsivePriority": 9, "targets": 8},
        ]

        context["packages_datatable_config"] = context["datatable_config"].copy()
        context["packages_datatable_config"]["columnDefs"] = [
            {"responsivePriority": 1, "targets": 0},
            {"responsivePriority": 2, "targets": 1},
            {"responsivePriority": 3, "targets": 2},
            {"responsivePriority": 4, "targets": 3},
        ]
        return context

    def form_valid(self, form):
        form.save()
        messages.add_message(self.request, messages.SUCCESS, _("Project updated."))
        context = self.get_context_data()
        return self.render_to_response(context)

    def get_form_kwargs(self):
        """Return the keyword arguments for instantiating the form."""
        kwargs = super().get_form_kwargs()
        if hasattr(self, "object"):
            kwargs.update({"instance": self.object})
        return kwargs

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = queryset.filter(organization=self.request.user.organization)
        return queryset

    def get_success_url(self):
        return reverse('administrativelevels:project-detail', kwargs={'pk': self.object.pk})


class ProjectCreateView(PageMixin, IsInvestorMixin, CreateView):
    template_name = 'project/create/index.html'
    form_class = ProjectForm
    title = _("Create Project")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update({'owner': self.request.user})
        return kwargs

    def get_success_url(self):
        # return reverse('administrativelevels:project-upload-investments', kwargs={'pk': self.object.pk})
        return reverse('administrativelevels:projects')


class BulkUploadInvestmentsView(PageMixin, AdminPermissionRequiredMixin, SingleObjectMixin, FormView):
    form_class = BulkUploadInvestmentsForm
    template_name = 'project/create/bulk_upload_investments.html'
    queryset = Project.objects.all()
    object = None

    def form_valid(self, form):
        # save() parses the workbook row-by-row and may raise ValidationError for a
        # missing column or a bad row. Catch it so the user gets a friendly error on
        # the form instead of a 500 (§3.9).
        try:
            self.object = form.save()
        except ValidationError as exc:
            form.add_error('xlsx_file', exc)
            return self.form_invalid(form)
        imported = getattr(form, 'imported_count', 0)
        messages.add_message(
            self.request,
            messages.SUCCESS,
            _("Successfully imported %(count)s investment(s) into the project.") % {'count': imported},
            extra_tags='success',
        )
        return super().form_valid(form)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update({'project': self.get_object()})
        return kwargs

    def get_success_url(self):
        return reverse('administrativelevels:project-detail', kwargs={'pk': self.object.pk})

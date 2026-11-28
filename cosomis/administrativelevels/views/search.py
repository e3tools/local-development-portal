"""Administrative levels list, creation and search."""

from django.core.paginator import Paginator
from django.shortcuts import redirect
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.generic import ListView, CreateView

from administrativelevels.forms import AdministrativeLevelForm, VillageSearchForm
from administrativelevels.models import AdministrativeLevel
from cosomis.mixins import PageMixin, LoginRequiredApproveRequiredMixin
from usermanager.permissions import AdminPermissionRequiredMixin


class AdministrativeLevelsListView(PageMixin, LoginRequiredApproveRequiredMixin, ListView):
    """Display administrative level list"""

    model = AdministrativeLevel
    queryset = []  # AdministrativeLevel.objects.filter(type="Village")
    template_name = "administrative_level/list.html"
    context_object_name = "administrativelevels"
    title = _("Administrative levels")
    active_level1 = "administrative_levels"
    breadcrumb = [
        {"url": "", "title": title},
    ]

    def get_queryset(self):
        search = self.request.GET.get("search", None)
        page_number = self.request.GET.get("page", None)
        _type = self.request.GET.get("type", "Village")
        # `type` is stored in different casings across datasets (e.g. "Village"
        # in the Togo seed vs "village" in the Benin dump), so always compare
        # case-insensitively. Ordered by name so pagination is deterministic.
        base = AdministrativeLevel.objects.filter(type__iexact=_type).order_by("name")
        if search:
            if search == "All":
                return Paginator(base, base.count() or 1).get_page(page_number)
            search = search.upper()
            return Paginator(base.filter(name__icontains=search), 100).get_page(page_number)
        return Paginator(base, 100).get_page(page_number)

        # return super().get_queryset()

    def get_context_data(self, **kwargs):
        ctx = super(AdministrativeLevelsListView, self).get_context_data(**kwargs)
        ctx["search"] = self.request.GET.get("search", None)
        ctx["type"] = self.request.GET.get("type", "Village")
        return ctx


class AdministrativeLevelCreateView(
    PageMixin, LoginRequiredApproveRequiredMixin, AdminPermissionRequiredMixin, CreateView
):
    model = AdministrativeLevel
    template_name = "administrative_level/create.html"
    context_object_name = "administrativelevel"
    title = _("Create Administrative level")
    active_level1 = "administrative_levels"
    breadcrumb = [
        {"url": "", "title": title},
    ]

    def get_parent(self, type: str):
        parent = None
        if type == "Prefecture":
            parent = "Region"
        elif type == "Commune":
            parent = "Prefecture"
        elif type == "Canton":
            parent = "Commune"
        elif type == "Village":
            parent = "Canton"
        return parent

    form_class = AdministrativeLevelForm  # specify the class form to be displayed

    def get_context_data(self, **kwargs):
        type = self.request.GET.get("type")
        context = super().get_context_data(**kwargs)
        context["form"] = AdministrativeLevelForm(self.get_parent(type), type)
        return context

    def post(self, request, *args, **kwargs):
        form = AdministrativeLevelForm(
            self.get_parent(self.request.GET.get("type")), request.POST
        )
        if form.is_valid():
            form.save()
            return redirect("administrativelevels:list")
        return super(AdministrativeLevelCreateView, self).get(request, *args, **kwargs)


class AdministrativeLevelSearchListView(PageMixin, LoginRequiredApproveRequiredMixin, ListView):
    """Display administrative level list by parent choice"""

    model = AdministrativeLevel
    queryset = []
    template_name = "administrative_level/list.html"
    context_object_name = "administrativelevels"
    title = _("Administrative levels")
    active_level1 = "administrative_levels"
    breadcrumb = [
        {"url": "", "title": title},
    ]

    def get_queryset(self):
        search = self.request.GET.get("search", None)
        page_number = self.request.GET.get("page", None)
        _type = self.request.GET.get("type", "Village")
        # `type` is stored in different casings across datasets (e.g. "Village"
        # in the Togo seed vs "village" in the Benin dump), so always compare
        # case-insensitively. Ordered by name so pagination is deterministic.
        base = AdministrativeLevel.objects.filter(type__iexact=_type).order_by("name")
        if search:
            if search == "All":
                return Paginator(base, base.count() or 1).get_page(page_number)
            search = search.upper()
            return Paginator(base.filter(name__icontains=search), 100).get_page(page_number)
        return Paginator(base, 100).get_page(page_number)

    def get_context_data(self, **kwargs):
        ctx = super(AdministrativeLevelSearchListView, self).get_context_data(**kwargs)
        # Pull the actual level names from the data so the form labels, select2
        # placeholders, and the "Choice the X in Y" / "See X" copy can match
        # the dataset's vocabulary (Country/Département/... for Benin,
        # Region/Prefecture/... for Togo, etc.).
        hierarchy_labels = AdministrativeLevel.get_hierarchy_labels()
        # When the dataset has a single root (e.g. Benin = one "country" row),
        # hide the top-level dropdown and pre-populate the next level.
        roots = AdministrativeLevel.objects.filter(parent__isnull=True)
        single_region = roots.first() if roots.count() == 1 else None
        ctx["single_region"] = single_region
        ctx["form"] = VillageSearchForm(
            hierarchy_labels=hierarchy_labels,
            single_region=single_region,
            initial={"region": single_region} if single_region else None,
        )
        ctx["search"] = self.request.GET.get("search", None)
        ctx["type"] = self.request.GET.get("type", "Village")
        ctx["current_language"] = translation.get_language()
        ctx["hierarchy_labels"] = hierarchy_labels
        ctx["leaf_label"] = hierarchy_labels[-1] if hierarchy_labels else _("Village")
        ctx["parent_of_leaf_label"] = (
            hierarchy_labels[-2] if len(hierarchy_labels) >= 2 else _("Arrondissement")
        )
        return ctx

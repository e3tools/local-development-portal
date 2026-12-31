"""
New needs page (staff only): decide what to do with the needs found in the answers of
the facilitators. Rendered once, then each decision swaps its card over HTMX, like the
category review page.
"""

from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import generic

from administrativelevels.models import Project, Sector
from cosomis.mixins import PageMixin
from . import category_review as review
from . import new_needs
from .models import Investment, NewNeed
from .views_category_review import StaffRequiredMixin

PAGE_SIZE = 10


def form_choices():
    projects = Project.objects.approved().order_by("name")
    return {
        "sector_groups": [
            (category, [(sector, review.estimated_cost_for(sector)) for sector in sectors])
            for category, sectors in review.grouped_sectors()
        ],
        "projects": projects,
        "default_project": next((p for p in projects if p.name == new_needs.DEFAULT_PROJECT), None),
        "funding_choices": [
            choice for choice in Investment.PROJECT_STATUS_CHOICES if choice[0] in new_needs.FUNDING_CHOICES
        ],
        "max_needs": new_needs.MAX_BY_SUB_COMPONENT,
    }


def _add_undo(needs):
    for need in needs:
        need.undoable = need.status != NewNeed.PENDING and new_needs.can_undo(need)
    return needs


def results_context(params):
    filters = new_needs.NeedFilters(params)
    page_obj = Paginator(filters.queryset(), PAGE_SIZE).get_page(params.get("page"))
    page_obj.object_list = _add_undo(new_needs.add_neighbours(list(page_obj.object_list)))
    querystring = params.copy()
    querystring.pop("page", None)
    return {
        "filters": filters, "page_obj": page_obj, "progress": filters.progress(),
        "querystring": querystring.urlencode(), **form_choices(),
    }


class NewNeedsView(StaffRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "investments/new_needs/page.html"
    title = _("New needs")

    def get_template_names(self):
        if self.request.htmx:
            return ["investments/new_needs/_results.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(results_context(self.request.GET))
        context["sub_components"] = Investment.SUB_COMPONENT_CHOICES
        return context


class DecisionView(StaffRequiredMixin, generic.View):
    """POST: apply a decision, then return the refreshed card."""

    def post(self, request, pk):
        need = get_object_or_404(NewNeed, pk=pk)
        error = ""
        try:
            answer = self.decide(request, need)
        except new_needs.DecisionError:
            error, answer = self.refused, None
        if answer:
            return answer
        if not request.htmx:
            return redirect("investments:new_needs")
        need = get_object_or_404(new_needs.with_card_data(NewNeed.objects.all()), pk=pk)
        _add_undo(new_needs.add_neighbours([need]))
        return render(request, "investments/new_needs/_card.html", {
            "need": need, "error": error, "just_decided": not error, "swapped": True,
            **form_choices(),
        })

    refused = _("This need has already been decided.")


class NewNeedAddView(DecisionView):
    def decide(self, request, need):
        sector_id, project_id = request.POST.get("sector", ""), request.POST.get("project", "")
        sector = (
            Sector.objects.select_related("category").filter(pk=sector_id).first()
            if sector_id.isdigit() else None
        )
        if sector is None:
            return HttpResponseBadRequest(_("Choose a sub-category."))
        title = request.POST.get("title", "").strip()
        funding = request.POST.get("funding", "")
        if not title or funding not in new_needs.FUNDING_CHOICES:
            return HttpResponseBadRequest(_("The title and the funding are required."))
        project = None
        if funding != Investment.NOT_FUNDED:
            project = (
                Project.objects.approved().filter(pk=project_id).first() if project_id.isdigit() else None
            )
            if project is None:
                return HttpResponseBadRequest(_("Choose the project that funds this need."))
        new_needs.add_to_portal(need, request.user, title, sector, funding, project)


class NewNeedAlreadyView(DecisionView):
    def decide(self, request, need):
        investment_id = request.POST.get("investment", "")
        investment = None
        if investment_id:
            investment = get_object_or_404(
                Investment.all_objects.filter(administrative_level=need.administrative_level_id),
                pk=investment_id if investment_id.isdigit() else 0,
            )
        new_needs.mark_already_handled(
            need, request.user, investment, request.POST.get("note", "").strip()
        )


class NewNeedUndoView(DecisionView):
    refused = _("This decision can no longer be undone: what was added is already used.")

    def decide(self, request, need):
        new_needs.undo_decision(need)

"""The "Priorities" tab of the profiles and its Excel export."""

from django.core.exceptions import PermissionDenied
from django.utils.text import slugify
from django.views.generic import DetailView

from administrativelevels.models import AdministrativeLevel
from administrativelevels.locality_priorities import LocalityPriorities
from administrativelevels.locality import descendant_village_ids
from cosomis.mixins import LoginRequiredApproveRequiredMixin
from investments import cart as partner_cart
from investments.export.xlsx import investments_xlsx_response
from investments.models import Investment
from usermanager.roles import is_partner
from utils.mixpanel.utils import track_user_activity


class LocalityPrioritiesView(LoginRequiredApproveRequiredMixin, DetailView):
    """HTMX partial: the needs of every village below a locality, with a
    cascading administrative filter (see administrativelevels/locality_priorities.py).
    POST toggles a not-funded investment in the user's cart and re-renders."""

    model = AdministrativeLevel
    template_name = "shared/locality_priorities.html"

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not is_partner(request.user):
            raise PermissionDenied
        investment_id = request.POST.get("cart-toggle", "")
        if investment_id.isdigit():
            investment = Investment.objects.filter(
                id=investment_id,
                administrative_level_id__in=descendant_village_ids(self.object),
            ).first()
            if investment:
                added = partner_cart.toggle(request.user, investment)
                if added is not None:
                    track_user_activity(request, 'AddInvestmentInPackage' if added else 'RemoveInvestmentInPackage')
        return self.render_to_response(self.get_context_data())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(LocalityPriorities(self.object, self.request.GET).get_context())
        context["cart_items_id"] = partner_cart.cart_investment_ids(self.request.user)
        return context


class LocalityPrioritiesExportView(LoginRequiredApproveRequiredMixin, DetailView):
    """Excel export of the "Priorities" tab, with the same filters."""

    model = AdministrativeLevel

    def get(self, request, *args, **kwargs):
        level = self.get_object()
        queryset = LocalityPriorities(level, request.GET).filtered_queryset()
        return investments_xlsx_response(
            queryset, "besoins_{}".format(slugify(level.name) or level.id),
            include_internal_ids=not is_partner(request.user))

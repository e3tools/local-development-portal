from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.request import Request

from investments.export.xlsx import investments_xlsx_response
from usermanager.roles import is_partner


@login_required
def export_investments_to_excel(request):
    """Needs of the investments page, with the filters of its querystring."""
    if not request.user.is_approved:
        raise PermissionDenied
    from investments.ajax_views import InvestmentModelViewSet

    viewset = InvestmentModelViewSet()
    viewset.request = Request(request)
    viewset.format_kwarg = None
    return investments_xlsx_response(
        viewset.get_queryset(), "besoins", include_internal_ids=not is_partner(request.user))

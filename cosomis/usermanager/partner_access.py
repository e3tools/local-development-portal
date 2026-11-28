"""
What a partner account can reach.

Partners only see the investments home page, the locality profiles, the
dashboard and the gallery (read-only), plus their own cart / positionings,
the Excel exports and their account pages. Everything else answers 403,
whatever the view's own mixins say: the list below is the single source of
truth, enforced by PartnerAccessMiddleware.
"""

from django.core.exceptions import PermissionDenied
from django.urls import Resolver404, resolve
from django.views.defaults import permission_denied

from usermanager.roles import is_partner

# Named routes ("namespace:name").
PARTNER_ALLOWED_VIEWS = frozenset({
    "set_language",
    # Account
    "usermanager:login", "usermanager:logout", "usermanager:pending",
    "usermanager:password_reset", "usermanager:password_reset_done",
    "usermanager:password_reset_confirm", "usermanager:password_reset_complete",
    "usermanager:change_password", "usermanager:user_manager_email_notification",
    "usermanager:email-verification",
    "usermanager:account_password_change", "usermanager:account_password_change_done",
    "investments:profile",
    # Investments home page (list, totals, filters) and Excel export
    "investments:home_investments",
    "investments:investment-list", "investments:investment-total_results",
    "investments:investment-results",
    "investments:export:export_investments_excel",
    # Partner cart and positionings
    "investments:partner_cart", "investments:partner_positionings", "investments:partner_organization",
    "investments:partner_positioning_detail", "investments:investor_notifications",
    # Locality profiles
    "administrativelevels:search", "administrativelevels:detail",
    "administrativelevels:village_detail", "administrativelevels:canton_detail",
    "administrativelevels:canton_planning_summary", "administrativelevels:canton_map",
    "administrativelevels:commune_detail", "administrativelevels:prefecture_detail",
    "administrativelevels:region_detail", "administrativelevels:locality_priorities",
    "administrativelevels:locality_priorities_export",
    "administrativelevels:infrastructure",
    "administrativelevels:utils:get_choices_for_next_administrative_level",
    "administrativelevels:utils:get_choices_for_next_administrative_level_no_condition",
    "administrativelevels:utils:get_ancestor_administrative_levels",
    "administrativelevels:utils:administrative_level_summary",
    "administrativelevels:utils:task_detail",
    # Gallery: browsing and single downloads (not the bulk ZIP)
    "administrativelevels:attachments", "administrativelevels:utils:attachment_filter",
    "administrativelevels:attachment_download_by_id",
    # Dashboard
    "dashboard:dashboard_summary", "dashboard:statistics",
    "dashboard:dashboard_download_excel_file",
})

# Unnamed routes, by view class / function path.
PARTNER_ALLOWED_FUNCS = frozenset({
    "investments.ajax_views.FillAdmLevelsSelectFilters",
    "investments.ajax_views.FillSectorsSelectFilters",
    "django.views.generic.base.RedirectView",
    "django.views.static.serve",
})


def partner_can_access(path):
    try:
        match = resolve(path)
    except Resolver404:
        return True  # let Django answer 404
    if match.url_name:
        return match.view_name in PARTNER_ALLOWED_VIEWS
    return match._func_path in PARTNER_ALLOWED_FUNCS


class PartnerAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_partner(request.user) and not partner_can_access(request.path_info):
            # Answer the 403 page directly: an expected refusal, not an error to log.
            return permission_denied(request, PermissionDenied("Partner accounts cannot open this page."))
        return self.get_response(request)

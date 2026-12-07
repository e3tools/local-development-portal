from django.contrib import messages
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.urls import Resolver404, resolve, reverse
from django.utils.http import urlencode
from django.utils.translation import gettext as _

PROFILE_URL_NAME = "investments:profile"

# Reachable with an incomplete profile: login/logout/password/token pages,
# the Django admin and the assistant drawer (it loads on the profile page too).
EXEMPT_NAMESPACES = {"usermanager", "admin", "assistant"}


class RequireCompleteProfileMiddleware:
    """Send approved users whose required profile fields are empty to their
    profile page until they fill them in.

    Only language-prefixed portal pages are gated: the REST API, static and
    media files and unknown URLs pass through untouched. Page navigations are
    redirected with `?next=` so the profile page can send the user back;
    background requests (HTMX, XHR) and form posts get a 403 instead of a
    redirect their caller would not follow.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (user is not None and user.is_authenticated and user.is_approved
                and not self._is_exempt(request)
                and user.missing_required_profile_fields()):
            return self._block(request)
        return self.get_response(request)

    @staticmethod
    def _is_exempt(request):
        try:
            match = resolve(request.path_info)
        except Resolver404:
            return True
        return match.view_name == PROFILE_URL_NAME or bool(
            set(match.namespaces) & EXEMPT_NAMESPACES)

    @staticmethod
    def _block(request):
        is_background = (getattr(request, "htmx", False)
                         or request.headers.get("x-requested-with") == "XMLHttpRequest")
        if request.method != "GET" or is_background:
            return HttpResponseForbidden(_("Complete your profile before using the portal."))
        messages.warning(request, _("Please complete your profile before using the portal."))
        query = urlencode({"next": request.get_full_path()})
        return HttpResponseRedirect(f"{reverse(PROFILE_URL_NAME)}?{query}")

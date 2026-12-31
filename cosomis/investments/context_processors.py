from datetime import timedelta

from django.conf import settings
from django.db.models import Count
from django.utils import timezone

from administrativelevels.models import Project
from investments.models import NewNeed, Package
from usermanager.models import Organization, User
from usermanager.roles import PARTNER_GROUP, can_moderate, is_partner


def _urgent_since():
    return timezone.now() - timedelta(days=getattr(settings, "MAX_RESPONSE_DAYS", 3))


def notifications(request):
    """Bell badge: what the moderator has to review, or the answers a partner
    has not looked at yet."""
    resp = {"pending_approvals": 0, "has_urgent_approvals": False, "new_needs_waiting": 0}
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return resp
    if user.is_staff:
        resp["new_needs_waiting"] = NewNeed.objects.filter(status=NewNeed.PENDING).count()
    if can_moderate(user):
        urgent = _urgent_since()
        accounts = User.objects.filter(is_approved=None, groups__name=PARTNER_GROUP)
        organizations = Organization.objects.filter(status=Organization.PENDING)
        positionings = Package.objects.submitted_positionings()
        projects = Project.objects.filter(status=Project.PENDING)
        resp["pending_approvals"] = (
            accounts.count() + organizations.count() + projects.count() + positionings.count())
        resp["has_urgent_approvals"] = (
            accounts.filter(date_joined__lte=urgent).exists()
            or organizations.filter(created_date__lte=urgent).exists()
            or projects.filter(created_date__lte=urgent).exists()
            or positionings.filter(updated_date__lte=urgent).exists()
        )
    elif is_partner(user):
        resp["pending_approvals"] = Package.objects.filter(
            user=user, status__in=[Package.APPROVED, Package.REJECTED], acknowledge_by_investor=False,
        ).count()
    return resp


def cart_items(request):
    """Number of needs in the partner's cart (staff have no cart). Never
    creates a cart: that only happens when a partner adds a need."""
    user = getattr(request, "user", None)
    if not is_partner(user):
        return {"cart_items": 0}
    cart = (
        Package.objects.filter(user=user, status=Package.PENDING_SUBMISSION)
        .annotate(n=Count("funded_investments")).order_by("-id").first()
    )
    return {"cart_items": cart.n if cart else 0}

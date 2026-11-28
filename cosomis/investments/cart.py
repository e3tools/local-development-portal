"""
Partner cart: the needs a partner is interested in, before submitting them as
a positioning. Only partners have a cart, and only unfunded needs go in it.
"""

from django.db import transaction
from django.utils import timezone

from investments.models import Investment, Package
from usermanager.roles import is_partner


def active_cart(user, create=True):
    """The partner's cart (PENDING_SUBMISSION package), created on demand."""
    cart = Package.objects.filter(user=user, status=Package.PENDING_SUBMISSION).order_by("-id").first()
    if cart is None and create:
        cart = Package.objects.create(user=user, status=Package.PENDING_SUBMISSION)
    return cart


def cart_investment_ids(user):
    if not is_partner(user):
        return set()
    cart = active_cart(user, create=False)
    return set(cart.funded_investments.values_list("id", flat=True)) if cart else set()


def toggle(user, investment):
    """Add or remove an unfunded need. Returns True if it is now in the cart,
    False if removed, None if nothing was done (not a partner / funded need)."""
    if not is_partner(user):
        return None
    cart = active_cart(user)
    if cart.funded_investments.filter(id=investment.id).exists():
        cart.funded_investments.remove(investment)
        return False
    if investment.project_status != Investment.NOT_FUNDED:
        return None
    cart.funded_investments.add(investment)
    return True


def add_many(user, investments):
    """Add the unfunded needs among `investments` (a queryset). Returns how many were added."""
    if not is_partner(user):
        return 0
    cart = active_cart(user)
    already = set(cart.funded_investments.values_list("id", flat=True))
    ids = [i for i in investments.filter(project_status=Investment.NOT_FUNDED).values_list("id", flat=True)
           if i not in already]
    cart.funded_investments.add(*ids)
    return len(ids)


@transaction.atomic
def submit(user, note=""):
    """Submit the cart as a positioning, with the partner's organization at that
    moment. Needs funded in the meantime are taken
    out of it first. Returns (positioning, removed_funded_count) or (None, 0)
    when nothing is left to submit."""
    cart = active_cart(user, create=False)
    if cart is None:
        return None, 0
    funded = list(cart.funded_investments.exclude(project_status=Investment.NOT_FUNDED))
    if funded:
        cart.funded_investments.remove(*funded)
    if not cart.funded_investments.exists():
        return None, len(funded)
    cart.status = Package.PENDING_APPROVAL
    cart.submitted_at = timezone.now()
    cart.partner_note = (note or "").strip() or None
    cart.organization_id = user.organization_id
    cart.save()
    return cart, len(funded)

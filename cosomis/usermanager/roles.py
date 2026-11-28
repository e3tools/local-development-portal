"""
Account roles.

- Staff: every approved account that is not a partner (current users).
- Partner: member of the PARTNER_GROUP group. Read-only access to a few
  pages (see usermanager/partner_access.py), Excel exports and a cart to
  position themselves on unfunded needs.
- Moderator: approves accounts, organizations and partner positionings.
  For now only superusers (or the legacy `is_moderator` flag).
"""

PARTNER_GROUP = "Partenaire"


def is_partner(user):
    if not getattr(user, "is_authenticated", False) or user.is_superuser:
        return False
    cached = getattr(user, "_is_partner_cache", None)
    if cached is None:
        cached = user.groups.filter(name=PARTNER_GROUP).exists()
        user._is_partner_cache = cached
    return cached


def can_moderate(user):
    return bool(
        getattr(user, "is_authenticated", False)
        and (user.is_superuser or getattr(user, "is_moderator", False))
    )

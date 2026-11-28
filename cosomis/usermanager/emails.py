"""
E-mails of the partner access flow. Every message uses the programme name
from settings (PROGRAM_NAME) and absolute links built on FRONTEND_URL_ROOT.
"""

import logging
from datetime import datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)


def absolute_url(path):
    return "{}{}".format((getattr(settings, "FRONTEND_URL_ROOT", "") or "").rstrip("/"), path)


def send_html_email(subject, template_name, context, to):
    recipients = [address for address in to if address]
    if not recipients or not getattr(settings, "PARTNER_EMAILS_ENABLED", False):
        return False
    context = {
        "program_name": settings.PROGRAM_NAME,
        "current_year": datetime.now().year,
        "login_url": absolute_url(reverse("usermanager:login")),
        **context,
    }
    message = EmailMessage(
        subject="[{}] {}".format(settings.PROGRAM_NAME, subject),
        body=render_to_string(template_name, context),
        from_email=settings.EMAIL_HOST_USER or None,
        to=recipients,
    )
    message.content_subtype = "html"
    try:
        message.send()
    except Exception:  # an e-mail failure must not break the user's action
        logger.exception("Could not send e-mail %r to %s", subject, recipients)
        return False
    return True


def display_name(user):
    return user.get_full_name() or user.email


def moderator_emails():
    return list(
        get_user_model().objects.filter(is_active=True, is_superuser=True)
        .exclude(email="").values_list("email", flat=True)
    )


def send_partner_request_received(user):
    with translation.override("fr"):
        return send_html_email(
            _("Your partner access request has been received"),
            "email/partner_request_received.html",
            {"user_name": display_name(user), "organization": user.organization},
            [user.email],
        )


def notify_moderators_of_request(user):
    with translation.override("fr"):
        return send_html_email(
            _("New partner access request"),
            "email/partner_request_moderator.html",
            {
                "user_name": display_name(user),
                "user_email": user.email,
                "organization": user.organization,
                "review_url": absolute_url(reverse("usermanager:partners")),
            },
            moderator_emails(),
        )


def send_partner_decision(user, approved):
    with translation.override("fr"):
        return send_html_email(
            _("Your partner access has been approved") if approved
            else _("Your partner access request was not accepted"),
            "email/partner_decision.html",
            {"user_name": display_name(user), "approved": approved},
            [user.email],
        )


# --- Partner positionings -------------------------------------------------

def _positioning_context(package):
    from django.db.models import Sum
    return {
        "user_name": display_name(package.user),
        "organization": package.user.organization,
        "needs_count": package.funded_investments.count(),
        "estimated_cost": package.funded_investments.aggregate(total=Sum("estimated_cost"))["total"] or 0,
        "submitted_at": package.submitted_at,
        "partner_note": package.partner_note,
    }


def send_positioning_submitted(package):
    with translation.override("fr"):
        return send_html_email(
            _("Your positioning has been submitted"),
            "email/positioning_submitted.html",
            {**_positioning_context(package),
             "detail_url": absolute_url(reverse("investments:partner_positioning_detail", args=[package.id]))},
            [package.user.email],
        )


def notify_moderators_of_positioning(package):
    with translation.override("fr"):
        return send_html_email(
            _("New partner positioning to review"),
            "email/positioning_moderator.html",
            {**_positioning_context(package),
             "partner_email": package.user.email,
             "review_url": absolute_url(reverse("investments:staff_positioning_detail", args=[package.id]))},
            moderator_emails(),
        )


def send_positioning_decision(package):
    from investments.models import PackageFundedInvestment
    items = PackageFundedInvestment.objects.filter(package=package)
    with translation.override("fr"):
        return send_html_email(
            _("Answer to your positioning"),
            "email/positioning_decision.html",
            {**_positioning_context(package),
             "status": package.get_status_display(),
             "accepted_count": items.filter(status=PackageFundedInvestment.APPROVED).count(),
             "declined_count": items.filter(status=PackageFundedInvestment.REJECTED).count(),
             "reason": package.rejection_reason,
             "detail_url": absolute_url(reverse("investments:partner_positioning_detail", args=[package.id]))},
            [package.user.email],
        )

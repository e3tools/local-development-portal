"""
Need (investment) filters shared by every page: investments list and its
API, dashboard, locality "Priorities" tab. One definition per filter, with
its choices (value, label) and the condition it applies.
"""

from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from investments.models import Investment

# "Endorsed by" groups: Investment boolean field -> label (Benin groups).
SUBPOPULATIONS = (
    ("endorsed_by_youth", _("Youth")),
    ("endorsed_by_chiefs", _("Notables & Chefferie")),
    ("endorsed_by_women", _("Women")),
    ("endorsed_by_pastoralist", _("Ethnic minorities")),
    ("endorsed_by_agriculturist", _("Agriculturist")),
)
SUBPOPULATION_FIELDS = tuple(field for field, _label in SUBPOPULATIONS)

# Dashboard charts "needs by sector for each group": chart key -> field.
DASHBOARD_GROUPS = {
    "youth": "endorsed_by_youth",
    "women": "endorsed_by_women",
    "farmers": "endorsed_by_agriculturist",
    "minorities": "endorsed_by_pastoralist",
    "chiefs": "endorsed_by_chiefs",
}

# Funding status: querystring value -> label; statuses in
# Investment.FUNDING_FILTER_STATUSES.
FUNDING_STATUSES = (
    ("not_funded", _("Unfunded needs")),
    ("funded_not_started", _("Funded — not started")),
    ("in_progress", _("Funded — in progress")),
    ("completed", _("Funded — completed")),
)

# Rank of the need in its village (1 = top priority).
RANKINGS = (
    ("1", _("Priority 1")),
    ("2", _("Priorities 1 and 2")),
    ("3", _("Priorities 1 to 3")),
)


def as_options(choices):
    """[{"id": value, "name": label}, ...] for templates that loop on dicts."""
    return [{"id": value, "name": label} for value, label in choices]


def subpopulation_q(values):
    """Endorsed by at least one of the selected groups (unknown values ignored)."""
    condition = Q()
    for field in values:
        if field in SUBPOPULATION_FIELDS:
            condition |= Q(**{field: True})
    return condition


def funding_statuses(values):
    """project_status values matching the selected funding choices."""
    return [Investment.FUNDING_FILTER_STATUSES[v] for v in values if v in Investment.FUNDING_FILTER_STATUSES]


def ranking_q(value):
    """Needs ranked 1..value in their village; no condition for an unknown value."""
    return Q(ranking__lte=int(value)) if value in dict(RANKINGS) else Q()

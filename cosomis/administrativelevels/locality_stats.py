"""
Figures shown on the locality profiles (village, arrondissement, commune,
department, country), always computed from the villages of the subtree.
"""

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce

from administrativelevels.locality_priorities import descendant_village_ids
from administrativelevels.models import Task
from investments.models import Investment


def needs_summary(level, village_ids=None):
    """Needs (investments) of the villages below `level`: how many, in how many
    villages, how many funded, estimated and funded cost."""
    if village_ids is None:
        village_ids = descendant_village_ids(level)
    funded = ~Q(project_status=Investment.NOT_FUNDED)
    summary = Investment.objects.filter(administrative_level_id__in=village_ids).aggregate(
        needs=Count("id"),
        funded=Count("id", filter=funded),
        cost=Coalesce(Sum("estimated_cost"), 0),
        funded_cost=Coalesce(Sum("estimated_cost", filter=funded), 0),
        villages_with_needs=Count("administrative_level", distinct=True),
    )
    summary["village_count"] = len(village_ids)
    summary["is_aggregate"] = not level.is_village()
    return summary


def planning_completion(village_ids):
    """Share of completed planning-cycle tasks over the given villages, in %,
    or '-' when they have no task."""
    tasks = Task.objects.filter(activity__phase__village_id__in=village_ids)
    total = tasks.count()
    if not total:
        return "-"
    return round(tasks.filter(status=Task.COMPLETED).count() * 100 / total, 2)

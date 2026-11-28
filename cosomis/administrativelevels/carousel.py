"""
Photos of the carousel at the top of every locality profile.

Same priority as the gallery: completed sub-projects first, then sub-projects
in progress, then the community process; newest first within each group.
Scanned documents (minutes, lists...) are left out even when they are images.
"""

from django.db.models import Case, IntegerField, Q, Subquery, Value, When

from cosomis.constants import IMAGE_EXTENSIONS
from investments.models import Attachment

CAROUSEL_SIZE = 12

PROCESS_ORDER = Case(
    When(process_moment=Attachment.COMPLETED_INFRASTRUCTURE, then=Value(1)),
    When(process_moment=Attachment.INFRASTRUCTURE_IN_PROGRESS, then=Value(2)),
    When(process_moment=Attachment.COMMUNITY_PROCESS, then=Value(3)),
    default=Value(4),
    output_field=IntegerField(),
)


def _image_url_q():
    q = Q()
    for ext in IMAGE_EXTENSIONS:
        q |= Q(url__icontains=ext)
    return q


def carousel_images(level_ids, limit=CAROUSEL_SIZE):
    """Up to `limit` photos attached to the given levels (or to their planning
    tasks), completed sub-projects first."""
    from administrativelevels.models import Task

    # Tasks of the levels as a subquery: joining task / activity / phase for
    # every attachment made the database scan all of them (~6x slower).
    level_tasks = Task.objects.filter(activity__phase__village_id__in=level_ids).values("id")
    return list(
        Attachment.objects.filter(
            Q(adm_id__in=level_ids) | Q(task_id__in=Subquery(level_tasks))
        )
        .filter(_image_url_q())
        .exclude(type=Attachment.DOCUMENT)
        .annotate(process_order=PROCESS_ORDER)
        .order_by("process_order", "-created_date", "-id")[:limit]
    )


def images_context(level_ids, limit=CAROUSEL_SIZE):
    images = carousel_images(level_ids, limit)
    return {
        "images": images,
        "exists_at_least_image": bool(images),
        "first_image": images[0] if images else None,
    }

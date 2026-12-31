from django import template
from django.utils.translation import ngettext

from administrativelevels.models import SyncRun

register = template.Library()


def describe_changes(changes):
    """The changes worth reading in one line, in words."""
    def number(name):
        return changes.get(name, 0)

    texts = (
        (number("new_needs"), ngettext("%d new need to review", "%d new needs to review", number("new_needs"))),
        (number("tasks_completed"), ngettext("%d task completed", "%d tasks completed", number("tasks_completed"))),
        (number("tasks_reopened"), ngettext("%d task reopened", "%d tasks reopened", number("tasks_reopened"))),
        (number("tasks_created"), ngettext("%d new task", "%d new tasks", number("tasks_created"))),
        (number("tasks_removed"), ngettext("%d task removed", "%d tasks removed", number("tasks_removed"))),
        (number("files_added"), ngettext("%d new file", "%d new files", number("files_added"))),
        (number("files_removed"), ngettext("%d file removed", "%d files removed", number("files_removed"))),
        (number("localities_created"),
         ngettext("%d new locality", "%d new localities", number("localities_created"))),
    )
    return [text % count for count, text in texts if count]


@register.inclusion_tag("layouts/edcc_update.html", takes_context=True)
def edcc_update(context):
    """The last update from eDCC, at the bottom of the pages of the administrator."""
    user = getattr(context.get("request"), "user", None)
    if not getattr(user, "is_superuser", False):
        return {"show": False}
    ended = SyncRun.objects.exclude(finished_at=None)
    last, last_success = ended.first(), ended.filter(succeeded=True).first()
    return {
        "show": True,
        "last_success": last_success,
        "failed": last if last and not last.succeeded else None,
        "changes": describe_changes(last_success.changes) if last_success else [],
    }

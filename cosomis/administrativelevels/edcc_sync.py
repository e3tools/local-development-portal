"""
Update of the portal from eDCC: localities, planning cycle, answers and files.

All or nothing: eDCC is read first, then everything is written in one transaction.

What the portal adds afterwards is never touched: needs and sub-projects (nothing is
written in Investment), population, coordinates and aliases of the localities, photos of
the sub-projects. Rows that did not change keep their id and their dates: the addresses
of the files and the order of the photos depend on them.
"""

import posixpath
from collections import Counter
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from administrativelevels.edcc import EdccError
from administrativelevels.models import Activity, AdministrativeLevel, Phase, Task
from investments.models import Attachment
from investments.stored_files import find_stored_file

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff"}
URL_MAX_LENGTH = Attachment._meta.get_field("url").max_length
BATCH = 500
# More tasks than this share to remove means that something is wrong in eDCC.
MAX_REMOVED_SHARE = 0.05
# ... but never for so few of them.
MIN_REMOVED = 500


def _set(instance, values):
    """Give these values to an instance; True if one of them is new."""
    changed = False
    for name, value in values.items():
        if getattr(instance, name) != value:
            setattr(instance, name, value)
            changed = True
    return changed


def _save(model, instances, fields):
    # bulk_update does not set the automatic date
    now = timezone.now()
    for instance in instances:
        instance.updated_date = now
    model.objects.bulk_update(instances, [*fields, "updated_date"], batch_size=BATCH)


class EdccSync:
    def __init__(self, data):
        self.data = data
        self.count = Counter()

    def apply(self):
        """Write the data; returns the number of changes by kind."""
        with transaction.atomic():
            self.sync_localities()
            self.sync_cycles()
            self.sync_tasks()
            self.sync_files()
            self.remove_old_tasks()
        return {name: number for name, number in self.count.items() if number}

    # --- localities ----------------------------------------------------------------

    def sync_localities(self):
        self.levels = {
            str(level.no_sql_db_id): level
            for level in AdministrativeLevel.objects.exclude(no_sql_db_id=None).order_by("-pk")
        }
        waiting, changed = list(self.data["localities"]), []
        ids = {str(row["id"]) for row in waiting}
        while waiting:
            # the parents first, whatever the order of eDCC
            ready = [
                row for row in waiting
                if str(row["parent_id"]) not in ids or str(row["parent_id"]) in self.levels
            ]
            if not ready:
                raise EdccError(_("The localities of eDCC have parents in a loop."))
            for row in ready:
                self.sync_locality(row, changed)
            done = {row["id"] for row in ready}
            waiting = [row for row in waiting if row["id"] not in done]
        _save(AdministrativeLevel, changed, ["name", "type", "parent"])
        self.count["localities_updated"] = len(changed)

    def sync_locality(self, row, changed):
        parent = self.levels.get(str(row["parent_id"]))
        # an empty value of eDCC never replaces the one of the portal
        values = {
            name: value
            for name, value in (("name", row["name"]), ("type", row["type"]), ("parent", parent))
            if value
        }
        level = self.levels.get(str(row["id"]))
        if level is None:
            self.levels[str(row["id"])] = AdministrativeLevel.objects.create(
                no_sql_db_id=row["id"], **{"type": "country", **values}
            )
            self.count["localities_created"] += 1
        elif _set(level, values):
            changed.append(level)

    # --- phases and activities -----------------------------------------------------

    def sync_cycles(self):
        """The phases and activities of each facilitator in each locality.

        eDCC only gives the tasks. The rows made by the former synchronisation are found
        again through their tasks, the ones made here through their own identifier.
        """
        self.process = {row["id"]: row for row in self.data["tasks"]}
        steps = {row["id"]: row for row in self.data["activities"]}
        stages = {row["id"]: row for row in self.data["phases"]}
        self.tasks = {
            task.no_sql_db_id: task
            for task in Task.objects.exclude(no_sql_db_id=None).select_related("activity__phase")
        }
        self.known_tasks = len(self.tasks)

        phases, activities = {}, {}
        self.work = []
        for row in self.data["work"]:
            level = self.levels.get(str(row["locality_id"]))
            if level is None:
                self.count["tasks_in_unknown_localities"] += 1
                continue
            self.work.append((row, level))
            task = self.tasks.get(row["key"])
            if task and task.activity.phase.village_id == level.pk:
                activity_id = self.process[row["task_id"]]["activity_id"]
                place = (row["agent"], level.pk)
                activities.setdefault((*place, activity_id), task.activity)
                phases.setdefault((*place, steps[activity_id]["phase_id"]), task.activity.phase)
        made_here = {
            model: {row.no_sql_db_id: row for row in model.objects.filter(no_sql_db_id__startswith="edcc-")}
            for model in (Phase, Activity)
        }

        changed = {Phase: {}, Activity: {}}

        def find(model, found, key, source, **parent):
            row = found.get(key)
            values = {name: source[name] for name in ("name", "description", "order")}
            if row is None:
                code = "edcc-%s-%s-%s" % key
                row = made_here[model].get(code)
                if row is None:
                    row = model.objects.create(no_sql_db_id=code, **values, **parent)
                    self.count["cycles_created"] += model is Phase
                found[key] = row
            if _set(row, values):
                changed[model][row.pk] = row
            return row

        self.activities = {}
        for row, level in self.work:
            step = steps[self.process[row["task_id"]]["activity_id"]]
            place = (row["agent"], level.pk)
            key = (*place, step["id"])
            if key in self.activities:
                continue
            phase = find(Phase, phases, (*place, step["phase_id"]), stages[step["phase_id"]], village=level)
            self.activities[key] = find(Activity, activities, key, step, phase=phase)
        for model, rows in changed.items():
            _save(model, list(rows.values()), ["name", "description", "order"])

    # --- tasks and answers ---------------------------------------------------------

    def sync_tasks(self):
        forms = {row["id"]: row["form"] for row in self.data["forms"]}
        new, changed = [], []
        for row, level in self.work:
            source = self.process[row["task_id"]]
            values = {
                "activity_id": self.activities[(row["agent"], level.pk, source["activity_id"])].pk,
                "name": source["name"],
                "description": source["description"],
                "order": source["order"],
                "status": Task.COMPLETED if row["completed"] else Task.NOT_STARTED,
                # as the phone wrote them: the page of a task reads this format
                "form_responses": row["answers"],
                "form": forms[row["form_id"]],
            }
            task = self.tasks.get(row["key"])
            if task is None:
                new.append(Task(no_sql_db_id=row["key"], **values))
                continue
            before = task.status
            if _set(task, values):
                changed.append(task)
                self.count["tasks_completed"] += task.status != before == Task.NOT_STARTED
                self.count["tasks_reopened"] += task.status != before == Task.COMPLETED
        Task.objects.bulk_create(new, batch_size=BATCH)
        self.tasks.update({task.no_sql_db_id: task for task in new})
        _save(Task, changed, [
            "activity", "name", "description", "order", "status", "form_responses", "form",
        ])
        self.count["tasks_created"] = len(new)
        self.count["tasks_updated"] = len(changed)

    # --- files ---------------------------------------------------------------------

    def sync_files(self):
        saved, without_task = {}, {}
        for file in Attachment.objects.filter(url__contains="/proof_of_work/").order_by("pk"):
            stored = find_stored_file(file.url)
            if stored is None:
                continue
            if file.task_id is None:
                without_task.setdefault(stored.key, []).append(file)
            else:
                saved.setdefault(file.task_id, {}).setdefault(stored.key, []).append(file)

        new, changed, gone = [], [], []
        for row, level in self.work:
            task = self.tasks[row["key"]]
            known = saved.get(task.pk, {})
            values = {"adm_id": level.pk, "task_id": task.pk, "name": task.name, "order": task.order}
            keys = dict.fromkeys(
                file["path"] for file in row["files"] if file["status"] == "received"
            )
            self.count["files_on_phones"] += sum(file["status"] == "phone" for file in row["files"])
            for key in keys:
                files = known.pop(key, None) or without_task.pop(key, None)
                if files:
                    if _set(files[0], values):
                        changed.append(files[0])
                    gone += files[1:]  # the same file twice in the same task
                    continue
                url = f"{settings.EDCC_URL}/{settings.EDCC_FILES_BUCKET}/{quote(key)}"
                if len(url) > URL_MAX_LENGTH or find_stored_file(url) != (settings.EDCC_FILES_BUCKET, key):
                    self.count["files_refused"] += 1
                    continue
                image = posixpath.splitext(key)[1].lower() in IMAGE_EXTENSIONS
                new.append(Attachment(
                    url=url, type=Attachment.PHOTO if image else Attachment.DOCUMENT, **values
                ))
            gone += [file for files in known.values() for file in files]
        # a file that someone linked to a sub-project is kept
        gone = [file.pk for file in gone if file.investment_id is None]
        Attachment.objects.bulk_create(new, batch_size=BATCH)
        _save(Attachment, changed, ["adm", "task", "name", "order"])
        Attachment.objects.filter(pk__in=gone).delete()
        self.count["files_added"] = len(new)
        self.count["files_removed"] = len(gone)

    # --- tasks which are no longer in eDCC -----------------------------------------

    def remove_old_tasks(self):
        """Tasks of a locality taken back from a facilitator: removed if nothing was done,
        kept otherwise."""
        keys = {row["key"] for row in self.data["work"]}
        old = [task for key, task in self.tasks.items() if key not in keys]
        kept = set(
            Attachment.objects.filter(task_id__in=[task.pk for task in old]).values_list("task_id", flat=True)
        )
        empty = [
            task.pk for task in old if task.status != Task.COMPLETED and task.pk not in kept
        ]
        if len(empty) > max(MIN_REMOVED, self.known_tasks * MAX_REMOVED_SHARE):
            raise EdccError(
                _("%(removed)d tasks out of %(total)d would be removed: check eDCC first.")
                % {"removed": len(empty), "total": self.known_tasks}
            )
        Task.objects.filter(pk__in=empty).delete()
        activities = {task.activity_id for task in old}
        phases = {task.activity.phase_id for task in old}
        Activity.objects.filter(pk__in=activities, tasks=None).delete()
        Phase.objects.filter(pk__in=phases, activities=None).delete()
        self.count["tasks_removed"] = len(empty)
        self.count["old_tasks_kept"] = len(old) - len(empty)

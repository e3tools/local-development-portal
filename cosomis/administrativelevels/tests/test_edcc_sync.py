"""Update of the portal from eDCC (`sync_edcc`) and its banner."""

import copy
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from administrativelevels import edcc, edcc_sync
from administrativelevels.models import (
    Activity, AdministrativeLevel, AdministrativeLevelAlias, Category, Phase, Sector, SyncRun, Task,
)
from administrativelevels.templatetags.custom_tags import structure_the_fields_labels
from investments.models import Attachment, Investment

FORM = [{"options": {"fields": {"total": {"label": "Total"}}}, "page": {"properties": {"total": {"type": "string"}}}}]
SAVED_URL = "https://edcc/serve/http://storage:9000/cdd/proof_of_work/r%C3%A9union.jpg?Signature=a"


def work(key, task_id=1, locality_id="13", agent="f1", completed=True, files=(), **values):
    return {
        "key": key, "agent": agent, "locality_id": locality_id, "task_id": task_id,
        "form_id": 1, "completed": completed, "answers": [{"total": "5"}],
        "files": [{"name": "n", "status": "received" if path else "phone", "path": path} for path in files],
        **values,
    }


DATA = {
    "localities": [
        # the parents can come after their children
        {"id": "13", "name": "GAH", "type": "village", "parent_id": "12"},
        {"id": "14", "name": "TASSO", "type": "village", "parent_id": "12"},
        {"id": "12", "name": "NIKKI", "type": "arrondissement", "parent_id": "1"},
        {"id": "1", "name": "BÉNIN", "type": "", "parent_id": ""},
    ],
    "phases": [{"id": 1, "name": "Ph1", "description": "d", "order": 1}],
    "activities": [{"id": 1, "name": "A1", "description": "d", "order": 1, "phase_id": 1}],
    "tasks": [
        {"id": 1, "name": "T1", "description": "d", "order": 1, "activity_id": 1},
        {"id": 2, "name": "T2", "description": "d", "order": 2, "activity_id": 1},
    ],
    "forms": [{"id": 1, "task_id": 1, "form": FORM}],
    "work": [
        work("t1", files=["proof_of_work/réunion.jpg", "proof_of_work/pv 1.pdf", None]),
        work("t2", task_id=2, completed=False),
        work("t3", locality_id="14"),
    ],
    "copied_at": timezone.now(),
}


@override_settings(EDCC_URL="https://edcc.test", EDCC_API_KEY="k", EDCC_FILES_BUCKET="cdd")
class SyncTestCase(TestCase):
    def setUp(self):
        self.data = copy.deepcopy(DATA)

    def sync(self, **options):
        output = StringIO()
        module = "administrativelevels.management.commands.sync_edcc.read_edcc"
        with patch(module, side_effect=lambda: copy.deepcopy(self.data)):
            call_command("sync_edcc", stdout=output, **options)
        return output.getvalue()

    def changes(self):
        self.sync()
        return SyncRun.objects.first().changes


class FirstUpdateTests(SyncTestCase):
    def test_everything_is_created_once(self):
        self.sync()
        village = AdministrativeLevel.objects.get(no_sql_db_id="13")
        self.assertEqual([village.parent.name, village.parent.parent.name], ["NIKKI", "BÉNIN"])
        self.assertEqual([Phase.objects.count(), Activity.objects.count(), Task.objects.count()], [2, 2, 3])
        self.assertEqual(
            list(village.phases.get().activities.get().tasks.order_by("order").values_list("name", "status")),
            [("T1", "completed"), ("T2", "not started")],
        )
        self.assertEqual(
            list(Attachment.objects.order_by("id").values_list("type", "adm__name", "task__name")),
            [("Photo", "GAH", "T1"), ("Document", "GAH", "T1")],
        )
        self.assertEqual(self.changes(), {"files_on_phones": 1})
        self.assertEqual([Phase.objects.count(), Task.objects.count(), Attachment.objects.count()], [2, 3, 2])

    def test_dry_run_changes_nothing(self):
        self.assertIn("tasks created", self.sync(dry_run=True))
        self.assertFalse(Task.objects.exists() or SyncRun.objects.exists())


class UpdateTests(SyncTestCase):
    """The portal as the former commands and its users left it."""

    def setUp(self):
        super().setUp()
        level = AdministrativeLevel.objects.create
        self.country = level(name="BÉNIN", type="country", no_sql_db_id="1")
        self.parent = level(name="NIKKI", type="arrondissement", no_sql_db_id="12", parent=self.country)
        self.village = level(
            name="GAH", type="village", no_sql_db_id="13", parent=self.parent,
            total_population=500, population_men=200, latitude="9.5", longitude="2.5",
        )
        self.phase = Phase.objects.create(
            village=self.village, name="Ph1", description="d", order=1, no_sql_db_id="couch-phase")
        self.activity = Activity.objects.create(
            phase=self.phase, name="A1", description="d", order=1, no_sql_db_id="couch-activity")
        self.task = self.create_task("t1", "completed")
        self.photo = Attachment.objects.create(
            adm=self.village, task=self.task, url=SAVED_URL, type="Photo", name="T1", order=1)

    def create_task(self, key, status="not started"):
        return Task.objects.create(
            activity=self.activity, name="T1", description="d", order=1, no_sql_db_id=key,
            status=status, form=FORM, form_responses=[{"total": "5"}])

    def test_what_the_portal_adds_is_kept(self):
        category = Category.objects.create(name="Eau")
        sector = Sector.objects.create(name="Forage", category=category)
        need = Investment.objects.create(
            title="Renommé", administrative_level=self.village, sector=sector, estimated_cost=7, duration=0,
            delays_consumed=0, physical_execution_rate=0, financial_implementation_rate=0, ranking=1,
            sub_component="1.1", project_status=Investment.FUNDED_NOT_STARTED)
        realisation = Attachment.objects.create(
            adm=self.village, investment=need, url="http://storage/ldp/realisation/a.jpg", type="Photo")
        AdministrativeLevelAlias.objects.create(administrative_level=self.village, name="GAAH")
        rows = {
            model: list(model.objects.filter(**params).values())
            for model, params in (
                (Investment, {}), (AdministrativeLevel, {"pk__in": [self.village.pk, self.country.pk]}),
                (AdministrativeLevelAlias, {}), (Phase, {}), (Activity, {}), (Task, {}), (Attachment, {}),
            )
        }
        self.sync()
        for model, before in rows.items():
            with self.subTest(model.__name__):
                kept = model.objects.filter(pk__in=[row["id"] for row in before])
                self.assertEqual(list(kept.order_by("pk").values()), before)
        self.assertTrue(Attachment.objects.filter(pk=realisation.pk).exists())

    def test_new_answers_and_files(self):
        self.data["work"][0]["answers"] = [{"total": "6"}]
        self.data["work"][0]["files"].pop(0)
        self.create_task("t2")
        self.data["work"][1]["completed"] = True
        changes = self.changes()
        self.task.refresh_from_db()
        self.assertEqual(self.task.form_responses, [{"total": "6"}])
        self.assertEqual(self.task.activity, self.activity)
        self.assertFalse(Attachment.objects.filter(pk=self.photo.pk).exists())
        self.assertEqual(changes["tasks_completed"], 1)
        self.assertEqual([changes["files_added"], changes["files_removed"]], [1, 1])

    def test_name_changes_but_is_never_emptied(self):
        self.data["localities"][0]["name"] = "GAH-BAKA"
        self.data["localities"][2]["name"] = ""
        self.sync()
        names = AdministrativeLevel.objects.filter(no_sql_db_id__in=["12", "13"]).order_by("no_sql_db_id")
        self.assertEqual([level.name for level in names], ["NIKKI", "GAH-BAKA"])

    def test_old_tasks(self):
        """Removed if nothing was done; work done and files are kept."""
        empty, done, with_file = (self.create_task(key) for key in ("o1", "o2", "o3"))
        Task.objects.filter(pk=done.pk).update(status="completed")
        file = Attachment.objects.create(adm=self.village, task=with_file, url=SAVED_URL)
        changes = self.changes()
        self.assertEqual([changes["tasks_removed"], changes["old_tasks_kept"]], [1, 2])
        self.assertFalse(Task.objects.filter(pk=empty.pk).exists())
        self.assertTrue(Attachment.objects.filter(pk=file.pk).exists())

    def test_empty_cycle_is_removed(self):
        self.data["work"] = [work("t9", locality_id="14")]
        Task.objects.update(status="not started")
        Attachment.objects.all().delete()
        self.sync()
        self.assertFalse(Phase.objects.filter(pk=self.phase.pk).exists())

    def test_too_many_removals(self):
        self.create_task("o1")
        with patch.object(edcc_sync, "MIN_REMOVED", 0), self.assertRaises(CommandError):
            self.sync()
        self.assertTrue(Task.objects.filter(no_sql_db_id="o1").exists())
        self.assertEqual(Task.objects.count(), 2)
        self.assertFalse(SyncRun.objects.get().succeeded)

    def test_two_facilitators_keep_their_own_cycle(self):
        self.data["work"].append(work("t5", agent="f2"))
        self.sync()
        self.assertEqual(self.village.phases.count(), 2)

    def test_one_update_at_a_time(self):
        run = SyncRun.objects.create()
        with self.assertRaises(CommandError):
            self.sync()
        SyncRun.objects.filter(pk=run.pk).update(started_at=timezone.now() - timedelta(hours=2))
        self.sync()

    def test_answers_from_another_form_are_shown(self):
        task = {"form": FORM, "form_response": [{"total": "5", "autre_champ": "x"}, {"b": 1}, None]}
        shown = structure_the_fields_labels(task)
        self.assertEqual(shown[0]["total"], {"name": "Total", "value": "5"})
        self.assertEqual(shown[0]["autre_champ"]["value"], "x")


class FakeAnswer:
    def __init__(self, data, status_code=200):
        self.data, self.status_code = data, status_code

    def json(self):
        return self.data


@override_settings(EDCC_URL="https://edcc.test", EDCC_API_KEY="k")
class ReadTests(TestCase):
    def read(self, **replaced):
        pages = [
            {"work": [{"key": "a"}], "total": 2, "next": 5}, {"work": [{"key": "b"}], "total": 2, "next": None},
        ]
        process = {name: [] for name in ("phases", "activities", "tasks", "forms")}
        answers = {
            "localities": [{"localities": [{"id": "1"}], "copied_at": "2026-12-31T10:00:00Z"}],
            "process": [process], "work": pages, **replaced,
        }

        def get(session, url, **kwargs):
            self.assertEqual(session.headers["Authorization"], "Bearer k")
            answer = answers[url.split("/")[-2]].pop(0)
            return answer if isinstance(answer, FakeAnswer) else FakeAnswer(answer)

        with patch("requests.Session.get", autospec=True, side_effect=get):
            return edcc.read_edcc()

    def test_all_the_pages(self):
        self.assertEqual([task["key"] for task in self.read()["work"]], ["a", "b"])

    def test_incomplete_answers(self):
        for replaced in (
            {"work": [{"work": [{"key": "a"}], "total": 2, "next": None}]},
            {"work": [{"work": [], "total": 0, "next": None}]},
            {"work": [{}]}, {"process": [{}]}, {"process": [[]]},
            {"localities": [FakeAnswer({}, 503)]}, {"localities": [FakeAnswer({}, 401)]},
        ):
            with self.subTest(replaced), self.assertRaises(edcc.EdccError):
                self.read(**replaced)
        with override_settings(EDCC_API_KEY=""), self.assertRaises(edcc.EdccError):
            self.read()


class BannerTests(TestCase):
    def setUp(self):
        self.url = reverse("investments:profile")

    def page(self, **values):
        user = get_user_model().objects.create_user(
            username="u", email="u@example.com", password="x", is_approved=True, **values)
        self.client.force_login(user)
        return self.client.get(self.url).content.decode()

    def add_run(self, hours, **values):
        date = timezone.now() - timedelta(hours=hours)
        return SyncRun.objects.create(started_at=date, finished_at=date, **values)

    def test_only_for_the_administrator(self):
        self.add_run(1, succeeded=True)
        self.assertNotIn("edcc-update", self.page(is_staff=True))

    def test_never_updated(self):
        self.assertIn("edcc-update", self.page(is_superuser=True))

    def test_last_success(self):
        self.add_run(1, succeeded=True, changes={"tasks_completed": 3, "files_on_phones": 8})
        page = self.page(is_superuser=True)
        self.assertIn("fa-check-circle text-success", page)
        ended = SyncRun.objects.get().finished_at.astimezone(ZoneInfo("Africa/Porto-Novo"))
        self.assertIn(f"{ended:%H:%M}", page.split('id="edcc-update"')[1])
        self.assertRegex(page, r"3 (tasks completed|tâches terminées)")

    def test_failure_and_delay_are_visible(self):
        self.add_run(50, succeeded=True)
        page = self.page(is_superuser=True)
        self.assertIn("fa-exclamation-triangle", page)
        self.add_run(1, error="eDCC answered 503")
        self.assertIn("eDCC answered 503", self.client.get(self.url).content.decode())

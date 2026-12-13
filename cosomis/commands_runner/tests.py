from unittest import mock

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.http import QueryDict
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import reverse

from administrativelevels.models import Project
from usermanager.access import ADMIN_TOOLS_GROUP, can_use_admin_tools
from usermanager.models import User

from . import registry
from .models import CommandRun


def qd(**values):
    q = QueryDict(mutable=True)
    for key, value in values.items():
        q.setlist(key, value if isinstance(value, list) else [value])
    return q


class RegistryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser(email="root@example.com", username="root", password="pw")
        self.project = Project.objects.create(name="PURS", owner=self.user)

    def test_every_listed_command_exists(self):
        from django.core.management import get_commands
        missing = [c["name"] for c in registry.COMMANDS if c["name"] not in get_commands()]
        self.assertEqual(missing, [])

    def test_validated_default_and_values(self):
        cmd = registry.BY_NAME["5_synctasks"]
        args, options, _, line, writes = registry.build(cmd, registry.clean(cmd, qd(validated=["true"])))
        self.assertEqual((args, options, line, writes), ([], {"validated": ["true"]}, "python manage.py 5_synctasks", False))
        _, options, _, line, writes = registry.build(cmd, registry.clean(cmd, qd(validated=["true"], apply="1")))
        self.assertEqual((options["apply"], line, writes), (True, "python manage.py 5_synctasks --apply", True))
        _, options, _, line, _ = registry.build(cmd, registry.clean(cmd, qd(validated=["false", "none"])))
        self.assertEqual(options, {"validated": ["false", "none"]})
        self.assertIn("--validated false none", line)
        with self.assertRaises(ValidationError):
            registry.clean(cmd, qd(validated=["bogus"]))
        with self.assertRaises(ValidationError):
            registry.clean(cmd, qd())

    def test_updatetaskresponses_never_prompts(self):
        cmd = registry.BY_NAME["7_updatetaskresponses"]
        _, options, _, line, _ = registry.build(cmd, registry.clean(cmd, qd(validated=["true"])))
        self.assertIs(options["interactive"], False)
        self.assertIn("--noinput", line)
        self.assertNotIn("interactive", [f["key"] for f in registry.BY_NAME["7_updatetaskresponses"]["fields"]
                                         if f["type"] != "fixed"] + [f["key"] for c in registry.public_commands()
                                                                    if c["name"] == "7_updatetaskresponses"
                                                                    for f in c["fields"]])

    def test_mis_positional_arguments(self):
        cmd = registry.BY_NAME["sync_subprojects_from_api"]
        args, options, _, line, _ = registry.build(cmd, registry.clean(cmd, qd(project_id=str(self.project.id))))
        self.assertEqual((args, options), ([self.project.id], {}))
        self.assertEqual(line, f"python manage.py sync_subprojects_from_api {self.project.id}")
        args, _, _, _, _ = registry.build(cmd, registry.clean(
            cmd, qd(project_id=str(self.project.id), url_default="https://mis.example/api/")))
        self.assertEqual(args, [self.project.id, "https://mis.example/api/"])
        with self.assertRaises(ValidationError):
            registry.clean(cmd, qd(project_id=""))
        with self.assertRaises(ValidationError):
            registry.clean(cmd, qd(project_id="999999"))
        with self.assertRaises(ValidationError):
            registry.clean(cmd, qd(project_id=str(self.project.id), url_default="ftp://x"))

    def test_align_sectors_simulates_unless_apply(self):
        cmd = registry.BY_NAME["align_sectors_with_mis"]
        _, _, _, line, _ = registry.build(cmd, registry.clean(cmd, qd()))
        self.assertEqual(line, "python manage.py align_sectors_with_mis")
        _, _, _, line, _ = registry.build(cmd, registry.clean(cmd, qd(apply="1")))
        self.assertEqual(line, "python manage.py align_sectors_with_mis --apply")

    def test_backup_dry_run_does_not_write(self):
        cmd = registry.BY_NAME["backup_postgres_db_sql"]
        data = qd(s3_uri="s3://bucket/ldp/", name="ldp", workdir="", min_free_mb="500", dry_run="1")
        _, options, _, line, writes = registry.build(cmd, registry.clean(cmd, data))
        self.assertFalse(writes)
        self.assertTrue(options["dry_run"])
        self.assertIn("--dry-run", line)


@override_settings(AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API="root@example.com, listed@example.com, su@example.com")
class ViewsTests(TestCase):
    def setUp(self):
        group = Group.objects.get_or_create(name=ADMIN_TOOLS_GROUP)[0]
        self.root = User.objects.create_user(email="root@example.com", username="root", password="pw")
        self.root.groups.add(group)                      # groupe + liste : accès
        self.user = User.objects.create_user(email="u@example.com", username="u", password="pw")
        User.objects.create_user(email="listed@example.com", username="listed", password="pw")  # liste seule
        grouped = User.objects.create_user(email="grouped@example.com", username="grouped", password="pw")
        grouped.groups.add(group)                        # groupe seul
        su = User.objects.create_superuser(email="su@example.com", username="su", password="pw")
        su.groups.add(group)                             # superutilisateur, même dans le groupe et la liste

    def test_group_and_list_required_superuser_refused(self):
        url = reverse("commands_runner:index")
        self.assertEqual(self.client.get(url).status_code, 302)
        for email in ("u@example.com", "listed@example.com", "grouped@example.com", "su@example.com"):
            with self.subTest(email=email):
                self.client.login(email=email, password="pw")
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(reverse("commands_runner:start"),
                                                  {"command": "1_syncvillagegeneral"}).status_code, 403)
                self.assertFalse(can_use_admin_tools(User.objects.get(email=email)))  # lien absent du menu
        self.assertTrue(can_use_admin_tools(self.root))
        self.client.login(email="root@example.com", password="pw")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "5_synctasks")

    def test_start_then_busy(self):
        self.client.login(email="root@example.com", password="pw")
        with mock.patch("commands_runner.runner.spawn"):
            response = self.client.post(reverse("commands_runner:start"),
                                        {"command": "3_syncpopulation", "validated": "true"})
            self.assertEqual(response.status_code, 200, response.content)
            run = CommandRun.objects.get()
            self.assertEqual(run.params, {"args": [], "options": {"validated": ["true"]}, "answers": []})
            response = self.client.post(reverse("commands_runner:start"),
                                        {"command": "1_syncvillagegeneral"})
            self.assertEqual(response.status_code, 409)
        status = self.client.get(reverse("commands_runner:status"), {"command": "3_syncpopulation"}).json()
        self.assertEqual(status["active"]["id"], run.id)
        self.client.post(reverse("commands_runner:cancel", args=[run.id]))
        run.refresh_from_db()
        self.assertTrue(run.cancel_requested)

    def test_invalid_options(self):
        self.client.login(email="root@example.com", password="pw")
        response = self.client.post(reverse("commands_runner:start"), {"command": "sync_subprojects_from_api"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("project_id", response.json()["errors"])


class ApplyTests(TestCase):
    def test_every_db_writing_command_simulates_without_apply(self):
        from django.core.management import load_command_class, get_commands
        for cmd in registry.COMMANDS:
            if cmd["name"].startswith("backup_"):
                continue
            with self.subTest(command=cmd["name"]):
                self.assertEqual(cmd["writes"], "if:apply")
                command = load_command_class(get_commands()[cmd["name"]], cmd["name"])
                self.assertIn("--apply", command.create_parser("manage.py", cmd["name"]).format_help())

    def test_rollback_without_apply_and_write_with_apply(self):
        from io import StringIO
        from django.core.management.base import BaseCommand
        from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply

        class Command(BaseCommand):
            def add_arguments(self, parser):
                add_apply_argument(parser)

            @dry_run_unless_apply
            def handle(self, *args, **options):
                User.objects.create_user(email="new@example.com", username="new", password="pw")

        out = StringIO()
        call_command(Command(), stdout=out)
        self.assertFalse(User.objects.filter(email="new@example.com").exists())
        self.assertIn("SIMULATION", out.getvalue())
        call_command(Command(), "--apply", stdout=StringIO())
        self.assertTrue(User.objects.filter(email="new@example.com").exists())


class ProgressTests(TestCase):
    def test_iterate_reports(self):
        from . import progress
        calls = []
        progress.install(lambda **kw: calls.append(kw))
        try:
            self.assertEqual(list(progress.iterate(["a", "b"], "Bases")), ["a", "b"])
        finally:
            progress.install(None)
        self.assertEqual(calls[0], {"phase": "Bases", "done": 0, "total": 2, "current": None})
        self.assertIn({"phase": None, "done": 1, "total": None, "current": "b"}, calls)
        self.assertEqual(calls[-1], {"phase": None, "done": 2, "total": 2, "current": None})
        self.assertEqual(list(progress.iterate(iter([1]), "x")), [1])  # sans suivi : simple parcours


class TrackedRunTests(TestCase):
    def test_runs_command_with_positional_args_and_records_output(self):
        run = CommandRun.objects.create(command="sync_subprojects_from_api",
                                        params={"args": [999999], "options": {}, "answers": []})
        with self.assertRaises(SystemExit):
            call_command("run_tracked_command", run.id)
        run.refresh_from_db()
        self.assertEqual(run.status, CommandRun.STATUS_FAILED)
        self.assertIn("999999", run.error)  # « Project with ID 999999 does not exist. »

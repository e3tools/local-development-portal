"""Update the localities, the planning cycle, its answers and its files from eDCC."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from administrativelevels.edcc import EdccError, read_edcc
from administrativelevels.edcc_sync import EdccSync
from administrativelevels.models import SyncRun
from investments.new_needs import collect_new_needs


class Command(BaseCommand):
    help = (
        "Update the localities, the tasks, their answers and their files from eDCC. "
        "All or nothing. Needs, sub-projects and profiles are never changed: the new needs "
        "wait for a decision on their own page."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Show what would change without modifying the database",
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            try:
                changes, _ = self.update(dry_run=True)
            except EdccError as error:
                raise CommandError(str(error)) from error
            self.show(changes)
            self.stdout.write(self.style.WARNING("DRY-RUN: nothing was changed."))
            return

        if SyncRun.is_running():
            raise CommandError("Another update is running.")
        run = SyncRun.objects.create()
        try:
            run.changes, run.data_date = self.update()
            run.succeeded = True
        except Exception as error:
            # the details of an unexpected error stay in the output of the command
            run.error = str(error) if isinstance(error, EdccError) else type(error).__name__
            if isinstance(error, EdccError):
                raise CommandError(f"Nothing was changed. {error}") from error
            raise
        finally:
            run.finished_at = timezone.now()
            run.save()
        self.show(run.changes)
        self.stdout.write(self.style.SUCCESS("Updated from eDCC."))

    def update(self, dry_run=False):
        data = read_edcc()
        with transaction.atomic():
            changes = EdccSync(data).apply()
            needs = collect_new_needs()
            if needs:
                changes["new_needs"] = needs
            transaction.set_rollback(dry_run)
        return changes, data["copied_at"]

    def show(self, changes):
        for name, number in changes.items():
            self.stdout.write(f"{name.replace('_', ' '):<28}: {number}")
        if not changes:
            self.stdout.write("Nothing new.")

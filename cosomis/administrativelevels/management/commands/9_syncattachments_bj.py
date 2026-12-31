"""
Attachments of the community process, from the facilitators' CouchDB databases.

Everything is read first. The attachments of the previous run are then replaced in one
transaction: a database that cannot be read stops the command and nothing changes.
Attachments from other sources (photos of the sub-projects...) are never touched.
"""

import os
from urllib.parse import urlparse

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from administrativelevels.models import AdministrativeLevel, Task
from investments.models import Attachment
from no_sql_client import NoSQLClient

BASE_URL = "https://cdd.coso.gouv.bj/fr/facilitators/serve-minio-file/"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff"}


class Command(BaseCommand):
    help = "Extract attachments from task documents and save them to the SQL database"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Run the command without modifying the database",
        )

    def handle(self, *args, **options):
        self.nsc = NoSQLClient()
        self.levels = {
            str(no_sql_id): pk
            for pk, no_sql_id in AdministrativeLevel.objects.exclude(
                no_sql_db_id=None
            ).values_list("pk", "no_sql_db_id")
        }
        self.tasks = {
            task.no_sql_db_id: task
            for task in Task.objects.exclude(no_sql_db_id=None).only(
                "no_sql_db_id", "name", "order"
            )
        }
        self.not_sent = self.unknown_levels = 0

        attachments, failures = [], []
        databases = self.nsc.list_all_databases("facilitator")
        for name in databases:
            try:
                found = self.read_database(name)
            except Exception as error:
                failures.append(f"{name}: {error}")
                continue
            self.stdout.write(f"{name}: {len(found)} attachment(s)")
            attachments += found

        if failures:
            raise CommandError(
                "Nothing was changed, these databases could not be read:\n"
                + "\n".join(failures)
            )
        if not attachments:
            raise CommandError("Nothing was changed: no attachment was found.")

        old = Attachment.objects.filter(url__contains="/proof_of_work/")
        self.stdout.write(f"Databases read        : {len(databases)}")
        self.stdout.write(f"Attachments found     : {len(attachments)}")
        self.stdout.write(f"Attachments to replace: {old.count()}")
        self.stdout.write(f"Files still on a phone: {self.not_sent}")
        self.stdout.write(f"Unknown localities    : {self.unknown_levels}")
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("DRY-RUN: nothing was changed."))
            return
        with transaction.atomic():
            old.delete()
            Attachment.objects.bulk_create(attachments, batch_size=1000)
        self.stdout.write(self.style.SUCCESS("Attachments replaced."))

    def read_database(self, name):
        db = self.nsc.get_db(name)
        # Missing fields are treated as False; no document means no real facilitator
        facilitator = next(iter(db.get_query_result({"type": "facilitator"})), None)
        if (
            facilitator is None
            or facilitator.get("develop_mode")
            or facilitator.get("training_mode")
        ):
            return []
        attachments = []
        for document in db.get_query_result({"type": "task"}):
            attachments += self.read_task(document)
        return attachments

    def read_task(self, document):
        uris = [
            (attachment.get("attachment") or {}).get("uri") or ""
            for attachment in document.get("attachments") or []
        ]
        # file:// = still on the phone of the facilitator
        self.not_sent += sum(uri.startswith("file:") for uri in uris)
        uris = [uri for uri in uris if uri and not uri.startswith("file:")]
        if not uris:
            return []
        # a facilitator works in several localities: the one of the task counts
        adm_id = self.levels.get(str(document.get("administrative_level_id")))
        if adm_id is None:
            self.unknown_levels += len(uris)
            return []
        task = self.tasks.get(document.get("_id"))
        return [
            Attachment(
                adm_id=adm_id,
                type=(
                    Attachment.PHOTO
                    if os.path.splitext(urlparse(uri).path)[1].lower()
                    in IMAGE_EXTENSIONS
                    else Attachment.DOCUMENT
                ),
                url=f"{BASE_URL}{uri}",
                task=task,
                name=task.name if task else "",
                order=task.order if task else 0,
            )
            for uri in uris
        ]

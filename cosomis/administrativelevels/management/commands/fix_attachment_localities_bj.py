"""
Give each attachment of the community process the locality of its task.

Former synchronisations gave all the attachments of a facilitator the locality of the
facilitator's first task. No CouchDB access: the task already knows its locality.
"""

from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F, Q

from investments.models import Attachment


class Command(BaseCommand):
    help = "Correct the locality of the attachments, from the one of their task."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would change without modifying the database",
        )

    def handle(self, *args, **options):
        files = Attachment.objects.filter(url__contains="/proof_of_work/")
        level = "task__activity__phase__village"
        wrong = files.filter(**{f"{level}__isnull": False}).filter(
            Q(adm__isnull=True) | ~Q(adm=F(level))
        )
        rows = list(wrong.values_list("pk", level))
        for name, count in Counter(
            wrong.values_list(f"{level}__name", flat=True)
        ).most_common(10):
            self.stdout.write(f"  {name}: {count}")
        self.stdout.write(f"Attachments checked  : {files.count()}")
        self.stdout.write(f"Without a task       : {files.filter(task=None).count()}")
        self.stdout.write(f"In a wrong locality  : {len(rows)}")
        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("DRY-RUN: nothing was changed."))
            return
        by_level = {}
        for pk, level_id in rows:
            by_level.setdefault(level_id, []).append(pk)
        with transaction.atomic():
            for level_id, pks in by_level.items():
                Attachment.objects.filter(pk__in=pks).update(adm_id=level_id)
        self.stdout.write(self.style.SUCCESS(f"Corrected: {len(rows)}"))

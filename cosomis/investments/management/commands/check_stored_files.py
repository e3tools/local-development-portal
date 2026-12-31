"""Check that this server can read the files of the attachments. Read only."""

from botocore.exceptions import BotoCoreError, ClientError
from django.core.management.base import BaseCommand, CommandError

from investments.models import Attachment
from investments.stored_files import find_stored_file, open_stored_file


class Command(BaseCommand):
    help = "Read a few files of each bucket, to check the access to the storage."

    def add_arguments(self, parser):
        parser.add_argument("--sample", type=int, default=5, help="Files by bucket.")

    def handle(self, *args, **options):
        buckets, others = {}, 0
        for url in Attachment.objects.order_by("-id").values_list("url", flat=True):
            stored = find_stored_file(url)
            if stored:
                buckets.setdefault(stored.bucket, []).append(stored)
            else:
                others += 1

        failed = False
        for bucket, files in sorted(buckets.items()):
            results = {}
            step = max(len(files) // options["sample"], 1)
            for stored in files[::step][: options["sample"]]:
                try:
                    open_stored_file(stored)["Body"].close()
                    result = "OK"
                except FileNotFoundError:
                    result = "missing file"
                except ClientError as error:
                    result = error.response["Error"]["Code"]
                except BotoCoreError as error:
                    result = type(error).__name__
                results[result] = results.get(result, 0) + 1
            failed = failed or "OK" not in results
            details = ", ".join(f"{name}: {n}" for name, n in results.items())
            self.stdout.write(f"{bucket}: {len(files)} attachments, read: {details}")
        self.stdout.write(f"Outside our storage: {others}")
        if failed:
            raise CommandError("Some files cannot be read: check the S3_* settings.")

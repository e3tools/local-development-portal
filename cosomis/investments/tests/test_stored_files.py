from importlib import import_module
from io import BytesIO, StringIO
from unittest.mock import patch
from zipfile import ZipFile

from botocore.exceptions import ClientError
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from administrativelevels.models import Activity, AdministrativeLevel, Phase, Task
from administrativelevels.templatetags.custom_tags import attachments_urls_list
from investments.models import Attachment
from investments.stored_files import find_stored_file, get_file_url
from usermanager.models import User
from usermanager.roles import PARTNER_GROUP

PROXY = "https://cdd.example.org/fr/facilitators/serve-minio-file/"
PHOTO = f"{PROXY}http://storage:9000/cdd/proof_of_work/r%C3%A9union%201.jpg?AWSAccessKeyId=a&Signature=b"
SUBPROJECT = "http://storage:9000/ldp/realisation/village_1/1.1/Forage n°2.jpg"
FILES = {
    ("cdd", "proof_of_work/réunion 1.jpg"): b"photo",
    ("ldp", "realisation/village_1/1.1/Forage n°2.jpg"): b"forage",
    ("cdd", "proof_of_work/page.html"): b"<script>",
    ("cdd", "proof_of_work/liste.pdf"): b"%PDF",
}


class FakeBody(BytesIO):
    def iter_chunks(self, size):
        yield self.read()


class FakeClient:
    def get_object(self, Bucket, Key):
        if Bucket == "closed":
            raise ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
        try:
            content = FILES[Bucket, Key]
        except KeyError:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": FakeBody(content), "ContentLength": len(content)}


class FindStoredFileTests(SimpleTestCase):
    def test_saved_addresses(self):
        for url, expected in [
            (PHOTO, ("cdd", "proof_of_work/réunion 1.jpg")),
            (SUBPROJECT, ("ldp", "realisation/village_1/1.1/Forage n°2.jpg")),
            (PROXY + SUBPROJECT, ("ldp", "realisation/village_1/1.1/Forage n°2.jpg")),
            ("https://s3.example.com/photo.jpg?x=1", None),
            ("http://storage:9000/cdd/secret/a.jpg", None),
            ("http://storage:9000/cdd/proof_of_work/../a.jpg", None),
            ("http://storage:9000/cdd/proof_of_work/%2E%2E/a.jpg", None),
            ("", None),
        ]:
            with self.subTest(url=url):
                self.assertEqual(find_stored_file(url), expected)

    def test_address_outside_our_storage_is_kept(self):
        self.assertEqual(
            get_file_url(1, "https://s3.example.com/photo.jpg?x=1"),
            "https://s3.example.com/photo.jpg",
        )


class StoredFilesTestCase(TestCase):
    def setUp(self):
        self.level = AdministrativeLevel.objects.create(
            name="Gah", type="village", no_sql_db_id=14
        )
        self.other_level = AdministrativeLevel.objects.create(
            name="Tasso", type="village", no_sql_db_id=15
        )
        self.photo = self.create(PHOTO)
        self.user = User.objects.create_user(
            username="a@b.com", email="a@b.com", password="x", is_approved=True
        )
        patcher = patch("investments.stored_files.get_client", FakeClient)
        patcher.start()
        self.addCleanup(patcher.stop)

    def create(self, url, **fields):
        return Attachment.objects.create(
            adm=self.level, url=url, **{"type": Attachment.PHOTO, **fields}
        )


class AttachmentFileTests(StoredFilesTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_file_is_shown(self):
        response = self.client.get(self.photo.file_url)
        self.assertEqual(b"".join(response), b"photo")
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(response["Content-Length"], "5")
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertIn("private", response["Cache-Control"])
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")

    def test_other_types_are_only_downloaded(self):
        page = self.create("http://storage:9000/cdd/proof_of_work/page.html")
        response = self.client.get(page.file_url)
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))

    def test_unavailable(self):
        for url in (
            "http://storage:9000/cdd/proof_of_work/absent.jpg",
            "http://storage:9000/closed/proof_of_work/a.jpg",
        ):
            with self.subTest(url=url):
                attachment = self.create(url)
                self.assertEqual(self.client.get(attachment.file_url).status_code, 404)
                download = reverse(
                    "administrativelevels:attachment_download_by_id",
                    args=[attachment.pk],
                )
                self.assertEqual(self.client.get(download).status_code, 502)

    def test_access(self):
        download = reverse(
            "administrativelevels:attachment_download_by_id", args=[self.photo.pk]
        )
        self.user.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])
        for url in (self.photo.file_url, download):
            self.assertEqual(self.client.get(url).status_code, 200)
        User.objects.update(is_approved=False)
        for url in (self.photo.file_url, download):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        for url in (self.photo.file_url, download):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_downloads(self):
        same_name = self.create(PHOTO)
        missing = self.create("http://storage:9000/cdd/proof_of_work/absent.jpg")
        url = reverse("administrativelevels:attachment_download_zip", args=[1])
        ids = f"{self.photo.pk},{same_name.pk},{missing.pk}"
        response = self.client.get(url, {"ids": ids})
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertEqual(
                archive.namelist(), ["réunion 1.jpg", f"{same_name.pk}-réunion 1.jpg"]
            )
            self.assertEqual(archive.read("réunion 1.jpg"), b"photo")
        self.assertEqual(self.client.get(url, {"ids": missing.pk}).status_code, 502)

    def test_pages_use_our_address(self):
        response = self.client.get(reverse("administrativelevels:attachments"))
        self.assertContains(response, f'src="{self.photo.file_url}"')
        self.assertNotContains(response, "serve-minio-file")

    def test_urls_list_of_an_investment(self):
        class FakeInvestment:
            attachments = Attachment.objects

        self.assertEqual(attachments_urls_list(FakeInvestment), self.photo.file_url)


class CheckStoredFilesTests(StoredFilesTestCase):
    def test_result(self):
        output = StringIO()
        call_command("check_stored_files", stdout=output)
        self.assertIn("cdd: 1 attachments, read: OK: 1", output.getvalue())
        self.create("http://storage:9000/closed/proof_of_work/a.jpg")
        with self.assertRaises(CommandError):
            call_command("check_stored_files", stdout=output)
        self.assertIn("AccessDenied: 1", output.getvalue())


def task(level_id, *uris):
    return {
        "_id": "t",
        "type": "task",
        "administrative_level_id": level_id,
        "attachments": [{"attachment": {"uri": uri}} for uri in uris],
    }


class FakeCouchDB:
    databases = {}

    def list_all_databases(self, filter_str):
        return list(self.databases)

    def get_db(self, name):
        documents = self.databases[name]

        class Database:
            def get_query_result(self, selector):
                if documents is None:
                    raise ConnectionError("403")
                return [d for d in documents if d["type"] == selector["type"]]

        return Database()


class SyncAttachmentsTests(StoredFilesTestCase):
    """The command used to empty the table before reading the databases."""

    def setUp(self):
        super().setUp()
        self.subproject = self.create(SUBPROJECT, source="realisation_upload")

    def sync(self, databases, **options):
        module = import_module(
            "administrativelevels.management.commands.9_syncattachments_bj"
        )
        with patch.object(module, "NoSQLClient", FakeCouchDB), patch.object(
            FakeCouchDB, "databases", databases
        ):
            call_command("9_syncattachments_bj", stdout=StringIO(), **options)

    def test_replaces_only_the_community_process(self):
        uri = "http://storage:9000/cdd/proof_of_work/"
        real = [
            {"type": "facilitator"},
            task("14", uri + "a.jpg?x=1", "file:///data/b.jpg", ""),
            task("15", uri + "c.pdf"),
            task("99", uri + "d.pdf"),
        ]
        training = [{"type": "facilitator", "training_mode": True}, *real[1:]]
        databases = {"facilitator_1": real, "facilitator_2": training}
        self.sync(databases, dry_run=True)
        self.assertTrue(Attachment.objects.filter(pk=self.photo.pk).exists())
        self.sync(databases)
        self.assertEqual(
            list(
                Attachment.objects.exclude(pk=self.subproject.pk)
                .order_by("id")
                .values_list("adm__name", "type")
            ),
            [("Gah", "Photo"), ("Tasso", "Document")],
        )
        self.assertTrue(Attachment.objects.filter(pk=self.subproject.pk).exists())

    def test_nothing_changes_after_a_failure(self):
        for databases in ({"facilitator_1": None}, {}):
            with self.subTest(databases=databases):
                with self.assertRaises(CommandError):
                    self.sync(databases)
                self.assertEqual(Attachment.objects.count(), 2)


class FixLocalitiesTests(StoredFilesTestCase):
    def test_locality_of_the_task(self):
        phase = Phase.objects.create(village=self.other_level, name="P", order=1)
        activity = Activity.objects.create(phase=phase, name="A", order=1)
        task = Task.objects.create(activity=activity, name="T", order=1)
        wrong = self.create(PHOTO, task=task)
        no_level = self.create(PHOTO, task=task)
        Attachment.objects.filter(pk=no_level.pk).update(adm=None)
        subproject = self.create(SUBPROJECT, task=task)

        def levels():
            return list(
                Attachment.objects.order_by("pk").values_list("adm__name", flat=True)
            )

        def run(**options):
            output = StringIO()
            call_command("fix_attachment_localities_bj", stdout=output, **options)
            return output.getvalue()

        self.assertIn("In a wrong locality  : 2", run(dry_run=True))
        self.assertEqual(levels(), ["Gah", "Gah", None, "Gah"])
        run()
        self.assertEqual(levels(), ["Gah", "Tasso", "Tasso", "Gah"])
        self.assertIn("In a wrong locality  : 0", run(dry_run=True))
        self.assertTrue(wrong.pk < subproject.pk)

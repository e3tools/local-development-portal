import io
from unittest import mock

from botocore.exceptions import ClientError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from usermanager.models import Organization, User

PASSWORD = "Profil2026!"


def png_upload():
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "green").save(buffer, format="PNG")
    return SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")


def make_user(email, organization=None, **extra):
    return User.objects.create_user(
        email=email, username=email, password=PASSWORD,
        is_approved=True, organization=organization, **extra)


class ProfileCompletionTests(TestCase):
    def test_empty_profile_lists_every_missing_field(self):
        organization = Organization.objects.create(name="ONG X")
        user = make_user("vide@example.org", organization)

        percent, missing = user.profile_completion()

        self.assertEqual(percent, 0)
        self.assertEqual(len(missing), 5)

    def test_organization_description_only_counts_with_an_organization(self):
        user = make_user("staff@example.org", first_name="Awa", last_name="Koffi", phone="+228 90 00 00 00")

        percent, missing = user.profile_completion()

        self.assertEqual(percent, 75)  # only the photo is missing
        self.assertEqual(len(missing), 1)

    def test_blank_strings_count_as_missing(self):
        user = make_user("blanc@example.org", first_name="  ", last_name="Koffi")

        _, missing = user.profile_completion()

        self.assertEqual(len(missing), 3)  # first name, phone, photo

    def test_initials_fall_back_to_the_email(self):
        self.assertEqual(make_user("awa@example.org", first_name="awa", last_name="koffi").initials, "AK")
        self.assertEqual(make_user("zoe@example.org").initials, "Z")


class ProfileViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(name="ONG X", description="")
        cls.other_organization = Organization.objects.create(name="ONG Y")
        cls.partner = make_user("partner@example.org", cls.organization)
        cls.colleague = make_user("colleague@example.org", cls.organization, first_name="Jean", last_name="Dossou")
        cls.outsider = make_user("outsider@example.org", cls.other_organization)
        cls.moderator = make_user("moderator@example.org", is_moderator=True)
        cls.url = reverse("investments:profile")

    def login(self, user):
        self.client.login(email=user.email, password=PASSWORD)

    def test_partner_sees_stats_and_colleagues_of_their_organization_only(self):
        self.login(self.partner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_partner"])
        self.assertEqual(response.context["user_investments_commited_funds"], 0)
        self.assertEqual(list(response.context["colleagues"]), [self.colleague])
        self.assertNotContains(response, "None FCFA")

    def test_moderator_can_open_the_page(self):
        self.login(self.moderator)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["is_partner"])
        self.assertIsNone(response.context["organization_form"])

    def test_anonymous_user_is_redirected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)

    def test_saving_updates_the_user_and_the_organization_description(self):
        self.login(self.partner)

        response = self.client.post(self.url, {
            "first_name": "Awa",
            "last_name": "Koffi",
            "phone": "+228 90 00 00 00",
            "organization-description": "ONG active dans les Savanes.",
            "organization-name": "Nom pirate",
            "email": "pirate@example.org",
        })

        self.assertRedirects(response, self.url)
        self.partner.refresh_from_db()
        self.organization.refresh_from_db()
        self.assertEqual((self.partner.first_name, self.partner.last_name), ("Awa", "Koffi"))
        self.assertEqual(self.partner.phone, "+228 90 00 00 00")
        self.assertEqual(self.partner.email, "partner@example.org")
        self.assertEqual(self.organization.description, "ONG active dans les Savanes.")
        self.assertEqual(self.organization.name, "ONG X")

    def test_invalid_data_is_not_saved(self):
        self.login(self.partner)

        response = self.client.post(self.url, {
            "first_name": "",
            "last_name": "Koffi",
            "phone": "pas un numéro",
        })

        self.assertEqual(response.status_code, 200)
        form = response.context["profile_form"]
        self.assertIn("first_name", form.errors)
        self.assertIn("phone", form.errors)
        self.partner.refresh_from_db()
        self.assertEqual(self.partner.last_name, "")

    def test_storage_failure_shows_a_form_error_instead_of_a_500(self):
        self.login(self.partner)
        storage = User._meta.get_field("photo").storage
        error = ClientError({"Error": {"Code": "InvalidAccessKeyId"}}, "PutObject")

        with mock.patch.object(storage, "save", side_effect=error):
            response = self.client.post(self.url, {
                "first_name": "Awa",
                "last_name": "Koffi",
                "phone": "+228 90 00 00 00",
                "photo": png_upload(),
            })

        self.assertEqual(response.status_code, 200)
        self.assertIn("photo", response.context["profile_form"].errors)
        self.partner.refresh_from_db()
        self.assertEqual(self.partner.first_name, "")  # nothing half-saved

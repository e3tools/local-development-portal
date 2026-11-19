"""Tests for the Django admin "Add user" page."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

ADD_URL = reverse("admin:usermanager_user_add")
PASSWORD = "Xq7!long-enough-pass"


class AdminAddUserTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="root@example.com", password="rootpass123")
        self.client.force_login(self.admin)

    def _post(self, email, **extra):
        data = {"username": email, "password1": PASSWORD, "password2": PASSWORD,
                "organization": "", "_save": "Save", **extra}
        return self.client.post(ADD_URL, data)

    def test_add_page_shows_email_and_organization_fields(self):
        html = self.client.get(ADD_URL).content.decode()
        self.assertIn('name="username"', html)
        self.assertIn('name="organization"', html)

    def test_create_user_with_email_and_password_only(self):
        response = self._post("New.Staff@Example.com")
        user = User.objects.get(email__iexact="new.staff@example.com")
        self.assertRedirects(response, reverse("admin:usermanager_user_change", args=[user.pk]))
        self.assertEqual(user.username, user.email)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertIsNone(user.organization)

    def test_duplicate_email_is_rejected_with_a_visible_error(self):
        User.objects.create_user(email="taken@example.com", username="taken", password="x")
        response = self._post("TAKEN@example.com")
        self.assertEqual(response.status_code, 200)
        form = response.context["adminform"].form
        self.assertTrue(form.has_error("username", code="duplicate_email"))
        self.assertEqual(User.objects.filter(email__iexact="taken@example.com").count(), 1)

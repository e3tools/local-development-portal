from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class FormerUrlsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        get_user_model().objects.create_user(
            username="staff", email="staff@email.com", password="testpass123",
            is_approved=True, is_staff=True,
        )

    def setUp(self):
        self.client.login(email="staff@email.com", password="testpass123")

    def test_former_dashboards_redirect_to_the_current_one(self):
        summary = reverse("dashboard:dashboard_summary")
        for path in ("", "subprojects/", "administrativelevels/"):
            response = self.client.get(f"/fr/dashboard/{path}")
            self.assertRedirects(response, summary, status_code=301, fetch_redirect_response=False)

    def test_administrative_level_creation_page_is_gone(self):
        self.assertEqual(self.client.get("/fr/administrative-levels/create/").status_code, 404)

"""Custom error pages (400 / 403 / 404 / 500 templates at the template root)."""

from django.contrib.auth.models import Group
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.views.defaults import bad_request, server_error

from usermanager.models import User
from usermanager.roles import PARTNER_GROUP


@override_settings(DEBUG=False)
class ErrorPagesTest(TestCase):
    def test_404_page(self):
        response = self.client.get("/fr/cette-page-n-existe-pas/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page non trouvée", status_code=404)
        self.assertContains(response, reverse("investments:home_investments"), status_code=404)

    def test_403_page_for_a_partner(self):
        partner = User.objects.create_user(email="p@example.org", username="p@example.org",
                                           password="x", is_approved=True)
        partner.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])
        self.client.force_login(partner)
        response = self.client.get(reverse("investments:staff_positionings"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "pas disponible pour les comptes partenaires", status_code=403)
        self.assertNotContains(response, "validation", status_code=403)

    def test_500_and_400_render_without_request_context(self):
        request = RequestFactory().get("/")
        response = server_error(request)
        self.assertEqual(response.status_code, 500)
        self.assertIn(b"500", response.content)
        self.assertEqual(bad_request(request, Exception()).status_code, 400)

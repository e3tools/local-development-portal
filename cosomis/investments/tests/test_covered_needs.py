from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.models import Investment, Package, PackageFundedInvestment


class CoveredNeedsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        adm = AdministrativeLevel.objects.create
        cls.arr = adm(name="Gando", type="arrondissement")
        cls.other_arr = adm(name="Ouénou", type="arrondissement")
        cls.funded_village = adm(name="Gando centre", type="village", parent=cls.arr)
        cls.village = adm(name="Loukassa", type="village", parent=cls.arr)
        cls.far_village = adm(name="Bori", type="village", parent=cls.other_arr)
        market = Category.objects.create(name="Infrastructure marchande")
        cls.rehab = Sector.objects.create(
            name="Réhabilitation de marché d'arrondissement", category=market)
        cls.hangar = Sector.objects.create(name="Hangar de marché", category=market)
        cls.user = get_user_model().objects.create_user(
            username="staff", email="staff@email.com", password="testpass123",
            is_approved=True, is_staff=True,
        )

    def _inv(self, village, sector=None, status=Investment.NOT_FUNDED, sub_component="1.2a",
             title="Réhabilitation du marché"):
        return Investment.all_objects.create(
            title=title, administrative_level=village, sector=sector or self.rehab,
            sub_component=sub_component, project_status=status, estimated_cost=90_000_000,
            duration=30, delays_consumed=0, physical_execution_rate=0,
            financial_implementation_rate=0,
        )

    def _run(self, *args):
        out = StringIO()
        call_command("mark_covered_needs_bj", *args, stdout=out)
        return out.getvalue()

    def test_marks_same_sector_needs_of_the_arrondissement_and_hides_them(self):
        funded = self._inv(self.funded_village, status=Investment.FUNDED_NOT_STARTED)
        duplicate = self._inv(self.village)
        self.assertIn("1 needs marked as covered", self._run())

        duplicate.refresh_from_db()
        self.assertEqual(duplicate.project_status, Investment.COVERED)
        self.assertEqual(duplicate.covered_by, funded)
        self.assertFalse(Investment.objects.filter(pk=duplicate.pk).exists())
        self.assertTrue(Investment.all_objects.filter(pk=duplicate.pk).exists())
        self.assertEqual(list(Investment.objects.all()), [funded])

    def test_other_sector_other_arrondissement_and_village_level_needs_stay(self):
        self._inv(self.funded_village, status=Investment.FUNDED_NOT_STARTED)
        stays = [
            self._inv(self.village, sector=self.hangar, title="Construction de hangars"),
            self._inv(self.far_village),
            self._inv(self.village, sub_component="1.1"),
        ]
        self.assertIn("0 needs marked", self._run())
        for inv in stays:
            inv.refresh_from_db()
            self.assertEqual(inv.project_status, Investment.NOT_FUNDED)

    def test_need_in_a_partner_cart_is_left_alone(self):
        self._inv(self.funded_village, status=Investment.FUNDED_NOT_STARTED)
        in_cart = self._inv(self.village)
        package = Package.objects.create(user=self.user)
        PackageFundedInvestment.objects.create(package=package, investment=in_cart)
        out = self._run()
        in_cart.refresh_from_db()
        self.assertEqual(in_cart.project_status, Investment.NOT_FUNDED)
        self.assertIn("1 covered needs left as they are", out)

    def test_dry_run_idempotence_and_revert(self):
        self._inv(self.funded_village, status=Investment.FUNDED_NOT_STARTED)
        need = self._inv(self.village)
        self.assertIn("1 needs would be marked", self._run("--dry-run"))
        need.refresh_from_db()
        self.assertEqual(need.project_status, Investment.NOT_FUNDED)

        self._run()
        self.assertIn("0 needs marked", self._run())

        self.assertIn("1 covered needs put back", self._run("--revert"))
        need.refresh_from_db()
        self.assertEqual((need.project_status, need.covered_by), (Investment.NOT_FUNDED, None))

    def test_village_profile_shows_the_covered_need_and_what_covers_it(self):
        self._inv(self.funded_village, status=Investment.FUNDED_NOT_STARTED)
        self._inv(self.village, title="Réhabilitation du marché de Loukassa")
        self._run()
        self.client.login(email="staff@email.com", password="testpass123")
        html = self.client.get(reverse("administrativelevels:village_detail", args=[self.village.id])).content.decode()
        self.assertIn("Réhabilitation du marché de Loukassa", html)
        self.assertIn("Gando centre", html)

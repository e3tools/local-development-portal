from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.constants import SECTOR_ESTIMATED_COSTS
from investments.management.commands.reclassify_sectors_bj import (
    CORRIDOR, MARKET, RETENTION,
)
from investments.models import Investment, InvestmentSectorChange


def _cost(target):
    category, sector = target
    return SECTOR_ESTIMATED_COSTS[category][sector]


class ReclassifySectorsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.village = AdministrativeLevel.objects.create(name="Sawararou", type="village")
        animal = Category.objects.create(name="Production animale")
        water = Category.objects.create(name="Accès à l'eau")
        health = Category.objects.create(name="Santé")
        cls.catch_all = Sector.objects.create(name="Aménagement", category=animal)
        cls.borehole = Sector.objects.create(name="Forage simple", category=water)
        cls.maternity = Sector.objects.create(
            name="Lits de maternité et d’hospitalisation", category=health)
        cls.staff = get_user_model().objects.create_user(
            username="staff", email="staff@email.com", password="x", is_staff=True)

    def _inv(self, title, sector=None, sub_component="1.1", **kwargs):
        return Investment.objects.create(
            title=title, administrative_level=self.village,
            sector=sector or self.catch_all, sub_component=sub_component,
            estimated_cost=3_000_000, duration=30, delays_consumed=0,
            physical_execution_rate=0, financial_implementation_rate=0, **kwargs,
        )

    def _run(self, *args):
        out = StringIO()
        call_command("reclassify_sectors_bj", *args, stdout=out)
        return out.getvalue()

    def test_moves_each_kind_to_its_sector_with_its_cost_and_logs_it(self):
        corridor = self._inv("Délimitation d’un couloir de passage des animaux")
        pond = self._inv("Aménagement d’un surcreusement")
        market = self._inv("Réhabilitation du marché d’arrondissement",
                           sector=self.maternity, sub_component="1.2a")
        self._run()
        for inv, target in ((corridor, CORRIDOR), (pond, RETENTION), (market, MARKET)):
            inv.refresh_from_db()
            self.assertEqual((inv.sector.category.name, inv.sector.name), target)
            self.assertEqual(inv.estimated_cost, _cost(target))
            change = InvestmentSectorChange.objects.get(investment=inv)
            self.assertIsNone(change.changed_by)
            self.assertEqual(change.old_estimated_cost, 3_000_000)

    def test_staff_work_is_never_overwritten(self):
        verified = self._inv("Couloir de passage", category_verified_at=timezone.now(),
                             category_verified_by=self.staff)
        # Corrected by a colleague then no longer verified: still theirs.
        corrected = self._inv("Aménagement d’une aire de pâturage")
        InvestmentSectorChange.objects.create(
            investment=corrected, old_sector=self.borehole, new_sector=self.catch_all,
            changed_by=self.staff,
        )
        out = self._run()
        for inv in (verified, corrected):
            inv.refresh_from_db()
            self.assertEqual(inv.sector, self.catch_all)
        self.assertIn("2 matching investments left untouched", out)

    def test_group_support_water_points_and_market_items_stay(self):
        support = self._inv("Couloir de passage", sub_component="1.2b")
        water_point = self._inv("Retenue d’eau", sector=self.borehole)
        hangar = self._inv("Construction de hangars dans le marché", sub_component="1.2a")
        village_market = self._inv("Réhabilitation du marché", sub_component="1.1")
        self._run()
        for inv, sector in ((support, self.catch_all), (water_point, self.borehole),
                            (hangar, self.catch_all), (village_market, self.catch_all)):
            inv.refresh_from_db()
            self.assertEqual(inv.sector, sector)

    def test_dry_run_writes_nothing_and_second_run_moves_nothing(self):
        inv = self._inv("Construction d’un barrage")
        self.assertIn("1 investments would move", self._run("--dry-run"))
        inv.refresh_from_db()
        self.assertEqual(inv.sector, self.catch_all)
        self.assertFalse(InvestmentSectorChange.objects.exists())

        self.assertIn("1 investments moved", self._run())
        self.assertIn("0 investments moved", self._run())
        self.assertEqual(InvestmentSectorChange.objects.count(), 1)

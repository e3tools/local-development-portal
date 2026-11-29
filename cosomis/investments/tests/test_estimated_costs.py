from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.constants import (
    DEFAULT_ESTIMATED_COST,
    SECTOR_ESTIMATED_COSTS,
    estimated_cost_for,
    has_estimated_cost,
)
from investments.models import Investment


class EstimatedCostLookupTest(TestCase):
    def test_same_sector_name_in_two_categories_has_two_costs(self):
        plant = estimated_cost_for("Production végétale", "Aménagement")
        animal = estimated_cost_for("Production animale", "Aménagement")
        self.assertEqual(plant, SECTOR_ESTIMATED_COSTS["Production végétale"]["Aménagement"])
        self.assertEqual(animal, SECTOR_ESTIMATED_COSTS["Production animale"]["Aménagement"])
        self.assertNotEqual(plant, animal)

    def test_stray_spaces_in_names_are_ignored(self):
        # The Benin dump stores the category as "Sport et loisirs " (trailing space).
        self.assertTrue(has_estimated_cost("Sport et loisirs ", "Terrain de football"))
        self.assertEqual(
            estimated_cost_for("Sport et loisirs ", " Terrain de football"),
            SECTOR_ESTIMATED_COSTS["Sport et loisirs"]["Terrain de football"],
        )

    def test_unknown_sector_gets_the_default(self):
        self.assertFalse(has_estimated_cost("Education", "Inconnu"))
        self.assertEqual(estimated_cost_for("Education", "Inconnu"), DEFAULT_ESTIMATED_COST)
        self.assertEqual(estimated_cost_for(None, None), DEFAULT_ESTIMATED_COST)


class UpdateCostsCommandTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.village = AdministrativeLevel.objects.create(name="Sawararou", type="village")
        plant = Category.objects.create(name="Production végétale")
        animal = Category.objects.create(name="Production animale")
        cls.plant = Sector.objects.create(name="Aménagement", category=plant)
        cls.animal = Sector.objects.create(name="Aménagement", category=animal)
        cls.unknown = Sector.objects.create(name="Sans coût", category=animal)

    def _investment(self, sector, cost, status=Investment.NOT_FUNDED):
        return Investment.objects.create(
            title="Besoin", administrative_level=self.village, sector=sector,
            estimated_cost=cost, project_status=status, duration=30,
            delays_consumed=0, physical_execution_rate=0, financial_implementation_rate=0,
        )

    def test_sets_flat_cost_by_category_and_sector_funded_included(self):
        plant = self._investment(self.plant, 1)
        animal = self._investment(self.animal, 1, status=Investment.IN_PROGRESS)
        unknown = self._investment(self.unknown, 1)
        out = StringIO()
        call_command("update_investment_estimated_costs_by_sector_bj", stdout=out)
        for inv in (plant, animal, unknown):
            inv.refresh_from_db()
        self.assertEqual(plant.estimated_cost, SECTOR_ESTIMATED_COSTS["Production végétale"]["Aménagement"])
        self.assertEqual(animal.estimated_cost, SECTOR_ESTIMATED_COSTS["Production animale"]["Aménagement"])
        self.assertEqual(unknown.estimated_cost, DEFAULT_ESTIMATED_COST)
        self.assertIn("3 investments changed", out.getvalue())
        self.assertIn("Production animale / Sans coût", out.getvalue())

    def test_dry_run_writes_nothing(self):
        inv = self._investment(self.plant, 1)
        out = StringIO()
        call_command("update_investment_estimated_costs_by_sector_bj", "--dry-run", stdout=out)
        inv.refresh_from_db()
        self.assertEqual(inv.estimated_cost, 1)
        self.assertIn("1 investments would change", out.getvalue())

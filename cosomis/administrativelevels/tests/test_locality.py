"""administrativelevels.locality.Locality: figures computed from the villages of a subtree."""

from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.db import connection

from administrativelevels.locality import Locality
from administrativelevels.models import AdministrativeLevel


class LocalityTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        adm = AdministrativeLevel.objects.create
        cls.country = adm(name="Bénin", type="country")
        cls.dept = adm(name="Zou", type="département", parent=cls.country)
        cls.commune = adm(name="Abomey", type="commune", parent=cls.dept)
        cls.arr1 = adm(name="Djègbè", type="arrondissement", parent=cls.commune)
        cls.arr2 = adm(name="Hounli", type="arrondissement", parent=cls.commune)
        cls.v1 = adm(name="V1", type="village", parent=cls.arr1, total_population=100, population_men=40,
                     latitude=7.1, longitude=2.0)
        cls.v2 = adm(name="V2", type="village", parent=cls.arr1, total_population=50, population_men=20)
        cls.v3 = adm(name="V3", type="village", parent=cls.arr2, total_population=10, population_men=5,
                     latitude=7.2, longitude=2.1)

    def test_subtree_and_villages(self):
        loc = Locality(self.commune)
        self.assertEqual(set(loc.subtree_ids),
                         {self.commune.id, self.arr1.id, self.arr2.id, self.v1.id, self.v2.id, self.v3.id})
        self.assertEqual(set(loc.village_ids), {self.v1.id, self.v2.id, self.v3.id})
        self.assertEqual(Locality(self.v1).village_ids, [self.v1.id])

    def test_subtree_is_walked_once(self):
        loc = Locality(self.country)
        with CaptureQueriesContext(connection) as queries:
            loc.subtree_ids, loc.village_ids, loc.subtree_ids, loc.village_ids
        self.assertEqual(len(queries), 4)  # one per tree level below the country

    def test_population(self):
        population = Locality(self.dept).population()
        self.assertEqual((population["total"], population["men"], population["village_count"]), (160, 65, 3))
        self.assertEqual(Locality(self.v2).population()["total"], 50)

    def test_children_with_stats(self):
        children = {c.name: (c.computed_village_count, c.computed_total_population)
                    for c in Locality(self.commune).children_with_stats()}
        self.assertEqual(children, {"Djègbè": (2, 150), "Hounli": (1, 10)})
        # Villages that are themselves direct children are counted.
        villages = {c.name: c.computed_village_count for c in Locality(self.arr1).children_with_stats()}
        self.assertEqual(villages, {"V1": 1, "V2": 1})

    def test_coordinates(self):
        self.assertEqual([c["name"] for c in Locality(self.commune).coordinates()], ["V1", "V3"])
        self.assertEqual(Locality(self.v1).coordinates()["coordinates"], [2.0, 7.1])
        self.assertEqual(Locality(self.v2).coordinates(), [])
        self.assertEqual(self.commune.get_villages_coordinates(), Locality(self.commune).coordinates())

    def test_child_count(self):
        self.assertEqual(Locality(self.commune).child_count(AdministrativeLevel.CANTON), 2)

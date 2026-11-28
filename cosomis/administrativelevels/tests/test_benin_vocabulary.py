"""
Benin vocabulary: department / commune / arrondissement / village.

- the arrondissement profile lives under /arrondissement/<id>/ and the old
  /canton/<id>/ URLs redirect to it;
- level labels come from the translated level names ("country" -> "Pays");
"""

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from administrativelevels.models import AdministrativeLevel


class BeninTreeMixin:
    @classmethod
    def make_tree(cls):
        adm = AdministrativeLevel.objects.create
        cls.country = adm(name="Bénin", type="country")
        cls.dept = adm(name="Zou", type="département", parent=cls.country)
        cls.dept2 = adm(name="Borgou", type="département", parent=cls.country)
        cls.commune = adm(name="Abomey", type="commune", parent=cls.dept)
        cls.commune2 = adm(name="Parakou", type="commune", parent=cls.dept2)
        cls.arr = adm(name="Djègbè", type="arrondissement", parent=cls.commune)
        cls.arr2 = adm(name="Titirou", type="arrondissement", parent=cls.commune2)
        cls.village = adm(name="Village Zou", type="village", parent=cls.arr)
        cls.village2 = adm(name="Village Borgou", type="village", parent=cls.arr2)


class ArrondissementUrlTest(BeninTreeMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_tree()

    def test_profile_url_uses_arrondissement(self):
        for name in ("canton_detail", "canton_planning_summary", "canton_map"):
            url = reverse(f"administrativelevels:{name}", args=[self.arr.id])
            self.assertIn(f"/arrondissement/{self.arr.id}/", url)
            self.assertNotIn("canton", url)

    def test_old_canton_url_redirects_permanently(self):
        new = reverse("administrativelevels:canton_detail", args=[self.arr.id])
        old = new.replace("/arrondissement/", "/canton/")
        response = self.client.get(old + "?tab=map")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], new + "?tab=map")

    def test_old_canton_subpages_redirect(self):
        for name in ("canton_planning_summary", "canton_map"):
            new = reverse(f"administrativelevels:{name}", args=[self.arr.id])
            response = self.client.get(new.replace("/arrondissement/", "/canton/"))
            self.assertEqual(response.status_code, 301, name)
            self.assertEqual(response["Location"], new)


class LevelLabelsTest(BeninTreeMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_tree()

    def test_hierarchy_labels_are_translated_level_names(self):
        with translation.override("fr"):
            labels = [str(l) for l in AdministrativeLevel.get_hierarchy_labels()]
        self.assertEqual(labels, ["Pays", "Département", "Commune", "Arrondissement", "Village"])
        with translation.override("en"):
            labels = [str(l) for l in AdministrativeLevel.get_hierarchy_labels()]
        self.assertEqual(labels, ["Country", "Department", "Commune", "Arrondissement", "Village"])

    def test_filter_labels_never_mention_canton_or_prefecture(self):
        with translation.override("fr"):
            labels = {k: str(v) for k, v in AdministrativeLevel.get_filter_labels().items()}
        self.assertEqual(labels["canton"], "Arrondissement")
        self.assertEqual(labels["prefecture"], "Département")

    def test_unknown_type_is_shown_as_stored(self):
        AdministrativeLevel.objects.all().delete()
        AdministrativeLevel.objects.create(name="X", type="quartier")
        self.assertEqual(AdministrativeLevel.get_hierarchy_labels(), ["Quartier"])

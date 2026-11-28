"""
Benin vocabulary: department / commune / arrondissement / village.

- the arrondissement profile lives under /arrondissement/<id>/ and the old
  /canton/<id>/ URLs redirect to it;
- level labels come from the translated level names ("country" -> "Pays");
- the moderator package review filters and columns resolve the Benin types
  (country / département / arrondissement) and the right ancestor per column.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.models import Investment, Package, PackageFundedInvestment

User = get_user_model()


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
        for name in ("canton_detail", "canton_planning_summary", "canton_map",
                     "canton_priorities_partial"):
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
        for name in ("canton_planning_summary", "canton_map", "canton_priorities_partial"):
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


class ModeratorPackageReviewTest(BeninTreeMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.make_tree()
        cls.moderator = User.objects.create_user(
            username="moderator@email.com", email="moderator@email.com",
            password="testpass123", is_approved=True, is_moderator=True,
        )
        investor = User.objects.create_user(
            username="investor@email.com", email="investor@email.com",
            password="testpass123", is_approved=True,
        )
        category = Category.objects.create(name="Infrastructure")
        cls.sector = Sector.objects.create(name="Water", category=category)
        cls.package = Package.objects.create(user=investor)
        cls.inv1 = cls._investment(cls.village, "Puits Zou")
        cls.inv2 = cls._investment(cls.village2, "Puits Borgou")

    @classmethod
    def _investment(cls, village, title):
        investment = Investment.objects.create(
            title=title, administrative_level=village, sector=cls.sector,
            estimated_cost=1_000_000, duration=30, delays_consumed=0,
            physical_execution_rate=0, financial_implementation_rate=0,
            investment_status=Investment.PRIORITY, no_sql_id=f"id-{title}",
        )
        PackageFundedInvestment.objects.create(package=cls.package, investment=investment)
        return investment

    def _get(self, querystring=""):
        self.client.force_login(self.moderator)
        url = reverse("investments:package_review", kwargs={"package": self.package.id})
        response = self.client.get(url + querystring)
        self.assertEqual(response.status_code, 200)
        return response

    def _titles(self, response):
        return {pfi.investment.title for pfi in response.context["package_investments"]}

    def test_filter_dropdowns_list_benin_levels(self):
        context = self._get().context
        self.assertEqual(set(context["regions"]), {self.country})
        self.assertEqual(set(context["prefectures"]), {self.dept, self.dept2})
        self.assertEqual(set(context["cantons"]), {self.arr, self.arr2})
        self.assertEqual(set(context["villages"]), {self.village, self.village2})

    def test_each_level_filter_narrows_the_investments(self):
        for key, level in (
            ("region-filter", self.country),
            ("prefecture-filter", self.dept),
            ("commune-filter", self.commune),
            ("canton-filter", self.arr),
            ("village-filter", self.village),
        ):
            response = self._get(f"?{key}={level.id}")
            expected = {"Puits Zou", "Puits Borgou"} if level == self.country else {"Puits Zou"}
            self.assertEqual(self._titles(response), expected, key)

    def test_villages_dropdown_follows_the_arrondissement_filter(self):
        context = self._get(f"?canton-filter={self.arr.id}").context
        self.assertEqual(set(context["villages"]), {self.village})

    def test_unknown_subpopulation_is_ignored(self):
        response = self._get("?subpopulation-filter=investment_status")
        self.assertEqual(self._titles(response), {"Puits Zou", "Puits Borgou"})

    def test_table_columns_show_arrondissement_commune_department(self):
        with translation.override("fr"):
            html = self._get().content.decode()
        row = html[html.index("Puits Zou"):]
        row = row[:row.index("</tr>")]
        cells = [c.strip() for c in re.findall(r"<td>([^<]*)</td>", row)]
        start = cells.index("Village Zou")
        self.assertEqual(cells[start:start + 4], ["Village Zou", "Djègbè", "Abomey", "Zou"])
        self.assertNotIn("Bénin", row)

"""
Shared "Priorities" tab of the arrondissement / commune / department / country
profiles (LocalityPrioritiesView + administrativelevels/locality_priorities.py).
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from administrativelevels.locality_priorities import PAGE_SIZE, descendant_village_ids
from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.models import Investment, Package

User = get_user_model()


def _investment(village, sector, title, status=Investment.NOT_FUNDED, ranking=1, cost=1000, **kwargs):
    return Investment.objects.create(
        title=title, administrative_level=village, sector=sector,
        estimated_cost=cost, duration=30, delays_consumed=0,
        physical_execution_rate=0, financial_implementation_rate=0,
        investment_status=Investment.PRIORITY, project_status=status,
        ranking=ranking, no_sql_id=f"id-{title}", **kwargs
    )


class LocalityPrioritiesTestBase(TestCase):
    """Benin tree: country > 2 departments > communes > arrondissements > villages."""

    @classmethod
    def setUpTestData(cls):
        adm = AdministrativeLevel.objects.create
        cls.country = adm(name="Bénin", type="country")
        cls.zou = adm(name="Zou", type="département", parent=cls.country)
        cls.borgou = adm(name="Borgou", type="département", parent=cls.country)
        cls.abomey = adm(name="Abomey", type="commune", parent=cls.zou)
        cls.bohicon = adm(name="Bohicon", type="commune", parent=cls.zou)
        cls.parakou = adm(name="Parakou", type="commune", parent=cls.borgou)
        cls.djegbe = adm(name="Djègbè", type="arrondissement", parent=cls.abomey)
        cls.hounli = adm(name="Hounli", type="arrondissement", parent=cls.abomey)
        cls.lissezoun = adm(name="Lissèzoun", type="arrondissement", parent=cls.bohicon)
        cls.titirou = adm(name="Titirou", type="arrondissement", parent=cls.parakou)
        cls.v_djegbe = adm(name="V-Djègbè", type="village", parent=cls.djegbe)
        cls.v_hounli = adm(name="V-Hounli", type="village", parent=cls.hounli)
        cls.v_lisse = adm(name="V-Lissèzoun", type="village", parent=cls.lissezoun)
        cls.v_titirou = adm(name="V-Titirou", type="village", parent=cls.titirou)

        water = Category.objects.create(name="Eau")
        health = Category.objects.create(name="Santé")
        cls.well = Sector.objects.create(name="Puits", category=water)
        cls.borehole = Sector.objects.create(name="Forage", category=water)
        cls.clinic = Sector.objects.create(name="Dispensaire", category=health)
        cls.water = water

        cls.i_djegbe = _investment(cls.v_djegbe, cls.well, "Puits Djègbè", endorsed_by_women=True)
        cls.i_djegbe_funded = _investment(
            cls.v_djegbe, cls.clinic, "Dispensaire Djègbè", status=Investment.IN_PROGRESS, ranking=2)
        cls.i_hounli = _investment(cls.v_hounli, cls.borehole, "Forage Hounli", ranking=3,
                                   climate_contribution=True)
        cls.i_lisse = _investment(cls.v_lisse, cls.clinic, "Dispensaire Lissèzoun",
                                  status=Investment.FUNDED_NOT_STARTED)
        cls.i_titirou = _investment(cls.v_titirou, cls.well, "Puits Titirou", cost=5000)

        cls.user = User.objects.create_user(
            username="officer@email.com", email="officer@email.com",
            password="testpass123", is_approved=True,
        )

    def _get(self, level, querystring=""):
        self.client.force_login(self.user)
        url = reverse("administrativelevels:locality_priorities", args=[level.id])
        response = self.client.get(url + querystring)
        self.assertEqual(response.status_code, 200)
        return response

    def _titles(self, response):
        return {i.title for i in response.context["page_obj"]}


class DescendantVillagesTest(LocalityPrioritiesTestBase):
    def test_every_level_compiles_its_villages(self):
        self.assertEqual(set(descendant_village_ids(self.country)),
                         {self.v_djegbe.id, self.v_hounli.id, self.v_lisse.id, self.v_titirou.id})
        self.assertEqual(set(descendant_village_ids(self.zou)),
                         {self.v_djegbe.id, self.v_hounli.id, self.v_lisse.id})
        self.assertEqual(set(descendant_village_ids(self.abomey)), {self.v_djegbe.id, self.v_hounli.id})
        self.assertEqual(set(descendant_village_ids(self.djegbe)), {self.v_djegbe.id})
        self.assertEqual(descendant_village_ids(self.v_djegbe), [self.v_djegbe.id])


class LocalityPrioritiesListTest(LocalityPrioritiesTestBase):
    def test_each_level_lists_funded_and_not_funded_needs_of_its_villages(self):
        self.assertEqual(len(self._titles(self._get(self.country))), 5)
        self.assertEqual(self._titles(self._get(self.zou)), {
            "Puits Djègbè", "Dispensaire Djègbè", "Forage Hounli", "Dispensaire Lissèzoun"})
        self.assertEqual(self._titles(self._get(self.abomey)), {
            "Puits Djègbè", "Dispensaire Djègbè", "Forage Hounli"})
        self.assertEqual(self._titles(self._get(self.djegbe)), {"Puits Djègbè", "Dispensaire Djègbè"})

    def test_not_funded_first_then_ranking(self):
        titles = [i.title for i in self._get(self.abomey).context["page_obj"]]
        self.assertEqual(titles, ["Puits Djègbè", "Forage Hounli", "Dispensaire Djègbè"])

    def test_totals_follow_the_filters(self):
        totals = self._get(self.zou).context["totals"]
        self.assertEqual(totals["count"], 4)
        self.assertEqual(totals["cost"], 4000)
        self.assertEqual(totals["funded"], 2)
        self.assertEqual(totals["villages"], 3)
        totals = self._get(self.zou, "?status=not_funded").context["totals"]
        self.assertEqual((totals["count"], totals["funded"]), (2, 0))

    def test_pagination(self):
        for n in range(PAGE_SIZE + 3):
            _investment(self.v_titirou, self.well, f"Extra {n}")
        page1 = self._get(self.borgou).context["page_obj"]
        self.assertEqual(len(page1.object_list), PAGE_SIZE)
        page2 = self._get(self.borgou, "?page=2").context["page_obj"]
        self.assertEqual(len(page2.object_list), 4)


class CascadeFilterTest(LocalityPrioritiesTestBase):
    def _selects(self, response):
        return [(s["name"], [o.name for o in s["options"]], s["selected"])
                for s in response.context["adm_selects"]]

    def test_country_starts_with_departments(self):
        selects = self._selects(self._get(self.country))
        self.assertEqual(selects, [("adm-1", ["Borgou", "Zou"], None)])
        self.assertEqual(str(self._get(self.country).context["adm_selects"][0]["label"]), "Département")

    def test_choosing_a_level_opens_the_next_one(self):
        response = self._get(self.country, f"?adm-1={self.zou.id}&adm-2={self.abomey.id}")
        self.assertEqual(self._selects(response), [
            ("adm-1", ["Borgou", "Zou"], self.zou.id),
            ("adm-2", ["Abomey", "Bohicon"], self.abomey.id),
            ("adm-3", ["Djègbè", "Hounli"], None),
        ])
        self.assertEqual(self._titles(response), {
            "Puits Djègbè", "Dispensaire Djègbè", "Forage Hounli"})

    def test_down_to_the_village(self):
        response = self._get(
            self.zou, f"?adm-1={self.abomey.id}&adm-2={self.hounli.id}&adm-3={self.v_hounli.id}")
        self.assertEqual(self._titles(response), {"Forage Hounli"})

    def test_stale_lower_value_is_ignored_after_a_higher_change(self):
        # Abomey's arrondissement left in adm-2 while adm-1 moved to Bohicon.
        response = self._get(self.zou, f"?adm-1={self.bohicon.id}&adm-2={self.djegbe.id}")
        self.assertEqual(self._titles(response), {"Dispensaire Lissèzoun"})
        self.assertIsNone(response.context["adm_selects"][1]["selected"])

    def test_level_outside_the_profile_is_ignored(self):
        response = self._get(self.zou, f"?adm-1={self.parakou.id}")
        self.assertEqual(len(self._titles(response)), 4)

    def test_arrondissement_profile_filters_by_village(self):
        response = self._get(self.djegbe)
        self.assertEqual(self._selects(response), [("adm-1", ["V-Djègbè"], None)])


class OtherFiltersTest(LocalityPrioritiesTestBase):
    def test_category_and_sector(self):
        self.assertEqual(self._titles(self._get(self.zou, f"?category={self.water.id}")),
                         {"Puits Djègbè", "Forage Hounli"})
        self.assertEqual(
            self._titles(self._get(self.zou, f"?category={self.water.id}&sector={self.borehole.id}")),
            {"Forage Hounli"})

    def test_sector_of_another_category_is_ignored(self):
        response = self._get(self.zou, f"?category={self.water.id}&sector={self.clinic.id}")
        self.assertEqual(self._titles(response), {"Puits Djègbè", "Forage Hounli"})

    def test_funding_statuses_like_the_investments_page(self):
        self.assertEqual(self._titles(self._get(self.zou, "?status=not_funded")),
                         {"Puits Djègbè", "Forage Hounli"})
        self.assertEqual(self._titles(self._get(self.zou, "?status=funded_not_started")),
                         {"Dispensaire Lissèzoun"})
        # Every funded state at once = "the funded priorities".
        funded = "?status=funded_not_started&status=in_progress&status=completed"
        self.assertEqual(self._titles(self._get(self.zou, funded)),
                         {"Dispensaire Djègbè", "Dispensaire Lissèzoun"})

    def test_several_sectors_and_types(self):
        health = self.clinic.category
        response = self._get(self.zou, f"?category={self.water.id}&category={health.id}")
        self.assertEqual(len(self._titles(response)), 4)
        response = self._get(
            self.zou, f"?category={self.water.id}&sector={self.well.id}&sector={self.borehole.id}")
        self.assertEqual(self._titles(response), {"Puits Djègbè", "Forage Hounli"})

    def test_several_endorsing_groups_are_ored(self):
        Investment.objects.filter(id=self.i_hounli.id).update(endorsed_by_youth=True)
        response = self._get(self.zou, "?endorsed=endorsed_by_women&endorsed=endorsed_by_youth")
        self.assertEqual(self._titles(response), {"Puits Djègbè", "Forage Hounli"})

    def test_endorsed_climate_ranking_search(self):
        self.assertEqual(self._titles(self._get(self.zou, "?endorsed=endorsed_by_women")), {"Puits Djègbè"})
        self.assertEqual(self._titles(self._get(self.zou, "?climate=yes")), {"Forage Hounli"})
        self.assertEqual(self._titles(self._get(self.abomey, "?ranking=2")),
                         {"Puits Djègbè", "Dispensaire Djègbè"})
        self.assertEqual(self._titles(self._get(self.zou, "?q=dispensaire")),
                         {"Dispensaire Djègbè", "Dispensaire Lissèzoun"})

    def test_unknown_values_are_ignored(self):
        response = self._get(self.zou, "?endorsed=project_status&status=x&ranking=9&climate=maybe")
        self.assertEqual(len(self._titles(response)), 4)
        self.assertEqual(response.context["active_filter_count"], 4)


class CartToggleTest(LocalityPrioritiesTestBase):
    """Only partners have a cart."""

    def setUp(self):
        from django.contrib.auth.models import Group
        from usermanager.roles import PARTNER_GROUP
        self.user.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])

    def _post(self, level, investment):
        self.client.force_login(self.user)
        url = reverse("administrativelevels:locality_priorities", args=[level.id])
        return self.client.post(url, {"cart-toggle": investment.id})

    def test_add_then_remove(self):
        cart = Package.objects.get_active_cart(user=self.user)
        response = self._post(self.zou, self.i_djegbe)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(cart.funded_investments.filter(id=self.i_djegbe.id).exists())
        self.assertIn(self.i_djegbe.id, response.context["cart_items_id"])
        self._post(self.zou, self.i_djegbe)
        self.assertFalse(cart.funded_investments.filter(id=self.i_djegbe.id).exists())

    def test_staff_has_no_cart(self):
        self.user.groups.clear()
        self.assertEqual(self._post(self.zou, self.i_djegbe).status_code, 403)
        self.assertFalse(Package.objects.filter(user=self.user).exists())

    def test_funded_or_outside_investments_are_not_added(self):
        cart = Package.objects.get_active_cart(user=self.user)
        self._post(self.zou, self.i_djegbe_funded)
        self._post(self.zou, self.i_titirou)
        self.assertFalse(cart.funded_investments.exists())


class ProfilePagesTest(LocalityPrioritiesTestBase):
    """Every non-village profile loads the shared tab and no longer has a
    separate "Sub-projects" tab."""

    def test_profiles_have_a_single_priorities_tab(self):
        self.client.force_login(self.user)
        partial = "administrativelevels:locality_priorities"
        for route, level in (
            ("canton_detail", self.djegbe),
            ("commune_detail", self.abomey),
            ("prefecture_detail", self.zou),
            ("region_detail", self.country),
        ):
            html = self.client.get(reverse(f"administrativelevels:{route}", args=[level.id])).content.decode()
            self.assertIn(f'hx-get="{reverse(partial, args=[level.id])}"', html, route)
            self.assertNotIn('href="#subprojects"', html, route)

    def test_partial_requires_login(self):
        url = reverse("administrativelevels:locality_priorities", args=[self.zou.id])
        self.assertEqual(self.client.get(url).status_code, 302)


class ProfileStatsTest(LocalityPrioritiesTestBase):
    """Stats cards of the profiles, computed from the villages of the subtree."""

    def _context(self, route, level):
        self.client.force_login(self.user)
        return self.client.get(reverse(f"administrativelevels:{route}", args=[level.id])).context

    def test_needs_summary_on_every_level(self):
        expected = (
            ("village_detail", self.v_djegbe, 2, 1, 1),
            ("canton_detail", self.djegbe, 2, 1, 1),
            ("commune_detail", self.abomey, 3, 1, 2),
            ("prefecture_detail", self.zou, 4, 2, 3),
            ("region_detail", self.country, 5, 2, 4),
        )
        for route, level, needs, funded, villages_with_needs in expected:
            summary = self._context(route, level)["needs"]
            self.assertEqual(summary["needs"], needs, route)
            self.assertEqual(summary["funded"], funded, route)
            self.assertEqual(summary["villages_with_needs"], villages_with_needs, route)
            self.assertEqual(summary["is_aggregate"], route != "village_detail", route)
        zou = self._context("prefecture_detail", self.zou)["needs"]
        self.assertEqual((zou["cost"], zou["funded_cost"], zou["village_count"]), (4000, 2000, 3))

    def test_commune_planning_cycle_aggregates_its_villages(self):
        from administrativelevels.models import Activity, Phase, Task
        for village, statuses in ((self.v_djegbe, ["completed", "completed"]),
                                  (self.v_hounli, ["completed", "not started"])):
            phase = Phase.objects.create(village=village, name="P", description="", order=1)
            activity = Activity.objects.create(phase=phase, name="A", description="", order=1)
            for i, status in enumerate(statuses):
                Task.objects.create(activity=activity, name=f"T{i}", description="", order=i, status=status)
        planning = self._context("commune_detail", self.abomey)["planning_status"]
        self.assertEqual(planning["completed"], 75.0)
        self.assertEqual(self._context("commune_detail", self.bohicon)["planning_status"]["completed"], "-")


class CarouselTest(LocalityPrioritiesTestBase):
    """Profile carousel: completed sub-projects first, like the gallery."""

    def _photo(self, village, name, moment, type_="Photo", ext="jpg"):
        from investments.models import Attachment
        return Attachment.objects.create(
            adm=village, url=f"https://s3.example.com/{name}.{ext}", type=type_, process_moment=moment)

    def _images(self, route, level):
        self.client.force_login(self.user)
        context = self.client.get(reverse(f"administrativelevels:{route}", args=[level.id])).context
        return [a.url.rsplit("/", 1)[1].split(".")[0] for a in context["images_data"]["images"]]

    def test_completed_first_then_in_progress_then_community(self):
        from investments.models import Attachment
        self._photo(self.v_djegbe, "community", Attachment.COMMUNITY_PROCESS)
        self._photo(self.v_hounli, "completed", Attachment.COMPLETED_INFRASTRUCTURE)
        self._photo(self.v_djegbe, "progress", Attachment.INFRASTRUCTURE_IN_PROGRESS)
        for route, level in (("village_detail", self.v_djegbe), ("canton_detail", self.djegbe),
                             ("commune_detail", self.abomey), ("prefecture_detail", self.zou),
                             ("region_detail", self.country)):
            images = self._images(route, level)
            expected = ["progress", "community"] if level in (self.v_djegbe, self.djegbe) \
                else ["completed", "progress", "community"]
            self.assertEqual(images, expected, route)

    def test_scanned_documents_and_pdfs_are_left_out(self):
        from investments.models import Attachment
        self._photo(self.v_djegbe, "minutes", Attachment.COMPLETED_INFRASTRUCTURE, type_="Document")
        self._photo(self.v_djegbe, "report", Attachment.COMPLETED_INFRASTRUCTURE, ext="pdf")
        self._photo(self.v_djegbe, "photo", Attachment.COMMUNITY_PROCESS)
        self.assertEqual(self._images("commune_detail", self.abomey), ["photo"])

    def test_up_to_carousel_size_completed_photos(self):
        from administrativelevels.carousel import CAROUSEL_SIZE
        from investments.models import Attachment
        for i in range(CAROUSEL_SIZE + 2):
            self._photo(self.v_titirou, f"done{i}", Attachment.COMPLETED_INFRASTRUCTURE)
        self._photo(self.v_titirou, "community", Attachment.COMMUNITY_PROCESS)
        images = self._images("region_detail", self.country)
        self.assertEqual(len(images), CAROUSEL_SIZE)
        self.assertTrue(all(name.startswith("done") for name in images))

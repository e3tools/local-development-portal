"""New needs: collection in the answers, decisions, and what the other pages see."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from administrativelevels.locality import Locality
from administrativelevels.models import Activity, Phase, Project, Task
from investments import new_needs
from investments.models import Investment, NewNeed, Package
from investments.tests.test_category_review import CLASSROOM_COST, ReviewBaseTest, _investment, _user
from usermanager.roles import PARTNER_GROUP


def answers(*titles, field="priorisationSC11", group="Groupe des femmes"):
    return [{field: [{"besoin": title, "groupe": group, "adaptationClimatique": None} for title in titles]}]


class NeedsTestCase(ReviewBaseTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.phase = Phase.objects.create(village=cls.village, name="P", order=1)
        cls.activity = Activity.objects.create(phase=cls.phase, name="A", order=1)
        cls.project = Project.objects.create(name="COSO", owner=cls.staff)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "ledger.json"
        patcher = patch.object(new_needs, "LEDGER_PATH", self.ledger)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add_task(self, key, form_responses, status="completed"):
        return Task.objects.create(
            activity=self.activity, name="EPB", order=1, no_sql_db_id=key,
            status=status, form_responses=form_responses)

    def collect(self):
        new_needs.collect_new_needs()
        return list(NewNeed.objects.filter(status="pending").order_by("pk").values_list("title", flat=True))

    def add_need(self, title="Forage au quartier", **values):
        return NewNeed.objects.create(**{
            "source_key": f"t{NewNeed.objects.count()}:1.1:1", "administrative_level": self.village,
            "sub_component": "1.1", "ranking": 1, "title": title, "group": "Groupe des femmes", **values})

    def post(self, action, need, **data):
        return self.client.post(
            reverse(f"investments:new_need_{action}", args=[need.pk]), data, HTTP_HX_REQUEST="true")

    def add(self, need, **data):
        return self.post("add", need, **{
            "title": "Forage", "sector": self.borehole.pk, "funding": "N", **data})


class CollectTests(NeedsTestCase):
    def test_new_needs_with_their_category(self):
        task = self.add_task("t1", answers(" 'Forage \n simple'", None, "Mystère"))
        self.assertEqual(self.collect(), ["Forage simple", "Mystère"])
        first, last = NewNeed.objects.order_by("ranking")
        self.assertEqual([first.source_key, last.source_key], ["t1:1.1:1", "t1:1.1:3"])
        self.assertEqual([first.suggested_sector, last.suggested_sector], [self.borehole, None])
        self.collect()
        self.assertEqual(NewNeed.objects.count(), 2)
        # written again, then taken back by the facilitator
        task.form_responses = answers("Forage de Gah")
        task.save()
        self.assertEqual(self.collect(), ["Forage de Gah"])

    def test_unfinished_task_and_other_answers(self):
        self.add_task("t1", answers("Forage"), status="not started")
        self.add_task("t2", [{"autre": 1}])
        self.add_task("t3", [None])
        self.add_task("t4", {})
        self.assertEqual(self.collect(), [])

    def test_known_places_are_not_proposed(self):
        """The title and the category of a need change in the portal, not its place."""
        _investment(
            self.village, self.classroom, "Tout autre titre", status="FNS", sub_component="1.1", ranking=1)
        _investment(
            self.village, self.classroom, "Couvert", status=Investment.COVERED, sub_component="1.1", ranking=2)
        self.add_task("t1", answers("Forage", "Pompe", "Dalot"))
        self.assertEqual(self.collect(), ["Dalot"])

    def test_need_replaced_by_the_facilitator(self):
        """Same rank, but a text which looks like nothing in the sub-component."""
        old = _investment(self.village, self.classroom, "Hangar", sub_component="1.1", ranking=1)
        _investment(self.village, self.borehole, "Pompe à eau", sub_component="1.1", ranking=2)
        task = self.add_task("t1", answers("Jardinage", "Pompe a eau du village"))
        self.assertEqual(self.collect(), ["Jardinage"])
        self._login()
        page = self.client.get(reverse("investments:new_needs"))
        need = page.context["page_obj"].object_list[0]
        self.assertTrue(need.is_changed and need.neighbours[0]["same_place"])
        self.assertEqual(need.neighbours[0]["investment"], old)
        # written again as in the portal: nothing to decide any more
        task.form_responses = answers("Hangar", "Pompe")
        task.save()
        self.assertEqual(self.collect(), [])
        self.assertFalse(NewNeed.objects.exists())

    def test_decided_needs_never_come_back(self):
        task = self.add_task("t1", answers("Forage", "Dalot"))
        self.collect()
        for need in NewNeed.objects.all():
            new_needs.mark_already_handled(need, self.staff)
        self.assertEqual(self.collect(), [])
        # same words in another rank, or by another facilitator
        task.form_responses = answers("Dalot", "Forage")
        task.save()
        self.add_task("t2", answers("Autre", "Autre 2", "FORAGE"))
        self.assertEqual(self.collect(), ["Autre", "Autre 2"])

    def test_decisions_of_the_excel_files(self):
        done = _investment(self.village, self.borehole, "x")
        Investment.objects.filter(pk=done.pk).update(no_sql_id="t1:1.1:1")
        entry = {"title_raw": "t", "resolved_at": "2026-10-08"}
        self.ledger.write_text(json.dumps({
            "t1:1.1:1": {"decision": "CREATE_UNFUNDED", **entry},
            "t1:1.1:2": {"decision": "ALREADY_IN_DB", **entry},
            "gone:1.3:1": {"decision": "EXCLUDED_CAPACITY_CAP", **entry},
        }))
        self.add_task("t1", answers("Forage", "Pompe", "Dalot"))
        self.assertEqual(self.collect(), ["Dalot"])
        created, already = NewNeed.objects.filter(source_key__startswith="t1").exclude(status="pending").order_by("pk")
        self.assertEqual([created.investment, created.status], [done, "created"])
        self.assertEqual([already.administrative_level, already.status], [self.village, "already"])
        # added before the page: not removed from here
        self.assertFalse(new_needs.can_undo(created))
        self.assertTrue(new_needs.can_undo(already))
        self.collect()
        self.assertEqual(NewNeed.objects.count(), 4)


class DecisionTests(NeedsTestCase):
    def setUp(self):
        super().setUp()
        self._login()

    def test_add_an_unfunded_need(self):
        need = self.add_need(climate_text="Ombrage")
        response = self.add(need, title="Forage de Gah", sector=self.classroom.pk)
        self.assertEqual(response.status_code, 200)
        need.refresh_from_db()
        investment = need.investment
        self.assertEqual([need.status, need.decided_by], ["created", self.staff])
        self.assertEqual(
            [investment.title, investment.estimated_cost, investment.project_status, investment.investment_status],
            ["Forage de Gah", CLASSROOM_COST, Investment.NOT_FUNDED, Investment.PRIORITY])
        self.assertEqual([investment.ranking, investment.sub_component, investment.no_sql_id], [1, "1.1", need.source_key])
        self.assertTrue(investment.endorsed_by_women and investment.climate_contribution)
        self.assertEqual([investment.category_verified_by, investment.funded_by], [self.staff, None])

    def test_add_a_funded_need(self):
        need = self.add_need()
        self.assertEqual(self.add(need, funding="FNS").status_code, 400)
        self.add(need, funding="FNS", project=self.project.pk)
        need.refresh_from_db()
        self.assertEqual(
            [need.investment.project_status, need.investment.investment_status, need.investment.funded_by],
            ["FNS", Investment.SUBPROJECT, self.project])

    def test_refused_values(self):
        need = self.add_need()
        for values in ({"sector": ""}, {"sector": "0"}, {"title": " "}, {"funding": "CV"}, {"funding": ""}):
            with self.subTest(values):
                self.assertEqual(self.add(need, **values).status_code, 400)
        self.assertFalse(Investment.all_objects.exists())

    def test_already_handled(self):
        existing = _investment(self.village, self.borehole, "Forage simple", sub_component="1.1")
        need, other = self.add_need(), self.add_need("Dalot")
        self.assertContains(self.post("already", need, investment=existing.pk), "Forage simple")
        self.post("already", other, note="Fait par la mairie")
        need.refresh_from_db(), other.refresh_from_db()
        self.assertEqual([need.status, need.investment], ["already", existing])
        self.assertEqual([other.status, other.note, other.investment], ["already", "Fait par la mairie", None])
        self.assertEqual(Investment.objects.count(), 1)
        page = self.client.get(reverse("investments:new_needs"), {"state": "done"})
        self.assertContains(page, "Fait par la mairie")

    def test_need_of_another_locality_is_refused(self):
        elsewhere = _investment(self.village.parent, self.borehole, "Forage")
        self.assertEqual(self.post("already", self.add_need(), investment=elsewhere.pk).status_code, 404)

    def test_decided_once(self):
        need = self.add_need()
        self.add(need)
        self.add(need)
        self.post("already", need)
        need.refresh_from_db()
        self.assertEqual([Investment.objects.count(), need.status], [1, "created"])

    def test_undo(self):
        added, handled = self.add_need(), self.add_need("Dalot")
        self.add(added)
        self.post("already", handled)
        for need in (added, handled):
            self.post("undo", need)
            need.refresh_from_db()
            self.assertEqual([need.status, need.decided_by, need.investment], ["pending", None, None])
        self.assertFalse(Investment.all_objects.exists())

    def test_undo_is_refused_once_used(self):
        need = self.add_need()
        self.add(need)
        package = Package.objects.create(user=self.member)
        package.funded_investments.add(Investment.objects.get())
        self.post("undo", need)
        need.refresh_from_db()
        self.assertEqual([need.status, Investment.objects.count()], ["created", 1])


class PageTests(NeedsTestCase):
    page_name = "investments:new_needs"

    def test_staff_only(self):
        need = self.add_need()
        partner = _user("partner@email.com", staff=True)
        partner.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])
        for user, status in ((self.member, 404), (partner, 403)):
            self._login(user)
            self.assertEqual(self.client.get(reverse(self.page_name)).status_code, status)
            for action in ("add", "already", "undo"):
                self.assertEqual(self.post(action, need).status_code, status)
        self.client.logout()
        self.assertEqual(self.client.get(reverse(self.page_name)).status_code, 302)

    def test_what_helps_to_decide(self):
        self._login()
        same = _investment(self.village, self.borehole, "Forage au quartier Est", sub_component="1.1", ranking=2)
        _investment(self.village, self.classroom, "Besoin 1.3", sub_component="1.3", ranking=1)
        funded = _investment(
            self.village, self.classroom, "École financée", status="C", sub_component="1.3", ranking=2)
        self.add_need("Forage au quartier")
        need = self.client.get(reverse(self.page_name)).context["page_obj"].object_list[0]
        self.assertEqual([row["investment"] for row in need.neighbours], [same, funded])
        self.assertEqual([need.neighbours[0]["alike"], need.same_count], [True, 1])

    def test_filters(self):
        self._login()
        self.add_need("Forage")
        self.add_need("Dalot", sub_component="1.3")
        done = self.add_need("Pompe")
        self.post("already", done)
        for params, titles in (
            ({}, ["Forage", "Dalot"]), ({"q": "dal"}, ["Dalot"]), ({"q": "parakou"}, ["Forage", "Dalot"]),
            ({"sub-component": "1.3"}, ["Dalot"]), ({"state": "done"}, ["Pompe"]),
        ):
            with self.subTest(params):
                page = self.client.get(reverse(self.page_name), params).context["page_obj"]
                self.assertEqual([need.title for need in page.object_list], titles)

    def test_number_of_queries_does_not_follow_the_needs(self):
        self._login()
        self.add_need()
        with CaptureQueriesContext(connection) as one:
            self.client.get(reverse(self.page_name))
        for number in range(8):
            self.add_need(f"Besoin {number}")
        with CaptureQueriesContext(connection) as many:
            self.client.get(reverse(self.page_name))
        self.assertEqual(len(one), len(many))


class OtherPagesTests(NeedsTestCase):
    """A need appears elsewhere only once it is decided, and then at once."""

    def setUp(self):
        super().setUp()
        self._login()
        self.need = self.add_need("Forage du quartier Zongo")

    def seen(self):
        needs = Locality(self.village).needs()
        parent = Locality(self.village.parent.parent).needs()
        profile = self.client.get(reverse("administrativelevels:detail", args=[self.village.pk]), follow=True)
        table = self.client.post(reverse("investments:investment-total_results"))
        dashboard = self.client.get(reverse("dashboard:dashboard_summary"))
        self.assertEqual([profile.status_code, table.status_code, dashboard.status_code], [200, 200, 200])
        return {
            "village": needs["needs"], "commune": parent["needs"], "cost": parent["cost"],
            "funded": parent["funded"], "profile": "Zongo" in profile.content.decode(),
            "table": table.content,
            "review": "Zongo" in self.client.get(reverse("investments:category_review"), {"verified": "all"}).content.decode(),
        }

    def test_waiting_then_added(self):
        waiting = self.seen()
        self.assertEqual(
            [waiting["village"], waiting["commune"], waiting["cost"], waiting["profile"], waiting["review"]],
            [0, 0, 0, False, False])
        self.add(self.need, title="Forage de Zongo", sector=self.classroom.pk)
        added = self.seen()
        self.assertEqual(
            [added["village"], added["commune"], added["cost"], added["funded"], added["profile"], added["review"]],
            [1, 1, CLASSROOM_COST, 0, True, True])
        self.assertNotEqual(waiting["table"], added["table"])

    def test_funded_need_counts_as_funded(self):
        self.add(self.need, funding="FNS", project=self.project.pk)
        self.assertEqual(self.seen()["funded"], 1)

    def test_already_handled_need_counts_nowhere(self):
        self.post("already", self.need)
        self.assertEqual(self.seen()["village"], 0)

    def test_bell(self):
        page = self.client.get(reverse("investments:profile"))
        self.assertEqual(page.context["new_needs_waiting"], 1)
        self.assertContains(page, reverse("investments:new_needs"))
        self.assertContains(self.post("already", self.need), 'id="bell-badge"')
        self.assertEqual(self.client.get(reverse("investments:profile")).context["new_needs_waiting"], 0)
        self._login(self.member)
        self.assertNotContains(self.client.get(reverse("investments:profile")), reverse("investments:new_needs"))

"""investments/filters.py: one definition of the need filters, used by every page."""

from django.test import TestCase
from django.urls import reverse

from investments import filters
from investments.ajax_views import InvestmentModelViewSet
from investments.models import Investment
from investments.views import IndexListView
from usermanager.models import User


class SharedFiltersTest(TestCase):
    def test_choices_match_the_model(self):
        self.assertEqual(set(dict(filters.FUNDING_STATUSES)), set(Investment.FUNDING_FILTER_STATUSES))
        for field in filters.SUBPOPULATION_FIELDS:
            self.assertTrue(hasattr(Investment, field), field)

    def test_conditions(self):
        self.assertEqual(filters.funding_statuses(["funded_not_started", "x"]), [Investment.FUNDED_NOT_STARTED])
        self.assertEqual(str(filters.ranking_q("2")), str(filters.Q(ranking__lte=2)))
        self.assertEqual(str(filters.ranking_q("9")), str(filters.Q()))
        self.assertEqual(str(filters.subpopulation_q(["investment_status"])), str(filters.Q()))

    def test_every_page_uses_the_same_lists(self):
        self.assertEqual([sp["id"] for sp in IndexListView.SUBPOPULATIONS], list(filters.SUBPOPULATION_FIELDS))
        self.assertEqual(InvestmentModelViewSet.SUBPOPULATION_FILTER_FIELDS, filters.SUBPOPULATION_FIELDS)
        from administrativelevels import locality_priorities
        self.assertIs(locality_priorities.FUNDING_STATUSES, filters.FUNDING_STATUSES)
        self.assertIs(locality_priorities.RANKINGS, filters.RANKINGS)


class PagesUseSharedFiltersTest(TestCase):
    def setUp(self):
        user = User.objects.create_user(email="s@example.org", username="s@example.org", password="x",
                                        is_approved=True)
        self.client.force_login(user)

    def test_home_ranking_labels(self):
        priorities = self.client.get(reverse("investments:home_investments")).context["priorities"]
        self.assertEqual([p["id"] for p in priorities], [1, 2, 3])
        self.assertEqual(str(priorities[2]["name"]), "Priorités 1 à 3")  # was "All priorities" for ranks 1-3

    def test_dashboard_offers_funded_not_started(self):
        statuses = dict(self.client.get(reverse("dashboard:dashboard_summary")).context["project_statuses"])
        self.assertIn("funded_not_started", statuses)

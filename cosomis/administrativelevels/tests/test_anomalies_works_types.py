"""Anomalies de données : onglets « Autre » au type connu, priorités sans type de travaux et types de travaux du
MIS (API get-works-types simulée), enregistrement d'un nouveau type de travaux."""
from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.urls import reverse

from administrativelevels.mis_subproject_types import works_type_name
from administrativelevels.models import WorksType
from administrativelevels.tests._mis_fixtures import MIS_SETTINGS, SyncFixturesMixin
from investments.mis_works_types import NEW, OK, PDL_ONLY, SPELLING, compare_works_types

MIS_POST = 'investments.mis_works_types.requests.post'
# le profil complet et l'approbation suffisent ; le middleware de profil n'est pas l'objet de ces tests
NO_PROFILE_MIDDLEWARE = [m for m in __import__('django.conf').conf.settings.MIDDLEWARE if 'usermanager.middleware' not in m]


def mis_answer(names, status_code=200):
    response = mock.Mock(status_code=status_code)
    response.json.return_value = [{'name': name, 'subprojects_count': 3} for name in names]
    return response


@override_settings(MIDDLEWARE=NO_PROFILE_MIDDLEWARE, **MIS_SETTINGS)
class AnomaliesWorksTypesTests(SyncFixturesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user.is_anomaly_corrector = True
        self.user.save()
        self.client.force_login(self.user)

    def tab(self, key):
        response = self.client.get(reverse('investments:anomalies_tab', kwargs={'tab_key': key}))
        self.assertEqual(response.status_code, 200)
        return next(tab for tab in response.context['tabs'] if tab['key'] == key), response

    # --- onglets du PDL ---------------------------------------------------------------------------------------------
    def test_other_with_known_type_tab(self):
        other = self.sector('Autre')
        latrines = self.priority('Construction de trois blocs latrines dans le village', other)
        self.priority('Activité génératrice de revenus', other)
        tab, response = self.tab('other_known_type')
        self.assertEqual(tab['total'], 1)
        item = list(tab['page_obj'])[0]
        self.assertEqual(item.pk, latrines.pk)
        self.assertEqual(item.suggested_type, 'Latrines communautaires')
        self.assertContains(response, 'Latrines communautaires')

    def test_no_works_type_tab(self):
        sector = self.sector('Maternité', 'Santé')
        with_works = self.priority('Réhabilitation maternité', sector)
        with_works.works_type = WorksType.objects.get(name='Réhabilitation')
        with_works.save()
        missing = self.priority('Construction maternité', sector)
        tab, _ = self.tab('no_works_type')
        self.assertEqual(tab['total'], 1)
        item = list(tab['page_obj'])[0]
        self.assertEqual((item.pk, item.suggested_type), (missing.pk, 'Construction'))

    # --- onglet MIS -------------------------------------------------------------------------------------------------
    def test_compare_works_types(self):
        WorksType.objects.create(name='Ancien type du PDL')
        rows = {row['name']: row['status'] for row in compare_works_types([
            {'name': 'Construction', 'subprojects_count': 10},
            {'name': 'Rehabilitation et equipement', 'subprojects_count': 2},
            {'name': 'Installation et formation', 'subprojects_count': 1},
        ])}
        self.assertEqual(rows['Construction'], OK)
        self.assertEqual(rows['Rehabilitation et equipement'], SPELLING)
        self.assertEqual(rows['Installation et formation'], NEW)
        self.assertEqual(rows['Ancien type du PDL'], PDL_ONLY)

    def test_mis_tab_calls_the_mis_only_when_open(self):
        with mock.patch(MIS_POST, return_value=mis_answer(['Construction', 'Installation et formation'])) as post:
            self.tab('other_known_type')
            post.assert_not_called()
            tab, response = self.tab('mis_works_types')
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], 'http://mis.test/api/subprojects/get-works-types/')
        self.assertEqual(post.call_args.kwargs['json'], {'token': 'test-key'})
        statuses = {row['name']: row['status'] for row in tab['rows']}
        self.assertEqual(statuses['Installation et formation'], NEW)
        self.assertGreaterEqual(tab['total'], 1)
        self.assertContains(response, 'Installation et formation')

    def test_mis_tab_shows_mis_errors(self):
        for side_effect in (requests.ConnectionError(), mis_answer([], status_code=403)):
            with mock.patch(MIS_POST, side_effect=[side_effect] if isinstance(side_effect, Exception) else None,
                            return_value=side_effect):
                tab, _ = self.tab('mis_works_types')
            self.assertTrue(tab['error'])
            self.assertNotIn('rows', tab)

    def test_register_a_new_mis_works_type(self):
        url = reverse('investments:anomaly_mis_works_type_register')
        # tant qu'il n'est pas enregistré, le type est ramené à son premier travail
        self.assertEqual(works_type_name('Installation et formation'), 'Installation')
        with mock.patch(MIS_POST, return_value=mis_answer(['Construction', 'Installation et formation'])):
            response = self.client.post(url, {'name': 'Installation et formation'})
            self.client.post(url, {'name': 'Installation et formation'})  # deuxième clic : pas de doublon
            self.client.post(url, {'name': 'Type inventé'})
        self.assertRedirects(response, reverse('investments:anomalies_tab', kwargs={'tab_key': 'mis_works_types'}),
                             fetch_redirect_response=False)
        self.assertEqual(WorksType.objects.filter(name='Installation et formation').count(), 1)
        self.assertFalse(WorksType.objects.filter(name='Type inventé').exists())
        # le nouveau type est aussitôt reconnu par les synchronisations
        self.assertEqual(works_type_name('Installation et formation'), 'Installation et formation')

    def test_register_requires_an_anomaly_corrector(self):
        self.user.is_anomaly_corrector = False
        self.user.is_moderator = True
        self.user.save()
        with mock.patch(MIS_POST, return_value=mis_answer(['Installation et formation'])):
            response = self.client.post(reverse('investments:anomaly_mis_works_type_register'),
                                        {'name': 'Installation et formation'})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(WorksType.objects.filter(name='Installation et formation').exists())

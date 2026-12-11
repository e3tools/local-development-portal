"""sync_subprojects_from_api : rattachement des sous-projets du MIS aux priorités du PDL, création des sous-projets
sans priorité, abandon, absence de doublons et idempotence. L'API du MIS est simulée."""
import contextlib
import io

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from administrativelevels.mis_subproject_types import TYPE_SECTOR
from administrativelevels.tests._mis_fixtures import MIS_SETTINGS, SyncFixturesMixin, mis_api, mis_subproject
from administrativelevels.models import Component
from investments.models import Investment

CMS = 'CMS (Centre Médico-Social)'
FORAGE = 'Forage photovoltaïque en communauté pour l’eau potable'


@override_settings(**MIS_SETTINGS)
class SyncSubprojectsTests(SyncFixturesMixin, TestCase):
    def run_sync(self, subprojects, apply=True, project=None, status_code=200):
        with mis_api(subprojects, status_code) as post, contextlib.redirect_stdout(io.StringIO()):
            call_command('sync_subprojects_from_api', str((project or self.coso).pk), apply=apply,
                         stdout=io.StringIO(), stderr=io.StringIO())
        return post

    def imported(self, number, kit='K1', project='COSO'):
        return Investment.objects.get(imported_project_id=f'{project}.{kit}.{number}')

    def snapshot(self):
        return sorted(Investment.objects.values_list(
            'pk', 'imported_project_id', 'sector__name', 'works_type__name', 'funded_by_id', 'project_status'))

    # --- rattachement --------------------------------------------------------------------------------------------
    def test_couchdb_label_priority_takes_the_exact_mis_type(self):
        priority = self.priority('Construction CMS', self.sector('Santé', 'Santé'))

        post = self.run_sync([mis_subproject(1, CMS)])

        payload = post.call_args.kwargs['json']
        self.assertEqual(payload['project_name'], 'COSO')
        self.assertEqual(payload['token'], 'test-key')
        self.assertEqual(Investment.objects.count(), 1)
        priority.refresh_from_db()
        self.assertEqual(priority.imported_project_id, 'COSO.K1.1')
        self.assertEqual(priority.sector.name, CMS)
        self.assertEqual(priority.sector.category.name, TYPE_SECTOR[CMS])
        self.assertEqual(priority.works_type.name, 'Construction')
        self.assertEqual(priority.funded_by, self.coso)
        self.assertEqual(priority.project_status, 'P')
        self.assertEqual(priority.physical_execution_rate, 40)
        self.assertEqual(priority.estimated_cost, 25000000)
        self.assertTrue(priority.endorsed_by_women)
        self.assertEqual(priority.title, 'Construction CMS')  # le titre de la priorité du village est gardé

    def test_old_mis_type_name_still_matches(self):
        priority = self.priority('Bâtiments scolaires au primaire', self.sector('Autre'))
        self.run_sync([mis_subproject(1, 'Bâtiment scolaire primaire')])
        priority.refresh_from_db()
        self.assertEqual(priority.imported_project_id, 'COSO.K1.1')
        self.assertEqual(priority.sector.name, 'Bâtiment scolaire primaire')

    def test_similar_title_is_the_last_resort(self):
        # titre libre proche du type MIS (comparé au type, pas à l'intitulé complet du sous-projet)
        priority = self.priority('Forage photovoltaïque de la communauté de KONG', self.sector('Autre'))
        self.run_sync([mis_subproject(1, FORAGE)])
        self.assertEqual(Investment.objects.count(), 1)
        priority.refresh_from_db()
        self.assertEqual(priority.sector.name, FORAGE)

    def test_mis_works_type_list_and_fallback_on_title(self):
        self.run_sync([
            mis_subproject(1, CMS, works_type=['Construction', 'Equipement']),
            mis_subproject(2, FORAGE, works_type=None,
                           full_title_of_approved_subproject='Réhabilitation du forage de KONG'),
        ])
        self.assertEqual(self.imported(1).works_type.name, 'Construction et équipement')
        self.assertEqual(self.imported(2).works_type.name, 'Réhabilitation')

    def test_works_type_from_couchdb_kept_when_mis_has_none(self):
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        priority.works_type = self.works_type('Construction et équipement')
        priority.save()
        self.run_sync([mis_subproject(1, CMS, works_type=None)])
        priority.refresh_from_db()
        self.assertEqual(priority.works_type.name, 'Construction et équipement')

    # --- doublons ------------------------------------------------------------------------------------------------
    def test_two_subprojects_of_the_same_type_for_one_priority(self):
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))

        self.run_sync([mis_subproject(1, CMS), mis_subproject(2, CMS)])

        self.assertEqual(Investment.objects.count(), 2)
        self.assertEqual(set(Investment.objects.values_list('imported_project_id', flat=True)),
                         {'COSO.K1.1', 'COSO.K1.2'})
        priority.refresh_from_db()
        self.assertIn(priority.imported_project_id, {'COSO.K1.1', 'COSO.K1.2'})
        created = Investment.objects.exclude(pk=priority.pk).get()
        self.assertEqual(created.title, CMS)
        self.assertEqual(created.component, self.c11)
        self.assertEqual(created.administrative_level, self.village)
        self.assertEqual(list(created.came_from.all()), [self.coso])

    def test_priority_of_an_active_subproject_is_never_taken_by_another(self):
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        self.run_sync([mis_subproject(1, CMS)])

        # le sous-projet 2 arrive AVANT le 1 dans la réponse de l'API
        self.run_sync([mis_subproject(2, CMS), mis_subproject(1, CMS)])

        priority.refresh_from_db()
        self.assertEqual(priority.imported_project_id, 'COSO.K1.1')
        self.assertEqual(Investment.objects.count(), 2)
        self.assertNotEqual(self.imported(2).pk, priority.pk)

    def test_second_run_changes_nothing(self):
        self.priority('Construction CMS', self.sector('Santé', 'Santé'))
        self.priority('Réalisation Forage photovoltaïque AEP', self.sector('Eau', 'Eau'), village=self.village2)
        subprojects = [
            mis_subproject(1, CMS), mis_subproject(2, CMS), mis_subproject(3, FORAGE, village='DAPAONG'),
            mis_subproject(4, 'Latrines communautaires'),
        ]
        self.run_sync(subprojects)
        first = self.snapshot()
        self.assertEqual(len(first), 4)

        self.run_sync(subprojects)

        self.assertEqual(self.snapshot(), first)

    def test_priority_funded_by_another_project_is_not_taken(self):
        other = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        other.funded_by = self.fa_coso
        other.save()
        self.run_sync([mis_subproject(1, CMS)])
        other.refresh_from_db()
        self.assertIsNone(other.imported_project_id)
        self.assertEqual(Investment.objects.count(), 2)

    def test_subprojects_of_other_projects_and_unknown_villages_are_skipped(self):
        self.run_sync([
            mis_subproject(1, CMS, projects=[{'name': 'FA-COSO'}]),
            mis_subproject(2, CMS, village='VILLAGE INCONNU'),
        ])
        self.assertEqual(Investment.objects.count(), 0)

    def test_linked_priority_found_even_in_another_component(self):
        # la synchro des priorités a rangé la priorité financée dans une autre sous-composante
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        self.run_sync([mis_subproject(1, CMS)])
        other_component = Component.objects.create(project=self.coso, name='Sous-composante 1.3', short_name='1.3')
        Investment.objects.filter(pk=priority.pk).update(component=other_component)

        self.run_sync([mis_subproject(1, CMS)])

        self.assertEqual(list(Investment.objects.values_list('pk', flat=True)), [priority.pk])
        priority.refresh_from_db()
        self.assertEqual(priority.component, self.c11)  # la composante du MIS l'emporte

    def test_priority_funded_by_another_project_is_not_a_phantom(self):
        # priorité identifiée dans COSO, financée par FA-COSO
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        priority.funded_by = self.fa_coso
        priority.imported_project_id = 'FA-COSO.K9.1'
        priority.project_status = 'P'
        priority.save()
        self.run_sync([mis_subproject(2, FORAGE)])
        self.assertTrue(Investment.objects.filter(pk=priority.pk, imported_project_id='FA-COSO.K9.1').exists())

    def test_duplicate_mis_id_keeps_the_oldest_priority(self):
        sector = self.sector(CMS, 'Santé')
        oldest = self.priority('Construction CMS', sector, imported_project_id='COSO.K1.1')
        self.priority('Construction CMS', sector, imported_project_id='COSO.K1.1', description='créée par erreur')

        self.run_sync([mis_subproject(1, CMS)])

        self.assertEqual(list(Investment.objects.values_list('pk', flat=True)), [oldest.pk])
        oldest.refresh_from_db()
        self.assertEqual((oldest.funded_by, oldest.physical_execution_rate), (self.coso, 40))  # mise à jour

    # --- abandon / erreurs / simulation --------------------------------------------------------------------------
    def test_deleted_subproject_unfunds_its_priority(self):
        priority = self.priority('Construction CMS', self.sector(CMS, 'Santé'))
        self.run_sync([mis_subproject(1, CMS), mis_subproject(2, FORAGE)])

        self.run_sync([mis_subproject(1, CMS, infrastructure_deleted=True), mis_subproject(2, FORAGE)])

        priority.refresh_from_db()
        self.assertIsNone(priority.funded_by)
        self.assertIsNone(priority.imported_project_id)
        self.assertEqual(priority.project_status, 'N')
        self.assertEqual(priority.physical_execution_rate, 0)
        self.assertTrue(priority.abandoned_in_the_meantime)
        self.assertEqual(priority.abandonment_history[0]['imported_project_id'], 'COSO.K1.1')
        self.assertEqual(priority.abandonment_history[0]['physical_execution_rate'], 40)

    def test_subproject_missing_from_api_is_removed_as_phantom(self):
        self.run_sync([mis_subproject(1, CMS), mis_subproject(2, FORAGE)])
        self.run_sync([mis_subproject(2, FORAGE)])
        self.assertEqual(list(Investment.objects.values_list('imported_project_id', flat=True)), ['COSO.K1.2'])

    def test_api_error_changes_nothing(self):
        self.run_sync([mis_subproject(1, CMS)])
        before = self.snapshot()
        with self.assertRaises(CommandError):
            self.run_sync([], status_code=500)
        with self.assertRaises(CommandError):
            self.run_sync([])  # réponse vide : surtout ne pas tout supprimer comme « fantômes »
        self.assertEqual(self.snapshot(), before)

    def test_without_apply_nothing_is_written(self):
        priority = self.priority('Construction CMS', self.sector('Santé', 'Santé'))
        self.run_sync([mis_subproject(1, CMS), mis_subproject(2, CMS)], apply=False)
        self.assertEqual(Investment.objects.count(), 1)
        priority.refresh_from_db()
        self.assertIsNone(priority.imported_project_id)
        self.assertEqual(priority.sector.name, 'Santé')

    # --- outils --------------------------------------------------------------------------------------------------
    def works_type(self, name):
        from administrativelevels.models import WorksType
        return WorksType.objects.get_or_create(name=name)[0]

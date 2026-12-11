"""2_syncpriorities : type d'ouvrage (Sector aligné sur le MIS) et type de travaux des priorités CouchDB de COSO,
FA-COSO, PURS et FA2-COSO ; pas de doublon à la relecture ; une priorité financée garde le type de son
sous-projet MIS. CouchDB est simulée."""
import contextlib
import io
from importlib import import_module
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from administrativelevels.mis_subproject_types import TYPE_SECTOR
from administrativelevels.models import Component, WorksType
from administrativelevels.tests._mis_fixtures import FakeCouch, SyncFixturesMixin, couch_task
from investments.models import Investment

sync_module = import_module('administrativelevels.management.commands.2_syncpriorities')

COSO_TASK = ("Soutenir la communauté dans la sélection des priorités par sous-composante (1.1, 1.2 et 1.3) à soumettre "
             "à la discussion du CCD lors de la réunion cantonale d'arbitrage")
PURS_TASK = "Soutenir la communauté dans la sélection des priorités par composante (1, 2 et 3) à soumettre à la discussion du CCD."
MEETING_TASK = "Présenter les activités de la journée"
CMS = 'CMS (Centre Médico-Social)'
CEG = 'Bâtiment scolaire au CEG'
ELECTRICITY = 'Extension réseau électrique en communauté (Basse tension)'


def coso_document(priorities, project='COSO', village_id='village-1', **extra):
    return couch_task(COSO_TASK, project, village_id, [{'sousComposante11': {'prioritesDuVillage': priorities}}], **extra)


def fa2_document(priorities, village_id='village-1', **extra):
    return couch_task(sync_module.FA2_PRIORITIES_TASK_NAME, 'FA2-COSO', village_id,
                      [{'listePriorites': {'prioritesDuVillage': priorities}}], phase='MOBILISATION COMMUNAUTAIRE',
                      **extra)


def fa2_needs_document(needs, task_name=None, village_id='village-1'):
    return couch_task(task_name or sync_module.FA2_NEEDS_TASK_NAMES[0], 'FA2-COSO', village_id,
                      [{'groupeDesJeunes': {'besoinsPrioritairesDuGroupe': needs}}], phase='MOBILISATION COMMUNAUTAIRE')


class SyncPrioritiesTypesTests(SyncFixturesMixin, TestCase):
    def run_sync(self, documents, apply=True, ignore_sync_date=False):
        with mock.patch.object(sync_module, 'NoSQLClient', return_value=FakeCouch(documents)), \
                mock.patch.object(sync_module.time, 'sleep'), contextlib.redirect_stdout(io.StringIO()):
            call_command('2_syncpriorities', apply=apply, ignore_sync_date=ignore_sync_date,
                         validated=['true', 'none'], stdout=io.StringIO(), stderr=io.StringIO())

    def snapshot(self):
        return sorted(Investment.objects.values_list(
            'pk', 'title', 'sector__name', 'works_type__name', 'component_id', 'ranking', 'estimated_cost'))

    # --- COSO / FA-COSO / PURS -----------------------------------------------------------------------------------
    def test_coso_label_gets_the_mis_type_and_works_type(self):
        self.run_sync([
            coso_document([
                {'priorite': 'Construction CMS', 'coutEstime': 30000000, 'nombreEstimeDeBeneficiaires': 1200,
                 'proposePar': {'groupeDesFemmes': 'Oui'}},
                {'priorite': 'Réhabilitation/équipement terrain foot', 'coutEstime': 5000000},
            ]),
            couch_task(MEETING_TASK, 'COSO', 'village-1', [{'dateDeLaReunion': '15/11/2026'}]),
        ])

        cms = Investment.objects.get(title='Construction CMS')
        self.assertEqual(cms.sector.name, CMS)
        self.assertEqual(cms.sector.category.name, TYPE_SECTOR[CMS])
        self.assertEqual(cms.works_type.name, 'Construction')
        self.assertEqual(cms.component, self.c11)
        self.assertEqual(list(cms.came_from.all()), [self.coso])
        self.assertEqual((cms.ranking, cms.estimated_cost, cms.beneficiaries), (1, 30000000, 1200))
        self.assertTrue(cms.endorsed_by_women)
        self.assertEqual(str(cms.start_date)[:10], '2026-11-15')
        foot = Investment.objects.get(title='Réhabilitation/équipement terrain foot')
        self.assertEqual(foot.sector.name, 'Terrain de jeux')
        self.assertEqual(foot.works_type.name, 'Réhabilitation et équipement')

    def test_the_same_label_in_several_projects_shares_one_sector(self):
        self.run_sync([
            coso_document([{'priorite': 'Construction CMS'}]),
            coso_document([{'priorite': 'Construction CMS'}], project='FA-COSO', village_id='village-2'),
        ])
        sectors = set(Investment.objects.values_list('sector__name', flat=True))
        self.assertEqual(sectors, {CMS})

    def test_purs_component(self):
        self.run_sync([couch_task(PURS_TASK, 'PURS', 'village-1', [
            {'Composante1': {'prioritesDuVillage': [{'priorite': 'Construction Bâtiment scolaire EPP'}]}},
        ])])
        investment = Investment.objects.get()
        self.assertEqual(investment.sector.name, 'Bâtiment scolaire primaire')
        self.assertEqual(investment.component.project, self.purs)
        self.assertEqual(investment.component.name, 'Composante 1')
        self.assertEqual(investment.works_type.name, 'Construction')

    # --- FA2-COSO -------------------------------------------------------------------------------------------------
    def test_fa2_priorities_with_works_types(self):
        self.run_sync([
            fa2_document([
                {'priorite': CEG, 'TypeDeTravaux': ['Construction', 'Equipement'], 'coutEstime2': '40000000'},
                {'priorite': ELECTRICITY, 'TypeDeTravaux': [], 'coutEstime2': 18750000,
                 'IntituleDuSousprojet ': "Extension du courant électrique dans le village de Kong"},
                {'priorite': 'Autre', 'IntituleDuSousprojet': 'Construction de trois blocs latrines au marché'},
            ]),
            # le type de travaux du besoin des groupes complète la priorité qui n'en a pas
            fa2_needs_document([{'besoinSelectionne': ELECTRICITY, 'TypeDeTravaux': 'Installation'}],
                               task_name=sync_module.FA2_NEEDS_TASK_NAMES[1]),
        ])

        component = Component.objects.get(project=self.fa2_coso)
        self.assertEqual(component.name, 'Composante 1')
        ceg = Investment.objects.get(title=CEG)
        self.assertEqual((ceg.sector.name, ceg.works_type.name), (CEG, 'Construction et équipement'))
        self.assertEqual(ceg.estimated_cost, 40000000)
        self.assertEqual(list(ceg.came_from.all()), [self.fa2_coso])
        electricity = Investment.objects.get(title=ELECTRICITY)
        self.assertEqual((electricity.sector.name, electricity.works_type.name), (ELECTRICITY, 'Installation'))
        self.assertEqual(electricity.description, "Extension du courant électrique dans le village de Kong")
        other = Investment.objects.get(title='Construction de trois blocs latrines au marché')
        self.assertEqual(other.sector.name, 'Autre')  # reste « Autre » : onglet des anomalies
        self.assertEqual(other.works_type.name, 'Construction')
        self.assertEqual(set(Investment.objects.values_list('component', flat=True)), {component.pk})

    def test_fa2_new_works_type_is_kept_when_known(self):
        WorksType.objects.create(name='Réhabilitation et formation')
        self.run_sync([fa2_document([{'priorite': CEG, 'TypeDeTravaux': 'Réhabilitation et formation'}])])
        self.assertEqual(Investment.objects.get().works_type.name, 'Réhabilitation et formation')

    # --- relectures / priorités financées -------------------------------------------------------------------------
    def test_second_run_creates_no_duplicate(self):
        documents = [
            coso_document([{'priorite': 'Construction CMS'}, {'priorite': 'Autre', 'siAutreVeuillezDecrire': 'Moulin'},
                           {'priorite': 'Autre', 'siAutreVeuillezDecrire': 'Séchoir'}]),
            fa2_document([{'priorite': CEG, 'TypeDeTravaux': 'Construction'}]),
        ]
        self.run_sync(documents)
        first = self.snapshot()
        self.assertEqual(len(first), 4)

        self.run_sync(documents)
        self.assertEqual(self.snapshot(), first)
        self.run_sync(documents, ignore_sync_date=True)
        self.assertEqual(self.snapshot(), first)

    def test_funded_priority_keeps_the_type_of_its_subproject(self):
        self.run_sync([coso_document([{'priorite': 'Construction CMS'}])])
        funded = Investment.objects.get()
        funded.sector = self.sector('Maternité', 'Santé')
        funded.works_type = WorksType.objects.get(name='Construction et équipement')
        funded.imported_project_id = 'COSO.K1.1'
        funded.funded_by = self.coso
        funded.component = Component.objects.create(project=self.coso, name='Sous-composante 1.3', short_name='1.3')
        funded.save()

        self.run_sync([coso_document([{'priorite': 'Construction CMS', 'coutEstime': 1}])], ignore_sync_date=True)

        funded.refresh_from_db()
        self.assertEqual((funded.sector.name, funded.works_type.name), ('Maternité', 'Construction et équipement'))
        self.assertEqual(funded.component.short_name, '1.3')  # composante du sous-projet MIS gardée
        self.assertEqual(funded.estimated_cost, 1)  # le reste du formulaire est bien relu
        self.assertEqual(Investment.objects.count(), 1)

    # --- rapprochement : même type d'ouvrage, lignes séparées ------------------------------------------------------
    def test_close_title_of_another_type_is_a_new_priority(self):
        self.run_sync([coso_document([{'priorite': 'Réalisation Forage photovoltaïque AEP'},
                                      {'priorite': 'Construction CMS'}])])
        aep = Investment.objects.get(title='Réalisation Forage photovoltaïque AEP')
        cms = Investment.objects.get(title='Construction CMS')

        # nouvelle version du formulaire : intitulés proches (93 et 87) mais d'un autre type d'ouvrage
        self.run_sync([coso_document([{'priorite': 'Réalisation Forage photovoltaïque Agri'},
                                      {'priorite': 'Construction USP'}])], ignore_sync_date=True)

        aep.refresh_from_db(), cms.refresh_from_db()
        self.assertEqual((aep.title, cms.title), ('Réalisation Forage photovoltaïque AEP', 'Construction CMS'))
        self.assertEqual(Investment.objects.count(), 4)

    def test_spelling_variant_is_the_same_priority(self):
        self.run_sync([coso_document([{'priorite': 'Extention réseau électrique'}])])
        priority = Investment.objects.get()
        self.run_sync([coso_document([{'priorite': 'Extension réseau électrique'}])], ignore_sync_date=True)
        self.assertEqual(list(Investment.objects.values_list('pk', 'title')),
                         [(priority.pk, 'Extension réseau électrique')])

    def test_close_title_of_the_same_type_is_the_same_priority(self):
        self.run_sync([coso_document([{'priorite': 'Construction magasin de stockage'}])])
        priority = Investment.objects.get()
        Investment.objects.filter(pk=priority.pk).update(title="Construction d'un magasin de stockage")
        self.run_sync([coso_document([{'priorite': 'Construction magasin de stockage'}])], ignore_sync_date=True)
        self.assertEqual(list(Investment.objects.values_list('pk', flat=True)), [priority.pk])

    def test_lines_of_a_form_stay_separate_but_identical_repeats_are_one(self):
        document = couch_task(COSO_TASK, 'COSO', 'village-1', [{
            'sousComposante11': {'prioritesDuVillage': [
                {'priorite': 'Autre'},
                {'priorite': 'Construction Bâtiment scolaire EPP', 'siAutreVeuillezDecrire': 'Ecole'},
                {'priorite': 'Construction Bâtiment scolaire EPP', 'siAutreVeuillezDecrire': 'Ecole'},
            ]},
            'sousComposante13': {'prioritesDuVillage': [{'priorite': 'Autre'}]},
            'sousComposante12b': {'principauxbesoinsSociauxEconomiques': [
                {'besoin': 'Financement des AGR'}, {'besoin': 'Financement des AGR'}]},
        }])
        self.run_sync([document])
        first = self.snapshot()
        titles = sorted(row[1] for row in first)
        # « Autre » de la 1.1 et de la 1.3 : deux priorités ; lignes répétées à l'identique : une seule
        self.assertEqual(titles, ['Autre', 'Autre', 'Construction Bâtiment scolaire EPP', 'Financement des AGR'])
        components = Investment.objects.filter(title='Autre').values_list('component__short_name', flat=True)
        self.assertEqual(sorted(components), ['1.1', '1.3'])

        self.run_sync([document])
        self.assertEqual(self.snapshot(), first)
        self.run_sync([document], ignore_sync_date=True)
        self.assertEqual(self.snapshot(), first)

    def test_duplicate_cleanup_keeps_the_oldest(self):
        sector = self.sector(CMS, 'Santé')
        oldest = self.priority('Construction CMS', sector, description='CMS du village')
        self.priority('Construction CMS', sector, description='CMS du village')
        self.priority('Construction CMS', sector, description='CMS du village')
        other = self.priority('Construction CMS', sector, description='Autre description')

        self.run_sync([])

        self.assertEqual(sorted(Investment.objects.values_list('pk', flat=True)), sorted([oldest.pk, other.pk]))

    def test_unknown_project_or_village_is_skipped(self):
        self.run_sync([
            coso_document([{'priorite': 'Construction CMS'}], project='PROJET INCONNU'),
            coso_document([{'priorite': 'Construction CMS'}], village_id='village-inconnu'),
        ])
        self.assertEqual(Investment.objects.count(), 0)

    def test_without_apply_nothing_is_written(self):
        self.run_sync([coso_document([{'priorite': 'Construction CMS'}])], apply=False)
        self.assertEqual(Investment.objects.count(), 0)

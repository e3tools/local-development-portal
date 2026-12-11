"""Référentiel des types d'ouvrage du MIS (Sector du PDL) et des types de travaux : correspondances des libellés
CouchDB, anciens noms, équipements de marché, déduction du type de travaux, suggestions."""
from importlib import import_module

from django.test import SimpleTestCase

from administrativelevels.management.commands import TYPE_OF_STRUCTURES_TO_PRIORITY_CATEGORY
from administrativelevels.management.commands._subproject_matching import LABELS_BY_TYPE
from administrativelevels.mis_subproject_types import (
    MIS_OLD_TYPE_NAMES, MIS_SECTORS, PRIORITY_LABEL_TO_TYPE, PRIORITY_LABEL_CATEGORY, TYPE_SECTOR, category_for_label,
    mis_category_name, mis_type_name, normalize, suggest_type_for_text, type_for_market_item,
    type_for_priority_label, works_type_from_label, works_type_name,
)
from administrativelevels.mis_subproject_types_data import MIS_SUBPROJECT_TYPES

collect_needs_works_types = import_module(
    'administrativelevels.management.commands.2_syncpriorities').collect_needs_works_types


class ReferentialDataTests(SimpleTestCase):
    def test_reference_has_179_unique_types_with_a_sector(self):
        names = [name for name, _, _ in MIS_SUBPROJECT_TYPES]
        self.assertEqual(len(names), 179)
        self.assertEqual(len(set(normalize(n) for n in names)), 179)
        self.assertTrue(all(TYPE_SECTOR[name] for name in names))

    def test_every_mapping_points_to_a_reference_type(self):
        for label, type_name in PRIORITY_LABEL_TO_TYPE.items():
            with self.subTest(label=label):
                self.assertIn(type_name, TYPE_SECTOR)
        for old, type_name in MIS_OLD_TYPE_NAMES.items():
            with self.subTest(old=old):
                self.assertIn(type_name, TYPE_SECTOR)

    def test_labels_without_type_are_not_also_mapped(self):
        self.assertFalse(set(map(normalize, PRIORITY_LABEL_CATEGORY)) & set(map(normalize, PRIORITY_LABEL_TO_TYPE)))

    def test_every_old_structure_mapping_reaches_labels_by_type(self):
        # chaque type MIS (nouveau ou ancien nom) de l'ancienne table retrouve son libellé CouchDB
        for type_name, label in TYPE_OF_STRUCTURES_TO_PRIORITY_CATEGORY.items():
            canonical = mis_type_name(type_name)
            if canonical:
                with self.subTest(type_name=type_name):
                    self.assertIn(normalize(label), LABELS_BY_TYPE[canonical])


class PriorityLabelTests(SimpleTestCase):
    def test_couchdb_labels(self):
        cases = {
            'Construction CMS': 'CMS (Centre Médico-Social)',
            'Construction Bâtiment scolaire EPP': 'Bâtiment scolaire primaire',
            'Réalisation Forage photovoltaïque AEP': 'Forage photovoltaïque en communauté pour l’eau potable',
            'Extention réseau électrique': 'Extension réseau électrique en communauté (Basse tension)',
            'Appui groupements maraichers': 'Appui aux groupements maraîchers',
            'Mise en place d’une maison de justice': 'Maison de justice',
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(type_for_priority_label(label), expected)

    def test_new_and_old_mis_names(self):
        self.assertEqual(type_for_priority_label('Bâtiment scolaire au CEG'), 'Bâtiment scolaire au CEG')
        self.assertEqual(type_for_priority_label('Bâtiments scolaires au primaire'), 'Bâtiment scolaire primaire')
        self.assertEqual(type_for_priority_label('Latrine Communautaire'), 'Latrines communautaires')
        # accents, casse et apostrophes ne comptent pas
        self.assertEqual(type_for_priority_label("forage photovoltaique en communaute pour l'eau potable"),
                         'Forage photovoltaïque en communauté pour l’eau potable')

    def test_labels_without_type(self):
        for label in ('Autre', 'Besoin socio-économique', 'Formation des enseignants', ''):
            with self.subTest(label=label):
                self.assertIsNone(type_for_priority_label(label))
        self.assertEqual(category_for_label('Formation des enseignants'), 'Education')
        self.assertEqual(category_for_label('Libellé inconnu', 'Eau'), 'Hydraulique')

    def test_category_renames(self):
        self.assertEqual(mis_category_name('Eau'), 'Hydraulique')
        self.assertEqual(mis_category_name('Pistes'), 'Piste')
        self.assertEqual(mis_category_name('Developpement–a–la–Base'), 'Action–sociale')
        self.assertEqual(mis_category_name('Appui Economique'), 'Appui–economique')
        self.assertEqual(mis_category_name('Marché et commerce'), 'Commerce')
        self.assertEqual(mis_category_name('Gouvernance'), 'Gouvernance')
        self.assertEqual(mis_category_name(None), 'Autre')
        for sector in MIS_SECTORS:
            self.assertEqual(mis_category_name(sector), sector)


class MarketItemTests(SimpleTestCase):
    def test_free_text_market_items(self):
        cases = {
            'Hangars': 'Hangars de marché (type cantonal)',
            'Hangar de gare routière': 'Hangars de gare routière',
            'WC public': 'Bloc de latrines du marché',
            'Des sanitaires': 'Bloc de latrines du marché',
            'Électrification du marché': 'Extension réseau électrique au marché (Basse tension)',
            'Éclairage public': 'Électrification hors réseau avec lampadaires solaires au marché',
            'Réalisation d’un forage pour eau de boisson': 'Forage photovoltaïque au marché',
            'Construction des apatams améliorés': 'Hangars de marché (type cantonal)',
            'Construction des magasins': 'Magasin de stockage du marché (75 tonnes)',
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(type_for_market_item(label), expected)

    def test_caniveaux_is_not_water(self):
        # « caniv-eau-x » ne doit pas être pris pour de l'eau
        self.assertEqual(type_for_market_item('Construction des caniveaux'), 'Caniveaux dans le marché')

    def test_unknown_market_item(self):
        self.assertIsNone(type_for_market_item('Chambre froide'))


class WorksTypeTests(SimpleTestCase):
    def test_entered_values(self):
        cases = [
            ('Construction et équipement', 'Construction et équipement'),
            (['Installation'], 'Installation'),
            (['Construction', 'Equipement'], 'Construction et équipement'),
            ('Contruction + Equipement', 'Construction et équipement'),
            ('Réhabilitation + Equipement', 'Réhabilitation et équipement'),
            ('equipement', 'Equipement'),
            ([], None), (None, None), ('', None), ('Inconnu', None),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(works_type_name(value), expected)

    def test_from_label_start(self):
        cases = {
            'Construction CMS': 'Construction',
            'Réhabilitation/équipement terrain foot': 'Réhabilitation et équipement',
            'Aménagement/équipement terrain de foot': 'Aménagement',
            'Extention réseau électrique': 'Installation',
            'Electrification avec Panneaux solaires': 'Installation',
            "Réalisation d'un pont reliant le village": 'Construction',
            'Réhabiliter des barrages et retenu d’eau': 'Réhabilitation',
            "Construction et équipement d'un CMS": 'Construction et équipement',
            'Equipement CMS': 'Equipement',
            # les nouveaux noms de types MIS ne commencent plus par le travail
            'Bâtiment scolaire au CEG': None,
            'Appui groupements maraichers': None,
            None: None,
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(works_type_from_label(label), expected)

    def test_needs_works_types_most_frequent_wins(self):
        needs = [{
            'administrative_level_id': 'village-1', 'project_name': 'FA2-COSO',
            'form_response': [
                {'groupeDesFemmes': {'besoinsPrioritairesDuGroupe': [
                    {'besoinSelectionne': 'Centre communautaire', 'TypeDeTravaux': 'Construction et équipement'},
                    {'besoinSelectionne': 'USP (Unité de soins périphériques)', 'TypeDeTravaux': None},
                ]}},
                {'groupeDesJeunes': {'besoinsPrioritairesDuGroupe': [
                    {'besoinSelectionne': 'Centre communautaire', 'TypeDeTravaux': 'Construction et équipement'},
                    {'besoinSelectionne': 'Centre communautaire', 'TypeDeTravaux': 'Construction'},
                ]}},
                None, 'texte',
            ],
        }]
        result = collect_needs_works_types(needs)
        self.assertEqual(result, {('village-1', 'FA2-COSO'): {
            normalize('Centre communautaire'): 'Construction et équipement'}})


class SuggestionTests(SimpleTestCase):
    def test_free_titles(self):
        cases = {
            'Construction de trois blocs latrines dans le village': 'Latrines communautaires',
            "Aménagement d'un terrain de football": 'Terrain de jeux',
            'Maternité': 'Maternité',
            'Dépotoir': 'Décharge intermédiaire en communauté (dépotoir)',
            "Installation d'une plateforme multifonctionnelle solaire": 'Plateforme multifonctionnelle',
            'Construction de deux salles de classe': 'Bâtiment scolaire primaire',
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(suggest_type_for_text(text), expected)

    def test_description_used_when_title_says_nothing(self):
        self.assertEqual(suggest_type_for_text('Autre', 'Réalisation d’un forage pour eau potable'),
                         'Forage photovoltaïque en communauté pour l’eau potable')
        self.assertIsNone(suggest_type_for_text('Autre', None))

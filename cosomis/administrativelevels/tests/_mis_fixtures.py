"""Données et doublures partagées par les tests des synchronisations (priorités CouchDB, sous-projets MIS) et de
l'alignement sur le référentiel des types d'ouvrage du MIS. Le module commence par `_` : pas de tests ici."""
import copy
from unittest import mock

from administrativelevels.management.commands.priorities_sync_helpers import clear_caches
from administrativelevels.models import AdministrativeLevel, Category, Component, Project, Sector
from investments.models import Investment
from usermanager.models import User
from usermanager.testing import COMPLETE_PROFILE

MIS_SETTINGS = {'MIS_URL': 'http://mis.test', 'MIS_API_KEY': 'test-key'}


class SyncFixturesMixin:
    """Hiérarchie Région > Préfecture > Commune > Canton > 2 villages, les projets COSO / FA-COSO / FA2-COSO / PURS
    et la composante 1.1 de COSO."""

    def setUp(self):
        super().setUp()
        clear_caches()
        self.user = User.objects.create_user(
            username='owner@example.com', email='owner@example.com', password='x', is_approved=True,
            **COMPLETE_PROFILE,
        )
        self.region = AdministrativeLevel.objects.create(name='SAVANES', type=AdministrativeLevel.REGION)
        self.prefecture = AdministrativeLevel.objects.create(
            name='TONE', type=AdministrativeLevel.PREFECTURE, parent=self.region)
        self.commune = AdministrativeLevel.objects.create(
            name='TONE 1', type=AdministrativeLevel.COMMUNE, parent=self.prefecture)
        self.canton = AdministrativeLevel.objects.create(
            name='NANERGOU', type=AdministrativeLevel.CANTON, parent=self.commune, no_sql_db_id='canton-1')
        self.village = AdministrativeLevel.objects.create(
            name='KONG', type=AdministrativeLevel.VILLAGE, parent=self.canton, no_sql_db_id='village-1')
        self.village2 = AdministrativeLevel.objects.create(
            name='DAPAONG', type=AdministrativeLevel.VILLAGE, parent=self.canton, no_sql_db_id='village-2')
        self.coso = Project.objects.create(name='COSO', owner=self.user)
        self.fa_coso = Project.objects.create(name='FA-COSO', owner=self.user)
        self.fa2_coso = Project.objects.create(name='FA2-COSO', owner=self.user)
        self.purs = Project.objects.create(name='PURS', owner=self.user)
        composante1 = Component.objects.create(project=self.coso, name='Composante 1', short_name='1')
        self.c11 = Component.objects.create(
            project=self.coso, name='Sous-composante 1.1', short_name='1.1', parent=composante1)

    # --- données PDL ------------------------------------------------------------------------------------------------
    def sector(self, name, category='Autre'):
        category_obj = Category.objects.get_or_create(name=category)[0]
        return Sector.objects.get_or_create(name=name, defaults={'category': category_obj})[0]

    def priority(self, title, sector, village=None, project=None, component='c11', **fields):
        investment = Investment.objects.create(
            title=title, sector=sector, administrative_level=village or self.village,
            component=self.c11 if component == 'c11' else component,
            investment_status=Investment.PRIORITY, project_status=Investment.NOT_FUNDED,
            duration=0, delays_consumed=0, physical_execution_rate=0, financial_implementation_rate=0,
            no_sql_id='', **fields,
        )
        investment.came_from.add(project or self.coso)
        return investment


# --- API MIS ---------------------------------------------------------------------------------------------------------
def mis_subproject(number, type_of_subproject, village='KONG', project='COSO', kit='K1', **overrides):
    """Un sous-projet tel que le renvoie get-subprojects-simple-by-user."""
    data = {
        'projects': [{'name': project}],
        'joint_subproject_number': kit,
        'number': number,
        'priority': None,
        'type_of_subproject': type_of_subproject,
        'works_type': 'Construction',
        'subproject_sector': None,
        'component': {'name': 'COMPOSANTE 1.1'},
        'location_subproject_realized': {'name': village, 'parent': {'name': 'NANERGOU', 'parent': {'name': 'TONE 1'}}},
        'infrastructure_deleted': False,
        'full_title_of_approved_subproject': f'Sous-projet {number}',
        'longitude': 0.2,
        'latitude': 10.8,
        'current_status_of_the_site': 'En cours',
        'estimated_cost': 25000000,
        'current_level_of_physical_realization_of_the_work_percent': 40,
        'women_s_group': True,
        'youth_group': False,
        'breeders_farmers_group': False,
        'ethnic_minority_group': False,
        'refugee_and_internally_displaced_persons_group': False,
        'updated_date': '2026-12-01T10:00:00Z',
    }
    data.update(overrides)
    return data


def mis_api(subprojects, status_code=200):
    """Doublure de requests.post pour l'API des sous-projets : une seule page."""
    response = mock.Mock(status_code=status_code, text='erreur')
    response.json.return_value = {'count': len(subprojects), 'next': None, 'results': copy.deepcopy(subprojects)}
    return mock.patch(
        'administrativelevels.management.commands.sync_subprojects_from_api.requests.post', return_value=response)


# --- CouchDB ---------------------------------------------------------------------------------------------------------
class FakeCouch:
    """Une base de facilitateur valide contenant `documents` (tâches)."""

    def __init__(self, documents):
        self.documents = documents

    def list_all_databases(self, prefix=None):
        return ['facilitator_1']

    def get_db(self, name):
        return self

    def get_query_result(self, selector, fields=None, **kwargs):
        if selector == {'type': 'facilitator'}:
            return [{'develop_mode': False, 'training_mode': False}]
        return [copy.deepcopy(document) for document in self.documents]


def couch_task(name, project, village_id, form_response, phase='PLANIFICATION', **extra):
    document = {
        'type': 'task', 'name': name, 'project_name': project, 'phase_name': phase,
        'administrative_level_id': village_id, 'form_response': form_response,
        'last_updated': '2026-12-01 10:00:00',
    }
    document.update(extra)
    return document

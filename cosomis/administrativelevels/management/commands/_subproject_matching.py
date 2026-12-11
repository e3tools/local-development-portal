"""Rapprochement des sous-projets du MIS avec les priorités du PDL (sync_subprojects_from_api).

Un sous-projet MIS porte un type d'ouvrage (SubprojectType = Sector du PDL). Il est rattaché, dans son village et
sa composante, à :
  1. la priorité qui porte déjà son identifiant MIS ;
  2. sinon une priorité du même type d'ouvrage : même Sector, ou libellé CouchDB qui correspond à ce type
     (« Construction Bâtiment scolaire EPP » pour « Bâtiment scolaire préscolaire »), ou libellé choisi dans le MIS
     (`priority.priorite`) ;
  3. sinon une priorité au titre proche (token_set_ratio >= 60, comme avant).
Une priorité déjà prise par un autre sous-projet (pendant l'exécution, ou par un identifiant MIS encore actif)
n'est jamais reprise : c'est ce qui évite qu'un sous-projet en écrase un autre puis soit recréé en doublon.

Le module commence par `_` : Django ne le prend pas pour une commande.
"""
from dataclasses import dataclass, field

from django.db.models import Q
from fuzzywuzzy import fuzz

from administrativelevels.management.commands import TYPE_OF_STRUCTURES_TO_PRIORITY_CATEGORY
from administrativelevels.management.commands.priorities_sync_helpers import (
    AdministrativeLevelIndex, find_or_create_group_investment,
)
from administrativelevels.mis_subproject_types import (
    MIS_OLD_TYPE_NAMES, PRIORITY_LABEL_TO_TYPE, label_works_type, mis_type_name, normalize,
    sector_for_priority_label, sector_for_subproject, works_type_for,
)
from administrativelevels.models import AdministrativeLevel, Component
from administrativelevels.utils.functions import normalize_text, safe_float, safe_value
from cosomis.constants import IGNORES, IGNORES_SPECIALS_CASE, STRUCTURE_COMPLETED_STATUS
from investments.models import Investment

SIMILARITY_THRESHOLD = 60


def _build_labels_by_type():
    """type MIS -> libellés normalisés des priorités CouchDB (et noms de type) qu'il peut réaliser."""
    labels = {}

    def add(type_name, label):
        canonical = mis_type_name(type_name)
        if canonical and label:
            labels.setdefault(canonical, set()).add(normalize(label))

    for label, type_name in PRIORITY_LABEL_TO_TYPE.items():
        add(type_name, label)
    for type_name, label in TYPE_OF_STRUCTURES_TO_PRIORITY_CATEGORY.items():
        add(type_name, label)
    for old_name, type_name in MIS_OLD_TYPE_NAMES.items():
        add(type_name, old_name)
    return labels


LABELS_BY_TYPE = _build_labels_by_type()

_adm_index = None


def reset_group_index():
    global _adm_index
    _adm_index = None


def _group_index():
    global _adm_index
    if _adm_index is None:
        _adm_index = AdministrativeLevelIndex()
    return _adm_index


@dataclass
class SubprojectContext:
    subproject: dict
    investment_id: str
    title: str
    title_key: str
    component: object
    village: object
    sector: object
    labels: set = field(default_factory=set)

    @property
    def village_not_found_key(self):
        location = self.subproject['location_subproject_realized']
        return (location['name'], location['parent']['name'], self.investment_id, self.title_key)


def subproject_context(subproject, project):
    # PROJECT_NAME.SUBPROJECT_KIT_NUMBER.NUMBER_INFRASTRUCTURE
    investment_id = f'{project.name}.{subproject["joint_subproject_number"]}.{subproject["number"]}'
    priority = subproject.get("priority")
    priorite = priority.get('priorite') if safe_value(priority) and safe_value(priority.get('priorite')) else None
    type_of_subproject = subproject.get("type_of_subproject")
    title = priorite if priorite and priorite != 'Autre' else type_of_subproject

    component_name = subproject["component"]['name']
    name_queries = Q()
    for alias in (component_name, f"Sous-{component_name}"):
        name_queries |= Q(name__iexact=alias)
    component = Component.objects.filter(
        name_queries | Q(short_name__iexact=component_name.split(' ')[-1]),
        project=project
    ).first()

    location = subproject['location_subproject_realized']
    village = AdministrativeLevel.objects.filter(
        name=location['name'],
        parent__name=location['parent']['name'],
        parent__parent__name=location['parent']['parent']['name'],
    ).first()

    if type_of_subproject:
        sector = sector_for_subproject(type_of_subproject, subproject.get("subproject_sector"))
    else:
        sector = sector_for_priority_label(title)

    canonical = mis_type_name(type_of_subproject)
    labels = set(LABELS_BY_TYPE.get(canonical, set()))
    labels.update(normalize(v) for v in (type_of_subproject, canonical, priorite) if v and v != 'Autre')

    return SubprojectContext(
        subproject=subproject, investment_id=investment_id, title=title, title_key=normalize_text(title),
        component=component, village=village, sector=sector, labels=labels,
    )


def _title_score(investment, context):
    return fuzz.token_set_ratio(normalize_text(investment.title), context.title_key)


def find_priority_for_subproject(context, project_id, claimed_ids, active_imported_ids):
    base = Investment.objects.filter(
        Q(component__isnull=True) | Q(component=context.component),
        administrative_level=context.village,
        came_from__id=project_id,
    ).exclude(pk__in=claimed_ids).distinct()

    # l'identifiant MIS suffit : la priorité déjà liée est retrouvée même si la synchro des priorités l'a rangée
    # dans une autre composante (sinon le sous-projet serait recréé et la priorité supprimée comme doublon)
    linked = list(
        Investment.objects.filter(imported_project_id=context.investment_id)
        .exclude(pk__in=claimed_ids).order_by('created_date', 'id')  # à égalité : la plus ancienne, celle gardée
    )
    if linked:
        return max(linked, key=lambda inv: _title_score(inv, context))

    candidates = [
        inv for inv in base.filter(Q(funded_by__isnull=True) | Q(funded_by_id=project_id))
        # pas une priorité qui porte l'identifiant d'un autre sous-projet encore actif dans le MIS
        if not inv.imported_project_id or inv.imported_project_id not in active_imported_ids
    ]
    same_type = [
        inv for inv in candidates
        if inv.sector_id == context.sector.id or normalize(inv.title) in context.labels
    ]
    pool = same_type or [inv for inv in candidates if _title_score(inv, context) >= SIMILARITY_THRESHOLD]
    if not pool:
        return None
    # meilleur titre, puis une priorité encore libre, puis la mieux classée par le village
    return sorted(pool, key=lambda inv: (
        -_title_score(inv, context), bool(inv.imported_project_id), inv.ranking or 999, inv.pk,
    ))[0]


def project_status_of(subproject):
    status = subproject["current_status_of_the_site"]
    if not status or status == "Identifié":
        return "F"
    if status == "En cours":
        return "P"
    if status == "Arrêt":
        return "PA"
    if status in STRUCTURE_COMPLETED_STATUS:
        return "C"
    return "P"


def apply_subproject(investment, context, project):
    """Reporte un sous-projet MIS actif sur l'Investment (priorité existante ou nouvelle). Ne sauvegarde pas."""
    subproject = context.subproject

    investment.sector = context.sector
    # type de travaux du MIS ; sinon celui déjà connu (CouchDB) ; sinon déduit de l'intitulé du sous-projet
    investment.works_type = (
        works_type_for(subproject.get("works_type")) or investment.works_type
        or label_works_type(subproject.get('full_title_of_approved_subproject'))
    )
    investment.component = context.component

    # Whose choice this subproject?
    if subproject.get("women_s_group"):
        investment.endorsed_by_women = True
    if subproject.get("youth_group"):
        investment.endorsed_by_youth = True
    if subproject.get("breeders_farmers_group"):
        investment.endorsed_by_agriculturist = True
    if subproject.get("ethnic_minority_group"):
        investment.endorsed_by_pastoralist = True
    if subproject.get("refugee_and_internally_displaced_persons_group"):
        investment.endorsed_by_displaced = True

    full_title = subproject['full_title_of_approved_subproject']
    if not investment.description:
        investment.description = full_title if full_title not in (IGNORES + IGNORES_SPECIALS_CASE) else None

    if context.component and str(context.component.short_name).lower() == "1.2a":
        village = context.village
        group_investment = find_or_create_group_investment(
            _group_index(), full_title, village.name, village, context.component, project,
        )
        if group_investment:
            if not group_investment.administrative_level or not group_investment.lieu:
                if not group_investment.administrative_level:
                    group_investment.administrative_level = village.parent
                if not group_investment.lieu:
                    group_investment.lieu = village
                group_investment.save()
            investment.group_investment = group_investment

    investment.funded_by = project
    investment.longitude = subproject['longitude']
    investment.latitude = subproject['latitude']
    investment.imported_project_id = context.investment_id

    rate = subproject.get("current_level_of_physical_realization_of_the_work_percent", 0)
    investment.physical_execution_rate = int(float(rate)) if rate else 0
    investment.project_status = project_status_of(subproject)

    cost = safe_float(subproject["estimated_cost"])
    if cost:
        investment.estimated_cost = cost

    investment.abandoned_in_the_meantime = False

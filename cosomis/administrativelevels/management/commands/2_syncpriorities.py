import time

from django.core.management.base import BaseCommand
from django.db.models import Count
from no_sql_client import NoSQLClient
from investments.models import Investment, Project
from administrativelevels.models import AdministrativeLevel
from administrativelevels.mis_subproject_types import (
    label_works_type, normalize as normalize_label, sector_for_market_item, works_type_for, works_type_name,
)
from administrativelevels.libraries.functions import safe_parse_date
from administrativelevels.management.commands._couch_sync import add_validated_argument, with_validated
from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply
from commands_runner.progress import iterate as progress_iter, report as report_progress
from administrativelevels.management.commands.priorities_sync_helpers import (
    AdministrativeLevelIndex,
    apply_endorsements,
    clear_caches,
    ensure_predefined_groupes_socioeconomiques,
    find_cdd_imported_investment,
    find_existing_flat_investment,
    find_matching_groupes_socioeconomiques,
    find_or_create_group_investment,
    find_or_create_group_investment_item,
    get_or_create_component,
    mark_synced,
    parse_document_date,
    resolve_sector,
    should_skip_for_sync_date,
    PRIORITE_11_TO_CATEGORY,
    PRIORITE_13_TO_CATEGORY,
    PRIORITE_PURS_C1_TO_CATEGORY,
    PRIORITE_PURS_C2_TO_CATEGORY,
    PRIORITE_PURS_C3_TO_CATEGORY,
)
from cosomis.constants import IGNORES, IGNORES_SPECIALS_CASE


# FA2-COSO : priorités et besoins des groupes dans la phase MOBILISATION COMMUNAUTAIRE
FA2_PRIORITIES_TASK_NAME = "Soutenir la communauté dans la sélection des priorités dont les 3 premières à soumettre à la discussion du CCD lors de la réunion cantonale d'arbitrage"
# le nom dans CouchDB porte une faute (« communauatires ») : les deux orthographes sont lues
FA2_NEEDS_TASK_NAMES = [
    "Identifier et établir la liste des besoins prioritaires pour la composante relative aux investissements communauatires",
    "Identifier et établir la liste des besoins prioritaires pour la composante relative aux investissements communautaires",
]
PRIORITIES_PHASES = ["PLANIFICATION", "MOBILISATION COMMUNAUTAIRE"]


def collect_needs_works_types(documents):
    """FA2-COSO : TypeDeTravaux saisi pour chaque besoin des groupes du village (tâche « Identifier et établir la
    liste des besoins... »). Renvoie {(village, projet): {besoin normalisé: type de travaux}} ; quand des groupes
    ont saisi des types différents pour un même besoin, le plus fréquent l'emporte."""
    from collections import Counter, defaultdict

    counts = defaultdict(lambda: defaultdict(Counter))
    for document in documents:
        key = (document.get('administrative_level_id'), document.get('project_name'))
        for entry in document.get('form_response') or []:
            if not isinstance(entry, dict):
                continue
            for group in entry.values():
                if not isinstance(group, dict):
                    continue
                for need in group.get('besoinsPrioritairesDuGroupe') or []:
                    if not isinstance(need, dict):
                        continue
                    works = works_type_name(need.get('TypeDeTravaux') or need.get('typeDeTravaux'))
                    if works and need.get('besoinSelectionne'):
                        counts[key][normalize_label(need['besoinSelectionne'])][works] += 1
    return {
        key: {need: counter.most_common(1)[0][0] for need, counter in needs.items()}
        for key, needs in counts.items()
    }


class Command(BaseCommand):
    help = 'Sync village priorities (sous-composantes 1.1/1.2a/1.2b/1.3 - COSO/FA-COSO, Composante1/2/3 - PURS)'

    def add_arguments(self, parser):
        add_apply_argument(parser)
        parser.add_argument(
            '--ignore-sync-date', action='store_true', default=False,
            help=(
                "Force la mise à jour d'un Investment même si le document traité "
                "est plus ancien que la dernière synchronisation déjà appliquée "
                "(last_sync). Par défaut, ces documents plus anciens sont ignorés."
            ),
        )
        add_validated_argument(parser)

    def check_for_valid_facilitator(self, facilitator):
        db = self.nsc.get_db(facilitator).get_query_result({
            "type": "facilitator"
        })
        for document in db:
            try:
                if not document['develop_mode'] and not document["training_mode"]:
                    # print("Facilitator is valid", document)
                    return True
            except:
                return False
        return False

    @dry_run_unless_apply
    def handle(self, *args, **options):
        is_considerate_sync_date = not options.get('ignore_sync_date', False)

        task_name_contain_meeting_date = "Présenter les activités de la journée" # To get the meeting date
        village_priorities_tasks_name = [
            "Soutenir la communauté dans la sélection des priorités par sous-composante (1.1, 1.2 et 1.3) à soumettre à la discussion du CCD lors de la réunion cantonale d'arbitrage", # COSO, FA-COSO
            "Soutenir la communauté dans la sélection des priorités par composante (1, 2 et 3) à soumettre à la discussion du CCD.", # PURS
            FA2_PRIORITIES_TASK_NAME, # FA2-COSO (phase MOBILISATION COMMUNAUTAIRE)
        ]

        clear_caches()
        ensure_predefined_groupes_socioeconomiques()
        adm_index = AdministrativeLevelIndex()

        self.nsc = NoSQLClient()
        facilitator_dbs = self.nsc.list_all_databases('facilitator')
        for db_name in progress_iter(facilitator_dbs, "Bases des facilitateurs"):
            if self.check_for_valid_facilitator(db_name):
                db = list(self.nsc.get_db(db_name).get_query_result(with_validated({
                    "type": "task",
                    "phase_name": {"$in": PRIORITIES_PHASES},
                    "name": {
                        "$in": [task_name_contain_meeting_date] + FA2_NEEDS_TASK_NAMES + village_priorities_tasks_name
                    }
                }, options['validated'])))

                ranking_priority = {
                    "coso": 0,
                    "fa-coso": 1,
                    "fa2-coso": 2,
                    "purs": 3
                }
                priorities_document = sorted([document for document in db if document.get('name') in village_priorities_tasks_name], key=lambda x: ranking_priority.get(x.get("project_name", "").lower(), 99))
                # date de réunion : la tâche « Présenter les activités » de la même phase que les priorités
                meeting_dates = {
                    (document['administrative_level_id'], document['project_name'], document.get('phase_name')): (document['form_response'][0].get('dateDeLaReunion') if document['form_response'] else None)
                    for document in db if document.get('name') == task_name_contain_meeting_date
                }
                needs_works_types = collect_needs_works_types(document for document in db if document.get('name') in FA2_NEEDS_TASK_NAMES)

                print(db_name, len(priorities_document))

                for document in priorities_document:
                    # try:
                        sync_priorities_document(
                            document,
                            meeting_dates.get((document['administrative_level_id'], document['project_name'], document.get('phase_name'))),
                            adm_index,
                            is_considerate_sync_date,
                            needs_works_types.get((document['administrative_level_id'], document['project_name']), {}),
                        )
                    # except Exception as e:
                    #     print(e, "Error syncing priorities document", document.get('project_name'), document.get('administrative_level_name'), document.get('administrative_level_id'))

        self.stdout.write(self.style.SUCCESS('Successfully executed mycommand!'))

        print()
        self.stdout.write(self.style.WARNING('Checking duplicated by project...'))
        duplicated_list = (
            Investment.objects
            .filter(funded_by__isnull=True, component__isnull=False)
            .values_list('title', 'administrative_level__id', 'description', 'component__id')
            .annotate(total=Count('id'))
            .filter(total__gt=1)
        )
        self.stdout.write(self.style.WARNING(f'{len(duplicated_list)} duplication found'))
        for investment_multiple in progress_iter(duplicated_list, "Doublons de priorités"):
            investments_multiple_objects = Investment.objects.filter(
                title=investment_multiple[0], 
                administrative_level__id=investment_multiple[1], 
                description=investment_multiple[2], 
                component__id=investment_multiple[3]
            ).order_by('created_date', 'id')
            # on garde le plus ancien (son id, ses rattachements) et on supprime les plus récents
            _first = investments_multiple_objects.first()
            investments_multiple_objects.exclude(id=_first.id).delete()
        if duplicated_list:
            self.stdout.write(self.style.SUCCESS(f"Deleted { len(duplicated_list) } Investments duplicated"))


# Libellé + place dans la hiérarchie (Composante 1 > Sous-composante) de chaque
# clé du form_response. Les composantes PURS sont déjà "top-level".
COMPONENT_LABELS = {
    'sousComposante11': 'Sous-composante 1.1',
    'sousComposante12a': 'Sous-composante 1.2a',
    'sousComposante12b': 'Sous-composante 1.2b',
    'sousComposante13': 'Sous-composante 1.3',
    'Composante1': 'Composante 1',
    'Composante2': 'Composante 2',
    'Composante3': 'Composante 3',
    'listePriorites': 'Composante 1',  # FA2-COSO : une seule composante d'investissements communautaires
}
SOUS_COMPOSANTE_KEYS = {'sousComposante11', 'sousComposante12a', 'sousComposante12b', 'sousComposante13'}

# Sous-composantes/composantes qui listent des priorités "à plat" (un array
# d'objets {priorite, proposePar, coutEstime, nombreEstimeDeBeneficiaires, ...})
# et deviennent chacune un Investment classique, comme le fait déjà 1.1 aujourd'hui.
FLAT_COMPONENT_CONFIG = {
    'sousComposante11': {
        'sector_map': PRIORITE_11_TO_CATEGORY,
        'default_category': 'Autre',
        'contribution_field': 'contributionClimatique',
        'is_climate': True,
    },
    'sousComposante13': {
        'sector_map': PRIORITE_13_TO_CATEGORY,
        'default_category': 'Jeunesse',
        'contribution_field': 'contributionClimatique',
        'is_climate': True,
        'force_youth': True,
    },
    'Composante1': {
        'sector_map': PRIORITE_PURS_C1_TO_CATEGORY,
        'default_category': 'Autre',
        'contribution_field': 'contributionClimatique',
        'is_climate': True,
    },
    'Composante2': {
        'sector_map': PRIORITE_PURS_C2_TO_CATEGORY,
        'default_category': 'Appui Economique',
        'contribution_field': 'contributionEconomique',
        'is_climate': False,
        'extra_note_field': 'groupementsConcernes',
    },
    'Composante3': {
        'sector_map': PRIORITE_PURS_C3_TO_CATEGORY,
        'default_category': 'Sécurité et gouvernance',
        'contribution_field': 'contributionSecurite',
        'is_climate': False,
    },
    # FA2-COSO : `priorite` porte déjà le nom du type d'ouvrage du MIS
    'listePriorites': {
        'sector_map': {},
        'default_category': 'Autre',
        'contribution_field': 'contributionClimatique',
        'is_climate': True,
    },
}


def get_component_for_key(project, key):
    label = COMPONENT_LABELS.get(key)
    if not label:
        return None
    if key in SOUS_COMPOSANTE_KEYS:
        parent = get_or_create_component(project, 'Composante 1')
        return get_or_create_component(project, label, parent=parent)
    return get_or_create_component(project, label)


def sync_priorities_document(priorities_document, meeting_date, adm_index, is_considerate_sync_date=True,
                             needs_works_types=None):
    adm_id = priorities_document['administrative_level_id']

    try:
        administrative_level = AdministrativeLevel.objects.get(no_sql_db_id=adm_id)
    except AdministrativeLevel.DoesNotExist:
        print("Administrative level not found", adm_id, priorities_document.get('project_name'))
        return

    project = Project.objects.filter(name=priorities_document.get('project_name')).first()
    if not project:
        print("Project not found in the LDP", priorities_document.get('project_name'), adm_id)
        return
    document_date = parse_document_date(priorities_document)

    start_date = None
    try:
        start_date = safe_parse_date(meeting_date)
    except Exception as e:
        print(e, "Error [date] creating investment", meeting_date, administrative_level, priorities_document.get('project_name'))

    if start_date:
        administrative_level.identified_priority = start_date
        administrative_level.save()

    # Investment déjà repris par une ligne de CE formulaire (toutes sous-composantes de la Composante 1 confondues :
    # 1.1, 1.2a, 1.2b, 1.3...) : une autre ligne ne peut plus les reprendre, chaque ligne reste une priorité séparée
    synced_ids = set()
    for entry in priorities_document.get('form_response') or []:
        for key, payload in entry.items():
            if not payload:
                continue
            component = get_component_for_key(project, key)
            if key in FLAT_COMPONENT_CONFIG:
                sync_flat_priorities(
                    payload, administrative_level, component, project, start_date,
                    document_date, is_considerate_sync_date, FLAT_COMPONENT_CONFIG[key],
                    needs_works_types or {}, synced_ids,
                )
            elif key == 'sousComposante12a':
                sync_market_priorities(
                    payload, administrative_level, component, project,
                    document_date, is_considerate_sync_date, adm_index, synced_ids,
                )
            elif key == 'sousComposante12b':
                sync_socioeconomic_needs(
                    payload, administrative_level, component, project,
                    document_date, is_considerate_sync_date, synced_ids,
                )

    time.sleep(1)


def sync_flat_priorities(payload, administrative_level, component, project, start_date,
                          document_date, is_considerate_sync_date, config, needs_works_types=None, synced_ids=None):
    """Sous-composantes 1.1/1.3 (COSO/FA-COSO) et Composante1/2/3 (PURS) : un
    array de priorités chiffrées, chacune devenant un Investment."""
    items = payload.get('prioritesDuVillage') or payload.get('classement') or []
    synced_ids = set() if synced_ids is None else synced_ids  # partagé par tout le formulaire
    seen_lines = set()

    for idx, priority in enumerate(items):
        priorite_value = priority.get('priorite')
        if not priorite_value:
            continue

        category_name = config['sector_map'].get(priorite_value, config['default_category'])
        sector = resolve_sector(priorite_value, category_name)

        # FA-COSO ajoute IntituleDuSousprojet (avec parfois un espace de trop
        # dans la clé JSON selon le document) comme intitulé libre du sous-projet.
        intitule = priority.get('IntituleDuSousprojet') or priority.get('IntituleDuSousprojet ')
        intitule = intitule if intitule and intitule.strip() not in (IGNORES+IGNORES_SPECIALS_CASE) else None

        description = priority.get('siAutreVeuillezDecrire')
        description = description if description and description.strip() not in IGNORES else intitule

        title = ((priorite_value if priorite_value != 'Autre' else intitule) or '').strip() or priorite_value

        # Sans intitulé libre, plusieurs priorités "Autre" du même village
        # partagent le même title générique : la description les distingue.
        disambiguate = priorite_value == 'Autre' and not intitule

        # ligne répétée à l'identique (même intitulé, description, sous-composante) : une seule priorité
        line_key = ('flat', component.pk if component else None, title, description)
        if line_key in seen_lines:
            continue
        seen_lines.add(line_key)

        investment = find_existing_flat_investment(
            administrative_level, component, title, description, disambiguate, exclude_ids=synced_ids, sector=sector,
        )
        if investment and should_skip_for_sync_date(investment, document_date, is_considerate_sync_date):
            synced_ids.add(investment.pk)
            continue

        if not investment and priorite_value != 'Autre':
            cdd_match = find_cdd_imported_investment(administrative_level, sector, title)
            if cdd_match and cdd_match.pk not in synced_ids:
                investment = cdd_match

        if not investment:
            investment = Investment(
                administrative_level=administrative_level,
                investment_status=Investment.PRIORITY,
                delays_consumed=0, duration=0,
                financial_implementation_rate=0, physical_execution_rate=0,
                no_sql_id='',
            )

        investment.title = title
        investment.description = description
        # Une priorité financée porte le type exact de son sous-projet MIS (sync_subprojects_from_api) :
        # le libellé générique du formulaire ne le remplace pas.
        if not investment.imported_project_id:
            investment.sector = sector
            # type de travaux : saisi sur la priorité (FA2-COSO), sinon sur le même besoin dans la liste des
            # besoins des groupes, sinon déduit du libellé (« Construction CMS ») ou de l'intitulé du sous-projet
            works_type = works_type_for(
                priority.get('TypeDeTravaux') or priority.get('typeDeTravaux'),
                (needs_works_types or {}).get(normalize_label(priorite_value)),
            ) or label_works_type(priorite_value, intitule, description)
            if works_type:
                investment.works_type = works_type
            # la composante d'une priorité financée est celle de son sous-projet MIS
            investment.component = component
        investment.ranking = idx + 1
        investment.estimated_cost = priority.get('coutEstime') or priority.get('coutEstime2')
        investment.beneficiaries = priority.get('nombreEstimeDeBeneficiaires')
        if start_date:
            investment.start_date = start_date

        contribution_text = priority.get(config['contribution_field'])
        extra_note_field = config.get('extra_note_field')
        if extra_note_field:
            extra_note = priority.get(extra_note_field)
            if extra_note and str(extra_note).strip().lower() not in ['', 'neant', 'néant'] + list(IGNORES):
                note = f"{extra_note_field}: {extra_note}"
                contribution_text = f"{contribution_text}\n{note}" if contribution_text else note
        investment.climate_contribution_text = contribution_text
        investment.climate_contribution = bool(contribution_text) and config.get('is_climate', False)

        apply_endorsements(investment, priority.get('proposePar'), reset=True)
        if config.get('force_youth'):
            investment.endorsed_by_youth = True

        mark_synced(investment, document_date)
        investment.save()
        synced_ids.add(investment.pk)

        if project:
            investment.came_from.add(project)

        investment.save()


def sync_market_priorities(payload, administrative_level, component, project,
                            document_date, is_considerate_sync_date, adm_index, synced_ids=None):
    """Sous-composante 1.2a : le marché cantonal le plus important pour le
    village et les équipements/infrastructures qu'il y souhaite."""
    nom_marche = payload.get('nomDuMarcheLePlusImportant')
    if not nom_marche:
        return
    lieu_marche = payload.get('lieuDuMarcheLePlusImportant')
    propose_par = payload.get('proposePar')  # absent selon les documents

    group_investment = find_or_create_group_investment(
        adm_index, nom_marche, lieu_marche, administrative_level, component, project,
    )
    if not group_investment:
        return

    seen_labels = set()
    for idx, item in enumerate(payload.get('typesInfrastructuresEtEquipements') or []):
        label = item.get('typeDeDeveloppement')
        if not label:
            continue
        # équipement répété à l'identique dans ce formulaire : un seul
        if label.strip() in seen_labels:
            continue
        seen_labels.add(label.strip())
        investment = find_or_create_group_investment_item(
            group_investment, label, idx + 1, component, administrative_level,
            exclude_ids=synced_ids if synced_ids is not None else (),
        )
        if not investment:
            continue
        if synced_ids is not None:
            synced_ids.add(investment.pk)
        if should_skip_for_sync_date(investment, document_date, is_considerate_sync_date):
            continue
        if not investment.imported_project_id:
            investment.sector = sector_for_market_item(investment.title)
            investment.works_type = label_works_type(investment.title) or investment.works_type

        # Les groupes ayant proposé les équipements de ce marché sont répliqués
        # sur chaque Investment (endorsement cumulatif, pas remplacé).
        apply_endorsements(investment, propose_par, reset=False)
        investment.administrative_levels.add(administrative_level)
        mark_synced(investment, document_date)
        investment.save()

        if project:
            investment.came_from.add(project)

        investment.save()

    group_investment.refresh_ranking()


def sync_socioeconomic_needs(payload, administrative_level, component, project,
                              document_date, is_considerate_sync_date, synced_ids=None):
    """Sous-composante 1.2b : les besoins socio-économiques et de renforcement
    de capacités des groupes économiques du village deviennent chacun un
    Investment, rattaché (si possible) au(x) groupe(s) socio-économique(s)
    concerné(s)."""
    village_group_names = [
        g.get('principalGroupeSocioeconomique')
        for g in payload.get('principauxGroupesSocioeconomiques') or []
        if g.get('principalGroupeSocioeconomique')
    ]
    contribution_text = payload.get('contributionClimatique')
    sector = resolve_sector('Besoin socio-économique', 'Appui Economique')

    besoin_sources = [
        payload.get('principauxbesoinsSociauxEconomiques') or [],
        payload.get('principauxBesoinsEnRenforcementDeCapacites') or [],
    ]

    synced_ids = set() if synced_ids is None else synced_ids
    seen_needs = set()
    idx = 0
    for entries in besoin_sources:
        for entry in entries:
            besoin = entry.get('besoin')
            if not besoin:
                continue
            # besoin répété à l'identique dans ce formulaire : un seul
            if besoin.strip() in seen_needs:
                continue
            seen_needs.add(besoin.strip())
            idx += 1

            investment = find_existing_flat_investment(
                administrative_level, component, besoin, exclude_ids=synced_ids, sector=sector)
            if investment and should_skip_for_sync_date(investment, document_date, is_considerate_sync_date):
                synced_ids.add(investment.pk)
                continue

            if not investment:
                investment = Investment(
                    administrative_level=administrative_level,
                    investment_status=Investment.PRIORITY,
                    delays_consumed=0, duration=0,
                    financial_implementation_rate=0, physical_execution_rate=0,
                    no_sql_id='',
                )

            investment.title = besoin
            investment.sector = sector
            investment.component = component
            investment.ranking = idx
            investment.climate_contribution_text = contribution_text
            investment.climate_contribution = bool(contribution_text)

            mark_synced(investment, document_date)
            investment.save()
            synced_ids.add(investment.pk)

            groups = find_matching_groupes_socioeconomiques(besoin, village_group_names)
            if groups:
                investment.groupes_socioeconomiques.set(groups)

            if project:
                investment.came_from.add(project)
            
            investment.save()
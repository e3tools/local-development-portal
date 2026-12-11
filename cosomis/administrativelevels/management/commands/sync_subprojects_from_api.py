from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q, Count
from administrativelevels.models import Project
from investments.models import Investment
from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply
from administrativelevels.management.commands._subproject_matching import (
    apply_subproject, find_priority_for_subproject, reset_group_index, subproject_context,
)
from administrativelevels.management.commands.priorities_sync_helpers import clear_caches
from administrativelevels.mis_subproject_types import clear_cache as clear_mis_cache
from commands_runner.progress import iterate as progress_iter, report as report_progress
from django.conf import settings
import requests
from django.utils import timezone


class Command(BaseCommand):
    help = 'Reads an Excel file and processes it with a given project ID.'

    def add_arguments(self, parser):
        parser.add_argument('project_id', type=int, help='The ID of the project.')
        parser.add_argument('url_default', type=str, help='The default URL of the MIS API.', default=None, nargs='?')
        add_apply_argument(parser)

    @dry_run_unless_apply
    def handle(self, *args, **kwargs):
        project_id = kwargs['project_id']
        url_default = kwargs.get('url_default', None)
        now = timezone.now()

        try:
            project = Project.objects.get(pk=project_id)
            print(f"Processing project: {project.name}")
        except Project.DoesNotExist:
            raise CommandError(f'Project with ID {project_id} does not exist.')
        
        MIS_API_KEY = settings.MIS_API_KEY
        MIS_URL = settings.MIS_URL

        url = f"{url_default}" if url_default else f"{MIS_URL}/api/subprojects/get-subprojects-simple-by-user/?page_size=1000"

        payload = {
            "token": MIS_API_KEY,
            "infrastructures_status": '__all__',
            'include_inactif': True,
            'project_name': project.name
        }

        headers = {
            "Content-Type": "application/json"
        }

        all_results = []
        links_error = []

        while url:
            response = requests.post(
                url, 
                json=payload, 
                headers=headers
            )
            # response.raise_for_status()
            if response.status_code != 200:
                links_error.append(url)
                self.stdout.write(self.style.ERROR(f"Error fetching data from {url}: {response.status_code} - {response.text}"))
                url = None  # Stop the loop if there's an error
            else:
                data = response.json()
                all_results.extend(data["results"])
                report_progress(phase="Lecture de l'API MIS", done=len(all_results), total=data.get("count") or 0)
                url = data["next"]

        # Sans données complètes, le nettoyage des "fantômes" supprimerait tout
        if links_error or not all_results:
            raise CommandError(
                f"MIS API returned errors ({len(links_error)}) or no subproject: "
                f"nothing was changed for project {project.name}."
            )

        clear_mis_cache()
        clear_caches()
        reset_group_index()
        creating = 0
        count = 0
        count_unfunded = 0
        imported_project_ids_found = set()
        claimed_investment_ids = set()  # priorités déjà prises par un sous-projet pendant cette exécution
        villages_not_found = set()
        unmatched = []  # sous-projets actifs sans priorité correspondante : créés en passe 2
        # identifiants MIS des sous-projets encore actifs : leur priorité ne peut pas être prise par un autre
        active_imported_ids = {
            f'{project.name}.{s["joint_subproject_number"]}.{s["number"]}' for s in all_results
            if s['infrastructure_deleted'] != True and any(p for p in s['projects'] if p['name'] == project.name)
        }
        print("Total Structures", len(all_results))

        # Passe 1 : rattacher chaque sous-projet MIS à sa priorité du PDL (même identifiant MIS, sinon même type
        # d'ouvrage, sinon titre proche) et la mettre à jour.
        for subproject in progress_iter(all_results, "Sous-projets : villages et correspondances", lambda s: s.get("number", "")):
            if not any(p for p in subproject['projects'] if p['name'] == project.name):
                continue
            context = subproject_context(subproject, project)
            print(context.investment_id)
            if context.village is None:
                print("Village not found:", *context.village_not_found_key)
                villages_not_found.add(context.village_not_found_key)
                continue

            best_match = find_priority_for_subproject(context, project_id, claimed_investment_ids, active_imported_ids)
            if best_match is None:
                if subproject['infrastructure_deleted'] != True:
                    unmatched.append(context)
                continue

            if subproject['infrastructure_deleted'] != True:
                claimed_investment_ids.add(best_match.pk)
                if best_match.funded_by and best_match.funded_by_id != project_id:
                    print('Ya esta financiado', best_match.pk)
                apply_subproject(best_match, context, project)
                best_match.save()
                best_match.came_from.add(project)
                imported_project_ids_found.add(context.investment_id)
                count += 1

            elif best_match.imported_project_id == context.investment_id:
                best_match.abandoned_in_the_meantime = True
                abandonment_history = list(best_match.abandonment_history) if best_match.abandonment_history else []
                abandonment_history.insert(0, {
                    'abandoned_date': subproject['updated_date'] if 'updated_date' in subproject else now.strftime('%Y-%m-%dT%H:%M:%S.%fZ'),
                    'funded_by':  ", ".join([p['name'] if type(p) == dict and 'name' in p else p for p in subproject['projects']]),
                    'project_status': str(best_match.project_status),
                    'physical_execution_rate': int(float(best_match.physical_execution_rate)),
                    'imported_project_id': context.investment_id
                })
                best_match.abandonment_history = abandonment_history

                best_match.funded_by = None
                best_match.imported_project_id = None
                best_match.physical_execution_rate = 0
                best_match.project_status = "N"
                best_match.save()

                count_unfunded += 1

        # Passe 2 : créer les sous-projets actifs restés sans priorité (une seule fois par identifiant MIS).
        for context in progress_iter(unmatched, "Sous-projets : création", lambda c: c.investment_id):
            if context.investment_id in imported_project_ids_found:
                continue
            # une priorité a pu se libérer ou être créée entre-temps
            best_match = find_priority_for_subproject(context, project_id, claimed_investment_ids, active_imported_ids)
            if best_match is not None:
                claimed_investment_ids.add(best_match.pk)
                apply_subproject(best_match, context, project)
                best_match.save()
                best_match.came_from.add(project)
                imported_project_ids_found.add(context.investment_id)
                count += 1
                continue

            creating += 1
            investment_created = Investment(
                title=context.title,
                administrative_level=context.village,
                duration=0,
                delays_consumed=0,
                financial_implementation_rate=0,
            )
            apply_subproject(investment_created, context, project)
            investment_created.save()
            investment_created.came_from.add(project)
            claimed_investment_ids.add(investment_created.pk)
            imported_project_ids_found.add(context.investment_id)

        print(f'Investment found {count}')
        print(f'created amount {creating}')
        print(f'Investment unfunded {count_unfunded}')
        print(f'Villages not found {len(villages_not_found)} : {villages_not_found}')
        self.stdout.write(self.style.SUCCESS('Successfully processed the Excel file for project ID "%s"' % project_id))

        print()
        self.stdout.write(self.style.WARNING('Checking duplicated "duplicated_imported_id"...'))
        duplicated_imported_ids = (
            Investment.objects.exclude(imported_project_id__isnull=True)
            .exclude(imported_project_id='')
            .values_list('imported_project_id', flat=True)
            .annotate(total=Count('id'))
            .filter(total__gt=1)
        )
        self.stdout.write(self.style.WARNING(f'{len(duplicated_imported_ids)} duplication found'))
        for investment_multiple_object in progress_iter(duplicated_imported_ids, "Doublons (identifiant MIS)"):
            investments_multiple_objects = Investment.objects.filter(
                imported_project_id=investment_multiple_object
            ).order_by('created_date', 'id')
            # on garde la plus ancienne (la priorité du village, son historique, ses rattachements)
            # et on supprime les plus récentes
            _first = investments_multiple_objects.first()
            investments_multiple_objects.exclude(id=_first.id).delete()
        if duplicated_imported_ids:
            self.stdout.write(self.style.SUCCESS(f"Deleted { len(duplicated_imported_ids) } Investment with multiple objects"))

        print()
        self.stdout.write(self.style.WARNING(f'Checking phantom investments (imported_project_id not found in the API for the {project.name} project)...'))
        # seulement les identifiants de CE projet (« COSO.… ») : une priorité COSO financée par FA-COSO
        # (« FA-COSO.… ») n'est pas un fantôme de COSO
        phantom_investments = (
            Investment.objects
                .filter(came_from__id=project_id, imported_project_id__startswith=f'{project.name}.')
                .exclude(imported_project_id__in=imported_project_ids_found)
        )
        phantom_count = phantom_investments.count()
        self.stdout.write(self.style.WARNING(f'{phantom_count} phantom investments found'))
        if phantom_count:
            phantom_investments.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {phantom_count} phantom investments Successfully!"))


        print()
        self.stdout.write(self.style.WARNING('Last once checking duplication Investments not funded...'))
        duplicated_list = (
            Investment.objects
            .filter(funded_by__isnull=True, component__isnull=False)
            .values_list('title', 'administrative_level__id', 'description', 'component__id')
            .annotate(total=Count('id'))
            .filter(total__gt=1)
        )
        self.stdout.write(self.style.WARNING(f'{len(duplicated_list)} duplication found'))
        for investment_multiple in progress_iter(duplicated_list, "Doublons (titre / village)"):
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
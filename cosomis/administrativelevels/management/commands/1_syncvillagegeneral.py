from django.core.management.base import BaseCommand, CommandError
import time
from no_sql_client import NoSQLClient
from cloudant.result import Result
from cloudant.document import Document
from administrativelevels.models import AdministrativeLevel
from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply
from commands_runner.progress import iterate as progress_iter, report as report_progress


class Command(BaseCommand):
    help = 'Description of your command'

    def add_arguments(self, parser):
        add_apply_argument(parser)

    @dry_run_unless_apply
    def handle(self, *args, **options):
        # Your command logic here
        self.nsc = NoSQLClient()
        db = self.nsc.get_db('administrative_levels')
        selector = {
            "type": "administrative_level",
            "administrative_level": "Country"
        }
        docs = db.get_query_result(selector)
        _processed[0] = 0
        report_progress(phase="Niveaux administratifs traités")
        for document in docs:
            create_or_update_adm(document)
            recursive_administrative_level(document, db)

        # delete all Country administrative levels and set parent to null for Region administrative levels for Togo
        if AdministrativeLevel.objects.filter(type__icontains='Country', name__icontains='Togo').exists():
            set_region_parent_null_and_delete_country_administrative_levels()
            self.stdout.write(self.style.SUCCESS('Successfully set parent to null for Region administrative levels and deleted Country administrative levels for Togo!'))

        self.stdout.write(self.style.SUCCESS('Successfully executed mycommand!'))


def recursive_administrative_level(administrative_level, database):
    print(
        administrative_level['name'],
        administrative_level['administrative_level'],
        administrative_level['administrative_id']
    )
    selector = {
        "type": "administrative_level",
        "parent_id": administrative_level['administrative_id']
    }
    docs = database.get_query_result(selector)
    for document in docs:
        create_or_update_adm(document)
        recursive_administrative_level(document, database)


_processed = [0]


def create_or_update_adm(administrative_level_data):
    _processed[0] += 1
    report_progress(done=_processed[0], current=administrative_level_data.get('name', ''))
    # Extract the administrative_level_id and other fields from the data
    adm_id = administrative_level_data.get('administrative_id')
    adm_name = administrative_level_data.get('name')
    adm_parent_id = administrative_level_data.get('parent_id')
    adm_type = administrative_level_data.get('administrative_level')
    is_headquarters = administrative_level_data.get('is_headquarters', False)  # Default to False if not provided
    # Other fields can be added as needed

    # Check if an AdministrativeLevel with the given adm_id exists
    try:
        adm_level = AdministrativeLevel.objects.get(no_sql_db_id=adm_id)
        # If the record exists, update it
        adm_level.name = adm_name
        adm_level.type = adm_type
        if adm_parent_id:
            # Set the parent if a parent_id is provided, otherwise leave it unchanged
            parent = AdministrativeLevel.objects.get(no_sql_db_id=adm_parent_id)
            adm_level.parent = parent
        adm_level.is_headquarters = is_headquarters
        # You can add more fields to update as necessary
        adm_level.save()
    except AdministrativeLevel.DoesNotExist:
        # If the record does not exist, create a new one
        parent = None
        if adm_parent_id:
            # Set the parent if a parent_id is provided, otherwise leave it unchanged
            parent = AdministrativeLevel.objects.get(no_sql_db_id=adm_parent_id)
        adm_level = AdministrativeLevel(
            no_sql_db_id=adm_id,
            name=adm_name,
            # Assuming the 'parent' field is a ForeignKey to another AdministrativeLevel
            parent=parent,
            type=adm_type,
            is_headquarters=is_headquarters,
            # Set other fields with defaults or extract from administrative_level_data
        )
        adm_level.save()

    # The record is now saved or updated in the Django model


def set_region_parent_null_and_delete_country_administrative_levels():
    # sets the parent field to null for all AdministrativeLevel records with type 'Region'
    AdministrativeLevel.objects.filter(type__icontains='Region').update(parent=None) # Important to set parent to null before deleting Country 
    
    # deletes all AdministrativeLevel records with type 'Country'
    AdministrativeLevel.objects.filter(type__icontains='Country').delete()

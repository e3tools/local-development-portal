"""Niveaux administratifs du PDL (régions -> villages) synchronisés depuis le SIG/MIS.

Le SIG n'écrit plus les niveaux administratifs dans la base CouchDB `administrative_levels` : la commande les lit
avec l'API du SIG (voir administrativelevels/mis_administrative_levels.py).

    python manage.py 1_syncvillagegeneral            # simulation : affiche, puis annule tout
    python manage.py 1_syncvillagegeneral --apply    # écrit
"""
from django.core.management.base import BaseCommand, CommandError

from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply
from administrativelevels.mis_administrative_levels import (
    MisAdministrativeLevelsError, fetch_mis_administrative_levels, sync_administrative_levels,
)
from administrativelevels.models import AdministrativeLevel
from commands_runner.progress import report as report_progress

LIST_LIMIT = 30  # niveaux détaillés par rubrique dans le compte rendu


class Command(BaseCommand):
    help = "Crée ou met à jour les niveaux administratifs du PDL (régions -> villages) d'après l'API du SIG/MIS."

    def add_arguments(self, parser):
        add_apply_argument(parser)
        parser.add_argument('--url', default=None,
                            help="URL complète de l'API du SIG (défaut : MIS_URL + get-administrative-levels-for-pdl).")

    @dry_run_unless_apply
    def handle(self, *args, **options):
        report_progress(phase="Lecture de l'API du SIG")
        try:
            levels = fetch_mis_administrative_levels(options['url'])
        except MisAdministrativeLevelsError as exc:
            raise CommandError(f"{exc} Rien n'a été modifié.")
        self.stdout.write(f"{len(levels)} niveaux administratifs lus dans le SIG.")

        result = sync_administrative_levels(levels)

        # Ancien import CouchDB : le PDL n'a pas de niveau « Country », les régions sont ses racines.
        if AdministrativeLevel.objects.filter(type__iexact='Country').exists():
            set_region_parent_null_and_delete_country_administrative_levels()
            self.stdout.write("Niveaux « Country » supprimés, régions sans parent.")

        self._list("Créés", result.created, lambda i: f"{i['type']} {i['name']} (SIG {i['id']})")
        self._list("Mis à jour", result.updated, lambda i: f"{i['type']} {i['name']} (SIG {i['id']})")
        self._list("Rattachés au SIG (même nom, parent et type, sans identifiant SIG)", result.adopted,
                   lambda i: f"{i['type']} {i['name']} (SIG {i['id']})")
        self.stdout.write(f"Inchangés : {result.unchanged}")
        self._list("Conflits non traités (nom, parent et type déjà pris par un autre niveau du PDL)", result.conflicts,
                   lambda c: f"{c[0]['type']} {c[0]['name']} (SIG {c[0]['id']}) <> PDL {c[1].pk} "
                             f"(no_sql_db_id {c[1].no_sql_db_id})", warning=True)
        self._list("Non créés, parent introuvable", result.without_parent,
                   lambda i: f"{i['type']} {i['name']} (SIG {i['id']}, parent SIG {i['parent_id']})", warning=True)
        self._list("Dans le PDL mais pas dans le SIG (non supprimés, à vérifier)", result.missing_in_mis,
                   lambda l: f"{l['type']} {l['name']} (PDL {l['id']}, no_sql_db_id {l['no_sql_db_id']})", warning=True)
        self.stdout.write(self.style.SUCCESS("Synchronisation des niveaux administratifs terminée."))

    def _list(self, title, items, label, warning=False):
        style = self.style.WARNING if warning and items else (lambda text: text)
        self.stdout.write(style(f"{title} : {len(items)}"))
        for item in items[:LIST_LIMIT]:
            self.stdout.write(f"  - {label(item)}")
        if len(items) > LIST_LIMIT:
            self.stdout.write(f"  ... et {len(items) - LIST_LIMIT} autres")


def set_region_parent_null_and_delete_country_administrative_levels():
    # les régions perdent leur parent AVANT la suppression des « Country » (suppression en cascade)
    AdministrativeLevel.objects.filter(type__icontains='Region').update(parent=None)
    AdministrativeLevel.objects.filter(type__iexact='Country').delete()

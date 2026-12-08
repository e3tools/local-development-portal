"""Répare les marchés (sous-composante 1.2a) abîmés par l'ancienne passe 2 de
sync_subprojects_from_api, qui utilisait le village d'un autre ouvrage
(`best_match` de la passe 1) pour résoudre le marché.

Par défaut la commande simule (transaction annulée). Ajouter --apply pour écrire.

    python manage.py fix_subprojects_group_investments            # simulation, tous projets
    python manage.py fix_subprojects_group_investments 1          # simulation, projet 1
    python manage.py fix_subprojects_group_investments 1 --apply  # applique
"""
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from administrativelevels.models import Project
from investments.models import GroupInvestment, Investment
from administrativelevels.management.commands.priorities_sync_helpers import (
    AdministrativeLevelIndex,
    find_or_create_group_investment,
)


class Command(BaseCommand):
    help = "Répare les liens ouvrage MIS -> marché 1.2a (simulation par défaut, --apply pour écrire)."

    def add_arguments(self, parser):
        parser.add_argument('project_id', type=int, nargs='?', default=None, help="ID du projet (tous si absent).")
        parser.add_argument('--apply', action='store_true', default=False, help="Écrit les corrections en base.")

    def handle(self, *args, **options):
        apply = options['apply']
        projects = Project.objects.all()
        if options['project_id']:
            projects = projects.filter(pk=options['project_id'])
            if not projects.exists():
                raise CommandError(f"Projet {options['project_id']} introuvable.")

        mode = "APPLICATION" if apply else "SIMULATION (rien n'est écrit)"
        self.stdout.write(self.style.WARNING(f"=== {mode} ==="))

        with transaction.atomic():
            index = AdministrativeLevelIndex()
            for project in projects:
                self.fix_project(project, index)
            if not apply:
                transaction.set_rollback(True)

        self.stdout.write(self.style.SUCCESS(
            "Corrections appliquées." if apply else "Simulation terminée. Relancer avec --apply pour écrire."
        ))

    def fix_project(self, project, index):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\n== Projet {project.id} {project.name}"))

        # 1) Ouvrages MIS 1.2a reliés à un marché d'un autre canton (ou sans marché)
        investments = (
            Investment.objects
            .filter(funded_by=project, component__project=project, component__short_name__iexact='1.2a')
            .exclude(imported_project_id__isnull=True).exclude(imported_project_id='')
            .select_related('administrative_level__parent', 'group_investment', 'component')
        )
        relinked, manual, old_groups = 0, [], set()
        for inv in investments:
            village = inv.administrative_level
            canton = village.parent if village else None
            gi = inv.group_investment
            if not canton or (gi and gi.administrative_level_id == canton.id):
                continue

            new_gi = find_or_create_group_investment(
                index, inv.description or inv.title, village.name, village, inv.component, project,
            )
            if not new_gi or new_gi.administrative_level_id not in (None, canton.id):
                manual.append((inv, gi, new_gi))
                continue
            if not new_gi.administrative_level or not new_gi.lieu:
                new_gi.administrative_level = new_gi.administrative_level or canton
                new_gi.lieu = new_gi.lieu or village
                new_gi.save()

            self.stdout.write(
                f"  relier  inv {inv.id} {inv.imported_project_id} [{village} / {canton}] : "
                f"{gi.id if gi else None} '{gi.title if gi else ''}' ({gi.administrative_level if gi else ''}) "
                f"-> {new_gi.id} '{new_gi.title}' ({new_gi.administrative_level})"
            )
            if gi:
                old_groups.add(gi.id)
            inv.group_investment = new_gi
            inv.save(update_fields=['group_investment'])
            new_gi.refresh_ranking()
            relinked += 1

        for inv, gi, new_gi in manual:
            self.stdout.write(self.style.ERROR(
                f"  À VÉRIFIER À LA MAIN inv {inv.id} {inv.imported_project_id} [{inv.administrative_level}] "
                f"marché actuel {gi.id if gi else None} '{gi.title if gi else ''}', "
                f"proposé {new_gi.id if new_gi else None} '{new_gi.title if new_gi else ''}' "
                f"({new_gi.administrative_level if new_gi else ''})"
            ))

        # 2) Marchés composés uniquement d'ouvrages MIS dont canton/lieu ne correspondent pas
        fixed_groups = 0
        for gi in GroupInvestment.objects.filter(component__project=project, component__short_name__iexact='1.2a'):
            invs = list(gi.investments.select_related('administrative_level__parent'))
            if not invs or any(not i.imported_project_id for i in invs):
                continue
            villages = Counter(i.administrative_level for i in invs if i.administrative_level)
            if not villages:
                continue
            village, _ = villages.most_common(1)[0]
            if gi.administrative_level_id == village.parent_id and gi.lieu_id == village.id:
                continue
            warn = " (plusieurs villages : vérifier)" if len(villages) > 1 else ""
            self.stdout.write(
                f"  marché  {gi.id} '{gi.title}' : canton {gi.administrative_level} -> {village.parent}, "
                f"lieu {gi.lieu} -> {village}{warn}"
            )
            gi.administrative_level, gi.lieu = village.parent, village
            gi.save(update_fields=['administrative_level', 'lieu'])
            fixed_groups += 1

        # 3) Anciens marchés vidés par l'étape 1 : signalés seulement, jamais supprimés
        emptied = GroupInvestment.objects.filter(id__in=old_groups, investments__isnull=True)
        for gi in emptied:
            self.stdout.write(self.style.WARNING(f"  marché devenu vide (non supprimé) {gi.id} '{gi.title}'"))

        self.stdout.write(
            f"  Bilan : {relinked} ouvrage(s) relié(s), {len(manual)} à vérifier, "
            f"{fixed_groups} marché(s) corrigé(s), {emptied.count()} marché(s) devenu(s) vide(s)"
        )

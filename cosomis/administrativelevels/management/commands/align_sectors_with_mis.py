"""Aligne les Sector / Category déjà en base sur le référentiel des types d'ouvrage du MIS.

    python manage.py align_sectors_with_mis            # simulation : affiche, puis annule tout
    python manage.py align_sectors_with_mis --apply    # écrit

1. Category : les anciennes catégories du PDL prennent le nom du secteur MIS (Eau -> Hydraulique, Pistes -> Piste,
   Developpement–a–la–Base -> Action–sociale, Appui Economique -> Appui–economique, Marché et commerce -> Commerce...).
   Quand le secteur MIS existe déjà, l'ancienne catégorie y est fusionnée (Sector et Project.sectors déplacés).
2. Sector : les 179 types d'ouvrage du MIS existent, chacun dans la Category de son secteur.
3. Investment : chaque priorité dont le Sector est un libellé CouchDB (« Construction CMS »), un ancien nom de type
   ou un équipement de marché en texte libre passe sur le Sector du type MIS. Le titre ne change pas.
   Les priorités financées (imported_project_id) prennent le type exact de leur sous-projet au prochain
   sync_subprojects_from_api.
4. Type de travaux (WorksType) : les Investment qui n'en ont pas le prennent du début de leur titre
   (« Construction CMS » -> Construction, « Réhabilitation/équipement terrain foot » -> Réhabilitation et équipement).
5. Les Sector et Category devenus vides sont supprimés (jamais un Sector encore utilisé : la suppression est en
   cascade sur les Investment).

La commande peut être relancée : elle ne refait que ce qui reste à faire.
"""
from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db.models import Count

from administrativelevels.management.commands._apply import add_apply_argument, dry_run_unless_apply
from administrativelevels.mis_subproject_types import (
    MIS_SUBPROJECT_TYPES, TYPE_SECTOR, category_for_label, clear_cache, get_works_type, mis_category_name,
    normalize, sector_for_type, type_for_market_item, type_for_priority_label, works_type_from_label,
)
from administrativelevels.models import Category, Project, Sector
from investments.models import Investment


class Command(BaseCommand):
    help = "Aligne les Sector (types d'ouvrage) et Category (secteurs) du PDL sur le référentiel du MIS."

    def add_arguments(self, parser):
        add_apply_argument(parser)

    @dry_run_unless_apply
    def handle(self, *args, **options):
        clear_cache()
        from administrativelevels.management.commands.priorities_sync_helpers import clear_caches
        clear_caches()
        self.align_categories()
        clear_cache()
        type_sector_ids = self.ensure_type_sectors()
        self.merge_duplicate_sectors(type_sector_ids)
        self.move_investments(type_sector_ids)
        self.fill_works_types()
        self.delete_empty()
        self.stdout.write(self.style.SUCCESS("Alignement terminé."))

    # --- 1. Category ------------------------------------------------------------------------------------------------
    def align_categories(self):
        for category in list(Category.objects.order_by('id')):
            target_name = mis_category_name(category.name)
            if target_name == category.name:
                continue
            target = Category.objects.filter(name=target_name).exclude(pk=category.pk).order_by('id').first()
            if target is None:
                self.stdout.write(f"Category renommée : {category.name} -> {target_name}")
                category.name = target_name
                category.save(update_fields=['name'])
                continue
            moved = Sector.objects.filter(category=category).update(category=target)
            for project in Project.objects.filter(sectors=category):
                project.sectors.add(target)
                project.sectors.remove(category)
            self.stdout.write(f"Category fusionnée : {category.name} -> {target_name} ({moved} Sector)")
            category.delete()  # vide : ses Sector ont été déplacés

    # --- 2. Sector des types MIS ------------------------------------------------------------------------------------
    def ensure_type_sectors(self):
        before = set(Sector.objects.values_list('id', flat=True))
        ids = {sector_for_type(name).id for name, _, _ in MIS_SUBPROJECT_TYPES}
        self.stdout.write(f"Types d'ouvrage MIS : {len(ids)} Sector, dont {len(ids - before)} créé(s).")
        return ids

    def merge_duplicate_sectors(self, type_sector_ids):
        """Sector de même nom (aux accents/casse près) : regroupés sur un seul (celui du type MIS s'il y en a un)."""
        groups = defaultdict(list)
        for sector in Sector.objects.order_by('id'):
            groups[normalize(sector.name)].append(sector)
        for sectors in groups.values():
            if len(sectors) < 2:
                continue
            keep = next((s for s in sectors if s.id in type_sector_ids), sectors[0])
            for sector in sectors:
                if sector.id != keep.id:
                    moved = Investment.objects.filter(sector=sector).update(sector=keep)
                    self.stdout.write(f"Sector en double : {sector.name} (#{sector.id}) -> #{keep.id} ({moved} Investment)")

    # --- 3. Investment ----------------------------------------------------------------------------------------------
    def target_type(self, sector):
        found = type_for_priority_label(sector.name)
        if found:
            return found
        if sector.category.name == 'Commerce':
            return type_for_market_item(sector.name)
        return None

    def move_investments(self, type_sector_ids):
        moves = defaultdict(int)
        kept = 0
        sectors = (Sector.objects.exclude(id__in=type_sector_ids).select_related('category')
                   .annotate(n=Count('investments')).order_by('category__name', 'name'))
        for sector in sectors:
            type_name = self.target_type(sector)
            if type_name:
                target = sector_for_type(type_name)
                moved = Investment.objects.filter(sector=sector).update(sector=target)
                if moved:
                    moves[(sector.name, type_name, TYPE_SECTOR[type_name])] += moved
                continue
            # pas de type MIS : le libellé reste son propre Sector, dans la bonne Category
            category_name = category_for_label(sector.name, sector.category.name)
            if sector.category.name != category_name:
                from administrativelevels.mis_subproject_types import get_category
                sector.category = get_category(category_name)
                sector.save(update_fields=['category'])
            kept += 1
            if sector.n:
                self.stdout.write(f"Sans type MIS (gardé) : {sector.name} [{category_name}] : {sector.n} Investment")

        for (label, type_name, category_name), n in sorted(moves.items()):
            self.stdout.write(f"{label} -> {type_name} [{category_name}] : {n} Investment")
        self.stdout.write(f"{sum(moves.values())} Investment déplacés, {kept} Sector sans type MIS gardés.")

    # --- 4. type de travaux -----------------------------------------------------------------------------------------
    def fill_works_types(self):
        by_works_type = defaultdict(list)
        missing = Investment.objects.filter(works_type__isnull=True).values_list('id', 'title', 'description')
        for pk, title, description in missing.iterator():
            name = works_type_from_label(title) or works_type_from_label(description)
            if name:
                by_works_type[name].append(pk)
        for name, ids in sorted(by_works_type.items()):
            works_type = get_works_type(name)
            for start in range(0, len(ids), 1000):
                Investment.objects.filter(id__in=ids[start:start + 1000]).update(works_type=works_type)
            self.stdout.write(f"Type de travaux {name} : {len(ids)} Investment")
        left = Investment.objects.filter(works_type__isnull=True).count()
        self.stdout.write(f"Sans type de travaux déductible du titre : {left} Investment")

    # --- 5. nettoyage -----------------------------------------------------------------------------------------------
    def delete_empty(self):
        empty_sectors = Sector.objects.annotate(n=Count('investments')).filter(n=0)
        type_names = set(TYPE_SECTOR)
        removable = [s.id for s in empty_sectors if s.name not in type_names and s.name != 'Autre']
        if removable:
            Sector.objects.filter(id__in=removable).delete()
        empty_categories = Category.objects.annotate(n=Count('sector')).filter(n=0, project__isnull=True)
        names = list(empty_categories.values_list('name', flat=True))
        empty_categories.delete()
        self.stdout.write(f"Supprimés : {len(removable)} Sector vide(s), {len(names)} Category vide(s) {names}")

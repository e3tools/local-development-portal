"""Move misfiled infrastructure needs to their own sectors.

Corridors / grazing areas, water retention works and market-wide
rehabilitations were filed under catch-all sectors (Production animale /
Aménagement, Autre…) or plainly wrong ones, priced like something else.
This command creates the three sectors when missing and moves the matching
investments there, by keywords in the title.

Guards:
  - only sub-components 1.1 / 1.2a: in 1.2b / 1.3 a sub-project is group
    support (≈ 2.5 M) whatever its title, it stays where it is;
  - work already done by staff on the category review page is never
    overwritten: investments marked verified, or with any sector change made
    by a user, are left alone (the count is reported), and a row a colleague
    edits while the command runs keeps their answer;
  - water points ("Accès à l'eau") are never moved to corridors / retention;
  - market rehabilitation only in 1.2a, the arrondissement level.

Each move is logged as an InvestmentSectorChange without user, so it can be
undone from /investments/category-review/. Running it again moves nothing.
"""

import re
import unicodedata
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from administrativelevels.models import Category, Sector
from investments.constants import estimated_cost_for
from investments.models import Investment, InvestmentSectorChange

CORRIDOR = ("Production animale", "Couloir de passage / aire de pâturage")
RETENTION = ("Accès à l'eau", "Retenue d'eau / surcreusement")
MARKET = ("Infrastructure marchande", "Réhabilitation de marché d'arrondissement")

WATER_CATEGORY = "Accès à l'eau"

# (target, title pattern, title exclusions, allowed sub-components,
#  may move from the water category). First matching rule wins.
RULES = [
    (
        MARKET,
        # The market itself is the object: "Réhabilitation du marché…",
        # "Aménager le marché de…", not "hangar / boutiques dans le marché".
        r"^[\W\d]*(rehabilit\w*|renov\w*|reamenag\w*|amenag\w*|elargi\w*|extension"
        r"|modernis\w*|construction|construire|realisation|refection)\s+"
        r"(du|le|d un|de la|des)?\s*(infrastructures? marchandes? du )?marche\b",
        r"betail",
        {"1.2a"},
        True,
    ),
    (
        RETENTION,
        r"surcreus|\bretenues?\b|barrage|lac collinaire"
        r"|\bmares?\s+(d eau|artificielle|multifonction\w*|pastorale)",
        r"forage|pompe|\bpea\b|poste d eau|adduction",
        {"1.1", "1.2a"},
        False,
    ),
    (
        CORRIDOR,
        r"couloir|aires? de (paturage|pature|repos|stationnement)|paturage|transhum"
        r"|espaces? pastora|ressources pastorales|piste\w* (pastorale|a betail|des animaux)",
        # A market corridor is not a cattle corridor; awareness sessions are
        # not works.
        r"\bmarche\b|^\W*(organisation|organiser)\b.*sensibilis",
        {"1.1", "1.2a"},
        False,
    ),
]
COMPILED = [
    (target, re.compile(pattern), re.compile(exclude), sub_components, from_water)
    for target, pattern, exclude, sub_components, from_water in RULES
]


def normalize(text):
    """Lower case, no accents, punctuation as spaces ("d’eau" -> "d eau")."""
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    text = text.encode("ascii", "ignore").decode()
    return re.sub(r"[^\w]+", " ", text).strip()


def target_for(investment):
    """The (category, sector) an investment should move to, or None."""
    title = normalize(investment.title)
    in_water = investment.sector.category.name.strip() == WATER_CATEGORY
    for target, pattern, exclude, sub_components, from_water in COMPILED:
        if (investment.sub_component or "").strip() not in sub_components:
            continue
        if in_water and not from_water:
            continue
        if pattern.search(title) and not exclude.search(title):
            return target
    return None


def reviewed_by_staff_ids():
    """Investments a colleague already worked on in the category review page:
    any sector change (or undo) made by a user, even if no longer verified."""
    return set(
        InvestmentSectorChange.objects.filter(changed_by__isnull=False)
        .values_list("investment_id", flat=True)
    )


def ensure_sectors():
    """Create the target sectors (and categories) when missing."""
    sectors = {}
    for category_name, sector_name in (CORRIDOR, RETENTION, MARKET):
        category = Category.objects.filter(name__iexact=category_name).first()
        if category is None:
            category = Category.objects.create(name=category_name)
        sector, _ = Sector.objects.get_or_create(
            name=sector_name, category=category,
            defaults={"description": sector_name},
        )
        sectors[(category_name, sector_name)] = sector
    return sectors


class Command(BaseCommand):
    help = "Move corridors, water retention works and market rehabilitations to their own sectors"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Show the moves without writing anything")
        parser.add_argument("--export", metavar="XLSX",
                            help="Write the list of moves to this Excel file")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        with transaction.atomic():
            sectors = ensure_sectors()
            touched = reviewed_by_staff_ids()
            moves, spared = [], 0
            candidates = Investment.all_objects.select_related(
                "sector__category", "administrative_level"
            )
            for inv in candidates.iterator():
                target = target_for(inv)
                if target is None:
                    continue
                new_sector = sectors[target]
                if inv.sector_id == new_sector.id:
                    continue
                if inv.category_verified_at is not None or inv.id in touched:
                    spared += 1
                    continue
                moves.append((inv, new_sector))

            moved = []
            for inv, new_sector in moves:
                new_cost = estimated_cost_for(new_sector.category.name, new_sector.name)
                # Conditional update: if a colleague verified or moved this
                # investment since it was read, their answer wins.
                updated = Investment.all_objects.filter(
                    pk=inv.pk, sector_id=inv.sector_id, category_verified_at__isnull=True,
                ).update(sector=new_sector, estimated_cost=new_cost, updated_date=timezone.now())
                if not updated:
                    spared += 1
                    continue
                InvestmentSectorChange.objects.create(
                    investment=inv, old_sector_id=inv.sector_id, new_sector=new_sector,
                    old_estimated_cost=inv.estimated_cost, new_estimated_cost=new_cost,
                    changed_by=None,
                )
                inv.old_label = f"{inv.sector.category.name.strip()} / {inv.sector.name}"
                inv.old_cost = inv.estimated_cost
                inv.sector = new_sector
                inv.estimated_cost = new_cost
                moved.append((inv, new_sector))

            if dry_run:
                transaction.set_rollback(True)

        moves = moved
        if spared:
            self.stdout.write(self.style.WARNING(
                f"{spared} matching investments left untouched: already reviewed "
                "on the category review page"
            ))
        self._report(moves, dry_run)
        if options["export"]:
            self._export(moves, options["export"])

    def _report(self, moves, dry_run):
        flows = Counter((inv.old_label, inv.sector.name) for inv, _ in moves)
        for (old, new), n in sorted(flows.items(), key=lambda item: (item[0][1], -item[1])):
            self.stdout.write(f"  {n:5}  {old}  ->  {new}")
        per_target = Counter(inv.sector.name for inv, _ in moves)
        for name, n in sorted(per_target.items()):
            self.stdout.write(f"  -> {name}: {n}")
        delta = sum(inv.estimated_cost - inv.old_cost for inv, _ in moves)
        verb = "would move" if dry_run else "moved"
        self.stdout.write(self.style.SUCCESS(
            f"{len(moves)} investments {verb}. Estimated cost change: {delta:+,} FCFA"
        ))

    def _export(self, moves, path):
        import pandas as pd

        rows = [{
            "id": inv.id,
            "titre": inv.title,
            "village": inv.administrative_level.name if inv.administrative_level else "",
            "sous_composante": inv.sub_component,
            "statut": inv.get_project_status_display(),
            "ancien_secteur": inv.old_label,
            "nouveau_secteur": inv.sector.name,
            "ancien_cout": inv.old_cost,
            "nouveau_cout": inv.estimated_cost,
        } for inv, _ in moves]
        pd.DataFrame(rows).sort_values(["nouveau_secteur", "ancien_secteur", "titre"]).to_excel(path, index=False)
        self.stdout.write(f"Moves written to {path}")

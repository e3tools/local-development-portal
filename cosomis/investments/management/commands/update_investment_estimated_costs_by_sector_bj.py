from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction

from administrativelevels.models import Sector
from investments.constants import estimated_cost_for, has_estimated_cost
from investments.models import Investment


class Command(BaseCommand):
    help = (
        "Set estimated_cost of every investment (funded or not) to the flat "
        "cost of its category/sector (investments/constants.py)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show the changes per sector without writing anything",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]

        target = {}
        missing = []
        for sector in Sector.objects.select_related("category"):
            target[sector.id] = estimated_cost_for(sector.category.name, sector.name)
            if not has_estimated_cost(sector.category.name, sector.name):
                missing.append(f"{sector.category.name.strip()} / {sector.name}")

        # Per sector: count, old costs seen, rows to change.
        summary = defaultdict(lambda: {"n": 0, "old": set(), "changed": 0})
        to_update = []
        old_total = new_total = 0
        for inv in Investment.all_objects.only("id", "sector_id", "estimated_cost").iterator():
            new_cost = target[inv.sector_id]
            row = summary[inv.sector_id]
            row["n"] += 1
            row["old"].add(inv.estimated_cost)
            old_total += inv.estimated_cost
            new_total += new_cost
            if inv.estimated_cost != new_cost:
                row["changed"] += 1
                inv.estimated_cost = new_cost
                to_update.append(inv)

        sectors = {s.id: s for s in Sector.objects.select_related("category")}
        for sector_id, row in sorted(
            summary.items(),
            key=lambda item: (sectors[item[0]].category.name.strip(), sectors[item[0]].name),
        ):
            if not row["changed"]:
                continue
            sector = sectors[sector_id]
            old = ", ".join(f"{c:,}" for c in sorted(row["old"]))
            self.stdout.write(
                f"  {sector.category.name.strip()} / {sector.name}: "
                f"{old} -> {target[sector_id]:,}  ({row['changed']}/{row['n']} investments)"
            )

        if not dry_run and to_update:
            with transaction.atomic():
                Investment.all_objects.bulk_update(to_update, ["estimated_cost"], batch_size=1000)

        verb = "would change" if dry_run else "changed"
        self.stdout.write(self.style.SUCCESS(
            f"{len(to_update)} investments {verb}. "
            f"Total estimated cost: {old_total:,} -> {new_total:,} FCFA"
        ))
        if missing:
            self.stdout.write(self.style.WARNING(
                "Sectors without explicit cost (default applied): " + "; ".join(sorted(missing))
            ))

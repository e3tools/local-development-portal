"""Mark the needs already covered by a funded sub-project.

Sub-component 1.2a is the arrondissement level: villages of the same
arrondissement often voiced the same need (e.g. rehabilitating its market),
and COSO funds one sub-project per arrondissement. An unfunded 1.2a need is
covered when a funded 1.2a sub-project of the same arrondissement has the
same sector: it gets project_status COVERED and covered_by = that
sub-project. The default manager then hides it from lists, totals and carts;
the village profile still shows it, as covered.

Not touched: needs a partner has put in a cart or positioning (counted).
Village-level sub-components (1.1, 1.2b, 1.3) are left alone: two needs of
one sector in a village are different groups or works, not duplicates.

--revert puts every covered need back to "not funded". Running the command
again marks nothing new.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from investments.models import Investment, PackageFundedInvestment

SUB_COMPONENT = "1.2a"


def covered_needs():
    """[(need, funded_sub_project)] for the unfunded needs to mark."""
    rows = (
        Investment.all_objects
        .filter(sub_component=SUB_COMPONENT)
        .exclude(project_status=Investment.COVERED)
        .select_related("administrative_level", "sector")
    )
    funded, unfunded = {}, []
    for inv in rows.order_by("id"):
        key = (inv.administrative_level.parent_id, inv.sector_id)
        if inv.project_status in Investment.FUNDED_STATUSES:
            funded.setdefault(key, inv)
        elif inv.project_status == Investment.NOT_FUNDED:
            unfunded.append((key, inv))
    return [(inv, funded[key]) for key, inv in unfunded
            if key[0] is not None and key in funded]


class Command(BaseCommand):
    help = "Mark 1.2a needs already covered by a funded sub-project of the same arrondissement"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Show what would change without writing anything")
        parser.add_argument("--revert", action="store_true",
                            help="Put every covered need back to 'not funded'")
        parser.add_argument("--export", metavar="XLSX",
                            help="Write the list of covered needs to this Excel file")

    def handle(self, *args, **options):
        if options["revert"]:
            return self._revert(options["dry_run"])

        pairs = covered_needs()
        in_carts = set(
            PackageFundedInvestment.objects
            .filter(investment_id__in=[need.id for need, _ in pairs])
            .values_list("investment_id", flat=True)
        )
        to_mark = [(need, by) for need, by in pairs if need.id not in in_carts]

        if not options["dry_run"]:
            with transaction.atomic():
                for need, by in to_mark:
                    # Conditional: a need funded in the meantime stays funded.
                    Investment.all_objects.filter(
                        pk=need.pk, project_status=Investment.NOT_FUNDED,
                    ).update(project_status=Investment.COVERED, covered_by=by)

        if in_carts:
            self.stdout.write(self.style.WARNING(
                f"{len(in_carts)} covered needs left as they are: in a partner cart or positioning"
            ))
        per_sector = {}
        for need, _ in to_mark:
            per_sector[need.sector.name] = per_sector.get(need.sector.name, 0) + 1
        for name, n in sorted(per_sector.items()):
            self.stdout.write(f"  {n:5}  {name}")
        cost = sum(need.estimated_cost for need, _ in to_mark)
        verb = "would be marked" if options["dry_run"] else "marked"
        self.stdout.write(self.style.SUCCESS(
            f"{len(to_mark)} needs {verb} as covered "
            f"({len({by.id for _, by in to_mark})} funded sub-projects). "
            f"Needs total: -{cost:,} FCFA"
        ))
        if options["export"]:
            self._export(to_mark, options["export"])

    def _revert(self, dry_run):
        covered = Investment.all_objects.filter(project_status=Investment.COVERED)
        count = covered.count()
        if not dry_run:
            covered.update(project_status=Investment.NOT_FUNDED, covered_by=None)
        verb = "would be put back" if dry_run else "put back"
        self.stdout.write(self.style.SUCCESS(f"{count} covered needs {verb} to 'not funded'"))

    def _export(self, pairs, path):
        import pandas as pd

        rows = [{
            "id": need.id,
            "titre": need.title,
            "village": need.administrative_level.name,
            "secteur": need.sector.name,
            "cout": need.estimated_cost,
            "couvert_par_id": by.id,
            "couvert_par_titre": by.title,
            "couvert_par_village": by.administrative_level.name,
        } for need, by in pairs]
        pd.DataFrame(rows).sort_values(["couvert_par_id", "village"]).to_excel(path, index=False)
        self.stdout.write(f"Covered needs written to {path}")

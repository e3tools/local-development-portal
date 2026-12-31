"""
Pipeline stage 4 — read-only sector/cost categorization of besoins that
reached this point without a funded match (stage-3 NO_MATCH) or that are
funded but still lack a Sector (stage-3 MATCH — Excel has no Sector/
Category taxonomy, only free-text "Sous-secteur d'activité").

Never writes to the database. Reads the stage-3 JSON and adds a
`categorization` block:
  - sector_name / category_name: best guess, or "Autre" if nothing matched.
  - confidence: "exact" (historical priority_to_sector_mapping.json hit),
    "high"/"medium" (keyword rule), or "low" (no rule matched — Autre).
  - estimated_cost: real Excel cost for funded rows, else
    estimated_cost_for(category, sector) (same table as
    update_investment_estimated_costs_by_sector_bj), else DEFAULT_ESTIMATED_COST.

Rows still sitting in MATCH/REVIEW/CONFLICT from stage 2 (already-in-DB
candidates) are passed through unchanged — they don't need a sector guess,
they need your manual arbitration first.

Usage:
    python manage.py categorize_candidates_bj \
        --in new_needs_excel_matched_bj.json \
        --out new_needs_categorized_bj.json
"""
import json

from django.core.management.base import BaseCommand

from administrativelevels.models import Sector
from investments.constants import estimated_cost_for
from investments.sector_guess import guess_sector, nk


class Command(BaseCommand):
    help = (
        "Stage 4 (read-only): assign a best-guess Sector/Category and "
        "estimated cost to besoins that have no funded match (final "
        "NO_MATCH) or are funded via Excel but still lack a Sector. Never "
        "writes to the database."
    )

    def add_arguments(self, parser):
        parser.add_argument("--in", dest="in_path", default="new_needs_excel_matched_bj.json")
        parser.add_argument("--out", dest="out_path", default="new_needs_categorized_bj.json")

    def handle(self, *args, **options):
        with open(options["in_path"], encoding="utf-8") as f:
            rows = json.load(f)

        try:
            with open("config_data/priority_to_sector_mapping.json", encoding="utf-8") as f:
                exact_mapping = json.load(f)
        except FileNotFoundError:
            exact_mapping = {}
        exact_mapping_norm = {nk(k): v for k, v in exact_mapping.items()}

        sector_cache = {}

        def resolve_sector_fk(sector_name, category_name):
            key = (sector_name, category_name)
            if key in sector_cache:
                return sector_cache[key]
            qs = Sector.objects.select_related("category").filter(name=sector_name)
            if category_name:
                qs = qs.filter(category__name=category_name)
            sector = qs.first() or Sector.objects.select_related("category").filter(name="Autre").first()
            sector_cache[key] = sector
            return sector

        stats = {"exact": 0, "high": 0, "medium": 0, "low": 0}
        out_rows = []

        for row in rows:
            em = row.get("excel_match")
            dm = row.get("db_match", {})

            cap_override = row.get("capacity_override", {})
            needs_categorization = (
                cap_override.get("reason") == "under_capacity_no_arbitration"
                or (
                    not cap_override.get("applied")
                    and (
                        (em is not None and em["status"] in ("MATCH", "NO_MATCH"))
                        or (em is None and dm.get("status") == "NO_MATCH")
                    )
                )
            )

            if not needs_categorization:
                out_rows.append(row)
                continue

            title_raw = row["title_raw"]
            exact_hit = exact_mapping_norm.get(nk(title_raw))

            if exact_hit:
                sector_name, category_name, confidence = exact_hit, None, "exact"
            else:
                sector_name, category_name, confidence = guess_sector(title_raw)

            stats[confidence] += 1
            sector = resolve_sector_fk(sector_name, category_name)

            is_funded = em is not None and em["status"] == "MATCH"
            if is_funded and em.get("cost"):
                try:
                    estimated_cost = int(float(str(em["cost"]).replace(" ", "").replace("\xa0", "")))
                except (ValueError, TypeError):
                    estimated_cost = estimated_cost_for(sector.category.name, sector.name)
            else:
                estimated_cost = estimated_cost_for(sector.category.name, sector.name)

            out_rows.append({
                **row,
                "categorization": {
                    "sector_id": sector.id,
                    "sector_name": sector.name,
                    "category_name": sector.category.name,
                    "confidence": confidence,
                    "estimated_cost": estimated_cost,
                    "funded": is_funded,
                },
            })

        with open(options["out_path"], "w", encoding="utf-8") as f:
            json.dump(out_rows, f, ensure_ascii=False, indent=2)

        self.stdout.write(self.style.SUCCESS(
            f"Categorized — exact: {stats['exact']} | high: {stats['high']} | "
            f"medium: {stats['medium']} | low (Autre): {stats['low']} | "
            f"written to {options['out_path']}"
        ))

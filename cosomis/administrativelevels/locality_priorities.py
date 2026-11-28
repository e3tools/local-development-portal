"""
"Priorities" tab shared by the non-village locality profiles
(arrondissement, commune, department, country).

It lists the needs (investments) of every village below the profile's level,
funded or not, with:

- a cascading administrative filter limited to the profile's subtree
  (on a department: commune -> arrondissement -> village);
- category / sector, endorsed-by group, climate contribution, funding status
  and village-ranking filters, plus a search in the title;
- server-side pagination and totals for the current filters.

Everything reads the GET parameters, so the HTMX partial and its links are
plain querystrings.
"""

from functools import cached_property

from django.core.paginator import Paginator
from django.db.models import Case, Count, F, IntegerField, Q, Sum, Value, When

from administrativelevels.locality import descendant_village_ids  # noqa: F401 (re-exported)
from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments import filters as need_filters
from investments.models import Investment

PAGE_SIZE = 25

# Choices shared with the investments page and the dashboard.
SUBPOPULATIONS = need_filters.SUBPOPULATIONS
FUNDING_STATUSES = need_filters.FUNDING_STATUSES
RANKINGS = need_filters.RANKINGS

FILTER_KEYS = (
    "q", "category", "sector", "endorsed", "climate", "status", "ranking",
)


class LocalityPriorities:
    def __init__(self, level, params):
        self.level = level
        self.params = params

    # --- administrative cascade -------------------------------------------

    def _param_id(self, key):
        value = self.params.get(key, "")
        return int(value) if value.isdigit() else None

    def _param_ids(self, key):
        return [int(v) for v in self.params.getlist(key) if v.isdigit()]

    @cached_property
    def adm_selects(self):
        """One select per level below the profile, down to the villages.

        Select i is named `adm-<i>` and lists the children of the value chosen
        in select i-1 (or of the profile for i = 1). A value that is not a child
        of the previous choice is ignored, as is everything after it, so a
        stale lower value never survives a change of a higher one.
        """
        selects = []
        parent = self.level
        depth = 1
        while parent is not None and not parent.is_village():
            options = list(parent.children.order_by("name").only("id", "name", "type"))
            if not options:
                break
            chosen_id = self._param_id(f"adm-{depth}")
            chosen = next((o for o in options if o.id == chosen_id), None)
            selects.append({
                "name": f"adm-{depth}",
                "label": AdministrativeLevel.label_for_type(options[0].type),
                "options": options,
                "selected": chosen.id if chosen else None,
            })
            if chosen is None:
                break
            parent = chosen
            depth += 1
        return selects

    @cached_property
    def selected_level(self):
        """Deepest level chosen in the cascade, or the profile itself."""
        chosen = self.level
        for select in self.adm_selects:
            if select["selected"]:
                chosen = next(o for o in select["options"] if o.id == select["selected"])
        return chosen

    # --- queryset ------------------------------------------------------------

    def base_queryset(self):
        return Investment.objects.filter(
            administrative_level_id__in=descendant_village_ids(self.selected_level)
        )

    @cached_property
    def _filtered(self):
        qs = self.base_queryset()
        p = self.params

        search = p.get("q", "").strip()
        if search:
            qs = qs.filter(title__icontains=search)

        categories = self._param_ids("category")
        if categories:
            qs = qs.filter(sector__category_id__in=categories)
            # Types left over from a sector that is no longer selected are ignored.
            sectors = list(
                Sector.objects.filter(id__in=self._param_ids("sector"), category_id__in=categories)
                .values_list("id", flat=True)
            )
            if sectors:
                qs = qs.filter(sector_id__in=sectors)

        qs = qs.filter(need_filters.subpopulation_q(p.getlist("endorsed")))

        climate = p.get("climate", "")
        if climate in ("yes", "no"):
            qs = qs.filter(climate_contribution=(climate == "yes"))

        statuses = need_filters.funding_statuses(p.getlist("status"))
        if statuses:
            qs = qs.filter(project_status__in=statuses)

        qs = qs.filter(need_filters.ranking_q(p.get("ranking", "")))

        return qs

    def filtered_queryset(self):
        return self._filtered.all()

    def ordered_queryset(self):
        return self.filtered_queryset().select_related(
            "administrative_level__parent__parent",
            "sector__category",
            "funded_by",
        ).annotate(
            funding_order=Case(
                When(project_status=Investment.NOT_FUNDED, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).order_by(
            "funding_order",
            F("ranking").asc(nulls_last=True),
            "administrative_level__name",
            "id",
        )

    # --- context ---------------------------------------------------------------

    def totals(self):
        return self.filtered_queryset().aggregate(
            count=Count("id"),
            cost=Sum("estimated_cost"),
            funded=Count("id", filter=~Q(project_status=Investment.NOT_FUNDED)),
            villages=Count("administrative_level", distinct=True),
        )

    def active_filter_count(self):
        adm = sum(1 for s in self.adm_selects if s["selected"])
        return adm + sum(1 for k in FILTER_KEYS if any(v.strip() for v in self.params.getlist(k)))

    def get_context(self):
        page = Paginator(self.ordered_queryset(), PAGE_SIZE).get_page(self.params.get("page"))
        categories = self._param_ids("category")
        querystring = self.params.copy()
        querystring.pop("page", None)
        return {
            "level": self.level,
            "adm_selects": self.adm_selects,
            "page_obj": page,
            "totals": self.totals(),
            "categories": Category.objects.order_by("name"),
            "sectors": Sector.objects.filter(category_id__in=categories).order_by("name") if categories else [],
            "subpopulations": SUBPOPULATIONS,
            "funding_statuses": FUNDING_STATUSES,
            "rankings": RANKINGS,
            "params": self.params,
            "selected": {
                "category": [str(i) for i in categories],
                "sector": self.params.getlist("sector"),
                "endorsed": self.params.getlist("endorsed"),
                "status": self.params.getlist("status"),
            },
            "querystring": querystring.urlencode(),
            "active_filter_count": self.active_filter_count(),
            # Show the arrondissement / commune under each village when they
            # sit below the profile's level.
            "show_arrondissement": not self.level.is_canton(),
            "show_commune": not (self.level.is_canton() or self.level.is_commune()),
        }

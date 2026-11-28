"""
Figures of a locality (village, arrondissement, commune, department,
country), always computed from the villages of its subtree.

    loc = Locality(level)
    loc.population()      # sums of the villages + village_count
    loc.needs()           # needs identified / funded / costs
    loc.planning_completion()
    loc.images()          # carousel
    loc.coordinates()     # villages with coordinates (maps)
    loc.children_with_stats()

The subtree is walked once (one query per tree level, villages included) and
reused by every
figure. Profile views and services must go through this class rather than
re-walking parents / children themselves.
"""

from functools import cached_property

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce

from administrativelevels.models import AdministrativeLevel, Task

# Canonical keys of population figures -> AdministrativeLevel fields.
POPULATION_FIELDS = {
    "total": "total_population",
    "men": "population_men",
    "women": "population_women",
    "young": "population_young",
    "elder": "population_elder",
    "handicap": "population_handicap",
    "agriculturist": "population_agriculturist",
    "pastoralist": "population_pastoralist",
    "minorities": "population_minorities",
}


def _walk(level):
    """Breadth-first walk below `level`, one query per depth. Villages are
    leaves, so their (empty) children are never fetched. Returns
    ([[ids of depth 1], [ids of depth 2], ...], [village ids])."""
    depths, villages = [], []
    frontier = [level.id]
    while frontier:
        rows = list(AdministrativeLevel.objects.filter(parent_id__in=frontier).values_list("id", "type"))
        if not rows:
            break
        depths.append([node_id for node_id, _ in rows])
        frontier = []
        for node_id, node_type in rows:
            if AdministrativeLevel.matches_type(node_type, AdministrativeLevel.VILLAGE):
                villages.append(node_id)
            else:
                frontier.append(node_id)
    return depths, villages


def descendant_ids_by_depth(level):
    """[[children ids], [grandchildren ids], ...] below `level`."""
    return Locality(level).ids_by_depth


def descendant_village_ids(level):
    """Ids of every village in the subtree of `level` (itself if it is a village)."""
    return Locality(level).village_ids


class Locality:
    def __init__(self, level):
        self.level = level

    # --- subtree -------------------------------------------------------------------

    @cached_property
    def _walked(self):
        return ([], [self.level.id]) if self.level.is_village() else _walk(self.level)

    @cached_property
    def ids_by_depth(self):
        return self._walked[0]

    @cached_property
    def subtree_ids(self):
        """The level itself and all its descendants."""
        return [self.level.id] + [i for depth in self.ids_by_depth for i in depth]

    @cached_property
    def village_ids(self):
        return self._walked[1]

    def villages(self):
        return AdministrativeLevel.objects.filter(id__in=self.village_ids)

    # --- figures -------------------------------------------------------------------

    def population(self):
        """Sums of the villages' population fields (canonical keys of
        POPULATION_FIELDS) and `village_count`."""
        figures = self.villages().aggregate(
            **{key: Coalesce(Sum(field), 0) for key, field in POPULATION_FIELDS.items()}
        )
        figures["village_count"] = len(self.village_ids)
        return figures

    def needs(self):
        """Needs (investments) of the villages: how many, in how many villages,
        how many funded, estimated and funded cost."""
        from investments.models import Investment

        funded = ~Q(project_status=Investment.NOT_FUNDED)
        summary = Investment.objects.filter(administrative_level_id__in=self.village_ids).aggregate(
            needs=Count("id"),
            funded=Count("id", filter=funded),
            cost=Coalesce(Sum("estimated_cost"), 0),
            funded_cost=Coalesce(Sum("estimated_cost", filter=funded), 0),
            villages_with_needs=Count("administrative_level", distinct=True),
        )
        summary["village_count"] = len(self.village_ids)
        summary["is_aggregate"] = not self.level.is_village()
        return summary

    def planning_completion(self):
        """Share of completed planning-cycle tasks of the villages, in %, or '-'."""
        tasks = Task.objects.filter(activity__phase__village_id__in=self.village_ids)
        total = tasks.count()
        if not total:
            return "-"
        return round(tasks.filter(status=Task.COMPLETED).count() * 100 / total, 2)

    def images(self):
        """Carousel context: photos of the subtree, completed sub-projects first."""
        from administrativelevels.carousel import images_context
        return images_context(self.subtree_ids)

    def coordinates(self):
        """A village: its own {name, id, coordinates} (or [] without coordinates).
        Any other level: the list of its villages that have coordinates."""
        level = self.level
        if level.is_village():
            if level.longitude is not None and level.latitude is not None:
                return {"name": level.name, "id": level.id,
                        "coordinates": [float(level.longitude), float(level.latitude)]}
            return []
        rows = (self.villages().exclude(longitude=None).exclude(latitude=None)
                .order_by("name").values("id", "name", "longitude", "latitude"))
        return [{"name": r["name"], "id": r["id"], "coordinates": [float(r["longitude"]), float(r["latitude"])]}
                for r in rows]

    def children_with_stats(self):
        """Direct children, each with `computed_village_count` and
        `computed_total_population` (villages of its subtree)."""
        children = list(self.level.children.all().order_by("name"))
        if not children:
            return children
        parent_map = dict(
            AdministrativeLevel.objects.filter(id__in=self.subtree_ids).values_list("id", "parent_id"))
        stats = {child.id: [0, 0] for child in children}
        for village in self.villages().values("id", "total_population"):
            node = village["id"]  # a village can itself be a direct child
            while node is not None and node not in stats:
                node = parent_map.get(node)
            if node is not None:
                stats[node][0] += 1
                stats[node][1] += village["total_population"] or 0
        for child in children:
            child.computed_village_count, child.computed_total_population = stats[child.id]
        return children

    def child_count(self, canonical_type):
        """Number of direct children of the given level type (e.g. the arrondissements of a commune)."""
        return self.level.children.filter(AdministrativeLevel.type_filter_q(canonical_type)).count()

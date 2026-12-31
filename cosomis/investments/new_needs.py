"""
New needs: found every night in the answers of the facilitators, then decided by hand.

A need is known by its place (locality, sub-component, rank): its title and its category
are changed by the staff afterwards, so they cannot be compared. One exception: an
unfunded need whose text looks like nothing in its sub-component has probably been
replaced by the facilitator, and is proposed. A decision is kept for ever and the need is
never proposed again.
"""

import json
from datetime import datetime, time
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from administrativelevels.models import Sector, Task
from investments.constants import estimated_cost_for
from investments.models import Investment, NewNeed
from investments.sector_guess import guess_sector, nk
from investments.text_match import similarity

LEDGER_PATH = Path(settings.BASE_DIR) / "config_data" / "resolved_needs_bj.json"
MAPPING_PATH = Path(settings.BASE_DIR) / "config_data" / "priority_to_sector_mapping.json"

SUB_COMPONENT_FIELDS = {
    "priorisationSC11": Investment.SUB_COMPONENT_11,
    "priorisationSC12A": Investment.SUB_COMPONENT_12A,
    "priorisationSC12B": Investment.SUB_COMPONENT_12B,
    "priorisationSC13": Investment.SUB_COMPONENT_13,
}

GROUP_FIELD_MAP = {
    "Jeunes":                   "endorsed_by_youth",
    "Groupe des jeunes":        "endorsed_by_youth",
    "Femmes":                   "endorsed_by_women",
    "Groupe des femmes":        "endorsed_by_women",
    "Éleveurs et Agriculteurs": "endorsed_by_agriculturist",
    "Groupe des éleveurs et agriculteurs": "endorsed_by_agriculturist",
    "Minorités ethniques":      "endorsed_by_pastoralist",
    "Notables & Chefferie":     "endorsed_by_chiefs",
    "Groupe des leaders/chefferie": "endorsed_by_chiefs",
}

# The form asks for this number of needs by locality and sub-component.
MAX_BY_SUB_COMPONENT = 5
# From this score, two titles probably speak of the same need.
ALIKE = 0.6
# Under this score with every need of the sub-component, the text is another need.
DIFFERENT = 0.4
DEFAULT_PROJECT = "COSO"
FUNDING_CHOICES = (
    Investment.NOT_FUNDED, Investment.FUNDED_NOT_STARTED, Investment.IN_PROGRESS, Investment.COMPLETED,
)


class DecisionError(Exception):
    """The need has already been decided, or its decision can no longer be undone."""


# --- collection ----------------------------------------------------------------------


def _clean(text):
    return " ".join(str(text or "").split()).strip("'").strip()


def read_needs():
    """{source key: values of NewNeed} of every need written in the answers."""
    found = {}
    tasks = Task.objects.filter(
        form_responses__0__has_any_keys=list(SUB_COMPONENT_FIELDS)
    ).exclude(no_sql_db_id=None).select_related("activity__phase")
    for task in tasks.order_by("pk"):
        for field, sub_component in SUB_COMPONENT_FIELDS.items():
            for ranking, answer in enumerate(task.form_responses[0].get(field) or [], start=1):
                title = _clean(answer.get("besoin")) if isinstance(answer, dict) else ""
                if not title:
                    continue
                found[f"{task.no_sql_db_id}:{sub_component}:{ranking}"] = {
                    "administrative_level_id": task.activity.phase.village_id,
                    "sub_component": sub_component,
                    "ranking": ranking,
                    "title": title,
                    "group": _clean(answer.get("groupe"))[:255],
                    "climate_text": _clean(answer.get("adaptationClimatique")),
                    "finished": task.status == Task.COMPLETED,
                }
    return found


class SectorGuesser:
    def __init__(self):
        self.sectors = list(Sector.objects.select_related("category").order_by("pk"))
        mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8")) if MAPPING_PATH.exists() else {}
        self.mapping = {nk(title): name for title, name in mapping.items()}

    def guess(self, title):
        """The likely Sector, or None: a wrong default would be validated by mistake."""
        name, category = self.mapping.get(nk(title)), None
        if name is None:
            name, category, _confidence = guess_sector(title)
        return next(
            (
                sector for sector in self.sectors
                if nk(sector.name) == nk(name) != "autre"
                and (category is None or nk(sector.category.name) == nk(category))
            ),
            None,
        )


def import_ledger():
    """The decisions made with the Excel files, before the page existed."""
    if not LEDGER_PATH.exists():
        return
    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    known = set(NewNeed.objects.values_list("source_key", flat=True))
    missing = {key: entry for key, entry in ledger.items() if key not in known}
    if not missing:
        return
    levels = dict(
        Task.objects.filter(no_sql_db_id__in={key.split(":")[0] for key in missing})
        .values_list("no_sql_db_id", "activity__phase__village_id")
    )
    created = dict(
        Investment.all_objects.filter(no_sql_id__in=missing).values_list("no_sql_id", "pk")
    )
    rows = []
    for key, entry in missing.items():
        task_key, sub_component, ranking = key.split(":")
        day = datetime.fromisoformat(entry["resolved_at"]).date()
        decision = entry["decision"]
        rows.append(NewNeed(
            source_key=key, administrative_level_id=levels.get(task_key),
            sub_component=sub_component, ranking=ranking, title=entry["title_raw"],
            status=NewNeed.CREATED if decision.startswith("CREATE_") else NewNeed.ALREADY_HANDLED,
            investment_id=created.get(key),
            note="Plus de 5 besoins dans la sous-composante" if "CAPACITY" in decision else "",
            decided_at=timezone.make_aware(datetime.combine(day, time(12))),
        ))
    NewNeed.objects.bulk_create(rows, batch_size=500)


def _is_in_portal(values, needs):
    """`needs`: (rank, status, title) of its locality and sub-component."""
    statuses = {status for ranking, status, _title in needs if ranking == values["ranking"]}
    if not statuses:
        return False
    if statuses != {Investment.NOT_FUNDED}:
        return True  # renamed when it was funded
    return any(similarity(values["title"], title) >= DIFFERENT for *_rest, title in needs)


@transaction.atomic
def collect_new_needs():
    """Look for new needs in the answers; returns how many were found."""
    import_ledger()
    found = read_needs()
    if not found:
        return 0
    guesser = SectorGuesser()
    portal = {}
    for level_id, sub_component, *need in Investment.all_objects.values_list(
        "administrative_level_id", "sub_component", "ranking", "project_status", "title"
    ):
        portal.setdefault((level_id, sub_component), []).append(need)

    decided, same_text = set(), set()
    for need in NewNeed.objects.all():
        values = found.get(need.source_key)
        if need.status != NewNeed.PENDING:
            decided.add(need.source_key)
        elif values is None or _is_in_portal(
            values, portal.get((values["administrative_level_id"], values["sub_component"]), [])
        ):
            need.delete()  # taken back by the facilitator, or added in another way
            continue
        elif (need.title, need.group, need.climate_text) != (
            values["title"], values["group"], values["climate_text"]
        ):
            if need.title != values["title"]:
                need.suggested_sector = guesser.guess(values["title"])
            need.title, need.group = values["title"], values["group"]
            need.climate_text = values["climate_text"]
            need.save()
        decided.add(need.source_key)
        same_text.add((need.administrative_level_id, need.sub_component, nk(need.title)))

    new = []
    for key, values in found.items():
        finished = values.pop("finished")
        place = (values["administrative_level_id"], values["sub_component"])
        # two facilitators of one locality can write the same need
        text = (*place, nk(values["title"]))
        if not finished or key in decided or text in same_text:
            continue
        if _is_in_portal(values, portal.get(place, [])):
            continue
        same_text.add(text)
        new.append(NewNeed(source_key=key, suggested_sector=guesser.guess(values["title"]), **values))
    NewNeed.objects.bulk_create(new, batch_size=500)
    return len(new)


# --- page ----------------------------------------------------------------------------


class NeedFilters:
    """The filters of the page, from a GET QueryDict."""

    TODO, DONE, ALL = "todo", "done", "all"

    def __init__(self, params):
        state = params.get("state", self.TODO)
        self.state = state if state in (self.TODO, self.DONE, self.ALL) else self.TODO
        self.query = params.get("q", "").strip()
        self.sub_component = params.get("sub-component", "")
        if self.sub_component not in dict(Investment.SUB_COMPONENT_CHOICES):
            self.sub_component = ""

    def base_queryset(self):
        needs = NewNeed.objects.all()
        if self.sub_component:
            needs = needs.filter(sub_component=self.sub_component)
        if self.query:
            words = Q(title__icontains=self.query)
            for level in ("", "parent__", "parent__parent__"):
                words |= Q(**{f"administrative_level__{level}name__icontains": self.query})
            needs = needs.filter(words)
        return needs

    def queryset(self):
        needs = with_card_data(self.base_queryset())
        # the needs of one village follow each other
        order = (
            "administrative_level__parent__parent__name", "administrative_level__parent__name",
            "administrative_level__name", "sub_component", "ranking", "pk",
        )
        if self.state == self.TODO:
            return needs.filter(status=NewNeed.PENDING).order_by(*order)
        if self.state == self.DONE:
            needs = needs.exclude(status=NewNeed.PENDING)
        return needs.order_by(F("decided_at").desc(nulls_first=True), *order)

    def progress(self):
        return self.base_queryset().aggregate(
            total=Count("pk"), decided=Count("pk", filter=~Q(status=NewNeed.PENDING))
        )


def with_card_data(needs):
    return needs.select_related(
        "administrative_level__parent__parent", "suggested_sector__category", "decided_by",
        "investment__sector__category", "investment__administrative_level", "investment__funded_by",
    )


def add_neighbours(needs):
    """Give each pending need what helps to decide: `neighbours`, the needs and
    sub-projects already in its locality (same sub-component, and the funded ones of the
    others), the one of the same rank then the most alike first; `same_count`, those of its
    sub-component; `is_changed`, the portal has another need at its rank."""
    pending = [need for need in needs if need.status == NewNeed.PENDING]
    by_level = {}
    investments = Investment.all_objects.filter(
        administrative_level_id__in={need.administrative_level_id for need in pending}
    ).select_related("sector__category", "funded_by")
    for investment in investments:
        by_level.setdefault(investment.administrative_level_id, []).append(investment)
    for need in pending:
        need.neighbours, need.same_count, need.is_changed = [], 0, False
        for investment in by_level.get(need.administrative_level_id, []):
            same = investment.sub_component == need.sub_component
            need.same_count += same
            same_place = same and investment.ranking == need.ranking
            need.is_changed |= same_place
            if same or investment.project_status != Investment.NOT_FUNDED:
                score = similarity(need.title, investment.title)
                need.neighbours.append({
                    "investment": investment, "alike": score >= ALIKE,
                    "score": round(score * 100), "same": same, "same_place": same_place,
                })
        need.neighbours.sort(key=lambda row: (-row["same_place"], -row["alike"], -row["same"], -row["score"]))
        need.is_full = need.same_count >= MAX_BY_SUB_COMPONENT
    return needs


# --- decisions -----------------------------------------------------------------------


def _lock(need, *statuses):
    need = NewNeed.objects.select_for_update().get(pk=need.pk)
    if need.status not in statuses:
        raise DecisionError
    return need


def _decide(need, user, **values):
    for name, value in values.items():
        setattr(need, name, value)
    need.decided_at, need.decided_by = timezone.now(), user
    need.save()
    return need


@transaction.atomic
def add_to_portal(need, user, title, sector, funding, project=None):
    """Create the real need, or the sub-project if it is funded. Its cost is the one of
    its category."""
    need = _lock(need, NewNeed.PENDING)
    funded = funding != Investment.NOT_FUNDED
    if Investment.all_objects.filter(no_sql_id=need.source_key).exists():
        raise DecisionError
    endorsed = GROUP_FIELD_MAP.get(need.group)
    investment = Investment.all_objects.create(
        title=title,
        description=need.group,
        administrative_level=need.administrative_level,
        sector=sector,
        sub_component=need.sub_component,
        ranking=need.ranking,
        estimated_cost=estimated_cost_for(sector.category.name, sector.name),
        investment_status=Investment.SUBPROJECT if funded else Investment.PRIORITY,
        project_status=funding,
        funded_by=project if funded else None,
        climate_contribution=bool(need.climate_text),
        climate_contribution_text=need.climate_text,
        duration=0,
        delays_consumed=0,
        physical_execution_rate=0,
        financial_implementation_rate=0,
        no_sql_id=need.source_key,
        # its category has just been chosen by hand
        category_verified_at=timezone.now(),
        category_verified_by=user,
        **({endorsed: True} if endorsed else {}),
    )
    return _decide(need, user, status=NewNeed.CREATED, investment=investment, note="")


@transaction.atomic
def mark_already_handled(need, user, investment=None, note=""):
    need = _lock(need, NewNeed.PENDING)
    return _decide(
        need, user, status=NewNeed.ALREADY_HANDLED, investment=investment, note=note[:255]
    )


def can_undo(need):
    """What was added can be taken back as long as nobody used it."""
    if need.status == NewNeed.ALREADY_HANDLED:
        return True
    investment = need.investment
    return bool(
        need.status == NewNeed.CREATED
        and need.decided_by_id
        and investment
        and investment.no_sql_id == need.source_key
        and not investment.packages.exists()
        and not investment.attachments.exists()
        and not investment.sector_changes.exists()
        and not Investment.all_objects.filter(covered_by=investment).exists()
        and not NewNeed.objects.filter(investment=investment).exclude(pk=need.pk).exists()
    )


@transaction.atomic
def undo_decision(need):
    """Put the need back in the list; the investment made from it is removed."""
    need = _lock(need, NewNeed.CREATED, NewNeed.ALREADY_HANDLED)
    if not can_undo(need):
        raise DecisionError
    investment = need.investment if need.status == NewNeed.CREATED else None
    need.status, need.investment, need.note = NewNeed.PENDING, None, ""
    need.decided_at = need.decided_by = None
    need.save()
    if investment:
        investment.delete()
    return need

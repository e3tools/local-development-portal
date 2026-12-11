"""Niveaux administratifs du PDL (régions -> villages) synchronisés depuis le SIG/MIS (commande 1_syncvillagegeneral).

Le SIG n'alimente plus la base CouchDB `administrative_levels` : les niveaux sont lus avec l'API
`POST {MIS_URL}/api/administrativelevels/get-administrative-levels-for-pdl/` (jeton MIS_API_KEY), qui renvoie
[{"id", "name", "type", "parent_id", "is_headquarters", "latitude", "longitude"}], parents avant enfants.

`id` (SIG) = `no_sql_db_id` (PDL) : c'est l'`administrative_id` que le SIG écrivait dans CouchDB, donc les niveaux
déjà en base sont retrouvés sans migration.

Un niveau du PDL absent du SIG n'est jamais supprimé (la suppression partirait en cascade sur ses priorités) :
il est seulement signalé.
"""
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings

from administrativelevels.models import AdministrativeLevel
from commands_runner.progress import iterate as progress_iter

MIS_ADMINISTRATIVE_LEVELS_PATH = '/api/administrativelevels/get-administrative-levels-for-pdl/'
TIMEOUT = 120

# Le PDL n'a pas de niveau « Country » : les régions sont ses racines.
COUNTRY = 'country'


class MisAdministrativeLevelsError(Exception):
    pass


def fetch_mis_administrative_levels(url=None):
    """Liste des niveaux du SIG ; MisAdministrativeLevelsError si le SIG ne répond pas correctement ou ne renvoie
    aucun niveau (on ne synchronise jamais à partir d'une liste vide)."""
    url = url or f"{settings.MIS_URL.rstrip('/')}{MIS_ADMINISTRATIVE_LEVELS_PATH}"
    try:
        response = requests.post(url, json={'token': settings.MIS_API_KEY}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise MisAdministrativeLevelsError(f"Le SIG est injoignable ({exc.__class__.__name__}) : {url}")
    if response.status_code != 200:
        raise MisAdministrativeLevelsError(f"Le SIG a répondu {response.status_code} : {response.text[:300]}")
    try:
        levels = [
            {
                'id': str(item['id']),
                'name': str(item['name'] or '').strip(),
                'type': str(item['type'] or '').strip(),
                'parent_id': str(item['parent_id']) if item.get('parent_id') is not None else None,
                'is_headquarters': bool(item.get('is_headquarters')),
                'latitude': _decimal(item.get('latitude')),
                'longitude': _decimal(item.get('longitude')),
            }
            for item in response.json()
        ]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MisAdministrativeLevelsError("La réponse du SIG est illisible.")
    if not levels:
        raise MisAdministrativeLevelsError("Le SIG n'a renvoyé aucun niveau administratif.")
    return levels


def _decimal(value):
    if value in (None, ''):
        return None
    try:
        return Decimal(str(value)).quantize(Decimal('0.000001'))
    except (InvalidOperation, ValueError):
        return None


@dataclass
class SyncResult:
    created: list = field(default_factory=list)
    updated: list = field(default_factory=list)
    unchanged: int = 0
    adopted: list = field(default_factory=list)  # niveau du PDL sans identifiant SIG, retrouvé par nom/parent/type
    conflicts: list = field(default_factory=list)  # (niveau SIG, niveau PDL qui a déjà ce nom/parent/type)
    without_parent: list = field(default_factory=list)  # parent absent du SIG et du PDL : niveau non créé
    missing_in_mis: list = field(default_factory=list)  # niveaux du PDL que le SIG ne connaît pas (non supprimés)


def sync_administrative_levels(levels):
    """Crée ou met à jour les AdministrativeLevel du PDL d'après `levels` (fetch_mis_administrative_levels)."""
    result = SyncResult()
    by_key = {}
    for level in AdministrativeLevel.objects.exclude(no_sql_db_id__isnull=True).exclude(no_sql_db_id=''):
        by_key.setdefault(level.no_sql_db_id, level)  # doublon éventuel : le premier créé est gardé

    mis_ids = {item['id'] for item in levels}
    country_ids = {item['id'] for item in levels if item['type'].lower() == COUNTRY}
    pending = [item for item in levels if item['type'].lower() != COUNTRY]
    # L'API met les parents devant ; les passes suivantes ne servent que si l'ordre n'est pas respecté.
    while pending:
        postponed = []
        for item in progress_iter(pending, "Niveaux administratifs", lambda i: i['name']):
            parent_id = None if item['parent_id'] in country_ids else item['parent_id']
            parent = by_key.get(parent_id) if parent_id else None
            if parent_id and parent is None:
                postponed.append(item)
                continue
            level = by_key.get(item['id'])
            if level is None:
                # même nom, parent et type (unique dans le PDL) : niveau créé à la main ou dont l'identifiant SIG
                # a changé ; il est rattaché au SIG au lieu d'être recréé en double
                same = _same_place(item, parent)
                if same is not None and same.no_sql_db_id not in mis_ids:
                    by_key.pop(same.no_sql_db_id, None)
                    same.no_sql_db_id = item['id']
                    same.save(update_fields=['no_sql_db_id', 'updated_date'])
                    by_key[item['id']] = same
                    _update(same, item, parent)
                    result.adopted.append(item)
                elif same is not None:
                    result.conflicts.append((item, same))
                else:
                    by_key[item['id']] = _create(item, parent)
                    result.created.append(item)
                continue
            same = _same_place(item, parent)
            if same is not None and same.pk != level.pk:
                result.conflicts.append((item, same))  # renommage ou déplacement impossible : place déjà prise
            elif _update(level, item, parent):
                result.updated.append(item)
            else:
                result.unchanged += 1
        if len(postponed) == len(pending):
            result.without_parent = postponed
            break
        pending = postponed

    result.missing_in_mis = list(
        AdministrativeLevel.objects.exclude(no_sql_db_id__in=mis_ids).exclude(type__iexact=COUNTRY)
        .order_by('type', 'name').values('id', 'name', 'type', 'no_sql_db_id')
    )
    return result


def _same_place(item, parent):
    return AdministrativeLevel.objects.filter(name=item['name'], type=item['type'], parent=parent).first()


def _create(item, parent):
    level = AdministrativeLevel(
        no_sql_db_id=item['id'], name=item['name'], type=item['type'], parent=parent,
        is_headquarters=item['is_headquarters'], latitude=item['latitude'], longitude=item['longitude'],
    )
    level.save()
    return level


def _update(level, item, parent):
    """Met à jour `level` ; True s'il a changé. Les coordonnées ne sont jamais effacées par un SIG qui n'en a pas."""
    wanted = {
        'name': item['name'],
        'type': item['type'],
        'parent_id': parent.pk if parent else None,
        'is_headquarters': item['is_headquarters'],
    }
    if item['latitude'] is not None and item['longitude'] is not None:
        wanted['latitude'] = item['latitude']
        wanted['longitude'] = item['longitude']
    changed = [name for name, value in wanted.items() if getattr(level, name) != value]
    if not changed:
        return False
    for name in changed:
        setattr(level, name, wanted[name])
    level.save(update_fields=changed + ['updated_date'])
    return True

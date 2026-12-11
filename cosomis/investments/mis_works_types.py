"""Comparaison des types de travaux du PDL (administrativelevels.WorksType) avec la liste du MIS/SIG.

L'API du MIS `POST {MIS_URL}/api/subprojects/get-works-types/` (jeton MIS_API_KEY) renvoie
[{"name": ..., "subprojects_count": ...}]. Utilisé par l'onglet « Types de travaux du MIS » des Anomalies de données.
"""
import requests
from django.conf import settings
from django.db.models import Count
from django.utils.translation import gettext_lazy as _

from administrativelevels.mis_subproject_types import normalize
from administrativelevels.models import WorksType

MIS_WORKS_TYPES_PATH = '/api/subprojects/get-works-types/'
TIMEOUT = 20

NEW = 'new'              # dans le MIS, absent du PDL : à enregistrer
SPELLING = 'spelling'    # même type, écrit autrement (accents, casse, espaces)
PDL_ONLY = 'pdl_only'    # dans le PDL, plus dans le MIS
OK = 'ok'

STATUS_LABELS = {
    NEW: _("New in the MIS"),
    SPELLING: _("Spelling difference"),
    PDL_ONLY: _("Only in the PDL"),
    OK: _("Identical"),
}


class MisWorksTypesError(Exception):
    pass


def fetch_mis_works_types():
    """[{'name', 'subprojects_count'}] lus dans le MIS ; MisWorksTypesError si le MIS ne répond pas correctement."""
    url = f"{settings.MIS_URL.rstrip('/')}{MIS_WORKS_TYPES_PATH}"
    try:
        response = requests.post(url, json={'token': settings.MIS_API_KEY}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise MisWorksTypesError(_("The MIS cannot be reached (%(error)s).") % {'error': exc.__class__.__name__})
    if response.status_code != 200:
        raise MisWorksTypesError(_("The MIS answered with the error %(status)s.") % {'status': response.status_code})
    try:
        data = response.json()
        return [{'name': str(item['name']).strip(), 'subprojects_count': item.get('subprojects_count')}
                for item in data if str(item.get('name') or '').strip()]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MisWorksTypesError(_("The MIS answer could not be read."))


def compare_works_types(mis_works_types):
    """Une ligne par type de travaux, du MIS ou du PDL, avec son statut. Les écarts d'abord."""
    pdl = {wt.name: wt for wt in WorksType.objects.annotate(investments_count=Count('investments'))}
    pdl_by_key = {normalize(name): wt for name, wt in pdl.items()}
    rows, seen = [], set()
    for item in mis_works_types:
        name = item['name']
        exact = pdl.get(name)
        close = exact or pdl_by_key.get(normalize(name))
        status = OK if exact else SPELLING if close else NEW
        if close:
            seen.add(close.name)
        rows.append({
            'name': name,
            'pdl_name': close.name if close else None,
            'mis_count': item['subprojects_count'],
            'pdl_count': close.investments_count if close else None,
            'status': status,
        })
    for name, wt in pdl.items():
        if name not in seen:
            rows.append({'name': name, 'pdl_name': name, 'mis_count': None,
                         'pdl_count': wt.investments_count, 'status': PDL_ONLY})
    order = {NEW: 0, SPELLING: 1, PDL_ONLY: 2, OK: 3}
    rows.sort(key=lambda row: (order[row['status']], row['name']))
    for row in rows:
        row['status_label'] = STATUS_LABELS[row['status']]
    return rows

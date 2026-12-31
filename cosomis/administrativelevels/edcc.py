"""
Read the work of the facilitators from eDCC (`/api/export/v1/`, read only).

Everything is read before anything is used: an answer that is missing or incomplete
raises EdccError, so that a caller never works on half of the data.
"""

import requests
from django.conf import settings
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _

TIMEOUT = (10, 60)  # seconds: connection, answer


class EdccError(Exception):
    """eDCC could not be read; the message can be shown to an administrator."""


def _get(session, name, **params):
    try:
        response = session.get(
            f"{settings.EDCC_URL}/api/export/v1/{name}/", params=params, timeout=TIMEOUT
        )
    except requests.RequestException as error:
        raise EdccError(_("eDCC does not answer (%s).") % type(error).__name__) from error
    if response.status_code != 200:
        raise EdccError(_("eDCC refused the request (code %(code)s, “%(name)s”).") % {"code": response.status_code, "name": name})
    try:
        data = response.json()
    except ValueError as error:
        raise EdccError(_("The answer of eDCC cannot be read (“%s”).") % name) from error
    if not isinstance(data, dict):
        raise EdccError(_("The answer of eDCC cannot be read (“%s”).") % name)
    return data


def _read_work(session):
    work, after, total = [], 0, None
    while after is not None:
        page = _get(session, "work", after=after)
        work += page["work"]
        total = page["total"]
        if page["next"] is not None and page["next"] <= after:
            raise EdccError(_("The answer of eDCC is incomplete."))
        after = page["next"]
    if len(work) != total or len({task["key"] for task in work}) != total:
        raise EdccError(_("The answer of eDCC is incomplete."))
    return work


def read_edcc():
    """{"localities", "phases", "activities", "tasks", "forms", "work", "copied_at"}"""
    if not settings.EDCC_URL or not settings.EDCC_API_KEY:
        raise EdccError(_("The settings EDCC_URL and EDCC_API_KEY are missing."))
    with requests.Session() as session:
        session.headers.update(
            {
                "Authorization": f"Bearer {settings.EDCC_API_KEY}",
                # never an answer kept by a proxy
                "Cache-Control": "no-cache, no-store",
            }
        )
        try:
            localities = _get(session, "localities")
            data = {
                **_get(session, "process"),
                "localities": localities["localities"],
                "work": _read_work(session),
                "copied_at": parse_datetime(localities["copied_at"]),
            }
            missing = {"phases", "activities", "tasks", "forms"} - data.keys()
        except (KeyError, TypeError, ValueError) as error:
            raise EdccError(_("The answer of eDCC cannot be read (“%s”).") % repr(error)) from error
    if missing or not data["localities"] or not data["work"]:
        raise EdccError(_("The answer of eDCC is incomplete."))
    return data

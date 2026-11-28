"""
Excel export of a list of needs (investments), shared by the investments
page and the "Priorities" tab of the locality profiles.
"""

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

MAX_ROWS = 50_000


def _yes_no(value):
    return _("Yes") if value else _("No")


def investments_xlsx_response(queryset, filename_prefix="besoins", include_internal_ids=False):
    # The caller's queryset may load only a few fields (.only()): load them all.
    queryset = queryset.defer(None).prefetch_related(None).select_related(
        "administrative_level__parent__parent__parent", "sector__category", "funded_by",
    ).order_by("administrative_level__parent__parent__parent__name",
               "administrative_level__parent__parent__name",
               "administrative_level__parent__name", "administrative_level__name", "ranking", "id")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = _("Needs")[:31]
    headers = [
        _("Department"), _("Commune"), _("Arrondissement"), _("Village"),
        _("Rank in the village"), _("Need"), _("Raised by"), _("Sector"), _("Type"),
        _("Estimated cost (FCFA)"), _("Funding status"), _("Funded by"),
        _("Youth"), _("Notables & Chefferie"), _("Women"), _("Ethnic minorities"), _("Agriculturist"),
        _("Climate contribution"), _("Physical execution rate (%)"),
    ]
    if include_internal_ids:
        headers += [_("Investment ID"), _("NoSQL ID")]
    sheet.append([str(h) for h in headers])
    for cell in sheet[1]:
        cell.font = Font(bold=True)

    for investment in queryset[:MAX_ROWS].iterator(chunk_size=2000):
        village = investment.administrative_level
        arrondissement = village.parent if village else None
        commune = arrondissement.parent if arrondissement else None
        department = commune.parent if commune else None
        row = [
            department.name if department else "", commune.name if commune else "",
            arrondissement.name if arrondissement else "", village.name if village else "",
            investment.ranking, investment.title, investment.description,
            investment.sector.category.name if investment.sector and investment.sector.category else "",
            investment.sector.name if investment.sector else "",
            investment.estimated_cost, str(investment.get_project_status_display()),
            investment.funded_by.name if investment.funded_by else "",
            _yes_no(investment.endorsed_by_youth), _yes_no(investment.endorsed_by_chiefs),
            _yes_no(investment.endorsed_by_women), _yes_no(investment.endorsed_by_pastoralist),
            _yes_no(investment.endorsed_by_agriculturist),
            investment.climate_contribution_text or "" if investment.climate_contribution else _("No"),
            investment.physical_execution_rate,
        ]
        if include_internal_ids:
            row += [investment.id, investment.no_sql_id]
        sheet.append(row)

    widths = [16, 18, 18, 22, 8, 50, 30, 24, 28, 16, 18, 20, 8, 10, 8, 10, 10, 30, 12, 12, 24]
    for index, width in enumerate(widths[:len(headers)], start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    filename = "{}_{}.xlsx".format(filename_prefix, timezone.localtime().strftime("%Y%m%d_%H%M"))
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    workbook.save(response)
    return response

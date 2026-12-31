"""Photo gallery and attachment downloads."""

import json
import logging
import posixpath
import zipfile
from io import BytesIO
from urllib.parse import quote, urlencode, urlsplit

import requests
from botocore.exceptions import BotoCoreError, ClientError
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import QuerySet
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.generic import ListView

from administrativelevels.forms import AttachmentFilterForm
from administrativelevels.models import AdministrativeLevel, Phase, Task, Activity
from administrativelevels.locality import Locality
from administrativelevels.carousel import PROCESS_ORDER
from cosomis.mixins import PageMixin, LoginRequiredApproveRequiredMixin
from investments.models import Attachment
from investments.stored_files import find_stored_file, open_stored_file
from usermanager.roles import is_partner

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024


# Attachments
class AttachmentListView(PageMixin, LoginRequiredApproveRequiredMixin, ListView):
    template_name = "attachments/attachments.html"
    context_object_name = "attachments"
    title = _("Gallery")
    # Grid page size — kept in one place so the ListView's page_obj (which drives
    # the HTMX infinite-scroll `has_next`/`number`) stays in lockstep with the
    # __build_db_filter paginator that actually renders the cards. A mismatch here
    # (was 10 vs 36) made page_obj claim more pages than the grid had, firing
    # empty HTMX fetches past the real end (§3.3).
    GALLERY_PAGE_SIZE = 36
    paginate_by = GALLERY_PAGE_SIZE
    model = Attachment

    filter_hierarchy = [
                           'task',
                           'activity',
                           'phase'
                       ] + [adm_type[0].lower() for adm_type in AdministrativeLevel.TYPE]

    def post(self, request, *args, **kwargs):
        url = reverse("administrativelevels:attachments")
        final_querystring = request.GET.copy()

        for key, value in request.GET.items():
            if (
                    key in request.POST
                    and value != request.POST[key]
                    and request.POST[key] != ""
            ):
                final_querystring.pop(key)

        post_dict = request.POST.copy()
        post_dict.update(final_querystring)
        post_dict.pop("csrfmiddlewaretoken")
        if "reset-hidden" in post_dict and post_dict["reset-hidden"] == "true":
            return redirect(url)

        for key, value in request.POST.items():
            if value == "":
                post_dict.pop(key)
        final_querystring.update(post_dict)
        if final_querystring:
            url = "{}?{}".format(url, urlencode(final_querystring))
        return redirect(url)

    def paginate_queryset(self, queryset, page_size):
        # Clamp a bad or out-of-range ?page= to the nearest valid page instead of
        # raising Http404 — a stray page number should never 404 or blank the
        # gallery, it should just show the closest real page (§3.3).
        paginator = self.get_paginator(
            queryset,
            page_size,
            orphans=self.get_paginate_orphans(),
            allow_empty_first_page=self.get_allow_empty(),
        )
        page_kwarg = self.page_kwarg
        raw = self.kwargs.get(page_kwarg) or self.request.GET.get(page_kwarg) or 1
        try:
            page_number = int(raw)
        except (TypeError, ValueError):
            page_number = 1
        page_number = min(max(page_number, 1), paginator.num_pages)
        page = paginator.page(page_number)
        return (paginator, page, page.object_list, page.has_other_pages())

    def get_context_data(self, **kwargs):
        context = super(AttachmentListView, self).get_context_data(**kwargs)

        regions_qs = AdministrativeLevel.objects.filter(
            AdministrativeLevel.type_filter_q(AdministrativeLevel.REGION)
        )
        context["regions"] = regions_qs
        # When the dataset has a single root (e.g. Benin = one "country" row),
        # the top-level dropdown is just decoration. Auto-select it server-side
        # and pre-load its prefectures so the modal starts at the next level.
        single_region = regions_qs.first() if regions_qs.count() == 1 else None
        context["single_region"] = single_region
        context["prefectures"] = (
            AdministrativeLevel.objects.filter(parent=single_region).filter(
                AdministrativeLevel.type_filter_q(AdministrativeLevel.PREFECTURE)
            )
            if single_region
            else AdministrativeLevel.objects.none()
        )
        context['phases'] = Phase.objects.all().values_list('name', flat=True).distinct()

        # Use the dataset's own level names so the modal/chip labels read
        # "Country / Département / ... / Village" on Benin instead of the
        # Togo-flavoured fallback.
        adm_labels = AdministrativeLevel.get_filter_labels()
        context["adm_labels"] = adm_labels

        query_params: dict = self.request.GET

        context["filter_hierarchy_query_strings"] = self.build_filter_hierarchy()
        context["query_strings_raw"] = query_params.copy()
        context["query_strings_raw"].pop("page", None)
        babylong_query_params_list = [key + '=' + value for key, value in context["query_strings_raw"].items()]
        if babylong_query_params_list:
            context["babylong_query_params"] = '&' + '&'.join(babylong_query_params_list)

        context["type_links"] = self._build_type_links(query_params)
        context["active_filter_chips"] = self._build_active_chips(query_params, adm_labels, single_region)

        form = AttachmentFilterForm()

        paginator = self.__build_db_filter()

        context["no_results"] = paginator.count == 0
        context["current_language"] = translation.get_language()
        # Parse the page safely: a non-numeric or out-of-range ?page= must never
        # 500 or leave a blank grid (§3.3). For a direct full-page load we clamp to
        # the last valid page so the user always sees content; for the HTMX
        # infinite-scroll fetch we still return an empty fragment past the last
        # page so the `revealed` loop terminates instead of repeating the last page.
        try:
            page_number = int(query_params.get("page", 1))
        except (TypeError, ValueError):
            page_number = 1
        page_number = max(page_number, 1)
        if page_number <= paginator.num_pages:
            context["attachments"] = paginator.get_page(page_number)
        elif not self.request.htmx:
            context["attachments"] = paginator.get_page(paginator.num_pages)
        else:
            context["attachments"] = []
        context["form"] = form
        return context

    def get_template_names(self, *args, **kwargs):
        if self.request.htmx:
            return "attachments/_grid.html"
        else:
            return self.template_name

    def __build_db_filter(self) -> Paginator:
        query: QuerySet = self.get_queryset()

        # Same order as the profile carousels; the village and the task of each
        # card are loaded with it (they were fetched one card at a time).
        query = query.select_related("adm", "task").annotate(
            process_order=PROCESS_ORDER
        ).order_by("process_order", "-created_date", "-id")
        paginator = Paginator(query, self.GALLERY_PAGE_SIZE)

        return paginator

    def build_filter_hierarchy(self):
        resp = {}

        def _build_filter_hierarchy(index, get_value):
            current_filter_level = self.filter_hierarchy[index]
            next_filter_level = self.filter_hierarchy[index + 1] if index + 1 < len(self.filter_hierarchy) else None
            if current_filter_level == "task":
                # task = Task.objects.get(id=int(get_value))
                resp[current_filter_level] = get_value
                resp[next_filter_level] = self.request.GET[next_filter_level]
            if current_filter_level == "activity":
                # activity = Activity.objects.get(id=int(get_value))
                resp[current_filter_level] = get_value
                resp[next_filter_level] = self.request.GET[next_filter_level]
            if current_filter_level == "phase":
                # phase = Phase.objects.filter(name=get_value)
                resp[current_filter_level] = get_value
                if next_filter_level in self.request.GET:
                    resp[next_filter_level] = int(self.request.GET[next_filter_level])
            if current_filter_level in [adm_type[0].lower() for adm_type in AdministrativeLevel.TYPE]:
                try:
                    adm_lvl = AdministrativeLevel.objects.get(id=int(self.request.GET[current_filter_level]))
                except:
                    adm_lvl = AdministrativeLevel.objects.get(id=int(get_value))
                resp[current_filter_level] = adm_lvl.id
                if hasattr(adm_lvl, "parent") and adm_lvl.parent is not None and len(self.filter_hierarchy) > index + 1:
                    resp[next_filter_level] = adm_lvl.parent.id

            if len(self.filter_hierarchy) > index + 1 and 'village' in self.request.GET and self.request.GET[
                'village'] is not None:
                return _build_filter_hierarchy(index + 1, resp[next_filter_level])
            return resp

        for idx, key_filter in enumerate(self.filter_hierarchy):
            if key_filter in self.request.GET and self.request.GET[key_filter] not in ['', None]:
                resp = _build_filter_hierarchy(idx, self.request.GET[key_filter])
                return json.dumps(resp)

    @staticmethod
    def _querystring_without(query_params, *keys_to_drop):
        clean = query_params.copy()
        for key in ("page",) + tuple(keys_to_drop):
            clean.pop(key, None)
        for key in list(clean.keys()):
            if clean.get(key) in ("", None):
                clean.pop(key, None)
        encoded = clean.urlencode()
        return "?" + encoded if encoded else "?"

    def _build_type_links(self, query_params):
        active = query_params.get("type") or ""
        if active not in (Attachment.PHOTO, Attachment.DOCUMENT):
            active = "all"

        base = self._querystring_without(query_params, "type")
        separator = "" if base == "?" else "&"
        return {
            "all": base,
            Attachment.PHOTO: f"{base}{separator}type={Attachment.PHOTO}",
            Attachment.DOCUMENT: f"{base}{separator}type={Attachment.DOCUMENT}",
            "active": active,
        }

    def _build_active_chips(self, query_params, adm_label_keys, single_region=None):
        chips = []
        single_region_id = str(single_region.id) if single_region else None

        attachment_type = query_params.get("type")
        if attachment_type in (Attachment.PHOTO, Attachment.DOCUMENT):
            label_map = {Attachment.PHOTO: _("Photo"), Attachment.DOCUMENT: _("Document")}
            chips.append({
                "key": "type",
                "label": "{}: {}".format(_("Type"), label_map[attachment_type]),
                "remove_url": self._querystring_without(query_params, "type"),
            })

        for key, prefix in adm_label_keys.items():
            value = query_params.get(key)
            if not value:
                continue
            if key == "region" and single_region_id and value == single_region_id:
                continue
            try:
                adm_lvl = AdministrativeLevel.objects.get(id=int(value))
                name = adm_lvl.name
            except (AdministrativeLevel.DoesNotExist, ValueError, TypeError):
                continue
            chips.append({
                "key": key,
                "label": "{}: {}".format(prefix, name),
                "remove_url": self._querystring_without(query_params, key),
            })

        phase_name = query_params.get("phase")
        if phase_name:
            chips.append({
                "key": "phase",
                "label": "{}: {}".format(_("Phase"), phase_name),
                "remove_url": self._querystring_without(query_params, "phase"),
            })

        for key, model, prefix in (
            ("activity", Activity, _("Activity")),
            ("task", Task, _("Task")),
            ("tasks", Task, _("Task")),
        ):
            value = query_params.get(key)
            if not value:
                continue
            try:
                instance = model.objects.get(id=int(value))
                name = instance.name
            except (model.DoesNotExist, ValueError, TypeError):
                continue
            chips.append({
                "key": key,
                "label": "{}: {}".format(prefix, name),
                "remove_url": self._querystring_without(query_params, key),
            })

        return chips

    def get_queryset(self):
        queryset = super().get_queryset()
        empty_list = ["", None]

        request_get = self.request.GET.copy()
        for filter_hierarchy in self.filter_hierarchy:
            if filter_hierarchy in request_get and request_get[filter_hierarchy] in [None, ""]:
                request_get.pop(filter_hierarchy)

        attachment_type = request_get.get("type")
        if attachment_type in (Attachment.PHOTO, Attachment.DOCUMENT):
            queryset = queryset.filter(type=attachment_type)

        if "tasks" in request_get and request_get["tasks"] not in empty_list:
            queryset = queryset.filter(
                task__id=request_get["tasks"]
            )
        elif "activities" in request_get and request_get["activities"] not in empty_list:
            queryset = queryset.filter(
                task__activity__id=request_get["activities"]
            )
        elif "phase" in request_get and request_get["phase"] not in empty_list:
            queryset = queryset.filter(
                task__activity__phase__name=request_get["phase"]
            )

        adm_lvls = [adm_name[0].lower() for adm_name in AdministrativeLevel.TYPE]
        adm_list = [adm_type for adm_type in adm_lvls if adm_type in request_get]
        adm_type = adm_list[0] if adm_list else None

        if adm_type and request_get[adm_type] not in empty_list:
            level = AdministrativeLevel.objects.get(id=request_get[adm_type])
            queryset = queryset.filter(adm__id__in=Locality(level).subtree_ids)

        ordering = self.get_ordering()
        if ordering:
            if isinstance(ordering, str):
                ordering = (ordering,)
            queryset = queryset.order_by(*ordering)
        elif not queryset.ordered:
            queryset = queryset.order_by("-created_date", "-id")  # stable pagination

        return queryset


def _check_approved(user):
    if not user.is_approved:
        raise PermissionDenied


class FileUnavailable(Exception):
    pass


def _open_attachment(attachment):
    """(name, content type, pieces of the file, size or None) of an attachment."""
    stored = find_stored_file(attachment.url)
    try:
        if stored:
            answer = open_stored_file(stored)
            return (
                stored.name,
                stored.content_type,
                answer["Body"].iter_chunks(CHUNK_SIZE),
                answer["ContentLength"],
            )
        url = attachment.url.split("?")[0]
        response = requests.get(url, timeout=20)
        response.raise_for_status()
    except (FileNotFoundError, requests.RequestException) as error:
        raise FileUnavailable from error
    except (BotoCoreError, ClientError) as error:
        logger.exception("Storage error while reading attachment %s", attachment.pk)
        raise FileUnavailable from error
    name = posixpath.basename(urlsplit(url).path)
    content_type = response.headers.get("content-type")
    return name, content_type, [response.content], len(response.content)


@login_required
@xframe_options_sameorigin  # the PDF files are shown in a frame of the task page
def attachment_file(request, pk, name):
    """Show the file of an attachment, read from the storage by this server."""
    _check_approved(request.user)
    attachment = get_object_or_404(Attachment, pk=pk)
    if find_stored_file(attachment.url) is None:
        raise Http404
    try:
        name, content_type, chunks, size = _open_attachment(attachment)
    except FileUnavailable as error:
        raise Http404 from error
    response = StreamingHttpResponse(
        chunks, content_type=content_type or "application/octet-stream"
    )
    response["Content-Length"] = size
    response["Content-Disposition"] = _disposition(name, inline=bool(content_type))
    response["Cache-Control"] = "private, max-age=86400"
    return response


def _disposition(name, inline=False):
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename*=UTF-8''{quote(name)}"


@login_required
def attachment_download_by_id(request, pk: int):
    _check_approved(request.user)
    attachment = get_object_or_404(Attachment, pk=pk)
    try:
        name, content_type, chunks, size = _open_attachment(attachment)
    except FileUnavailable:
        return HttpResponse("Failed to download the file.", status=502)
    response = StreamingHttpResponse(
        chunks, content_type=content_type or "application/octet-stream"
    )
    response["Content-Length"] = size
    response["Content-Disposition"] = _disposition(name)
    return response


@login_required
def attachment_download_zip(self, adm_id: int):
    # `self` is the request. Bulk download: approved staff accounts only.
    _check_approved(self.user)
    if is_partner(self.user):
        raise PermissionDenied
    ids = [i for i in (self.GET.get("ids") or "").split(",") if i.isdigit()]

    buffer = BytesIO()
    names = set()
    with zipfile.ZipFile(buffer, "w") as zip_file:
        for attachment in Attachment.objects.filter(id__in=ids).order_by("id"):
            try:
                name, _type, chunks, _size = _open_attachment(attachment)
            except FileUnavailable:
                continue  # the other files are still useful
            if name in names:
                name = f"{attachment.pk}-{name}"
            names.add(name)
            zip_file.writestr(name, b"".join(chunks))
    if ids and not names:
        return HttpResponse("Failed to download the files.", status=502)

    response = HttpResponse(buffer.getvalue())
    response["Content-Type"] = "application/x-zip-compressed"
    response["Content-Disposition"] = "attachment; filename=attachments.zip"

    return response

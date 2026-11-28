from datetime import datetime, timedelta
from urllib.parse import urlencode

from cosomis.mixins import PageMixin, LoginRequiredApproveRequiredMixin
from django.conf import settings
from django.contrib import messages
from django.db.models import Subquery, Sum, Count
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django import forms
from django.views import generic

from administrativelevels.models import AdministrativeLevel, Category, Sector, Project
from static.config.datatable import get_datatable_config
from usermanager.models import User
from usermanager.roles import is_partner
from .forms import AddToCartForm
from . import cart as partner_cart
from .models import Investment, Package, PackageFundedInvestment
from utils.mixpanel.utils import track_user_activity



class ProfileContactForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "job_title", "phone")


class ProfileTemplateView(LoginRequiredApproveRequiredMixin, PageMixin, generic.UpdateView):
    """"My profile" for every account: name and contact details (the moderator
    uses them to reach the person), organization, password change."""
    template_name = "investments/profile.html"
    form_class = ProfileContactForm
    title = _("My profile")
    active_level1 = "profile"

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Your contact details have been saved."))
        return redirect("investments:profile")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["organization"] = user.organization
        if is_partner(user):
            context["positionings_count"] = Package.objects.positionings().filter(user=user).count()
            context["cart_count"] = len(partner_cart.cart_investment_ids(user))
        return context


class IndexListView(
    LoginRequiredApproveRequiredMixin, PageMixin, generic.edit.BaseFormView, generic.ListView
):
    template_name = "investments/list.html"
    # BJ context: show all investments (needs + funded sub-projects) by default,
    # filtering is handled per-request in get_queryset().
    # BEFORE:
    # queryset = Investment.objects.filter(
    #     investment_status=Investment.PRIORITY,
    #     project_status=Investment.NOT_FUNDED
    # )
    queryset = Investment.objects.filter(
        investment_status__in=[Investment.PRIORITY, Investment.SUBPROJECT]
    )
    form_class = AddToCartForm
    title = _("Investments")

    # BJ context: added endorsed_by_chiefs for Notables & Chefferie group.
    # Ids must match InvestmentModelViewSet.SUBPOPULATION_FILTER_FIELDS.
    SUBPOPULATIONS = [
        {"id": "endorsed_by_youth",         "name": _("Endorsed by youth")},
        {"id": "endorsed_by_women",         "name": _("Endorsed by women")},
        {"id": "endorsed_by_agriculturist", "name": _("Endorsed by agriculturist")},
        {"id": "endorsed_by_pastoralist",   "name": _("Endorsed by ethnic minorities")},
        {"id": "endorsed_by_chiefs",        "name": _("Endorsed by chiefs")},
    ]

    def post(self, request, *args, **kwargs):
        if "cart-submitted" in request.POST:
            form = self.get_form()
            if form.is_valid():
                return self.form_valid(form)
            else:
                return self.form_invalid(form)
        url = reverse("investments:home_investments")

        if request.POST.get("reset-hidden") == "true":
            return redirect(url)

        # Start from whatever filters are already in the URL (set by a
        # *different* filter form than the one just submitted — this page
        # has several independent filter forms), then overwrite only the
        # keys the submitted form actually carries. Rebuilding each key with
        # setlist() (rather than QueryDict.update(), which appends instead
        # of replacing) is what lets a multi-select filter like
        # category-filter/sector-filter submit several values at once
        # without them accumulating on top of the previous page's values.
        final_querystring = request.GET.copy()
        submitted_keys = [
            key for key in request.POST.keys()
            if key not in ("csrfmiddlewaretoken", "reset-hidden")
        ]
        for key in submitted_keys:
            final_querystring.pop(key, None)
            values = [v for v in request.POST.getlist(key) if v != ""]
            if values:
                final_querystring.setlist(key, values)

        if final_querystring:
            url = "{}?{}".format(url, final_querystring.urlencode())
        return redirect(url)

    def get_form_kwargs(self):
        kwargs = {
            "initial": self.get_initial(),
            "prefix": self.get_prefix(),
        }

        if self.request.method in ("POST", "PUT"):
            kwargs.update(
                {
                    "data": self.request.POST,
                    "files": self.request.FILES,
                }
            )
        return kwargs

    def get_context_data(self, **kwargs):
        adm_queryset = AdministrativeLevel.objects.all()
        regions_qs = adm_queryset.filter(
            AdministrativeLevel.type_filter_q(AdministrativeLevel.REGION)
        )
        kwargs["regions"] = regions_qs

        # When the dataset has a single root (Benin = one "country" row), hide
        # the top-level select and treat that root as implicitly selected so
        # the prefecture dropdown starts pre-loaded.
        single_region = regions_qs.first() if regions_qs.count() == 1 else None
        kwargs["single_region"] = single_region
        kwargs["adm_labels"] = AdministrativeLevel.get_filter_labels()

        region_filter_id = self.request.GET.get("region-filter") or (
            str(single_region.id) if single_region else None
        )

        prefectures_qs = adm_queryset.filter(
            AdministrativeLevel.type_filter_q(AdministrativeLevel.PREFECTURE)
        )
        # A dropdown whose parent is not selected is disabled and gets filled
        # by the AJAX cascade: rendering every option anyway (848 villages on
        # Benin) only bloated the page.
        if region_filter_id:
            prefectures_qs = prefectures_qs.filter(parent__id=region_filter_id)
        else:
            prefectures_qs = prefectures_qs.none()
        kwargs["prefectures"] = prefectures_qs

        # Multi-select: each dropdown lists the children of every selected parent.
        for context_key, level, parent_filter_key in (
            ("communes", AdministrativeLevel.COMMUNE, "prefecture-filter"),
            ("cantons", AdministrativeLevel.CANTON, "commune-filter"),
            ("villages", AdministrativeLevel.VILLAGE, "canton-filter"),
        ):
            level_qs = adm_queryset.filter(AdministrativeLevel.type_filter_q(level))
            parent_ids = [
                v for v in self.request.GET.getlist(parent_filter_key) if v.isdigit()
            ]
            if parent_ids:
                level_qs = level_qs.filter(parent__id__in=parent_ids)
            else:
                level_qs = level_qs.none()
            kwargs[context_key] = level_qs

        kwargs["categories"] = Category.objects.all()
        category_filter_ids = [v for v in self.request.GET.getlist("category-filter") if v]
        if category_filter_ids:
            kwargs["sectors"] = Sector.objects.filter(
                category__id__in=category_filter_ids
            )

        # kwargs["subpopulations"] = [
        #     {"id": "endorsed_by_youth", "name": _("Endorsed by youth")},
        #     {"id": "endorsed_by_women", "name": _("Endorsed by women")},
        #     {"id": "endorsed_by_agriculturist", "name": _("Endorsed by agriculturist")},
        #     {
        #         "id": "endorsed_by_pastoralist",
        #         "name": _("Endorsed by ethnic minorities"),
        #     },
        # ]
        kwargs["subpopulations"] = self.SUBPOPULATIONS

        kwargs["priorities"] = [
            {"id": 1, "name": _("Priority 1")},
            {"id": 2, "name": _("Priorities 1 and 2")},
            {"id": 3, "name": _("All priorities")}
        ]

        kwargs["land_types"] = ['Grassland', 'Cropland', 'Savanna', 'Cropland Mosaic', 'Urban/Built-Up Land', 'Water']

        kwargs["query_strings"] = self.get_query_strings_context()
        kwargs["query_strings_raw"] = self.request.GET.copy()

        # .urlencode() (not .items(), which only yields the last value per
        # key) so multi-select filters like category-filter/sector-filter
        # keep every selected value when carried into the DataTable's own
        # ajax URL.
        kwargs["selected_investments_data_querystring"] = kwargs["query_strings_raw"].urlencode()

        kwargs["is_partner"] = is_partner(self.request.user)

        kwargs.setdefault("view", self)
        if self.extra_context is not None:
            kwargs.update(self.extra_context)

        queryset = (
            kwargs["object_list"]
            if "object_list" in kwargs and kwargs["object_list"] is not None
            else self.object_list
        )
        page_size = self.get_paginate_by(queryset)
        context_object_name = self.get_context_object_name(queryset)
        if page_size:
            paginator, page, queryset, is_paginated = self.paginate_queryset(
                queryset, page_size
            )
            context = {
                "paginator": paginator,
                "page_obj": page,
                "is_paginated": is_paginated,
                "object_list": queryset,
            }
        else:
            context = {
                "paginator": None,
                "page_obj": None,
                "is_paginated": False,
                "object_list": queryset,
            }
        if context_object_name is not None:
            context[context_object_name] = queryset

        context["datatable_config"] = get_datatable_config()
        context["datatable_config"]["responsive"] = "true"
        context["datatable_config"]["server-side"] = "true"
        context["datatable_config"]["processing"] = "true"
        context["datatable_config"]["searching"] = "false"
        context["datatable_config"][
            "ajax"] = self.request.scheme + '://' + self.request.get_host() + self.request.path + "ajax/datatable?format=datatables"
        context["datatable_config"]["columns"] = [
            {'data': 'select_input', 'name': 'select_input', 'searchable': 'false', 'orderable': 'false'},
            {'data': 'title'},
            {'data': 'administrative_level__type_with_projects_priority_came_from', 'orderable': 'false'},
            {'data': 'estimated_cost'},
            {'data': 'administrative_level__name'},
            {'data': 'administrative_level__parent__name'},
            {'data': 'administrative_level__parent__parent__name'},
            {'data': 'administrative_level__parent__parent__parent__name'},
            {'data': 'ranking'},
            {'data': 'population_priority', 'name': 'population_priority', 'searchable': 'false', 'orderable': 'false'},

        ]
        context["datatable_config"]["order"] = [3, 'asc']
        if len(kwargs["query_strings_raw"]) > 0:
            context["datatable_config"]["ajax"] += "&" + kwargs["selected_investments_data_querystring"]
        context.update(kwargs)

        return context

    def get_queryset(self):
        # The table rows, totals and every filter are served by
        # InvestmentModelViewSet (investments/ajax_views.py) over AJAX; this
        # view never lists investments itself. The old per-filter code that
        # lived here was dead (it ended in .none()) but still crashed the page
        # on unknown filter values, since .filter() resolves field names eagerly.
        return super().get_queryset().none()

    # Badge label, querystring key and canonical level of each admin filter
    ADM_LEVEL_BADGES = (
        (_("Countries"), "region-filter", AdministrativeLevel.REGION),
        (_("Departments"), "prefecture-filter", AdministrativeLevel.PREFECTURE),
        (_("Communes"), "commune-filter", AdministrativeLevel.COMMUNE),
        (_("Arrondissements"), "canton-filter", AdministrativeLevel.CANTON),
        (_("Villages"), "village-filter", AdministrativeLevel.VILLAGE),
    )

    def _names_badge(self, queryset, key):
        """Comma-separated names of every id selected for a multi-select filter."""
        ids = [v for v in self.request.GET.getlist(key) if v.isdigit()]
        return ", ".join(queryset.filter(id__in=ids).values_list("name", flat=True))

    def get_query_strings_context(self):
        resp = dict()
        for label, key, level in self.ADM_LEVEL_BADGES:
            level_qs = AdministrativeLevel.objects.filter(
                AdministrativeLevel.type_filter_q(level)
            )
            # Single-root dataset (Benin): the root select is hidden, so is its badge.
            if level == AdministrativeLevel.REGION and level_qs.count() == 1:
                continue
            names = self._names_badge(level_qs, key)
            if names:
                resp[str(label)] = names
        for label, key, queryset in (
            ("Categories", "category-filter", Category.objects.all()),
            ("Sectors", "sector-filter", Sector.objects.all()),
        ):
            names = self._names_badge(queryset, key)
            if names:
                resp[str(label)] = names

        for key, value in self.request.GET.items():
            if key == "subpopulation-filter":
                names = dict((sp["id"], sp["name"]) for sp in self.SUBPOPULATIONS)
                selected = [
                    str(names[v]) for v in self.request.GET.getlist(key) if v in names
                ]
                if selected:
                    resp["Subpopulations"] = ", ".join(selected)

            if key == "climate-contribution-filter":
                resp["Climate contribution"] = _("Yes") if value == "True" else _("No")

            if key == "priorities-filter":
                if value == "1":
                    resp["Priorities"] = _('Priority 1')
                elif value == "2":
                    resp["Priorities"] = _('Priorities 1 and 2')
                else:
                    resp["Priorities"] = _('All priorities')
        return resp

    def form_valid(self, form):
        """Add the ticked needs (unfunded ones only) to the partner's cart."""
        if not is_partner(self.request.user):
            raise PermissionDenied
        from rest_framework.request import Request
        from .ajax_views import InvestmentModelViewSet

        viewset = InvestmentModelViewSet()
        viewset.request = Request(self.request)
        viewset.format_kwarg = None
        added = partner_cart.add_many(self.request.user, form.selected(viewset.get_queryset()))
        if added:
            messages.success(self.request, _("%(count)s need(s) added to your cart.") % {"count": added})
        else:
            messages.info(self.request, _("No new unfunded need to add to your cart."))
        track_user_activity(self.request, "AddInvestmentInPackage")
        return HttpResponseRedirect(self.request.get_full_path())

    def form_invalid(self, form):
        return HttpResponseRedirect(self.request.get_full_path())

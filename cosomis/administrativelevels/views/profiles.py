"""Locality profiles: village / department / country (generic view), commune, arrondissement and its fragments."""

import json
import logging
import os

import requests
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import Sum, Q, Case, When, F, IntegerField
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.templatetags.static import static
from django.utils.translation import gettext_lazy as _
from django.views.generic import DetailView, TemplateView

from administrativelevels.models import AdministrativeLevel, Task
from administrativelevels.services.canton_map_service import CantonMapService
from administrativelevels.services.canton_planning_service import CantonPlanningService
from administrativelevels.locality import Locality
from cosomis.mixins import PageMixin, LoginRequiredApproveRequiredMixin
from cosomis.utils_functions import get_api_datas
from investments.domain.investment_criteria import InvestmentCriteria
from investments.infrastructure.repositories.db_investment_repository import DbInvestmentRepository
from investments import cart as partner_cart
from investments.models import Investment
from usermanager.roles import is_partner
from utils.mixpanel.utils import track_user_activity

logger = logging.getLogger(__name__)


class AdministrativeLevelDetailView(PageMixin, LoginRequiredApproveRequiredMixin, DetailView):
    """Class to present the detail page of one village"""

    model = AdministrativeLevel
    template_name = "administrative_level/detail/index.html"
    active_level1 = "administrative_levels"

    def __init__(self):
        super().__init__()
        self.__investment_repository = DbInvestmentRepository()

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not is_partner(request.user):
            raise PermissionDenied
        investment_id = request.POST.get('cart-toggle', '')
        investment = Investment.objects.filter(id=investment_id).first() if investment_id.isdigit() else None
        if investment is not None:
            added = partner_cart.toggle(request.user, investment)
            if added is not None:
                track_user_activity(request, 'AddInvestmentInPackage' if added else 'RemoveInvestmentInPackage')
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super(AdministrativeLevelDetailView, self).get_context_data(**kwargs)

        if "object" in context:
            context["title"] = "%s %s" % (_(context['object'].type), context['object'].name)
            if context["object"].is_village():
                # context["investments"] = self.__investment_repository.find_by_criteria(InvestmentCriteria(administrative_level=self.object))
                context['geo_segment'] = context["object"].geo_segment
        admin_level = context.get("object")

        context["context_object_name"] = admin_level.type.lower()


        # Every figure of a non-village level comes from the villages of its
        # subtree, walked once by the Locality service.
        locality = Locality(admin_level)

        if admin_level.is_village():
            # The planning cycle runs in the village itself.
            context['phases'] = self._get_planning_cycle()
            context['development_plan'] = self._get_development_plan(context['phases'])
            current_task = admin_level.get_current_task()
            current_activity = current_task.activity if current_task else None
            context["planning_status"] = {
                "current_phase": current_activity.phase if current_activity else None,
                "current_activity": current_activity,
                "current_task": current_task,
                "completed": locality.planning_completion(),
                "village_development_plan_date": "",
                "facilitator": "",
            }

        context["images_data"] = locality.images()

        # Always display village priorities in ranking order, regardless of
        # funding state. NULL rankings sink to the bottom so legacy rows
        # without a ranking don't jump to the top.
        # The village profile also lists its needs covered by a funded
        # sub-project (hidden everywhere else), with what covers them.
        if admin_level.is_village():
            context["investments"] = (
                Investment.all_objects.filter(administrative_level=self.object)
                .select_related("funded_by", "covered_by__administrative_level")
                .order_by(F('ranking').asc(nulls_last=True), 'id')
            )

        if not admin_level.is_village():
            context["population"] = locality.population()
            context["planning_status"] = {
                "current_phase": None,
                "current_activity": None,
                "current_task": None,
                "completed": locality.planning_completion(),
                "village_development_plan_date": "",
                "facilitator": "",
            }
            context["children_list"] = locality.children_with_stats()
            # Priorities are loaded by LocalityPrioritiesView (shared tab).

        context["needs"] = locality.needs()
        context["mapbox_access_token"] = os.environ.get("MAPBOX_ACCESS_TOKEN")

        context['children_coordinates'] = json.dumps(locality.coordinates())

        context["cart_items_id"] = partner_cart.cart_investment_ids(self.request.user)

        # GRM Call
        complaints = []
        complaints_error = False
        try:
            GRM_SECRET_KEY_GENRATE = settings.GRM_SECRET_KEY_GENRATE
            GRM_URL = settings.GRM_URL
            payload = {
                "token": GRM_SECRET_KEY_GENRATE,
                "region": str(self.object.id),
                "region_name": str(self.object.name)
            }
            complaints, links_error = get_api_datas(f"{GRM_URL}/api/issue/get-issues/", payload)
        except Exception as e:
            complaints_error = True
            logger.warning("Error fetching data from GRM API: %s", e)

        context["complaints"] = complaints
        context["complaints_error"] = complaints_error
        # End GRM Call

        return context

    def _get_planning_cycle(self):
        phases = list()
        admin_level = self.object
        for phase in admin_level.phases.all().order_by("order"):
            phase_node = {
                "id": phase.id,
                "name": phase.name,
                "order": phase.order,
                "activities": list(),
            }
            activities_status = None
            for activity in phase.activities.all().order_by("order"):
                activity_node = {
                    "id": activity.id,
                    "name": activity.name,
                    "order": activity.order,
                    "tasks": list(),
                }
                tasks_status = None
                for task in activity.tasks.all().order_by("order"):
                    task_node = {
                        "id": task.id,
                        "name": task.name,
                        "order": task.order,
                        "status": task.status,
                    }
                    activity_node["tasks"].append(task_node)
                    if tasks_status is None:
                        tasks_status = task.status
                    if task.status != Task.ERROR:
                        if tasks_status == Task.COMPLETED and task.status == Task.IN_PROGRESS:
                            tasks_status = Task.IN_PROGRESS
                    else:
                        tasks_status = Task.ERROR
                activity_node["status"] = tasks_status
                phase_node["activities"].append(activity_node)
                if activities_status is None:
                    activities_status = tasks_status
                if activity_node["status"] != Task.ERROR:
                    if activities_status == Task.COMPLETED and activity_node["status"] == Task.IN_PROGRESS:
                        activities_status = Task.IN_PROGRESS
                else:
                    activities_status = Task.ERROR
            phase_node["status"] = activities_status
            phases.append(phase_node)
        return phases

    def _get_development_plan(self, phases):
        phase = next((phase for phase in phases if phase['order'] == 3), None)
        if phase is not None:
            activity = next((activity for activity in phase['activities'] if activity['order'] == 2), None)
            if activity is not None:
                task = next((task for task in activity['tasks'] if task['order'] == 1), None)
                if task is not None:
                    task_obj = Task.objects.get(id=task['id'])
                    return task_obj.attachments.filter(
                        Q(type__icontains='pdf') |
                        Q(type__icontains='Document')
                    ).first()
        return None


class AdministrativeLevelInfrastructureDistributionDetailView(
    PageMixin, LoginRequiredApproveRequiredMixin, TemplateView
):
    template_name = 'administrative_level/infrastructure.html'
    category = None

    def get_context_data(self, **kwargs):
        obj = AdministrativeLevel.objects.get(id=self.kwargs['pk'])
        context = super().get_context_data(**kwargs)
        context['title'] = "{} {}".format(obj.type, obj.name)
        context['villages_that_has_it'], villages = self.__get_villages_services_infrastructure(obj)
        context['villages_that_dont_has_it'] = [village for village in villages if
                                                village not in context['villages_that_has_it']]
        context['infrastructure'] = self.kwargs['infrastructure']
        context['category'] = self.category
        return context

    def __get_villages_services_infrastructure(self, parent):
        children = parent.children.all()
        has_it = list()
        villages = list()
        for child in children:
            grandchildren = child.children.all()
            if grandchildren:
                has_it_aux, dont_has_it_aux = self.__get_villages_services_infrastructure(child)
                has_it += has_it_aux
                villages += dont_has_it_aux
            else:
                if child.infrastructure is not None:
                    has_it_bool = False
                    for key, value in child.infrastructure.items():
                        for k, v in child.infrastructure[key].items():
                            if k == self.kwargs['infrastructure'] and child.infrastructure[key][k] == True:
                                has_it_bool = True
                                if self.category is None:
                                    self.category = key
                    if has_it_bool:
                        has_it.append(child)
                villages.append(child)

        return has_it, villages


class CommuneDetailView(PageMixin, LoginRequiredApproveRequiredMixin, DetailView):
    model = AdministrativeLevel
    template_name = "commune/commune_detail.html"
    active_level1 = "administrative_levels"

    def __init__(self):
        super().__init__()
        self.__investment_repository = DbInvestmentRepository()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if "object" in context:
            context["title"] = "%s %s" % (_(context['object'].type), context['object'].name)
            if context["object"].is_village():
                context["investments"] = self.__investment_repository.find_by_criteria(
                    InvestmentCriteria(administrative_level=self.object))
        admin_level = context.get("object")

        context["context_object_name"] = admin_level.type.lower()

        locality = Locality(admin_level)
        context["images_data"] = locality.images()
        needs = locality.needs()
        context["needs"] = needs
        context["population"] = {
            **locality.population(),
            "total_estimated_cost": needs["cost"],
            "canton_count": locality.child_count(AdministrativeLevel.CANTON),
        }
        # The planning cycle runs in the villages: aggregate their tasks.
        context["planning_status"] = {"completed": locality.planning_completion()}

        context["villages"] = AdministrativeLevel.objects.filter(
            parent__parent=admin_level
        ).select_related("parent").order_by("parent__name", "name").annotate(
            total_estimated_cost=Coalesce(
                Sum('investments__estimated_cost'), 0
            ),
            total_founded=Coalesce(
                Sum(
                    Case(
                        When(investments__project_status__in=Investment.FUNDED_STATUSES, then=F('investments__estimated_cost')),
                        default=0,
                        output_field=IntegerField(),
                    )
                ), 0
            )
        ).annotate(
            per_capita_invested=Case(
                When(total_population__gt=0, then=F('total_founded') / F('total_population')),
                default=0,
                output_field=IntegerField(),
            ),
            per_capita_required=Case(
                When(total_population__gt=0, then=F('total_estimated_cost') / F('total_population')),
                default=0,
                output_field=IntegerField(),
            )
        )

        context["mapbox_access_token"] = os.environ.get("MAPBOX_ACCESS_TOKEN")
        context['children_coordinates'] = json.dumps(locality.coordinates())

        return context


class CantonDetailView(PageMixin, LoginRequiredApproveRequiredMixin, DetailView):
    model = AdministrativeLevel
    template_name = "canton/canton_detail.html"
    active_level1 = "administrative_levels"

    def __init__(self):
        super().__init__()
        self.__investment_repository = DbInvestmentRepository()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        canton = self.object

        context["title"] = f"{_(canton.type)} {canton.name}"
        context["context_object_name"] = canton.type.lower()

        locality = Locality(canton)
        context["images_data"] = locality.images()
        context["population"] = locality.population()
        context["needs"] = locality.needs()

        # Keep existing villages queryset for the Villages tab
        context["villages"] = AdministrativeLevel.objects.filter(
            parent=canton,
        ).filter(
            AdministrativeLevel.type_filter_q(AdministrativeLevel.VILLAGE)
        ).annotate(
            total_estimated_cost=Coalesce(Sum('investments__estimated_cost'), 0),
            total_founded=Coalesce(
                Sum(Case(
                    When(investments__project_status__in=Investment.FUNDED_STATUSES,
                         then=F('investments__estimated_cost')),
                    default=0,
                    output_field=IntegerField(),
                )), 0
            )
        )

        context["mapbox_access_token"] = os.environ.get("MAPBOX_ACCESS_TOKEN")
        context['children_coordinates'] = json.dumps(locality.coordinates())

        return context


class CantonPlanningSummaryView(LoginRequiredApproveRequiredMixin, DetailView):
    model = AdministrativeLevel
    template_name = "canton/tabs/planning_cycle.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        canton = self.get_object()
        planning_service = CantonPlanningService(canton)
        context["planning_summary"] = planning_service.get_summary()
        return context


class CantonMapView(LoginRequiredApproveRequiredMixin, DetailView):
    model = AdministrativeLevel
    template_name = "canton/tabs/map_tab.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        canton = self.get_object()
        context["mapbox_access_token"] = os.environ.get("MAPBOX_ACCESS_TOKEN")

        map_service = CantonMapService(canton)
        villages_map_data = map_service.get_villages_geo_data()
        context["villages_map_data_json"] = json.dumps(villages_map_data, default=str)
        return context


# Class that looks for the file in static/investments/upload_manual.md transforms it in pdf and returns in pdf
class DownloadManualView(PageMixin, LoginRequiredApproveRequiredMixin, DetailView):

    def get(self, request, *args, **kwargs):
        md_url = request.build_absolute_uri(static('investments/upload_manual.md'))
        response = requests.get(md_url)
        md = response.text

        pdf = self.md_to_pdf(md)

        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="upload_manual.pdf"'
        return response

    def md_to_pdf(self, md):
        import markdown
        from xhtml2pdf import pisa
        import io

        # Convert Markdown to HTML
        html = markdown.markdown(md)

        # Create a file-like buffer to receive PDF data
        result = io.BytesIO()

        # Convert HTML to PDF
        pisa_status = pisa.CreatePDF(io.StringIO(html), dest=result)

        # Check for errors
        if pisa_status.err:
            return None

        # Return the PDF data
        return result.getvalue()

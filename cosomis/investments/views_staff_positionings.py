"""
Staff pages on partner positionings: every positioning (and, on request, the
carts not submitted yet), the needs several partners position themselves on,
cost summaries, and the review of a positioning by the moderator.
"""

from collections import defaultdict

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import generic

from administrativelevels.models import AdministrativeLevel, Category
from cosomis.mixins import LoginRequiredApproveRequiredMixin, PageMixin
from investments.models import Investment, Package, PackageFundedInvestment
from investments.views_partner import filter_needs, needs_filter_choices, needs_totals
from usermanager.emails import send_positioning_decision
from usermanager.models import Organization, User
from usermanager.roles import PARTNER_GROUP, can_moderate, is_partner

PAGE_SIZE = 25

STATUS_CHOICES = (
    ("submitted", gettext_lazy("All submitted")),
    (Package.PENDING_APPROVAL, gettext_lazy("Waiting for review")),
    (Package.APPROVED, gettext_lazy("Accepted")),
    (Package.PARTIALLY_APPROVED, gettext_lazy("Partially accepted")),
    (Package.REJECTED, gettext_lazy("Declined")),
    (Package.PENDING_SUBMISSION, gettext_lazy("Carts (not submitted)")),
    ("all", gettext_lazy("Submitted and carts")),
)


class StaffRequiredMixin(LoginRequiredApproveRequiredMixin):
    """Approved accounts that are not partners."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_approved and is_partner(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


def partner_packages(params):
    """Packages of partners holding at least one need, filtered by status,
    organization and partner."""
    qs = Package.objects.filter(user__groups__name=PARTNER_GROUP, funded_investments__isnull=False)
    status = params.get("status") or "submitted"
    if status == "submitted":
        qs = qs.exclude(status=Package.PENDING_SUBMISSION)
    elif status != "all" and status in dict(STATUS_CHOICES):
        qs = qs.filter(status=status)
    organization = params.get("organization", "")
    if organization.isdigit():
        # Submitted positionings keep the organization of the moment; carts follow the partner.
        qs = qs.filter(Q(organization_id=int(organization))
                       | Q(organization__isnull=True, user__organization_id=int(organization)))
    partner = params.get("partner", "")
    if partner.isdigit():
        qs = qs.filter(user_id=int(partner))
    return qs.distinct()


def targeted_items(packages, params):
    """PackageFundedInvestment rows of `packages` whose need matches the need filters."""
    needs = filter_needs(Investment.objects.all(), params)
    return PackageFundedInvestment.objects.filter(package__in=packages, investment__in=needs)


class StaffPositioningsView(StaffRequiredMixin, PageMixin, generic.TemplateView):
    template_name = "investments/staff_positionings/page.html"
    title = gettext_lazy("Partner positionings")
    active_level1 = "staff_positionings"
    TABS = ("positionings", "needs", "summary")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        tab = params.get("tab") if params.get("tab") in self.TABS else "positionings"
        packages = partner_packages(params)
        items = targeted_items(packages, params)
        querystring = params.copy()
        querystring.pop("page", None)
        filters_qs = params.copy()
        for key in ("page", "tab"):
            filters_qs.pop(key, None)

        targeted = Investment.objects.filter(id__in=items.values("investment_id"))
        context.update({
            "tab": tab,
            "params": params,
            "querystring": querystring.urlencode(),
            "filters_querystring": filters_qs.urlencode(),
            "status_choices": STATUS_CHOICES,
            "current_status": params.get("status") or "submitted",
            "organizations": Organization.objects.filter(
                users__groups__name=PARTNER_GROUP).distinct().order_by("name"),
            "partners": User.objects.filter(groups__name=PARTNER_GROUP).order_by("last_name", "email"),
            "keep": [("tab", tab), ("status", params.get("status", "")),
                     ("organization", params.get("organization", "")), ("partner", params.get("partner", ""))],
            "overview": {
                "positionings": packages.count(),
                "partners": packages.values("user").distinct().count(),
                "needs": targeted.count(),
                "cost": targeted.aggregate(total=Sum("estimated_cost"))["total"] or 0,
                "shared_needs": items.values("investment").annotate(
                    partners=Count("package__user", distinct=True)).filter(partners__gte=2).count(),
                "accepted_cost": Investment.objects.filter(id__in=items.filter(
                    status=PackageFundedInvestment.APPROVED).values("investment_id")).aggregate(
                    total=Sum("estimated_cost"))["total"] or 0,
            },
            **needs_filter_choices(Investment.objects.filter(
                id__in=PackageFundedInvestment.objects.filter(
                    package__in=partner_packages(params)).values("investment_id")), params),
        })
        getattr(self, f"_{tab}_context")(context, packages, items)
        return context

    def _positionings_context(self, context, packages, items):
        rows = packages.filter(id__in=items.values("package_id")).select_related(
            "user__organization", "organization", "project").annotate(
            needs=Count("funded_investments", distinct=True),
            cost=Sum("funded_investments__estimated_cost"),
        ).order_by("-submitted_at", "-updated_date")
        context["page_obj"] = Paginator(rows, PAGE_SIZE).get_page(self.request.GET.get("page"))

    def _needs_context(self, context, packages, items):
        min_partners = 2 if self.request.GET.get("shared") == "1" else 1
        partner_items = Prefetch(
            "packagefundedinvestment_set",
            queryset=items.select_related("package__user__organization").order_by("package__user__last_name"),
            to_attr="positioning_items",
        )
        needs = (
            Investment.objects.filter(id__in=items.values("investment_id"))
            .annotate(partners=Count("packagefundedinvestment__package__user", distinct=True,
                                     filter=Q(packagefundedinvestment__in=items)))
            .filter(partners__gte=min_partners)
            .select_related("administrative_level__parent__parent__parent", "sector__category")
            .prefetch_related(partner_items)
            .order_by("-partners", "-estimated_cost", "id")
        )
        context["page_obj"] = Paginator(needs, PAGE_SIZE).get_page(self.request.GET.get("page"))
        context["shared_only"] = min_partners == 2

    def _summary_context(self, context, packages, items):
        """Cost summaries counting each need once per group, even when several
        positionings of the group target it."""
        rows = [
            (inv, cost, status, user_id, package_org or user_org, sector, department, project)
            for inv, cost, status, user_id, package_org, user_org, sector, department, project in items.values_list(
                "investment_id", "investment__estimated_cost", "status",
                "package__user_id", "package__organization__name", "package__user__organization__name",
                "investment__sector__category__name",
                "investment__administrative_level__parent__parent__parent__name",
                "project__name",
            )
        ]

        def group_by(index, label_missing):
            groups = defaultdict(lambda: {"needs": {}, "partners": set(), "accepted": {}})
            for row in rows:
                key = row[index] or label_missing
                group = groups[key]
                group["needs"][row[0]] = row[1] or 0
                group["partners"].add(row[3])
                if row[2] == PackageFundedInvestment.APPROVED:
                    group["accepted"][row[0]] = row[1] or 0
            return sorted(
                ({"label": key, "needs": len(g["needs"]), "cost": sum(g["needs"].values()),
                  "partners": len(g["partners"]), "accepted_cost": sum(g["accepted"].values())}
                 for key, g in groups.items()),
                key=lambda r: -r["cost"],
            )

        no_org = _("No organization")
        context["by_organization"] = group_by(4, no_org)
        context["by_sector"] = group_by(5, "—")
        context["by_department"] = group_by(6, "—")
        context["by_project"] = group_by(7, _("No project or funding source"))


class StaffPositioningDetailView(StaffRequiredMixin, PageMixin, generic.DetailView):
    template_name = "investments/staff_positionings/detail.html"
    title = gettext_lazy("Partner positioning")
    active_level1 = "staff_positionings"

    def get_queryset(self):
        return Package.objects.filter(user__groups__name=PARTNER_GROUP).select_related(
            "user__organization", "project", "review_by")

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not can_moderate(request.user):
            raise PermissionDenied
        package = self.object
        if package.status == Package.PENDING_SUBMISSION:
            messages.error(request, _("This cart has not been submitted yet."))
            return redirect("investments:staff_positioning_detail", pk=package.pk)
        action = request.POST.get("action", "")
        items = PackageFundedInvestment.objects.filter(package=package)
        if action in ("accept_selected", "decline_selected"):
            items = items.filter(id__in=[i for i in request.POST.getlist("item") if i.isdigit()])
            if not items.exists():
                messages.warning(request, _("Select at least one need."))
                return redirect("investments:staff_positioning_detail", pk=package.pk)
        elif action not in ("accept_all", "decline_all"):
            return redirect("investments:staff_positioning_detail", pk=package.pk)
        accept = action.startswith("accept")
        comment = request.POST.get("comment", "").strip()
        with transaction.atomic():
            items.update(
                status=PackageFundedInvestment.APPROVED if accept else PackageFundedInvestment.REJECTED,
                rejection_reason=None if accept else (comment or None),
            )
            decided = review_package(package, request.user, comment)
        if decided:
            send_positioning_decision(package)
            messages.success(request, _("Positioning reviewed: the partner has been notified by email."))
        else:
            messages.success(request, _("Answer saved. Some needs are still waiting for an answer."))
        return redirect("investments:staff_positioning_detail", pk=package.pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        items = PackageFundedInvestment.objects.filter(package=self.object).select_related(
            "investment__administrative_level__parent__parent__parent", "investment__sector__category", "project",
        ).order_by("investment__administrative_level__name")
        other_partners = (
            PackageFundedInvestment.objects.filter(investment__in=items.values("investment_id"))
            .exclude(package=self.object).exclude(package__status=Package.PENDING_SUBMISSION)
            .values("investment_id").annotate(n=Count("package__user", distinct=True))
        )
        context.update({
            "items": items,
            "totals": needs_totals(self.object.funded_investments.all()),
            "other_partners": {row["investment_id"]: row["n"] for row in other_partners},
            "can_review": can_moderate(self.request.user) and self.object.status != Package.PENDING_SUBMISSION,
        })
        return context


def review_package(package, reviewer, comment=""):
    """Recompute the positioning status from its needs. Returns True when every
    need has an answer (the decision can be sent to the partner)."""
    statuses = set(PackageFundedInvestment.objects.filter(package=package).values_list("status", flat=True))
    decided = PackageFundedInvestment.PENDING_APPROVAL not in statuses
    if not decided:
        package.status = Package.PENDING_APPROVAL
    elif statuses == {PackageFundedInvestment.APPROVED}:
        package.status = Package.APPROVED
    elif statuses == {PackageFundedInvestment.REJECTED}:
        package.status = Package.REJECTED
    else:
        package.status = Package.PARTIALLY_APPROVED
    package.review_by = reviewer
    package.reviewed_at = timezone.now()
    if comment:
        package.rejection_reason = comment
    package.save()
    return decided

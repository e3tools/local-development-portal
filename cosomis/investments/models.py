from boto3.session import Session
from botocore.exceptions import NoCredentialsError, ClientError
from django.conf import settings
from django.db import models, transaction
from cosomis.models_base import BaseModel
from django.utils.translation import gettext_lazy as _

from administrativelevels.models import AdministrativeLevel, Project, Task, Sector
from investments.stored_files import get_file_url
from usermanager.models import User


class InvestmentManager(models.Manager):
    """Default manager: hides the needs covered by a funded sub-project.

    A covered need (project_status COVERED) is neither a need nor a funded
    sub-project: leaving it out of `Investment.objects` keeps it out of every
    list, total, dashboard and partner cart. Use `Investment.all_objects` where
    it must be seen: admin, management commands, the village profile.
    """

    def get_queryset(self):
        return super().get_queryset().exclude(project_status=Investment.COVERED)


class PackageQuerySet(models.QuerySet):
    def get_active_cart(self, user):
        """Get active invoice for user"""
        qs = self.model.objects.filter(user=user, status=Package.PENDING_SUBMISSION)
        package = qs.last()
        if qs.count() > 1:
            qs = qs.exclude(id=package.id)
            for obj in qs:
                obj.status = Package.REJECTED
                obj.save()
        elif qs.count() < 1:
            return self.model.objects.create(
                user=user, status=Package.PENDING_SUBMISSION
            )
        return package

    def positionings(self):
        """Carts a partner has submitted (whatever the answer), with at least one need."""
        return self.exclude(status=Package.PENDING_SUBMISSION).filter(
            funded_investments__isnull=False).distinct()

    def submitted_positionings(self):
        """Positionings waiting for the moderator's answer."""
        return self.filter(status=Package.PENDING_APPROVAL, funded_investments__isnull=False).distinct()


class Investment(BaseModel): # Investment module
    NOT_FUNDED = "N"
    FUNDED = "F"
    IN_PROGRESS = "P"
    COMPLETED = "C"
    PAUSED = "PA"
    FUNDED_NOT_STARTED = "FNS"
    # Unfunded need whose object a funded sub-project already delivers (e.g.
    # the market rehabilitation of the arrondissement): see covered_by.
    COVERED = "CV"
    PROJECT_STATUS_CHOICES = (
        (NOT_FUNDED, _("Not Funded")),
        (FUNDED, _("Funded")),
        (IN_PROGRESS, _("In Progress")),
        (COMPLETED, _("Completed")),
        (PAUSED, _("Paused")),
        (FUNDED_NOT_STARTED, _("Funded — not started")),
        (COVERED, _("Covered by a funded sub-project")),
    )
    # Every status that means the investment has a funder.
    FUNDED_STATUSES = (FUNDED, FUNDED_NOT_STARTED, IN_PROGRESS, PAUSED, COMPLETED)
    # Funding filter of the investments page and of the locality "Priorities"
    # tab: querystring value -> project_status.
    FUNDING_FILTER_STATUSES = {
        "not_funded": NOT_FUNDED,
        "funded_not_started": FUNDED_NOT_STARTED,
        "in_progress": IN_PROGRESS,
        "completed": COMPLETED,
    }

    PRIORITY = "p"
    SUBPROJECT = "s"
    INVESTMENT_STATUS_CHOICES = (
        (PRIORITY, _("Priority")),
        (SUBPROJECT, _("SubProject")),
    )

    SUB_COMPONENT_11 = "1.1"
    SUB_COMPONENT_12A = "1.2a"
    SUB_COMPONENT_12B = "1.2b"
    SUB_COMPONENT_13 = "1.3"
    SUB_COMPONENT_CHOICES = (
        (SUB_COMPONENT_11, _("1.1")),
        (SUB_COMPONENT_12A, _("1.2a")),
        (SUB_COMPONENT_12B, _("1.2b")),
        (SUB_COMPONENT_13, _("1.3")),
    )

    sub_component = models.CharField(
        max_length=10,
        choices=SUB_COMPONENT_CHOICES,
        null=True,
        blank=True,
        verbose_name=_("Sub Component")
    )

    ranking = models.PositiveIntegerField(null=True, blank=True)
    title = models.TextField(null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    responsible_structure = models.CharField(max_length=255, null=True, blank=True)
    administrative_level = models.ForeignKey(
        AdministrativeLevel, on_delete=models.CASCADE, related_name="investments"
    )
    sector = models.ForeignKey(
        Sector, on_delete=models.CASCADE, related_name="investments"
    )
    estimated_cost = models.PositiveBigIntegerField()
    real_cost = models.PositiveIntegerField(null=True, blank=True)
    start_date = models.DateField(null=True)
    came_from = models.ManyToManyField(
        Project,
        related_name="projects_investments",
        default=[],
        blank=True,
    )
    
    duration = models.PositiveIntegerField(help_text=_("In days"))
    delays_consumed = models.PositiveIntegerField(help_text=_("In days"))
    physical_execution_rate = models.PositiveIntegerField(help_text=_("Percentage"))
    financial_implementation_rate = models.PositiveIntegerField(
        help_text=_("Percentage")
    )
    # project_manager_id // TBD Probably is the moderator
    investment_status = models.CharField(
        max_length=30, choices=INVESTMENT_STATUS_CHOICES, default=PRIORITY
    )
    project_status = models.CharField(
        max_length=30, choices=PROJECT_STATUS_CHOICES, default=NOT_FUNDED
    )
    endorsed_by_youth = models.BooleanField(default=False)
    endorsed_by_women = models.BooleanField(default=False)
    endorsed_by_agriculturist = models.BooleanField(default=False)
    endorsed_by_pastoralist = models.BooleanField(default=False)
    endorsed_by_chiefs = models.BooleanField(default=False)
    climate_contribution = models.BooleanField(default=False)
    climate_contribution_text = models.TextField(null=True, blank=True)
    latitude = models.FloatField(null=True, blank=True, verbose_name=_("Latitude"))
    longitude = models.FloatField(null=True, blank=True, verbose_name=_("Longitude"))
    funded_by = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        related_name="investments",
        null=True,
        blank=True,
    )
    no_sql_id = models.CharField(max_length=255)
    imported_project_id = models.CharField(max_length=255, null=True, blank=True)

    # Set with project_status COVERED: the funded sub-project that covers it.
    covered_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="covered_needs",
    )

    abandoned_in_the_meantime = models.BooleanField(default=False)
    abandonment_history = models.JSONField(null=True, blank=True)

    # Category review (/investments/category-review/): when a staff member
    # confirmed the sector of this investment, by correcting it or by
    # validating a page of results.
    category_verified_at = models.DateTimeField(null=True, blank=True)
    category_verified_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    objects = InvestmentManager()
    all_objects = models.Manager()

    def get_projects_priority_came_from(self, join_on_chain=True):
        projects = self.came_from.all()
        if join_on_chain:
            return ", ".join([p.name for p in projects])
        else:
            return projects
    
    @property
    def endorsed_groups(self):
        description = (self.description or "").lower()

        return {
            "youth": "jeunes" in description,
            "chiefs": "chefferie" in description,
            "women": "femmes" in description,
            "minorities": "minorités ethniques" in description,
            "farmers": "éleveurs et agriculteurs" in description,
        }
        
    def __str__(self):
        return f'{self.title}'


class InvestmentSectorChange(models.Model):
    """One sector correction made from the category review page.

    Written only when a correction (or its undo) happens and never joined by
    the listing queries, so keeping the history costs nothing on page loads.
    """
    investment = models.ForeignKey(
        Investment, on_delete=models.CASCADE, related_name="sector_changes"
    )
    old_sector = models.ForeignKey(
        Sector, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    new_sector = models.ForeignKey(
        Sector, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    old_estimated_cost = models.PositiveBigIntegerField(null=True)
    new_estimated_cost = models.PositiveBigIntegerField(null=True)
    changed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    # Set on the entry recording an undo: the correction it reverted.
    undoes = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="undone_by"
    )

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name = _("Sector change")
        verbose_name_plural = _("Sector changes")

    def __str__(self):
        return f"{self.investment_id}: {self.old_sector_id} -> {self.new_sector_id}"


class NewNeed(models.Model):
    """A need found in the answers of the facilitators, waiting for a decision.

    Kept apart from Investment on purpose: until someone decides, it appears in no
    list, total, dashboard or cart. A decision is never deleted, so that the same need
    is not proposed again. See investments/new_needs.py.
    """
    PENDING = "pending"
    CREATED = "created"
    ALREADY_HANDLED = "already"
    STATUS_CHOICES = (
        (PENDING, _("To review")),
        (CREATED, _("Added to the portal")),
        (ALREADY_HANDLED, _("Already handled")),
    )

    # <task of eDCC>:<sub-component>:<rank>, also the `no_sql_id` of the investment
    source_key = models.CharField(max_length=120, unique=True)
    administrative_level = models.ForeignKey(
        AdministrativeLevel, on_delete=models.CASCADE, null=True, related_name="new_needs"
    )
    sub_component = models.CharField(max_length=10, choices=Investment.SUB_COMPONENT_CHOICES)
    ranking = models.PositiveIntegerField()
    # as the facilitator wrote it
    title = models.TextField()
    group = models.CharField(max_length=255, blank=True)
    climate_text = models.TextField(blank=True)
    suggested_sector = models.ForeignKey(Sector, on_delete=models.SET_NULL, null=True, related_name="+")
    found_at = models.DateTimeField(auto_now_add=True)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    # the one created, or the one which already answers this need
    investment = models.ForeignKey(Investment, on_delete=models.SET_NULL, null=True, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    decided_at = models.DateTimeField(null=True)
    # None with a date: decided before this page existed
    decided_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")

    def __str__(self):
        return self.title


class Package(BaseModel):  # investments module (orden de compra(cart de invesments(products)))
    PENDING_SUBMISSION = "PS"
    PENDING_APPROVAL = "P"
    APPROVED = "A"
    REJECTED = "R"
    UNDER_EXECUTION = "E"
    PARTIALLY_APPROVED = "PA"
    SELECTED_BY_GOVERNMENT = "SG"
    STATUS = (
        (PENDING_SUBMISSION, _("Pending Submission")),
        (PENDING_APPROVAL, _("Pending Approval")),
        (APPROVED, _("Approved")),
        (REJECTED, _("Rejected")),
        (UNDER_EXECUTION, _("Under Execution")),
        (PARTIALLY_APPROVED, _("Partially Approved")),
        (SELECTED_BY_GOVERNMENT, _("Selected by Government")),
    )

    objects = PackageQuerySet.as_manager()

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="packages",
        null=True,
        blank=True,
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="packages")
    source = models.CharField(
        max_length=255,
        help_text=_("Source of the funding, e.g., a particular organization or grant"),
        blank=True,
        null=True,
    )
    funded_investments = models.ManyToManyField(Investment, through="PackageFundedInvestment", related_name="packages")
    draft_status = models.BooleanField(default=True)
    status = models.CharField(max_length=50, choices=STATUS, default=PENDING_SUBMISSION)
    acknowledge_by_investor = models.BooleanField(default=False)

    review_by = models.ForeignKey(User, on_delete=models.SET_NULL,
                                  help_text=_("User who reviews the status of the Package. This user must be a moderator."),
                                  null=True, blank=True)

    rejection_reason = models.TextField(null=True, blank=True)
    # Partner positioning (the cart once submitted): when, and the partner's note.
    submitted_at = models.DateTimeField(_("Submitted at"), null=True, blank=True)
    partner_note = models.TextField(_("Message from the partner"), null=True, blank=True)
    reviewed_at = models.DateTimeField(_("Reviewed at"), null=True, blank=True)
    # Organization of the partner when the positioning was submitted (kept even
    # if the partner changes organization later).
    organization = models.ForeignKey(
        "usermanager.Organization", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="positionings", verbose_name=_("Organization"),
    )

    def estimated_final_cost(self):
        return self.funded_investments.all().aggregate(
            estimated_final_cost=models.Sum("estimated_cost")
        )["estimated_final_cost"]


class PackageFundedInvestment(BaseModel):
    package = models.ForeignKey(Package, on_delete=models.CASCADE)
    investment = models.ForeignKey(Investment, on_delete=models.CASCADE)
    PENDING_APPROVAL = "P"
    APPROVED = "A"
    REJECTED = "R"
    STATUS = (
        (PENDING_APPROVAL, _("Pending Approval")),
        (APPROVED, _("Approved")),
        (REJECTED, _("Rejected")),
    )

    status = models.CharField(max_length=50, choices=STATUS, default=PENDING_APPROVAL)
    rejection_reason = models.TextField(null=True, blank=True)
    # Optional: the partner's project or funding source meant for this need.
    project = models.ForeignKey(
        Project, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="positioning_items", verbose_name=_("Project or funding source"),
    )

    class Meta:
        db_table = "investments_package_funded_investments"

    def approve(self):
        with transaction.atomic():
            self.status = self.APPROVED
            self.save()
            self.update_package_status()

    def reject(self):
        with transaction.atomic():
            self.status = self.REJECTED
            self.save()
            self.update_package_status()

    def update_package_status(self):
        packages = PackageFundedInvestment.objects.filter(package_id=self.package_id)
        pending = packages.filter(status__in=self.PENDING_APPROVAL).count()

        if pending > 0:
            self.package.status = self.package.PENDING_APPROVAL
            self.package.save()
            return

        approved = packages.filter(status__in=self.APPROVED).count()
        rejected = packages.filter(status__in=self.REJECTED).count()

        if approved > 0 and rejected == 0:
            self.package.status = self.package.APPROVED

        elif rejected > 0 and approved == 0:
            self.package.status = self.package.REJECTED

        elif rejected > 0 and approved > 0:
            self.package.status = self.package.PARTIALLY_APPROVED

        self.package.save()


class Attachment(BaseModel):
    """
    parent info and tasks info
    """
    AWS_STORAGE_BUCKET_NAME = settings.AWS_STORAGE_BUCKET_NAME
    AWS_ACCESS_KEY_ID = settings.AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY = settings.AWS_SECRET_ACCESS_KEY

    PHOTO = "Photo"
    DOCUMENT = "Document"
    TYPE_CHOICES = ((PHOTO, _("Photo")), (DOCUMENT, _("Document")))

    COMMUNITY_PROCESS = "Community Process" 
    INFRASTRUCTURE_IN_PROGRESS = "Infrastructure in Progress"
    COMPLETED_INFRASTRUCTURE = "Completed Infrastructure"

    PROCESS_MOMENTS = (
        (COMMUNITY_PROCESS, _("Community Process")),
        (INFRASTRUCTURE_IN_PROGRESS, _("Infrastructure in Progress")),
        (COMPLETED_INFRASTRUCTURE, _("Completed Infrastructure")),
    )

    adm = models.ForeignKey(
        AdministrativeLevel, on_delete=models.CASCADE, related_name="attachments", null=True, blank=True
    )
    investment = models.ForeignKey(
        Investment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attachments",
    )
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='attachments', null=True, blank=True)
    url = models.URLField(max_length=300)
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=DOCUMENT)
    process_moment = models.CharField(max_length=50, choices=PROCESS_MOMENTS, default=COMMUNITY_PROCESS)

    name = models.CharField(max_length=255, null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(null=True, blank=True)
    
    source = models.CharField(max_length=30, null=True, blank=True)

    @property
    def file_url(self):
        """Address of the file for the browser (`url` is only where it is stored)."""
        return get_file_url(self.pk, self.url)

    @classmethod
    def investment_upload(cls, investment, image, object_name=None):
        s3_client = Session(aws_access_key_id=cls.AWS_ACCESS_KEY_ID, aws_secret_access_key=cls.AWS_SECRET_ACCESS_KEY).client("s3")

        try:
            if object_name is None:
                object_name = image.name

            response = s3_client.upload_fileobj(
                image, cls.AWS_STORAGE_BUCKET_NAME, object_name
            )
            file_url = f"https://{cls.AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com/{object_name}"

            new_attachment = cls.objects.create(
                name=object_name,
                type=cls.PHOTO,
                investment=investment,
                adm=investment.administrative_level,
                url=file_url
            )

            return True, new_attachment

        except NoCredentialsError:
            return False, "Credentials not available"

        except ClientError as e:
            return False, f"Failed to upload file: {e}"

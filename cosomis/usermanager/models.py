from django.db import models
from django.conf import settings
from django.contrib import auth
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.auth.hashers import make_password
from django.utils.translation import gettext_lazy as _
from datetime import timedelta
from django.utils import timezone

from cosomis.models_base import BaseModel


def upload_to_user_photo(instance, filename):
    return f'users/{instance.pk}'


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        """
        Create and save a user with the given username, email, and password.
        """
        if not email:
            raise ValueError("The given email must be set")
        email = self.normalize_email(email)
        # Lookup the real model class from the global app registry so this
        # manager method can be used in migrations. This is fine because
        # managers are by definition working on the real model.
        user = self.model(email=email, **extra_fields)
        user.password = make_password(password)
        user.save(using=self._db)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("username", email.split('@')[0])

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)

    def with_perm(
        self, perm, is_active=True, include_superusers=True, backend=None, obj=None
    ):
        if backend is None:
            backends = auth._get_backends(return_tuples=True)
            if len(backends) == 1:
                backend, _ = backends[0]
            else:
                raise ValueError(
                    "You have multiple authentication backends configured and "
                    "therefore must provide the `backend` argument."
                )
        elif not isinstance(backend, str):
            raise TypeError(
                "backend must be a dotted import path string (got %r)." % backend
            )
        else:
            backend = auth.load_backend(backend)
        if hasattr(backend, "with_perm"):
            return backend.with_perm(
                perm,
                is_active=is_active,
                include_superusers=include_superusers,
                obj=obj,
            )
        return self.none()


class OrganizationQuerySet(models.QuerySet):
    def approved(self):
        return self.filter(status=Organization.APPROVED)


class Organization(BaseModel):
    """Partner organization. The list is managed by the moderator; a person
    signing up can propose a new one, which stays PENDING until reviewed."""
    APPROVED = "approved"
    PENDING = "pending"
    REJECTED = "rejected"
    STATUS_CHOICES = (
        (APPROVED, _("Approved")),
        (PENDING, _("Pending review")),
        (REJECTED, _("Rejected")),
    )

    name = models.CharField(_("Name"), max_length=255)
    description = models.TextField(_("Description"), null=True, blank=True)
    status = models.CharField(_("Status"), max_length=20, choices=STATUS_CHOICES, default=APPROVED)
    submitted_by = models.ForeignKey(
        "User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="submitted_organizations", verbose_name=_("Submitted by"),
    )

    objects = OrganizationQuerySet.as_manager()

    class Meta:
        ordering = ("name",)
        verbose_name = _("Organization")
        verbose_name_plural = _("Organizations")

    def __str__(self):
        return "%s" % self.name


class User(AbstractUser):
    email = models.EmailField(_("email address"), blank=False, null=False, unique=True)

    is_moderator = models.BooleanField(default=False)

    photo = models.ImageField(upload_to=upload_to_user_photo, null=True, blank=True)

    confirm_email_token = models.UUIDField(blank=True, null=True)
    forgot_password_token = models.UUIDField(blank=True, null=True)

    is_password_change = models.BooleanField(default=False)
    email_was_confirm = models.BooleanField(default=False)
    is_approved = models.BooleanField(null=True)

    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL,
                                     null=True, blank=True, related_name='users')
    
    password_changed_once = models.BooleanField(null=True, blank=True, default=None)

    # Contact details shown to the moderator (partner profile page).
    phone = models.CharField(_("Phone"), max_length=50, blank=True, default="")
    job_title = models.CharField(_("Job title"), max_length=150, blank=True, default="")
    # The person of the organization the moderator calls to check what it submits.
    # One per organization, given by the moderator.
    is_focal_point = models.BooleanField(_("Focal point"), default=False)

    objects = UserManager()

    @property
    def is_partner(self):
        from usermanager.roles import is_partner
        return is_partner(self)

    @property
    def can_moderate(self):
        from usermanager.roles import can_moderate
        return can_moderate(self)

    EMAIL_FIELD = "email"
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []


class UserPassCode(models.Model):
    pass_code = models.CharField(max_length=128)
    user = models.OneToOneField(User, on_delete=models.CASCADE)

    def __str__(self) -> str:
        return self.user.__str__()


class ValidationCode(BaseModel):
    code = models.CharField(max_length=128, verbose_name=_('Code'))
    email = models.CharField(max_length=100, verbose_name=_('Email'))
    asking_datetime = models.DateTimeField(verbose_name=_("Asking datetime"))
    validation_code_ending_datetime = models.DateTimeField(verbose_name=_("Validation Code Ending datetime"))
    motif = models.TextField(verbose_name=_('Reason'))
    already_use = models.BooleanField(default=False, verbose_name=_('Already Use?'))



# Default token lifetime: 3 years
TOKEN_LIFETIME = settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'] if settings.SIMPLE_JWT and 'ACCESS_TOKEN_LIFETIME' in settings.SIMPLE_JWT else timedelta(days=365*3)

def default_token_expiry():
    return timezone.now() + TOKEN_LIFETIME


class UserToken(BaseModel):
    """
    Stocke les jetons d'accès pour un service API tiers, liés à un utilisateur.
    """
    
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='api_token', verbose_name=_('User'))
    
    token = models.TextField()
    
    refresh_token = models.TextField(
        null=True, blank=True,
        verbose_name="Jeton de Rafraîchissement",
        help_text="Permet d'obtenir un nouveau jeton d'accès sans reconnexion."
    )
    
    service_name = models.CharField(max_length=100,default='External_API',verbose_name="Nom du Service Tiers")
    
    # A callable, evaluated for each new token (a fixed date computed when the
    # module was imported made every token share one expiry and produced a
    # new migration on every makemigrations).
    expires_at = models.DateTimeField(default=default_token_expiry)


    def __str__(self):
        return f"Jeton pour {self.user.username} - {self.service_name}"

    def is_valid(self):
        return self.expires_at > (timezone.now() + timedelta(minutes=5))
    
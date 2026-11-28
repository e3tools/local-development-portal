import unicodedata

from django.contrib.auth import authenticate, get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.contrib.auth.hashers import UNUSABLE_PASSWORD_PREFIX, identify_hasher
from django import forms
from django.utils.translation import gettext as _
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy

from usermanager.models import Organization

UserModel = get_user_model()


class ReadOnlyPasswordHashWidget(forms.Widget):
    template_name = "auth/widgets/read_only_password_hash.html"
    read_only = True

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        summary = []
        if not value or value.startswith(UNUSABLE_PASSWORD_PREFIX):
            summary.append({"label": gettext("No password set.")})
        else:
            try:
                hasher = identify_hasher(value)
            except ValueError:
                summary.append(
                    {
                        "label": gettext(
                            "Invalid password format or unknown hashing algorithm."
                        )
                    }
                )
            else:
                for key, value_ in hasher.safe_summary(value).items():
                    summary.append({"label": gettext(key), "value": value_})
        context["summary"] = summary
        return context

    def id_for_label(self, id_):
        return None


class ReadOnlyPasswordHashField(forms.Field):
    widget = ReadOnlyPasswordHashWidget

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("disabled", True)
        super().__init__(*args, **kwargs)


class UsernameField(forms.CharField):
    def to_python(self, value):
        return unicodedata.normalize("NFKC", super().to_python(value))

    def widget_attrs(self, widget):
        return {
            **super().widget_attrs(widget),
            "autocapitalize": "none",
            "autocomplete": "username",
        }


class EmailAuthenticationForm(AuthenticationForm):
    """
    Base class for authenticating users. Extend this to get a form that accepts
    username/password logins.
    """

    username = None
    email = forms.EmailField(
        label=_('Email'),
        widget=forms.EmailInput(attrs={"autofocus": True})
    )
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    error_messages = {
        "invalid_login": _(
            "Please enter a correct %(email)s and password. Note that password "
            "field may be case-sensitive."
        ),
        "inactive": _("This account is inactive."),
    }

    def __init__(self, request=None, *args, **kwargs):
        """
        The 'request' parameter is set for custom auth use by subclasses.
        The form data comes in via the standard 'data' kwarg.
        """
        self.request = request
        self.user_cache = None
        self.username_field = UserModel._meta.get_field(UserModel.USERNAME_FIELD)
        forms.forms.BaseForm.__init__(self, *args, **kwargs)
        self.fields['password'].label = _('Password')
        self.fields['email'].label = _('Email')

    def clean(self):
        username = self.cleaned_data.get("email")
        password = self.cleaned_data.get("password")

        if username is not None and password:
            self.user_cache = authenticate(
                self.request, username=username, password=password
            )
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class PassCodeAuthenticationForm(EmailAuthenticationForm):
    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password'].label = _('Pass Code')


class UserCreationForm(forms.ModelForm):
    """
    A form that creates a user, with no privileges, from the given username and
    password.
    """

    error_messages = {
        "password_mismatch": _("The two password fields didn’t match."),
    }
    password1 = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    password2 = forms.CharField(
        label=_("Password confirmation"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        strip=False,
        help_text=_("Enter the same password as before, for verification."),
    )
    username = forms.CharField(
        label=_("Email"),
        widget=forms.EmailInput(attrs={
            "autofocus": True, "placeholder": _("Email")
        }),
        help_text=_("Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only."),
    )
    organization = forms.ModelChoiceField(
        label=_("Organization"),
        queryset=Organization.objects.all()
    )

    class Meta:
        model = UserModel
        fields = ("username", "password1", "password2", "organization")
        field_classes = {"username": UsernameField}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self._meta.model.USERNAME_FIELD in self.fields:
            self.fields[self._meta.model.USERNAME_FIELD].widget.attrs[
                "autofocus"
            ] = True
            self.fields[self._meta.model.USERNAME_FIELD].label = _("Email")
            self.fields[self._meta.model.USERNAME_FIELD].placeholder = _("Email")

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            raise ValidationError(
                self.error_messages["password_mismatch"],
                code="password_mismatch",
            )
        return password2

    def _post_clean(self):
        super()._post_clean()
        # Validate the password after self.instance is updated with form data
        # by super().
        password = self.cleaned_data.get("password2")
        if password:
            try:
                password_validation.validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error("password2", error)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.email = user.username
        if commit:
            user.save()
        return user


class AdminUserCreationForm(UserCreationForm):
    """
    Django admin "Add user" form: email + password, organization optional.
    The login email is stored in both ``username`` and ``email``, so check
    that it is not already used as an email by another account.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organization"].required = False

    def clean_username(self):
        email = UserModel.objects.normalize_email(self.cleaned_data.get("username", ""))
        if UserModel.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("A user with this email already exists."), code="duplicate_email")
        return email


class UserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(
        label=_("Password"),
        help_text=_(
            "Raw passwords are not stored, so there is no way to see this "
            "user’s password, but you can change the password using "
            '<a href="{}">this form</a>.'
        ),
    )

    class Meta:
        model = UserModel
        fields = "__all__"
        field_classes = {"username": UsernameField}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        password = self.fields.get("password")
        if password:
            password.help_text = password.help_text.format("../password/")
        user_permissions = self.fields.get("user_permissions")
        if user_permissions:
            user_permissions.queryset = user_permissions.queryset.select_related(
                "content_type"
            )


class PartnerSignupForm(forms.ModelForm):
    """Partner access request: identity, password and an organization picked
    from the approved list, or a new one proposed for review."""

    email = forms.EmailField(label=gettext_lazy("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    password1 = forms.CharField(
        label=gettext_lazy("Password"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text=password_validation.password_validators_help_text_html(),
    )
    password2 = forms.CharField(
        label=gettext_lazy("Password confirmation"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    organization = forms.ModelChoiceField(
        label=gettext_lazy("Organization"), required=False,
        queryset=Organization.objects.none(),
        empty_label=gettext_lazy("Choose your organization"),
    )
    new_organization_name = forms.CharField(
        label=gettext_lazy("My organization is not in the list: its name"), required=False, max_length=255,
    )
    new_organization_description = forms.CharField(
        label=gettext_lazy("Short description of the organization"), required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    class Meta:
        model = UserModel
        fields = ("first_name", "last_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["organization"].queryset = Organization.objects.approved()
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True

    def clean_email(self):
        email = UserModel.objects.normalize_email(self.cleaned_data["email"]).lower()
        if UserModel.objects.filter(email__iexact=email).exists() or \
                UserModel.objects.filter(username__iexact=email).exists():
            raise ValidationError(gettext("A user with this email already exists."), code="duplicate_email")
        return email

    def clean_new_organization_name(self):
        return " ".join(self.cleaned_data.get("new_organization_name", "").split())

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", ValidationError(gettext("The two password fields didn’t match.")))
        organization, new_name = cleaned.get("organization"), cleaned.get("new_organization_name")
        if organization and new_name:
            self.add_error("new_organization_name", gettext(
                "Choose an organization from the list or propose a new one, not both."))
        elif not organization and not new_name:
            self.add_error("organization", gettext(
                "Choose your organization, or propose it if it is not in the list."))
        elif new_name:
            existing = Organization.objects.filter(name__iexact=new_name).first()
            if existing and existing.status == Organization.APPROVED:
                self.add_error("new_organization_name", gettext(
                    "This organization is already in the list: choose it above."))
        return cleaned

    def _post_clean(self):
        super()._post_clean()
        password = self.cleaned_data.get("password2")
        if password:
            self.instance.email = self.cleaned_data.get("email", "")
            try:
                password_validation.validate_password(password, self.instance)
            except ValidationError as error:
                self.add_error("password2", error)

    def save(self, commit=True):
        from usermanager.roles import PARTNER_GROUP
        from django.contrib.auth.models import Group

        user = super().save(commit=False)
        user.email = user.username = self.cleaned_data["email"]
        user.set_password(self.cleaned_data["password1"])
        user.is_approved = None
        if not commit:
            return user
        user.save()
        organization = self.cleaned_data.get("organization")
        if not organization:
            name = self.cleaned_data["new_organization_name"]
            organization = Organization.objects.filter(
                name__iexact=name, status=Organization.PENDING).first() or Organization.objects.create(
                name=name,
                description=self.cleaned_data.get("new_organization_description") or None,
                status=Organization.PENDING,
                submitted_by=user,
            )
        user.organization = organization
        user.save(update_fields=["organization"])
        user.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])
        return user

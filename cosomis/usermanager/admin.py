from django.contrib.auth.hashers import make_password, check_password

from django.utils.translation import gettext_lazy as _

from django import forms
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm
from django.contrib import admin
from .forms import AdminUserCreationForm, UserChangeForm

from .models import UserPassCode, Organization, User, UserToken


class UserCustomAdmin(UserAdmin):
    form = UserChangeForm
    add_form = AdminUserCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = ('email', 'username', 'date_joined', 'last_login', 'is_staff', "is_moderator")
    search_fields = ('email', 'username')
    readonly_fields = ('date_joined', 'last_login')

    # The default UserAdmin.add_fieldsets omit fields required by our form
    # (organization), which made the "Add user" page fail silently.
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "password1", "password2", "organization")}),
    )

    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (_("Personal info"), {"fields": ("first_name", "last_name", "email", "organization", "photo")}),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "is_moderator",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (_("Management"), {"fields": ("is_password_change", "email_was_confirm", "is_approved", "confirm_email_token")}),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )

    def get_form(self, request, obj=None, **kwargs):
        """
        Use special form during user creation
        """
        defaults = {}
        if obj is None:
            defaults["form"] = self.add_form
        defaults.update(kwargs)
        return super().get_form(request, obj, **defaults)


class UserPassCodeForm(forms.ModelForm):
    class Meta:
        model = UserPassCode
        exclude = []


class UserPassCodeAdmin(admin.ModelAdmin):
    form = UserPassCodeForm
    list_display = ['user', 'pass_code']

    def save_model(self, request, obj, form, change):
        obj.pass_code = make_password(obj.pass_code)
        super().save_model(request, obj, form, change)

    def get_readonly_fields(self, request, obj=None):
        if hasattr(obj, "pass_code"):
            return ['pass_code']
        return self.readonly_fields


admin.site.register(UserPassCode, UserPassCodeAdmin)
admin.site.register(Organization)
admin.site.register(User, UserCustomAdmin)
admin.site.register(UserToken)
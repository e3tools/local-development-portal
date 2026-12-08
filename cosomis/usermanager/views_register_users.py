from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView

from usermanager.access import AdminToolsAccessMixin
from usermanager.models import Organization
from usermanager.bulk_registration import (
    can_register_users, read_excel_rows, analyze_rows, register_users_from_rows,
    organization_column, REQUIRED_COLUMNS, OPTIONAL_COLUMNS,
)

PAYLOAD_SALT = 'usermanager.register_users_by_excel'
PAYLOAD_MAX_AGE = 60 * 60  # l'aperçu reste valable 1 heure


class CanRegisterUsersMixin(AdminToolsAccessMixin):
    """Groupe « Outils d'administration » ET e-mail dans AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API ;
    superutilisateurs refusés (usermanager/access.py)."""


class RegisterUsersByExcelView(CanRegisterUsersMixin, TemplateView):
    """Étape 1 : envoi du fichier -> étape 2 : aperçu -> étape 3 : création."""
    template_name = 'register_users_by_excel.html'

    GENERIC_ORGANIZATION_TYPES = (
        ('commune', _('Town hall of the COMMUNE column')),
        ('prefecture', _('Prefecture of the PREFECTURE column')),
        ('region', _('Governorate of the REGION column')),
    )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['generic_organization_types'] = self.GENERIC_ORGANIZATION_TYPES
        context['organizations'] = Organization.objects.order_by('name').values_list('name', flat=True)
        context['required_columns'] = REQUIRED_COLUMNS
        context['optional_columns'] = OPTIONAL_COLUMNS
        return context

    def post(self, request, *args, **kwargs):
        if request.POST.get('step') == 'confirm':
            return self._confirm(request)
        return self._preview(request)

    def _organization_label(self, organization_type):
        return dict(self.GENERIC_ORGANIZATION_TYPES).get(organization_type, organization_type)

    def _preview(self, request):
        file = request.FILES.get('file')
        organization_type = (request.POST.get('organization_type') or '').strip()
        context = self.get_context_data(selected_organization_type=organization_type)

        if not file:
            context['form_error'] = _('Please choose an Excel file.')
            return self.render_to_response(context)
        if not file.name.lower().endswith(('.xlsx', '.xls')):
            context['form_error'] = _('The file must be an Excel file (.xlsx or .xls).')
            return self.render_to_response(context)
        if not organization_type:
            context['form_error'] = _('Please choose the organization of the users.')
            return self.render_to_response(context)

        try:
            rows, missing_columns, columns = read_excel_rows(file)
        except Exception as e:
            context['form_error'] = _('The file could not be read: %(error)s') % {'error': e}
            return self.render_to_response(context)

        org_column = organization_column(organization_type)
        if org_column and org_column not in columns:
            missing_columns.append(org_column)
        if missing_columns:
            context['form_error'] = _('Missing columns in the file: %(columns)s') % {'columns': ', '.join(missing_columns)}
            return self.render_to_response(context)

        items, summary = analyze_rows(rows, organization_type)
        if not items:
            context['form_error'] = _('The file does not contain any user.')
            return self.render_to_response(context)

        context.update({
            'step': 'preview',
            'file_name': file.name,
            'organization_label': self._organization_label(organization_type),
            'items': items,
            'summary': summary,
            'payload': signing.dumps(
                {'rows': rows, 'organization_type': organization_type, 'file_name': file.name},
                salt=PAYLOAD_SALT, compress=True,
            ),
        })
        return self.render_to_response(context)

    def _confirm(self, request):
        context = self.get_context_data()
        try:
            payload = signing.loads(request.POST.get('payload', ''), salt=PAYLOAD_SALT, max_age=PAYLOAD_MAX_AGE)
        except signing.SignatureExpired:
            context['form_error'] = _('The preview has expired. Please upload the file again.')
            return self.render_to_response(context)
        except signing.BadSignature:
            context['form_error'] = _('Invalid data. Please upload the file again.')
            return self.render_to_response(context)

        rows = payload['rows']
        selected = set()
        for value in request.POST.getlist('selected'):
            if value.isdigit() and int(value) < len(rows):
                selected.add(int(value))
        selected_rows = [row for index, row in enumerate(rows) if index in selected]

        if not selected_rows:
            context['form_error'] = _('No line was selected: nothing was saved.')
            return self.render_to_response(context)

        result, error = register_users_from_rows(selected_rows, payload['organization_type'])
        context.update({
            'step': 'result',
            'file_name': payload.get('file_name'),
            'organization_label': self._organization_label(payload['organization_type']),
            'result': result,
            'error': error,
        })
        return self.render_to_response(context)

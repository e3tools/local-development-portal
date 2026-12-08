import io
from unittest import mock

import pandas as pd
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from usermanager.models import User, Organization
from usermanager.bulk_registration import read_excel_rows, analyze_rows

AUTHORIZED = 'admin@example.com'


def make_excel(rows):
    buffer = io.BytesIO()
    pd.DataFrame(rows).to_excel(buffer, index=False)
    return SimpleUploadedFile(
        'users.xlsx', buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


ROWS = [
    # créé normalement (téléphone numérique, mot de passe numérique)
    {'ADRESSE MAIL': 'new@example.com', 'MOT DE PASSE': 12345678, 'NOM ET PRENOMS': 'DOE John Paul',
     'TITRE': 'Maire', 'TELEPHONE': 90123456, 'COMMUNE': 'Lomé'},
    # existe déjà
    {'ADRESSE MAIL': 'Existing@example.com', 'MOT DE PASSE': 'secret123', 'NOM ET PRENOMS': 'OLD Jane',
     'TITRE': None, 'TELEPHONE': 91000000, 'COMMUNE': 'Lomé'},
    # pas d'organisation
    {'ADRESSE MAIL': 'noorg@example.com', 'MOT DE PASSE': 'secret123', 'NOM ET PRENOMS': 'X Y',
     'TITRE': None, 'TELEPHONE': None, 'COMMUNE': 'Inconnue'},
    # colonne COMMUNE vide : ne doit PAS prendre n'importe quelle mairie
    {'ADRESSE MAIL': 'emptycommune@example.com', 'MOT DE PASSE': 'secret123', 'NOM ET PRENOMS': 'A B',
     'TITRE': None, 'TELEPHONE': None, 'COMMUNE': None},
    # doublon dans le fichier
    {'ADRESSE MAIL': 'new@example.com', 'MOT DE PASSE': 'other1234', 'NOM ET PRENOMS': 'DOE Bis',
     'TITRE': None, 'TELEPHONE': None, 'COMMUNE': 'Lomé'},
    # e-mail invalide
    {'ADRESSE MAIL': 'pas-un-mail', 'MOT DE PASSE': 'secret123', 'NOM ET PRENOMS': 'C D',
     'TITRE': None, 'TELEPHONE': None, 'COMMUNE': 'Lomé'},
]


@override_settings(AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API=f' {AUTHORIZED.upper()} , other@example.com')
@mock.patch('usermanager.bulk_registration.time.sleep')
@mock.patch('usermanager.bulk_registration.user_manager_email_notification', return_value='ok')
class RegisterUsersByExcelViewTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.org = Organization.objects.create(name='Mairie Lomé')
        User.objects.create_user(email='existing@example.com', username='existing', password='x')
        cls.admin = User.objects.create_user(email=AUTHORIZED, username='admin', password='pw')
        from django.contrib.auth.models import Group
        from usermanager.access import ADMIN_TOOLS_GROUP
        cls.admin.groups.add(Group.objects.get_or_create(name=ADMIN_TOOLS_GROUP)[0])
        cls.other = User.objects.create_user(email='random@example.com', username='random', password='pw')
        cls.url = reverse('usermanager:register_users_by_excel')

    def test_anonymous_is_redirected_to_login(self, *_mocks):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_unauthorized_user_gets_403(self, *_mocks):
        self.client.login(email='random@example.com', password='pw')
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_authorized_user_sees_form(self, *_mocks):
        self.client.login(email=AUTHORIZED, password='pw')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="organization_type"')
        self.assertContains(response, f'href="{self.url}"')  # lien dans la sidebar

    def test_sidebar_link_hidden_for_unauthorized_user(self, *_mocks):
        self.client.login(email='random@example.com', password='pw')
        response = self.client.get(reverse('usermanager:token'))
        self.assertContains(response, 'nav-sidebar')
        self.assertNotContains(response, f'href="{self.url}"')

    def test_analysis(self, *_mocks):
        rows, missing, _columns = read_excel_rows(make_excel(ROWS))
        self.assertEqual(missing, [])
        self.assertEqual(rows[0]['TELEPHONE'], '90123456')  # pas "90123456.0"
        items, summary = analyze_rows(rows, 'commune')
        actions = [item['action'] for item in items]
        self.assertEqual(actions, ['create', 'update', 'skip', 'skip', 'skip', 'skip'])
        self.assertEqual(items[0]['organization_name'], 'Mairie Lomé')
        self.assertEqual(summary['to_create'], 1)

    def test_preview_saves_nothing_then_confirm_creates(self, mock_email, _sleep):
        self.client.login(email=AUTHORIZED, password='pw')
        before = User.objects.count()
        response = self.client.post(self.url, {
            'step': 'preview', 'organization_type': 'commune', 'file': make_excel(ROWS),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['step'], 'preview')
        self.assertEqual(User.objects.count(), before)
        mock_email.assert_not_called()

        payload = response.context['payload']
        response = self.client.post(self.url, {
            'step': 'confirm', 'payload': payload, 'selected': ['0', '1'],
        })
        self.assertEqual(response.context['step'], 'result')
        self.assertIsNone(response.context['error'])
        self.assertEqual(response.context['result']['users_saved_emails'], ['new@example.com'])
        created = User.objects.get(email='new@example.com')
        self.assertEqual(created.organization, self.org)
        self.assertEqual((created.last_name, created.first_name), ('DOE', 'John Paul'))
        self.assertTrue(created.check_password('12345678'))
        self.assertEqual(User.objects.get(email='existing@example.com').phone, '91000000')
        self.assertFalse(User.objects.filter(email='emptycommune@example.com').exists())
        mock_email.assert_called_once()

    def test_unticked_lines_are_not_created(self, *_mocks):
        self.client.login(email=AUTHORIZED, password='pw')
        response = self.client.post(self.url, {
            'step': 'preview', 'organization_type': 'commune', 'file': make_excel(ROWS),
        })
        response = self.client.post(self.url, {'step': 'confirm', 'payload': response.context['payload']})
        self.assertIn('form_error', response.context)
        self.assertFalse(User.objects.filter(email='new@example.com').exists())

    def test_tampered_payload_is_rejected(self, *_mocks):
        self.client.login(email=AUTHORIZED, password='pw')
        response = self.client.post(self.url, {'step': 'confirm', 'payload': 'forged', 'selected': ['0']})
        self.assertIn('form_error', response.context)
        self.assertFalse(User.objects.filter(email='new@example.com').exists())

    def test_missing_column_is_reported(self, *_mocks):
        self.client.login(email=AUTHORIZED, password='pw')
        response = self.client.post(self.url, {
            'step': 'preview', 'organization_type': 'commune',
            'file': make_excel([{'ADRESSE MAIL': 'a@b.co', 'MOT DE PASSE': 'secret123'}]),
        })
        self.assertIn('COMMUNE', str(response.context['form_error']))

    def test_page_is_translated_in_french(self, *_mocks):
        from django.utils import translation
        self.client.login(email=AUTHORIZED, password='pw')
        with translation.override('fr'):
            url = reverse('usermanager:register_users_by_excel')
        response = self.client.get(url)
        self.assertContains(response, 'Étape 1/3')
        self.assertContains(response, 'Créer des utilisateurs')


@override_settings(AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API='listed@example.com, grouped_listed@example.com, su@example.com')
class RegisterUsersApiAccessTests(TestCase):
    """API register-users-by-excel : groupe « Outils d'administration » ET e-mail autorisé ; superutilisateur refusé."""
    url = '/api/auth/register-users-by-excel/'

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from usermanager.access import ADMIN_TOOLS_GROUP
        group = Group.objects.get_or_create(name=ADMIN_TOOLS_GROUP)[0]
        User.objects.create_user(email='listed@example.com', username='listed', password='pw')
        User.objects.create_user(email='grouped@example.com', username='grouped', password='pw').groups.add(group)
        User.objects.create_user(email='grouped_listed@example.com', username='ok', password='pw').groups.add(group)
        User.objects.create_superuser(email='su@example.com', username='su', password='pw').groups.add(group)

    def post(self, email):
        return self.client.post(self.url, {'username': email, 'password': 'pw'})

    def test_refused_without_both_checks_or_as_superuser(self):
        for email in ('listed@example.com', 'grouped@example.com', 'su@example.com'):
            with self.subTest(email=email):
                self.assertEqual(self.post(email).status_code, 403)

    def test_group_and_list_pass_the_access_check(self):
        # Accès accordé : la requête va jusqu'au contrôle du fichier (absent -> 400).
        self.assertEqual(self.post('grouped_listed@example.com').status_code, 400)

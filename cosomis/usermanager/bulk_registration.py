"""Création de comptes en masse à partir d'un fichier Excel.

Partagé par l'API (RegisterUsersByUploadingExcelAPIView) et l'interface web
(RegisterUsersByExcelView) : lecture du fichier, aperçu sans écriture, puis
création effective des comptes.
"""
import math
import time

import pandas as pd
from django.conf import settings
from django.db.models.functions import Lower
from django.utils.translation import gettext as _

from usermanager.models import User, Organization
from usermanager.functions import user_manager_email_notification


# Choix "génériques" de organization_type : l'organisation est retrouvée
# ligne par ligne à partir de la colonne Excel indiquée.
ORGANIZATION_TYPE_COLUMNS = {
    'commune': ('COMMUNE', 'Mairie '),
    'prefecture': ('PREFECTURE', 'Préfecture '),
    'region': ('REGION', 'Gouvernorat '),
}

REQUIRED_COLUMNS = ('ADRESSE MAIL', 'MOT DE PASSE')
OPTIONAL_COLUMNS = ('NOM ET PRENOMS', 'TITRE', 'TELEPHONE')

# Pause entre deux e-mails (évite de surcharger le serveur de messagerie)
EMAIL_PAUSE_SECONDS = 2
# Au-delà, une requête risque de dépasser le délai du serveur (60 s sur Vercel)
SAFE_NUMBER_OF_CREATIONS_PER_REQUEST = 20
MIN_PASSWORD_LENGTH = 8


def get_authorized_registration_emails():
    """Emails listés dans AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API."""
    return [
        email.strip().lower()
        for email in settings.AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API.split(',')
        if '@' in email.strip()
    ]


def can_register_users(user):
    """True si l'utilisateur est autorisé à créer des comptes par fichier Excel."""
    email = getattr(user, 'email', None)
    if not email:
        return False
    return email.strip().lower() in get_authorized_registration_emails()


def _clean_cell(value):
    """Cellule Excel -> texte nettoyé, ou None si vide.

    pandas renvoie NaN (float, donc "vrai") pour une cellule vide et des
    nombres pour les téléphones / mots de passe numériques : sans cette
    conversion, `.strip()` plantait l'import entier.
    """
    if value is None:
        return None
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if value.is_integer():
            value = int(value)
    value = str(value).strip()
    return value or None


def read_excel_rows(file):
    """Lit le fichier Excel et renvoie (lignes nettoyées, colonnes manquantes)."""
    df = pd.read_excel(file, dtype=object)
    df.columns = [str(column).strip() for column in df.columns]
    rows = [
        {column: _clean_cell(value) for column, value in record.items()}
        for record in df.to_dict(orient="records")
    ]
    missing_columns = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    return rows, missing_columns, list(df.columns)


def _is_valid_email(email):
    return bool(email) and '@' in email and '.' in email.split('@')[-1]


def _split_full_name(full_name):
    parts = (full_name or '').split()
    last_name = (parts[0] if parts else '').upper()
    first_name = ' '.join(parts[1:]).title()
    return last_name, first_name


def _organization_queryset(row, organization_type):
    """Organisations candidates pour une ligne (None si on ne peut pas chercher)."""
    if organization_type in ORGANIZATION_TYPE_COLUMNS:
        column, prefix = ORGANIZATION_TYPE_COLUMNS[organization_type]
        value = row.get(column)
        if not value:
            # Un filtre icontains='' prendrait n'importe quelle organisation
            return None
        return Organization.objects.filter(name__icontains=prefix).filter(name__icontains=value).order_by('pk')
    return Organization.objects.filter(name__iexact=organization_type).order_by('pk')


def find_organization(row, organization_type):
    queryset = _organization_queryset(row, organization_type)
    return queryset.first() if queryset is not None else None


def organization_column(organization_type):
    if organization_type in ORGANIZATION_TYPE_COLUMNS:
        return ORGANIZATION_TYPE_COLUMNS[organization_type][0]
    return None


def analyze_rows(rows, organization_type):
    """Aperçu de ce que l'import ferait, sans rien écrire en base.

    Chaque ligne reçoit une action ('create', 'update', 'skip') et une liste
    de remarques (niveau Bootstrap + texte).
    """
    emails = [row.get('ADRESSE MAIL') for row in rows if row.get('ADRESSE MAIL')]
    existing_emails = set(
        User.objects.annotate(email_lower=Lower('email'))
        .filter(email_lower__in=[email.lower() for email in emails])
        .values_list('email_lower', flat=True)
    )
    org_column = organization_column(organization_type)
    organization_cache = {}
    seen_emails = {}
    items = []

    for index, row in enumerate(rows):
        line = index + 2  # ligne 1 = en-têtes dans Excel
        email = row.get('ADRESSE MAIL')
        password = row.get('MOT DE PASSE')
        full_name = row.get('NOM ET PRENOMS')
        remarks = []
        action = 'create'
        organization_name = None

        if not email and not password and not full_name:
            continue  # ligne vide

        if not _is_valid_email(email):
            action = 'skip'
            remarks.append(('danger', _('Missing or invalid e-mail address: the line is ignored.')))
        elif email.lower() in seen_emails:
            action = 'skip'
            remarks.append(('danger', _('E-mail already present on line %(line)s of the file: this line is ignored.') % {'line': seen_emails[email.lower()]}))
        elif email.lower() in existing_emails:
            action = 'update'
            if row.get('TELEPHONE'):
                remarks.append(('info', _('An account already exists: only its phone number will be updated.')))
            else:
                remarks.append(('info', _('An account already exists: nothing will be changed.')))

        if _is_valid_email(email):
            seen_emails.setdefault(email.lower(), line)

        if action == 'create':
            if not password:
                action = 'skip'
                remarks.append(('danger', _('No password: the line is ignored.')))
            elif len(password) < MIN_PASSWORD_LENGTH:
                remarks.append(('warning', _('Weak password (less than %(n)s characters).') % {'n': MIN_PASSWORD_LENGTH}))

        if action == 'create':
            key = row.get(org_column) if org_column else organization_type
            if key not in organization_cache:
                queryset = _organization_queryset(row, organization_type)
                candidates = list(queryset.values_list('name', flat=True)[:5]) if queryset is not None else []
                organization_cache[key] = candidates
            candidates = organization_cache[key]
            if not candidates:
                action = 'skip'
                if org_column and not row.get(org_column):
                    remarks.append(('danger', _('Column %(column)s is empty: no organization, the account will not be created.') % {'column': org_column}))
                else:
                    remarks.append(('danger', _('No matching organization: the account will not be created.')))
            else:
                organization_name = candidates[0]
                if len(candidates) > 1:
                    remarks.append(('warning', _('Several organizations match (%(names)s): "%(chosen)s" will be used.') % {
                        'names': ', '.join(candidates), 'chosen': organization_name,
                    }))

        if action == 'create':
            if not full_name:
                remarks.append(('warning', _('No name: the account will be created without a first or last name.')))
            elif len(full_name.split()) < 2:
                remarks.append(('warning', _('Only one word in the name: it will be used as the last name, the first name will be empty.')))
            if not row.get('TELEPHONE'):
                remarks.append(('info', _('No phone number.')))

        last_name, first_name = _split_full_name(full_name)
        items.append({
            'index': index,
            'line': line,
            'email': email,
            'last_name': last_name,
            'first_name': first_name,
            'title': row.get('TITRE'),
            'phone': row.get('TELEPHONE'),
            'organization_value': row.get(org_column) if org_column else None,
            'organization_name': organization_name,
            'action': action,
            'remarks': remarks,
            'has_danger': any(level == 'danger' for level, _text in remarks),
            'has_warning': any(level == 'warning' for level, _text in remarks),
        })

    summary = {
        'total': len(items),
        'to_create': sum(1 for item in items if item['action'] == 'create'),
        'to_update': sum(1 for item in items if item['action'] == 'update'),
        'to_skip': sum(1 for item in items if item['action'] == 'skip'),
        'with_warnings': sum(1 for item in items if item['action'] == 'create' and item['has_warning']),
    }
    summary['estimated_seconds'] = summary['to_create'] * EMAIL_PAUSE_SECONDS
    summary['too_many_for_one_request'] = summary['to_create'] > SAFE_NUMBER_OF_CREATIONS_PER_REQUEST
    summary['safe_limit'] = SAFE_NUMBER_OF_CREATIONS_PER_REQUEST
    return items, summary


def register_users_from_rows(rows, organization_type):
    """Crée les comptes et envoie les e-mails.

    Retourne (result, error) : result contient toujours les compteurs et
    listes, même partiels ; error est le message de l'exception, ou None.
    """
    users_saved_emails = []
    mails_not_sent_to = []
    users_emails_already_exist = []
    users_cant_see_organization = []
    error = None

    try:
        for row in rows:
            email = row.get('ADRESSE MAIL')
            password = row.get('MOT DE PASSE')
            if not (_is_valid_email(email) and password):
                continue

            existing = User.objects.filter(email__iexact=email)
            if existing.exists():
                if row.get('TELEPHONE'):
                    existing.update(phone=row.get('TELEPHONE'))
                users_emails_already_exist.append(email)
                continue

            organization = find_organization(row, organization_type)
            if not organization:
                users_cant_see_organization.append(email)
                continue

            last_name, first_name = _split_full_name(row.get('NOM ET PRENOMS'))
            title = row.get('TITRE') or ''

            user = User.objects.create_user(
                email=email,
                username=email,
                password=password,
                phone=row.get('TELEPHONE'),
            )
            user.first_name = first_name
            user.last_name = last_name
            user.is_approved = True
            user.is_active = True
            user.password_changed_once = False
            user.organization = organization
            user.save()

            users_saved_emails.append(email)

            msg = user_manager_email_notification(
                {'email': email, 'first_name': f"{last_name} {first_name}" if last_name else first_name, 'last_name': last_name, 'username': email},
                "user_created_notification",
                motif=password,
                deadline=None,
                user_position=(f"l'{title}" if title.lower().startswith(('a', 'e', 'i', 'o', 'u')) else f"le {title}") if title else None
            )
            if msg == 'error':
                mails_not_sent_to.append(email)

            time.sleep(EMAIL_PAUSE_SECONDS)
    except Exception as e:
        error = str(e)

    result = {
        "number_of_users_created": len(users_saved_emails),
        "number_of_users_already_exist": len(users_emails_already_exist),
        "number_of_mails_not_sent_to": len(mails_not_sent_to),
        "number_of_users_cant_see_organization": len(users_cant_see_organization),
        "users_saved_emails": users_saved_emails,
        "users_emails_already_exist": users_emails_already_exist,
        "mails_not_sent_to": mails_not_sent_to,
        "users_cant_see_organization": users_cant_see_organization,
    }
    return result, error


def register_users_from_excel(file, organization_type):
    """Lecture + création en une passe (utilisé par l'API)."""
    try:
        rows, _missing, _columns = read_excel_rows(file)
    except Exception as e:
        result, _error = register_users_from_rows([], organization_type)
        return result, str(e)
    return register_users_from_rows(rows, organization_type)

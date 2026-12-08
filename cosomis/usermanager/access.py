"""Accès aux outils d'administration du LDP : « Commandes / sync » et « Créer des utilisateurs ».

Deux niveaux de vérification, tous deux obligatoires :
  1. le compte appartient au groupe ADMIN_TOOLS_GROUP (géré dans l'admin Django : Groupes) ;
  2. son e-mail figure dans AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API (réglage / variable d'environnement).

Le statut superutilisateur (is_superuser) ne donne AUCUN accès : un superutilisateur est refusé, même s'il est
dans le groupe et dans la liste. Un compte inactif est refusé.
"""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied

ADMIN_TOOLS_GROUP = "Outils d'administration"


def can_use_admin_tools(user):
    from usermanager.models import User
    # Seul un compte LDP (pas un Facilitator CDD renvoyé par l'API de connexion) peut être autorisé.
    if not isinstance(user, User) or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return False
    if not user.groups.filter(name=ADMIN_TOOLS_GROUP).exists():
        return False
    from usermanager.bulk_registration import can_register_users  # liste AUTHORIZED_USERS_...
    return can_register_users(user)


class AdminToolsAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Non connecté : page de connexion ; connecté sans les deux autorisations : 403."""

    def test_func(self):
        return can_use_admin_tools(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied
        return super().handle_no_permission()

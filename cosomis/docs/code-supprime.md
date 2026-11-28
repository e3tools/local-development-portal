# Registre du code supprimé

*Code retiré volontairement de la branche `benin-main`, pour qu'il ne revienne pas lors d'une fusion depuis une autre branche (`main`, `develop2`…).*

**Avant de fusionner une autre branche**, vérifier que rien de ce registre ne réapparaît. Le test `cosomis/tests/test_removed_code.py` le vérifie automatiquement pour les **fichiers** et les **noms de routes** listés ci-dessous : il échoue si l'un d'eux revient.

**Pour ajouter une entrée** : une ligne dans le tableau concerné, avec le chemin (relatif à `cosomis/`) ou le nom de route entre accents graves dans la première colonne, la raison, et le commit ou la branche de la suppression.

Si un élément doit vraiment revenir, retirer sa ligne du registre dans le même commit, en expliquant pourquoi dans le message de commit.

## Fichiers

| Fichier | Raison | Supprimé dans |
|---|---|---|
| `administrativelevels/templates/canton/tabs/priorities.html` | Remplacé par l'onglet « Priorités » partagé (`shared/locality_priorities.html`) | 6240e16c |
| `administrativelevels/templates/commune/tabs/priorities.html` | Idem | 6240e16c |
| `administrativelevels/tests/test_canton_priorities_partial_view.py` | Testait la vue partielle supprimée | 6240e16c |
| `administrativelevels/tests/test_commune_priorities_partial_view.py` | Idem | 6240e16c |
| `administrativelevels/templates/administrative_level/detail/tabs/service_infrastructure.html` | Inclus nulle part (l'onglet « Infrastructure » du village affiche « Bientôt disponible ») | benin/perf-profils-requetes |
| `administrativelevels/templates/administrative_level/detail/tabs/upper_service_infrastructure.html` | Inclus nulle part ; son calcul récursif coûtait ~1 000 requêtes sur la page pays | benin/perf-profils-requetes |

## Routes (noms d'URL)

| Route | Raison | Supprimé dans |
|---|---|---|
| `administrativelevels:commune_priorities_partial` | Remplacée par `administrativelevels:locality_priorities` | 6240e16c |
| `administrativelevels:canton_priorities_partial` | Idem | 6240e16c |
| `administrativelevels:attachment_download` | Téléchargeait n'importe quelle URL passée dans le chemin ; inutilisée (le téléchargement passe par `attachment_download_by_id`) | e2ed6a2f |

## Autres suppressions (non vérifiées automatiquement)

| Élément | Raison | Supprimé dans |
|---|---|---|
| Vues `CartView`, `PackageDetailView`, `InvestorApprovesListView`, `ModeratorApprovalsListView`, `ModeratorPackageReviewView` ; formulaires `InvestmentsForm`, `PackageApprovalForm`, `UserApprovalForm` | Remplacés par le panier partenaire, les positionnements et la gestion des partenaires (les anciennes URL redirigent) | e2ed6a2f |
| Méthode `AdministrativeLevelDetailView.__get_upper_services_infrastructure` et filtre de gabarit `InfrastructurePercentage` | Ne servaient qu'au gabarit `upper_service_infrastructure.html`, inclus nulle part | benin/perf-profils-requetes |
| Mixins `CommunePrioritiesMixin`, `CantonPrioritiesMixin` | Remplacés par `administrativelevels/locality_priorities.py` | 6240e16c |
| Signal d'e-mail « bienvenue » à chaque création d'utilisateur ; signal d'e-mail de statut de package | Remplacés par les e-mails explicites de `usermanager/emails.py` | e2ed6a2f |

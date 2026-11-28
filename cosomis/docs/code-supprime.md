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
| `administrativelevels/templates/administrativelevel_detail.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `administrativelevels/templates/administrativelevel_village_list.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `administrativelevels/templates/canton_detail copy.html` | Copie de travail d'un gabarit | benin/chore-templates-morts |
| `administrativelevels/templates/canton_detail.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `administrativelevels/templates/village_detail copy.html` | Copie de travail d'un gabarit | benin/chore-templates-morts |
| `administrativelevels/templates/components/administrative_level_overview.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/villages_overview_under_canton.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/overview_canton_infrastructure_and_services.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/overview_village_civil_servants_associations.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/village_attachments_images.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/cvd_create.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/cvd_detail.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/cvds_list.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/geographical_unit_create.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/geographical_unit_detail.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/geographical_unit_list.html` | Pages CVD / unités géographiques (Togo) : plus aucune vue ni route | benin/chore-templates-morts |
| `administrativelevels/templates/prefecture/prefecture_detail.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `administrativelevels/templates/region/region_detail.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `administrativelevels/templates/priorities/goals.html` | Anciennes pages de priorités (django_unicorn, route désactivée) | benin/chore-templates-morts |
| `administrativelevels/templates/priorities/obstacles.html` | Anciennes pages de priorités (django_unicorn, route désactivée) | benin/chore-templates-morts |
| `administrativelevels/templates/priorities/priorities.html` | Anciennes pages de priorités (django_unicorn, route désactivée) | benin/chore-templates-morts |
| `administrativelevels/templates/priorities/layouts/base_priorities.html` | Anciennes pages de priorités (django_unicorn, route désactivée) | benin/chore-templates-morts |
| `administrativelevels/templates/shared/grm_table.html` | Inclus nulle part | benin/chore-templates-morts |
| `administrativelevels/templates/upload.html` | Inclus nulle part | benin/chore-templates-morts |
| `cdd_funnel/templates/village_list.html` | Ancienne page de profil, remplacée (vue générique, `canton/canton_detail.html`…) | benin/chore-templates-morts |
| `cosomis/templates/common/progress_bar.html` | Inclus nulle part | benin/chore-templates-morts |
| `investments/templates/investments/cart.html` | Ancien panier / package / modération, remplacés par l'espace partenaire | benin/chore-templates-morts |
| `investments/templates/investments/package.html` | Ancien panier / package / modération, remplacés par l'espace partenaire | benin/chore-templates-morts |
| `investments/templates/investments/investor/approvals_list.html` | Ancien panier / package / modération, remplacés par l'espace partenaire | benin/chore-templates-morts |
| `investments/templates/investments/moderator/approvals_list.html` | Ancien panier / package / modération, remplacés par l'espace partenaire | benin/chore-templates-morts |
| `investments/templates/investments/moderator/package_review.html` | Ancien panier / package / modération, remplacés par l'espace partenaire | benin/chore-templates-morts |
| `administrativelevels/templates/components/subprojects_modal.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/modal_upload_one_sheet.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/overview_canton_community_details.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/priorities_modal.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/administrative_level_planning_status.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/priorities_list.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `administrativelevels/templates/components/subprojects_list.html` | Composant inclus uniquement par des gabarits supprimés | benin/chore-templates-morts |
| `cosomis/templates/common/400.html` | Jamais utilisée (Django cherche `400.html` à la racine) ; remplacée par `cosomis/templates/400.html` | benin/feat-pages-erreur |
| `cosomis/templates/common/403.html` | Jamais utilisée (Django cherche `403.html` à la racine) ; remplacée par `cosomis/templates/403.html` | benin/feat-pages-erreur |
| `cosomis/templates/common/404.html` | Jamais utilisée (Django cherche `404.html` à la racine) ; remplacée par `cosomis/templates/404.html` | benin/feat-pages-erreur |
| `cosomis/templates/common/500.html` | Jamais utilisée (Django cherche `500.html` à la racine) ; remplacée par `cosomis/templates/500.html` | benin/feat-pages-erreur |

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

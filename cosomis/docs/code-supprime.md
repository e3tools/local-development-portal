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
| `cosomis/forms.py` | Ne contenait que `DeleteConfirmForm`, utilisé par la vue supprimée `DeleteObjectFormView` | benin/chore-code-mort |
| `usermanager/utils.py` | E-mails de bienvenue / confirmation / statut de package, remplacés par `usermanager/emails.py` | benin/chore-code-mort |
| `usermanager/tokens/utils.py` | Générateurs de jetons jamais appelés | benin/chore-code-mort |
| `administrativelevels/libraries/convert_file_to_dict.py` | Conversion de fichiers utilisée seulement par `libraries/services`, jamais branché | benin/chore-code-mort |
| `administrativelevels/libraries/call_services.py` | Entièrement commenté | benin/chore-code-mort |
| `administrativelevels/libraries/services/views_file.py` | Vues de service jamais routées | benin/chore-code-mort |
| `administrativelevels/libraries/services/urls.py` | Jamais inclus dans les URL | benin/chore-code-mort |
| `administrativelevels/api/views.py` | API d'origine Togo, désactivée (include commenté), presque entièrement commentée | benin/chore-code-mort |
| `administrativelevels/api/urls.py` | Idem | benin/chore-code-mort |
| `usermanager/templates/email/welcome.html` | Utilisé par `usermanager/utils.py` (supprimé) | benin/chore-code-mort |
| `usermanager/templates/email/confirmation_email.html` | Idem | benin/chore-code-mort |
| `usermanager/templates/email/package/approved.html` | Idem | benin/chore-code-mort |
| `usermanager/templates/email/package/partially_approved.html` | Idem | benin/chore-code-mort |
| `usermanager/templates/email/package/pending_approval.html` | Idem | benin/chore-code-mort |
| `usermanager/templates/email/package/rejected.html` | Idem | benin/chore-code-mort |
| `messages.mo` | Catalogue compilé égaré à la racine (le vrai est dans `locale/fr/LC_MESSAGES/`) | benin/chore-racine-depot |
| `administrativelevels/services/canton_summary_service.py` | Remplacé par le service commun `administrativelevels/locality.py` (`Locality`) | benin/refactor-service-localite |
| `administrativelevels/tests/test_canton_summary_service.py` | Testait le service supprimé (couvert par `test_locality.py` et `test_canton_detail_view.py`) | benin/refactor-service-localite |
| `administrativelevels/locality_stats.py` | Fusionné dans `administrativelevels/locality.py` | benin/refactor-service-localite |
| `administrativelevels/views.py` | Découpé en paquet `administrativelevels/views/` (un module par thème) : reporter les changements dans le module concerné, ne pas recréer le fichier | benin/refactor-decoupage-vues |
| `administrativelevels/management/commands/1_syncvillagegeneral.py` | Version Togo, remplacée par 1_syncvillagegeneral_bj | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/2_syncpriorities.py` | Version Togo, remplacée par 2_syncpriorities_bj, elle-même supprimée | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/5_synctasks.py` | Version Togo, remplacée par 5_synctasks_bj, elle-même supprimée | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/7_updatetaskresponses.py` | Version Togo, remplacée par 7_updatetaskresponses_bj, elle-même supprimée | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/9_syncattachments.py` | Version Togo, remplacée par 9_syncattachments_bj, elle-même supprimée | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/5_synctasks_bj.py` | Remplacée par `sync_edcc` | benin/feat-synchro-edcc |
| `administrativelevels/management/commands/9_syncattachments_bj.py` | Remplacée par `sync_edcc` | benin/feat-synchro-edcc |
| `administrativelevels/management/commands/7_updatetaskresponses_bj.py` | Remplacée par `sync_edcc` ; écrivait les réponses sous une forme que la page d'une tâche ne lit pas | benin/feat-synchro-edcc |
| `administrativelevels/management/commands/2_syncpriorities_bj.py` | Dangereuse : recréait les besoins déjà renommés ou arbitrés | benin/feat-synchro-edcc |
| `administrativelevels/management/commands/list_facilitator_with_specific_uncompleted_task_bj.py` | Listes d'eDCC (tâches et agents) | benin/feat-synchro-edcc |
| `administrativelevels/management/commands/3_syncpopulation.py` | Synchro CouchDB de l'ancien cycle (Togo), sans équivalent Bénin utilisé | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/4_syncendorsement.py` | Ancien cycle ; les cases « porté par » viennent de populate_endorsed_booleans | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/6_updatecurrenttask.py` | Ancien cycle (Togo) | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/8_syncclimatecontribution.py` | Ancien cycle (Togo) | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/10_updatefacilitatorstoadminlevel.py` | Ancien cycle (Togo) | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/sync_service_infrastructure_togo.py` | Spécifique Togo | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/4_random_data.py` | Dangereuse : écrase les cases « porté par » avec des valeurs factices | benin/chore-commandes-gestion |
| `investments/management/commands/simulate_mark_investments_funded.py` | Dangereuse : marque 843 besoins financés (simulation) | benin/chore-commandes-gestion |
| `investments/management/commands/simulate_rollback_mark_investments_funded.py` | Rollback de la simulation ci-dessus | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/create_training_users.py` | Dangereuse : 100 comptes au mot de passe commun | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/remove_training_users.py` | Pendant de create_training_users | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/add_priorities_date.py` | Dangereuse : dates aléatoires | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/export_cdd_data.py` | Cassée (importe un modèle qui n'existe plus) | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/priorities_diagnostic.py` | Cassée (importe un modèle qui n'existe plus) | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/update_coso_subprojects_mis_export.py` | Cassée (dépendance thefuzz absente) | benin/chore-commandes-gestion |
| `investments/management/commands/fix_forage_categorization.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `investments/management/commands/fix_forage_categorization_2.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/missing_demographics.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/resync_attachments.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/sync_proj_vill_coor.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/check_investments_consistency.py` | Contrôle ponctuel | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/check_missing_investments.py` | Contrôle ponctuel | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/ensures_the_compliance_of_securities_and_sectors.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/update_investment_description.py` | Correctif ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/sync_subprojects_from_excel.py` | Import ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/sync_subprojects_from_api.py` | Import ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `administrativelevels/management/commands/update_subprojects_attachments_by_api_mis.py` | Import ponctuel déjà appliqué | benin/chore-commandes-gestion |
| `cdd_client.py` | Client CDD (CouchDB) sans aucun utilisateur ; le client `no_sql_client.py` est conservé | benin/chore-couchdb |
| `administrativelevels/templates/administrative_level/create.html` | Création de niveau administratif : le portail ne crée pas de localités (elles viennent des imports) ; la page renvoyait une erreur 500 | benin/chore-n6-code-herite |
| `dashboard/views_subprojects.py` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/views_administrativelevels.py` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/views_excel.py` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/functions.py` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/forms.py` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/templates/dashboard_subprojects.html` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/templates/dashboard_administrativelevels.html` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/templates/tracking.html` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |
| `dashboard/templates/components/summary_table.html` | Anciens tableaux de bord (suivi des sous-projets, niveaux administratifs : vagues, phases, CVD du Togo), hors menu ; remplacés par `dashboard_summary` (les anciennes URL y redirigent) | benin/chore-n6-code-herite |

## Routes (noms d'URL)

| Route | Raison | Supprimé dans |
|---|---|---|
| `administrativelevels:commune_priorities_partial` | Remplacée par `administrativelevels:locality_priorities` | 6240e16c |
| `administrativelevels:canton_priorities_partial` | Idem | 6240e16c |
| `administrativelevels:attachment_download` | Téléchargeait n'importe quelle URL passée dans le chemin ; inutilisée (le téléchargement passe par `attachment_download_by_id`) | e2ed6a2f |
| `administrativelevels:create` | Création de niveau administratif : le portail ne crée pas de localités | benin/chore-n6-code-herite |
| `dashboard:dashboard` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_administrativelevels` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects_sectors` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects_sectors_amount` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects_sectors_and_steps` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects_steps_already_track` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_subprojects_current_steps` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_waves` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_waves_times` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_summary_administrativel_levels_number` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_summary_allocation` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |
| `dashboard:dashboard_download_excel_file` | Anciens tableaux de bord supprimés (les URL `/dashboard/`, `/dashboard/subprojects/`, `/dashboard/administrativelevels/` redirigent vers `dashboard_summary`) | benin/chore-n6-code-herite |

## Autres suppressions (non vérifiées automatiquement)

| Élément | Raison | Supprimé dans |
|---|---|---|
| Vues `CartView`, `PackageDetailView`, `InvestorApprovesListView`, `ModeratorApprovalsListView`, `ModeratorPackageReviewView` ; formulaires `InvestmentsForm`, `PackageApprovalForm`, `UserApprovalForm` | Remplacés par le panier partenaire, les positionnements et la gestion des partenaires (les anciennes URL redirigent) | e2ed6a2f |
| Méthode `AdministrativeLevelDetailView.__get_upper_services_infrastructure` et filtre de gabarit `InfrastructurePercentage` | Ne servaient qu'au gabarit `upper_service_infrastructure.html`, inclus nulle part | benin/perf-profils-requetes |
| Mixins `CommunePrioritiesMixin`, `CantonPrioritiesMixin` | Remplacés par `administrativelevels/locality_priorities.py` | 6240e16c |
| Signal d'e-mail « bienvenue » à chaque création d'utilisateur ; signal d'e-mail de statut de package | Remplacés par les e-mails explicites de `usermanager/emails.py` | e2ed6a2f |
| Fonctions et classes jamais appelées : `FinancialPartnerForm` ; filtres/tags `join_with_commas`, `call_method`, `get_step_color`, `structureTheFields`, `string_to_date` ; `extract_priority_description` ; `DeleteObjectFormView` ; `get_user_by_email` ; `IsModeratorMixin` ; `is_jwt_token_valid`, `refresh_jwt_token`, `jwt_token_remaining_time`, `create_token_for_all_users`, `token_view` ; `needs_queryset` | Aucun appel dans le code ni les gabarits | benin/chore-code-mort |
| Dans `cosomis/utils.py` : `all_functions_call`, `set_projects_images` (SQL en dur), `sort_dictionary_list_by_field` et six fonctions de sous-projets Togo (`attribute_component_to_subprojects`, `attribute_project_to_subprojects`, `link_infrastures_to_subproject`, `copy_cvd_to_list_of_beneficiary_villages`, `set_step`, `save_subproject_tracking`) | Jamais appelées ; quatre faisaient référence à des modèles qui n'existent plus | benin/chore-code-mort |
| Application `django_unicorn` (`INSTALLED_APPS`, `requirements.txt`) | Ne servait qu'aux anciennes pages de priorités supprimées | benin/chore-code-mort |
| ~200 lignes de code commenté (anciennes versions de vues, de filtres, d'URL, de signaux CouchDB) | Versions obsolètes conservées en commentaire ; l'historique Git les garde | benin/chore-code-mort |
| `AdministrativeLevel.get_all_descendants()` | Parcours récursif (une requête par nœud), remplacé par `Locality(level).subtree_ids` | benin/refactor-service-localite |
| `cosomis/utils.py` : `get_facilitators_village_liste`, `delete_administrative_levels_who_are_not_children`, `delete_administrative_levels_who_are_not_attribute_to_facilitator`, `delete_administrative_levels_who_are_not_id_in_sql_db`, `save_facilitator_assignment_in_mis` | Fonctions animateurs CouchDB / ancien MIS jamais appelées (la dernière référençait un modèle disparu) | benin/chore-couchdb |
| Vue `AdministrativeLevelCreateView`, formulaire `AdministrativeLevelForm` | Création de niveau administratif : le portail ne crée pas de localités | benin/chore-n6-code-herite |
| Modèle `GeographicalUnit` et champ `AdministrativeLevel.geographical_unit` (migration `administrativelevels` 0038, qui refuse de s'appliquer s'il reste des données) ; méthodes `get_list_geographical_unit`, `get_list_subprojects` ; vues AJAX `GetAdministrativeLevelForCVDByADLView`, `GetChoicesAdministrativeLevelByGeographicalUnitView` ; affichage du CVD dans la barre de navigation | Unités géographiques et CVD (Togo) : 0 ligne au Bénin, le modèle CVD n'existait déjà plus (ce code aurait planté s'il était appelé) | benin/chore-n6-code-herite |

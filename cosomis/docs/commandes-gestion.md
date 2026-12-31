# Commandes de gestion (`manage.py <commande>`)

Commandes conservées pour le déploiement Bénin. Les commandes retirées (versions Togo,
simulations, correctifs ponctuels déjà appliqués, commandes cassées) sont listées dans
`docs/code-supprime.md` et restent consultables dans l'historique git.

En production, elles se lancent dans le conteneur de l'application :
voir `docs/deploiement-prod.md`, section « Lancer une commande d'import en production ».
Toujours commencer par `--dry-run` quand la commande le propose.

## 1. Synchronisation depuis CouchDB (application des animateurs)

Utilisent `no_sql_client.py` et les variables `NO_SQL_*`.

| Commande | Rôle |
|---|---|
| `1_syncvillagegeneral_bj` | Niveaux administratifs (nom, type, parent) |
| `2_syncpriorities_bj` | Besoins prioritaires des villages |
| `5_synctasks_bj` | Cycle de planification : phases, activités, tâches et statut |
| `7_updatetaskresponses_bj` | Réponses aux formulaires des tâches |
| `9_syncattachments_bj` | Pièces jointes (photos, documents) des tâches |
| `fix_attachment_localities_bj` | Redonne à chaque pièce jointe la localité de sa tâche (`--dry-run` d'abord) |
| `list_facilitator_with_specific_uncompleted_task_bj` | Export des animateurs n'ayant pas terminé la tâche EPB |

## 2. Pipeline des nouveaux besoins

Procédure complète : `docs/protocole-synchro-nouveaux-besoins.md`. Toutes les étapes sont en
lecture seule sauf la dernière.

| Étape | Commande |
|---|---|
| 1 | `extract_new_needs_bj` — extraction depuis CouchDB |
| 2 | `match_candidates_against_db_bj` — rapprochement avec la base |
| 3 | `match_candidates_against_excel_bj` — rapprochement avec les fichiers de suivi COSO |
| 3.5 | `apply_capacity_cap_bj` — plafond de 5 besoins par village et sous-composante |
| 4 | `categorize_candidates_bj` — secteur, catégorie et coût estimé |
| 5 | `build_review_file_bj` — fichier Excel d'arbitrage |
| 5.5 | `lock_in_resolved_needs_bj` — enregistre l'arbitrage |
| final | `import_new_needs_bj` — crée les besoins (prod, `--dry-run` d'abord) |

## 3. Sous-projets financés

| Commande | Rôle |
|---|---|
| `import_funded_investments` | Import initial des sous-projets financés (fichiers de rapprochement) |
| `import_new_funded_investments` | Import des nouveaux sous-projets financés (non démarrés) |
| `check_stored_files` | Vérifie que le serveur lit bien les fichiers des pièces jointes dans MinIO (lecture seule) |
| `setup_ldp_bucket` | Crée le bucket MinIO des photos (une seule fois) |
| `upload_realisation_images` | Envoie les photos de réalisation et crée les pièces jointes |

## 4. Qualité des données

| Commande | Rôle |
|---|---|
| `populate_endorsed_booleans` | Coche les cases « porté par » à partir de la description |
| `update_investment_sectors` | Met à jour catégories / secteurs depuis les fichiers de classification |
| `extract_other_sector_investments` | Exporte les besoins du secteur « Autre » à reclasser |
| `update_investment_estimated_costs_by_sector_bj` | Applique à tous les investissements le coût forfaitaire de leur catégorie / secteur (`investments/constants.py`) ; `--dry-run` affiche ancien → nouveau coût par secteur |
| `reclassify_sectors_bj` | Crée les secteurs « Couloir de passage / aire de pâturage », « Retenue d'eau / surcreusement », « Réhabilitation de marché d'arrondissement » et y déplace les besoins concernés (mots-clés, sous-composantes 1.1 / 1.2a) ; ne touche jamais un besoin déjà traité sur la page de catégorisation ; chaque déplacement est annulable depuis cette page ; `--dry-run`, `--export fichier.xlsx` |
| `mark_covered_needs_bj` | Marque « couverts » les besoins 1.2a non financés dont l'arrondissement a déjà un sous-projet 1.2a financé du même secteur (masqués des listes et totaux, visibles sur le profil du village) ; épargne les besoins dans un panier partenaire ; `--dry-run`, `--export fichier.xlsx`, `--revert` |
| `deduplicate_investments` | Supprime les doublons créés par un import |

## 5. Géographie et exports

| Commande | Rôle |
|---|---|
| `load_localities_geo` | Géolocalise communes, villages et besoins (cartes du tableau de bord) |
| `export_administrative_hierarchy` | Export Excel de la hiérarchie Département > … > Village |

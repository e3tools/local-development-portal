# Déploiement en production

*Procédure de mise en production de la plateforme (Bénin). À mettre à jour à chaque version.*

---

## 1. Architecture

| Élément | Détail |
|---|---|
| Site | `https://pdl.coso.gouv.bj` |
| Image | `cosobenin/ldp-app:<version>` sur Docker Hub — **dépôt public** : l'image ne doit contenir ni secret ni donnée interne |
| Serveur | VM, utilisateur `coso`, dossier `~/docker-app`, `docker compose` (avec `sudo`) |
| Configuration | `~/docker-app/env_vars.env` (chargé par `env_file` dans le compose) — jamais dans l'image |
| Frontal | `nginx:alpine` avec `data/nginx/nginx.conf` (gzip, cache des fichiers statiques) |
| Démarrage du conteneur | `run.sh serve` : **applique les migrations**, collecte les fichiers statiques, puis lance gunicorn (port 9000) |

Le build et le push se font depuis le poste de développement ; le pull et le redémarrage se font sur la VM.

---

## 2. Avant le build (poste de développement)

Depuis `cosomis/`, sur la branche à livrer, à jour et commitée :

```bash
venv/bin/python manage.py test                              # tout doit passer
venv/bin/python manage.py makemigrations --check --dry-run  # doit afficher « No changes detected »
venv/bin/python manage.py compilemessages --ignore venv     # le test des traductions vérifie le .mo
git status                                                  # rien de non commité
```

- Mettre à jour `CHANGELOG.md` et la section **« 7. Historique des versions »** ci-dessous.
- Si l'espace partenaire a changé : mettre à jour `docs/role-partenaire/role-partenaire.md` et régénérer le PDF (`docs/role-partenaire/build.py`).
- Choisir le numéro de version : version suivante (ex. `v1.3.1` pour un correctif, `v1.4.0` pour des fonctionnalités).

---

## 3. Build, vérification et push de l'image

```bash
cd cosomis
docker build -t cosobenin/ldp-app:vX.Y.Z .
```

**Vérifier l'image avant de la pousser** (dépôt public) — les deux commandes ne doivent rien afficher :

```bash
# aucun fichier d'environnement
docker run --rm --entrypoint sh cosobenin/ldp-app:vX.Y.Z -c 'find /usr/appserver -name ".env*"'
# aucune donnée d'import (Excel, photos, fichiers de rapprochement, shapefiles)
docker run --rm --entrypoint sh cosobenin/ldp-app:vX.Y.Z -c \
  'cd /usr/appserver && ls -d *.xlsx *.csv ./*.json images_realisation_* Benin_localities_shp docs 2>/dev/null'
```

Ces exclusions sont dans `cosomis/.dockerignore`. Si un nouveau fichier de données apparaît à la racine de `cosomis/`, l'y ajouter.

```bash
docker push cosobenin/ldp-app:vX.Y.Z
```

---

## 4. Déploiement sur la VM

```bash
cd ~/docker-app
```

1. **Sauvegarder la base** avant toute version qui contient des migrations (adapter à l'emplacement de la base) :
   ```bash
   pg_dump -Fc -h <hôte> -U <utilisateur> <base> > ~/backups/ldp_$(date +%Y%m%d_%H%M).dump
   ```
2. **Vérifier `env_vars.env`** — sans afficher les autres valeurs :
   ```bash
   grep -E '^(FRONTEND_URL_ROOT|PROGRAM_NAME|PARTNER_EMAILS_ENABLED)=' env_vars.env
   ```
   Ajouter les variables nouvelles de la version (voir section 5).
3. **Changer le tag** de l'image dans `docker-compose.yml` (`image: cosobenin/ldp-app:vX.Y.Z`).
4. **Récupérer et redémarrer** :
   ```bash
   sudo docker compose pull
   sudo docker compose up -d
   sudo docker compose logs -f --tail=100   # les migrations s'appliquent au démarrage
   ```
5. **Contrôler** : page de connexion (nom du programme), connexion admin, page d'accueil, un profil de localité, le tableau de bord.

### Retour arrière

Remettre le tag précédent dans `docker-compose.yml`, puis `sudo docker compose up -d`. Les migrations récentes **ajoutent** des champs ou des tables : l'ancienne version fonctionne en général avec le nouveau schéma. Si ce n'est pas le cas, restaurer la sauvegarde (`pg_restore`).

### Lancer une commande d'import en production

Les fichiers de données ne sont pas dans l'image : monter le dossier qui les contient.

```bash
sudo docker compose run --rm -v ~/imports:/usr/appserver/imports <service-app> \
  django import_new_needs_bj --review-file imports/new_needs_review_bj.xlsx --dry-run
```

(`<service-app>` = nom du service de l'application dans `docker-compose.yml` ; retirer `--dry-run` une fois le résultat vérifié.)

---

## 5. Variables d'environnement

Valeurs **non secrètes** à connaître (les mots de passe et clés restent uniquement dans `env_vars.env`, à ne jamais copier ailleurs) :

| Variable | Valeur en production | Rôle |
|---|---|---|
| `FRONTEND_URL_ROOT` | `https://pdl.coso.gouv.bj` (sans `/` final ni `/fr`) | Liens absolus des e-mails |
| `PROGRAM_NAME` | `Programme pour la résilience et la prévention au Bénin` | Nom affiché (connexion, inscription, e-mails). Sans elle : texte anglais du Togo |
| `PARTNER_EMAILS_ENABLED` | `False` (tant qu'il n'y a pas de service d'envoi d'e-mails) | E-mails de l'espace partenaire ; les notifications passent par la cloche |
| `ALLOWED_HOSTS` | domaine(s) du site | Sécurité Django |
| `MAX_RESPONSE_DAYS` | `3` par défaut | Délai après lequel une demande en attente passe en rouge dans la cloche |

---

## 6. Prochaine version — à faire lors du déploiement

*Version en préparation (après les prochaines tâches). Contenu depuis `v1.3.0` : vocabulaire Bénin, onglet « Priorités » unique des profils, statistiques, carrousel, espace partenaire.*

**Migrations** (appliquées automatiquement au démarrage) :
`administrativelevels` 0036–0038, `investments` 0033–0035, `usermanager` 0011–0013.
La 0038 supprime les unités géographiques (inutilisées au Bénin) : elle s'arrête avec un message si la base en contient encore — dans ce cas, ne pas forcer, les exporter d'abord.
Elles créent notamment le groupe « Partenaire ».

**Variables** : vérifier `FRONTEND_URL_ROOT` et `PROGRAM_NAME` ; ajouter `PARTNER_EMAILS_ENABLED=False`.

**Après le déploiement** (connecté en superutilisateur) :
1. *Gestion des partenaires → Organisations* : créer les organisations, et rattacher le projet **COSO** à la bonne organisation.
2. *Gestion des partenaires → Créer un compte partenaire* : créer un compte de démonstration et vérifier la vue partenaire dans une fenêtre privée (menu réduit, panier, pages internes refusées).
3. Vérifier que l'export Excel (`/fr/investments/export/excel/`) demande une connexion.
4. Les URL `/fr/administrative-levels/canton/<id>/` redirigent vers `/arrondissement/<id>/`.
5. Cocher les cases « porté par » manquantes, que le tableau de bord utilise désormais pour ses graphiques par groupe (sans effet sur les besoins déjà cochés ; vérifier d'abord avec `--dry-run`) :
   `sudo docker compose run --rm <service-app> django populate_endorsed_booleans --dry-run`
6. Appliquer la nouvelle grille de coûts estimatifs par secteur (tous les investissements, financés compris). Contrôler d'abord le récapitulatif ancien → nouveau coût par secteur, puis lancer sans `--dry-run` :
   `sudo docker compose run --rm <service-app> django update_investment_estimated_costs_by_sector_bj --dry-run`
7. Reclasser couloirs de passage, retenues d'eau et réhabilitations de marché dans leurs nouveaux secteurs (après l'étape 6). Les besoins déjà vérifiés ou corrigés par le staff sur la page de catégorisation ne sont pas touchés : le dry-run indique combien sont épargnés. Contrôler le dry-run (et au besoin l'export Excel), puis lancer sans `--dry-run` :
   `sudo docker compose run --rm <service-app> django reclassify_sectors_bj --dry-run`
8. Marquer les besoins déjà couverts par un sous-projet financé (après l'étape 7, qui crée le secteur « Réhabilitation de marché d'arrondissement »). Contrôler le dry-run, puis lancer sans `--dry-run` ; `--revert` annule tout :
   `sudo docker compose run --rm <service-app> django mark_covered_needs_bj --dry-run`

**Image** : faire les vérifications de la section 3 avant le push.

---

## 7. Historique des versions

| Version | Date | Contenu | Remarques |
|---|---|---|---|
| v1.2.10 | 29/10/2026 | Corrections, nginx (gzip, cache statique) | — |
| v1.3.0 | — | (construite localement) | — |
| *prochaine* | — | Voir section 6 | — |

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
| `EDCC_URL`, `EDCC_API_KEY` | adresse d'eDCC ; clé (secrète) | Lecture d'eDCC par `sync_edcc` |
| `MAX_RESPONSE_DAYS` | `3` par défaut | Délai après lequel une demande en attente passe en rouge dans la cloche |

---

## Version v1.5.0 (écart avec `v1.4.1`, commit `ec715803`)

**Contenu** : mise à jour depuis l'API d'eDCC (`sync_edcc`), dernière mise à jour affichée à l'administrateur, page
« Nouveaux besoins » avec sa cloche.

- **Migrations** : `administrativelevels` 0039 et `investments` 0036 (nouvelles tables).
- **eDCC d'abord** : `v1.6.0` ou plus récent (`/api/export/v1/`).
- **Variables à ajouter** dans `env_vars.env` : `EDCC_URL` (adresse du site eDCC, sans `/` final) et `EDCC_API_KEY` (la
  valeur de `EXPORT_API_KEY` d'eDCC). `EDCC_FILES_BUCKET` est facultative (`cdd` par défaut).

Après la mise en service, sauvegarder la base, puis :

```bash
sudo docker compose exec django-app python manage.py sync_edcc --dry-run
sudo docker compose exec django-app python manage.py sync_edcc
```

La ligne `new needs` donne le nombre de besoins à décider sur la page « Nouveaux besoins ». Relancée ensuite avec
`--dry-run`, la commande ne doit plus annoncer de tâche ni de pièce à changer. Une fois le résultat
vérifié sur le site, la programmer chaque nuit (`sudo crontab -e`, dossier et fichier de journal à adapter) :

```
30 2 * * * cd <dossier du compose> && docker compose exec -T django-app python manage.py sync_edcc >> /var/log/ldp-sync.log 2>&1
```

---

## Version v1.4.1 (écart avec `v1.4.0`, commit `e7d94304`)

**Contenu** : les photos et documents sont lus dans MinIO et servis par le portail aux comptes connectés et approuvés. Aucune migration, aucune variable nouvelle.

Les identifiants `S3_*` doivent permettre de lire les compartiments `cdd` et `ldp`. **À vérifier avant de redémarrer**, une fois le tag changé et l'image récupérée :

```bash
sudo docker compose run --rm django-app django check_stored_files
```

Chaque compartiment doit afficher `OK`. Sinon, garder la version en service.

Après la mise en service, corriger la localité des pièces déjà enregistrées (sauvegarder la base avant) :

```bash
sudo docker compose exec django-app python manage.py fix_attachment_localities_bj --dry-run
sudo docker compose exec django-app python manage.py fix_attachment_localities_bj
```

Le même essai relancé ensuite doit annoncer 0.

---

## 6. Version v1.4.0 (déployée le 29/11/2026)

*Pour la prochaine version : repartir de ce modèle (écart avec `v1.4.0`, commit `e7d94304`).*


*Écart avec la version en production `v1.3.0` (commit `e3289519`, 29/10/2026) : 48 commits, de `e3289519` à `e7d94304`. Détail dans `CHANGELOG.md`.*

**Contenu** : vocabulaire Bénin (arrondissement, département, pays) ; onglet « Priorités » unique des profils avec filtre en cascade ; carrousel des réalisations ; **espace partenaire** (comptes, organisations, panier, positionnements) ; pages d'erreur ; performances des profils, de la galerie et des listes ; **nouvelle grille de coûts estimatifs** par secteur ; **3 nouveaux secteurs** et reclassement des besoins ; **besoins couverts** par un sous-projet financé ; suppression du code hérité du Togo (anciens tableaux de bord, unités géographiques, CVD, page de création de localité, 32 commandes).

### Avant

1. **Sauvegarde de la base obligatoire** (section 4, étape 1). Cette version **ne permet pas de retour arrière sans restauration** : la migration `administrativelevels` 0038 supprime une colonne que le code `v1.3.0` lit encore, et les étapes 6 à 8 modifient les données (coûts, secteurs, statut « Couvert » inconnu de la `v1.3.0`).
2. Prévenir les collègues qui utilisent la **page de catégorisation** : ne pas l'utiliser pendant les étapes 6 à 8 (quelques minutes). Leur travail déjà fait est préservé (étape 7).

### Migrations (appliquées automatiquement au démarrage du conteneur)

| Application | Migrations | Effet |
|---|---|---|
| `administrativelevels` | 0036 | Libellés des types de niveaux (vocabulaire Bénin) |
| | 0037 | Projets : type, statut, soumis par (espace partenaire) |
| | 0038 | **Supprime les unités géographiques** (inutilisées au Bénin). S'arrête avec un message si la base en contient encore : dans ce cas ne pas forcer ; restaurer la sauvegarde, remettre la `v1.3.0`, puis exporter ces données avant de recommencer |
| `investments` | 0033, 0034 | Positionnements partenaires (note, dates, organisation, projet) |
| | 0035 | Statut « Couvert » et lien `covered_by` |
| `usermanager` | 0011, 0012 | Organisations (statut), utilisateurs (point focal, fonction, téléphone) ; crée le groupe « Partenaire » |
| | 0013 | Valeurs par défaut des jetons |

Dans les logs du démarrage (`sudo docker compose logs -f --tail=100`), vérifier que chaque migration affiche `OK`.

### Variables d'environnement (`env_vars.env`)

- **Ajouter** `PARTNER_EMAILS_ENABLED=False` (nouvelle ; `False` par défaut si absente, l'ajouter pour que ce soit explicite).
- **Vérifier** `FRONTEND_URL_ROOT=https://pdl.coso.gouv.bj` et `PROGRAM_NAME` (section 5).
- Aucune autre variable nouvelle ni supprimée.

### Après le déploiement (dans cet ordre)

`<service-app>` = nom du service de l'application dans `~/docker-app/docker-compose.yml`. Pour chaque commande : **d'abord `--dry-run`**, lire le résultat, puis relancer sans `--dry-run`.

**Contrôles de base** (connecté en superutilisateur)

1. Page de connexion (nom du programme), page d'accueil, un profil de village, d'arrondissement, de commune, le tableau de bord, la page de catégorisation.
2. `/fr/dashboard/` redirige vers le tableau de bord ; `/fr/administrative-levels/canton/<id>/` redirige vers `/arrondissement/<id>/` ; l'export Excel (`/fr/investments/export/excel/`) demande une connexion.

**Espace partenaire**

3. *Gestion des partenaires → Organisations* : créer les organisations, rattacher le projet **COSO** à la bonne organisation.
4. *Gestion des partenaires → Créer un compte partenaire* : créer un compte de démonstration et vérifier la vue partenaire dans une fenêtre privée (menu réduit, panier, pages internes refusées).

**Données** (attendus mesurés sur la copie locale de la base ; la production peut différer un peu)

5. Cases « porté par » manquantes, utilisées par les graphiques par groupe du tableau de bord :
   ```bash
   sudo docker compose run --rm <service-app> django populate_endorsed_booleans --dry-run
   ```
6. **Grille de coûts estimatifs** : le récapitulatif liste, par secteur, l'ancien → le nouveau coût.
   ```bash
   sudo docker compose run --rm <service-app> django update_investment_estimated_costs_by_sector_bj --dry-run
   ```
   Attendu : environ 11 800 investissements modifiés, total des besoins ≈ 347 → 229 milliards FCFA. Une deuxième exécution doit afficher `0 investments would change`.
7. **Reclassement** (couloirs de passage, retenues d'eau, réhabilitations de marché) — crée les 3 secteurs :
   ```bash
   sudo docker compose run --rm <service-app> django reclassify_sectors_bj --dry-run
   ```
   Attendu : environ 880 besoins déplacés. La ligne `N matching investments left untouched` compte les besoins **déjà traités par les collègues** sur la page de catégorisation : ils ne sont pas modifiés. Liste détaillée possible avec `--export` (monter un dossier, voir section 4). Chaque déplacement est annulable depuis la page de catégorisation (« reclassement automatique »).
8. **Besoins couverts** (après l'étape 7) :
   ```bash
   sudo docker compose run --rm <service-app> django mark_covered_needs_bj --dry-run
   ```
   Attendu : environ 170 besoins « réhabilitation de marché » couverts par une trentaine de sous-projets financés, ≈ −15 milliards FCFA de besoins. `--revert` annule tout.
9. Relancer les étapes 6, 7 et 8 en `--dry-run` : elles ne doivent plus rien changer. Vérifier le total des besoins sur la page des investissements (≈ 241 milliards FCFA sur la copie locale) et un profil de village ayant un besoin « Couvert ».

**Après coup** : prévenir le coordonnateur que les montants des besoins changent (nouvelle grille, reclassement, besoins couverts).

### Retour arrière

Remettre `cosobenin/ldp-app:v1.3.0` dans `docker-compose.yml` **et restaurer la sauvegarde** (`pg_restore`) : sans restauration, la `v1.3.0` ne fonctionne pas avec le schéma de la `v1.4.0`.

---

## 7. Historique des versions

| Version | Date | Contenu | Remarques |
|---|---|---|---|
| v1.2.10 | 29/10/2026 | Corrections, nginx (gzip, cache statique) | — |
| v1.3.0 | 29/10/2026 | Page de catégorisation (staff), commit `e3289519` | — |
| v1.4.0 | 29/11/2026 | Voir section 6 (commit `e7d94304`) | **Déployée le 29/11/2026.** Sauvegarde obligatoire, pas de retour arrière sans restauration. Tags antérieurs retirés de Docker Hub |
| v1.4.1 | 31/12/2026 | Photos et documents servis par le portail, localité des pièces jointes | Aucune migration. `check_stored_files` avant le redémarrage, `fix_attachment_localities_bj` après |
| v1.5.0 | 01/01/2027 | Mise à jour depuis l'API d'eDCC, page « Nouveaux besoins » | Deux tables ajoutées. eDCC `v1.6.0` avant ; variables `EDCC_URL` et `EDCC_API_KEY` |

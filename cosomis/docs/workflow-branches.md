# Flux de travail Git — déploiement Bénin

*Pour les collaborateurs et les agents IA qui travaillent sur la version béninoise de la plateforme.*

## Branches

| Branche | Rôle |
|---|---|
| `benin-main` | **Branche de référence du Bénin.** Tout ce qui est propre au déploiement béninois (vocabulaire, données, espace partenaire, nettoyages…) y est intégré. Les images de production sont construites depuis cette branche. |
| `benin/<type>-<sujet>` | **Une branche par tâche**, créée depuis `benin-main`, fusionnée dans `benin-main` une fois terminée. |
| `main`, `develop2` | Branches partagées du projet multi-pays (Togo, Bénin). On peut y récupérer des évolutions communes, mais on ne travaille pas directement dessus pour le Bénin. |
| `local-run` | Ancienne branche de travail Bénin (jusqu'au 28/11/2026). `benin-main` en est la suite. |

`<type>` reprend les préfixes des messages de commit : `feat`, `fix`, `perf`, `refactor`, `chore`, `docs`, `i18n`.
Exemples : `benin/perf-profils-requetes`, `benin/chore-templates-morts`, `benin/feat-export-pdf`.

> Le nom `benin-main` (et non `benin`) est voulu : Git ne peut pas avoir à la fois une branche `benin` et des branches `benin/...`.

## Cycle d'une tâche

```bash
git checkout benin-main && git pull                    # partir de la référence à jour
git checkout -b benin/<type>-<sujet>                    # une branche dédiée

# … travail, commits au format Conventional Commits (feat(scope): …) …

cd cosomis
venv/bin/python manage.py test                          # tout doit passer
venv/bin/python manage.py makemigrations --check --dry-run
# + CHANGELOG.md mis à jour ; docs/deploiement-prod.md (section « prochaine version ») si
#   la tâche ajoute des migrations, des variables ou une étape de déploiement

git checkout benin-main
git merge --no-ff benin/<type>-<sujet>                  # un commit de fusion par tâche
git push origin benin-main
git branch -d benin/<type>-<sujet>                      # la branche de tâche peut être supprimée
```

- **Une tâche = une branche = une fusion.** On ne mélange pas deux sujets dans une branche.
- `--no-ff` garde un commit de fusion par tâche : l'historique de `benin-main` se lit tâche par tâche.
- Les traductions (`locale/fr/LC_MESSAGES/django.po`) : lancer `make setup-git` une fois par clone (pilote de fusion des `.po`), puis `make generate-translations` après les fusions (voir `CLAUDE.md` § 6).

## Récupérer des évolutions d'une autre branche (`main`, `develop2`…)

1. Créer une branche de tâche : `git checkout -b benin/chore-merge-develop2 benin-main`.
2. Fusionner la branche source dans cette branche de tâche, résoudre les conflits.
3. **Vérifier que rien de ce qui a été supprimé ne revient** : le registre `docs/code-supprime.md` liste le code retiré volontairement, et le test `cosomis/tests/test_removed_code.py` échoue si l'un de ces fichiers réapparaît.
4. Tests, puis fusion dans `benin-main` comme une tâche normale.

**Fichiers découpés sur `benin-main`.** `administrativelevels/views.py` est devenu le paquet `administrativelevels/views/` (un module par thème : `search`, `profiles`, `priorities`, `projects`, `attachments`). Si la branche source modifie encore l'ancien `views.py`, git signale un conflit « modified/deleted » : ne pas recréer le fichier (`git rm administrativelevels/views.py`), reporter la modification à la main dans le module qui contient la vue concernée (`git show <commit> -- cosomis/administrativelevels/views.py` pour voir le changement), et exporter toute nouvelle vue dans `views/__init__.py`.

## Code hérité

Certains éléments viennent du déploiement togolais ou d'anciennes versions. Ils ne sont supprimés qu'après arbitrage, et ce qui est supprimé est consigné dans `docs/code-supprime.md`.

- **Arbitré (2026-11)** : les commandes de gestion Togo, ponctuelles ou cassées sont supprimées ; les 25 commandes conservées sont décrites dans `docs/commandes-gestion.md`. Le client CouchDB `no_sql_client.py` est **conservé et actif** (synchro Bénin `*_bj`, pipeline des nouveaux besoins) ; `cdd_client.py` et les fonctions animateurs de `cosomis/utils.py` sont supprimés.
- **Arbitré (2026-11, N6)** : supprimés — page de création de niveau administratif (le portail ne crée pas de localités), anciens tableaux de bord (les URL redirigent vers le tableau de bord actuel), unités géographiques et restes du CVD.

## Liens utiles

- `CLAUDE.md` — conventions du code (types de niveaux administratifs, traductions, accès partenaires…).
- `CHANGELOG.md` — historique des changements.
- `docs/deploiement-prod.md` — mise en production.
- `docs/role-partenaire/` — guide non technique de l'espace partenaire.

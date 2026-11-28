# Scripts ponctuels

Scripts exécutés à la main lors d'opérations de données (pas des commandes de gestion Django).
À lancer depuis `cosomis/` : `python manage.py shell < scripts/ponctuels/<script>.py`.

Leurs fichiers d'entrée et de sortie (`*.xlsx`, `*.json`, `*.csv` à la racine de `cosomis/`) ne sont
pas suivis par Git ni copiés dans l'image Docker.

- `match_new_subprojects.py` — rapproche les listes Excel de sous-projets avec les besoins en base
  (sorties `new_matching_results.json` / `.xlsx`).
- `export_forage_abreuvoir.py` — exporte les besoins « forage / abreuvoir » (`forage_abreuvoir_export.csv`).

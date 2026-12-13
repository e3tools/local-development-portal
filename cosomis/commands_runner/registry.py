"""Commandes proposées dans le menu « Commandes / sync » : description, champs (= options de la commande) et
conversion des champs de la page en arguments `call_command` + ligne de commande équivalente.

Les règles métier restent dans les commandes : ce module ne fait que décrire leurs options et les valider.

Types de champ : bool, int, text, project, multichoice (plusieurs valeurs parmi `choices` : [[valeur, libellé], ...]).
Clés d'un champ :
    key        nom du champ dans la page
    dest       nom de l'option pour call_command (défaut : key)
    flag       option de la ligne de commande (« --s3-uri ») ; absent : argument positionnel (`positional`)
    positional argument positionnel (ordre des champs), passé dans `args` de call_command
    default    valeur initiale (et valeur sous laquelle l'option n'est pas écrite dans la ligne de commande)
    required, min, max, danger (case à risque, en rouge), show_if {champ: valeur}
"""
import os
import shlex

from django.conf import settings
from django.core.exceptions import ValidationError

DEFAULT_S3_POSTGRES = "s3://elasticbeanstalk-us-west-1-371600284712/backupsdb/ldp/"


def s3_postgres_default():
    return getattr(settings, "BACKUP_S3_URI", None) or os.environ.get("BACKUP_S3_URI") or DEFAULT_S3_POSTGRES


VALIDATED_FIELD = {
    "key": "validated", "flag": "--validated", "type": "multichoice", "default": ["true"], "required": True,
    "choices": [["true", "Validées (true)"], ["false", "Rejetées (false)"],
                ["none", "Pas encore validées (champ absent ou null)"], ["all", "Toutes"]],
    "label": "Tâches CouchDB à lire selon leur champ « validated »",
    "help": "Par défaut, seulement les tâches validées. « Toutes » lit toutes les tâches.",
}


def _validated_field():
    return dict(VALIDATED_FIELD)


def _s3_postgres_fields(with_zip):
    fields = [
        {"key": "s3_uri", "flag": "--s3-uri", "type": "text", "default": s3_postgres_default(), "required": True,
         "label": "Destination S3", "help": "Dossier S3 où le fichier est envoyé (aws s3 cp)."},
        {"key": "name", "flag": "--name", "type": "text", "default": "ldp", "required": True,
         "label": "Préfixe du fichier", "help": "Fichier envoyé : <préfixe>_<AAAAMMJJHHMM> + extension."},
        {"key": "workdir", "flag": "--workdir", "type": "text", "default": "",
         "label": "Dossier temporaire du serveur", "help": "Vide : /var/tmp, sinon le dossier temporaire du système."},
        {"key": "min_free_mb", "flag": "--min-free-mb", "type": "int", "default": 500, "min": 0, "required": True,
         "label": "Espace libre minimum (Mo)", "help": "Refuse de démarrer si le dossier temporaire a moins d'espace libre."},
    ]
    if with_zip:
        fields.append({"key": "zip", "flag": "--zip", "type": "bool", "default": False,
                       "label": "Zipper le .sql (.sql.zip) au lieu du .sql.gz",
                       "help": "Exporte en .sql brut puis le zippe avant l'envoi (le .sql est supprimé dès que le zip existe)."})
    fields += [
        {"key": "dry_run", "flag": "--dry-run", "type": "bool", "default": False,
         "label": "Essai : exporter sans envoyer sur S3", "help": "Le fichier est quand même supprimé ensuite (sauf « conserver »)."},
        {"key": "keep", "flag": "--keep", "type": "bool", "default": False, "danger": True,
         "label": "Conserver le fichier sur le serveur (débogage)", "help": "Attention à l'espace disque du serveur web."},
    ]
    return fields


def _mis_fields():
    return [
        {"key": "project_id", "positional": True, "type": "project", "required": True, "label": "Projet"},
        {"key": "url_default", "positional": True, "type": "text", "default": "",
         "label": "URL de l'API MIS (facultatif)",
         "help": "Vide : MIS_URL des réglages + /api/subprojects/get-subprojects-simple-by-user/?page_size=1000."},
    ]


COMMANDS = [
    {
        "name": "1_syncvillagegeneral",
        "title": "1. Informations générales des villages",
        "summary": "Lit les niveaux administratifs du SIG (API get-administrative-levels-for-pdl) et crée ou met à "
                   "jour les régions, préfectures, communes, cantons et villages (AdministrativeLevel) du LDP.",
        "details": [
            "Nom, type, parent, village chef-lieu et coordonnées (si le SIG en a) ; lecture seule dans le SIG.",
            "Un niveau du LDP absent du SIG n'est jamais supprimé : il est seulement listé dans le compte rendu.",
            "Si le SIG ne répond pas ou ne renvoie rien, rien n'est modifié.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [],
    },
    {
        "name": "2_syncpriorities",
        "title": "2. Priorités des villages",
        "summary": "Lit dans les bases des facilitateurs les tâches de sélection des priorités (sous-composantes "
                   "1.1/1.2a/1.2b/1.3 COSO/FA-COSO, composantes 1/2/3 PURS) et crée ou met à jour les priorités "
                   "(Investment) des villages.",
        "details": [
            "Par défaut, une tâche déjà synchronisée depuis sa dernière modification est ignorée (date de synchro).",
            "Lecture seule dans CouchDB ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "de quelques minutes à une demi-heure",
        "fields": [
            _validated_field(),
            {"key": "ignore_sync_date", "flag": "--ignore-sync-date", "type": "bool", "default": False,
             "label": "Ignorer la date de dernière synchronisation (tout relire)"},
        ],
    },
    {
        "name": "3_syncpopulation",
        "title": "3. Population des villages",
        "summary": "Lit dans les bases des facilitateurs les tâches contenant les données démographiques et met à jour "
                   "la population des villages.",
        "details": ["Lecture seule dans CouchDB ; écrit dans la base du LDP."],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [_validated_field()],
    },
    {
        "name": "4_syncendorsement",
        "title": "4. Validation (endossement) des priorités",
        "summary": "Lit dans les bases des facilitateurs les tâches d'endossement des priorités par le canton et met à "
                   "jour les priorités (Investment) correspondantes.",
        "details": ["Lecture seule dans CouchDB ; écrit dans la base du LDP."],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [_validated_field()],
    },
    {
        "name": "5_synctasks",
        "title": "5. Cycle de planification (phases, activités, tâches)",
        "summary": "Synchronise les phases, activités et tâches des villages depuis les bases CouchDB des facilitateurs.",
        "details": [
            "Chaque document CouchDB correspond à une seule ligne par village : une nouvelle exécution met à jour "
            "sans dupliquer.",
            "Lecture seule dans CouchDB ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "de quelques minutes à une demi-heure",
        "fields": [_validated_field()],
    },
    {
        "name": "7_updatetaskresponses",
        "title": "7. Réponses des tâches terminées",
        "summary": "Remplace les réponses (form_responses) des tâches terminées par une liste « libellé / réponse ».",
        "details": [
            "Attention : la page du village ne pourra plus afficher le détail de ces tâches (formulaire et pièces "
            "jointes).",
            "Lancée depuis cette page, la commande ne pose pas sa question de confirmation (--noinput) : la "
            "confirmation est demandée au lancement.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [
            _validated_field(),
            # Toujours --noinput : pas de clavier dans le processus de suivi.
            {"key": "interactive", "flag": "--noinput", "type": "fixed", "value": False, "label": ""},
        ],
    },
    {
        "name": "9_syncattachments",
        "title": "9. Pièces jointes des tâches",
        "summary": "Crée les pièces jointes référencées par les documents de tâches des bases CouchDB des facilitateurs.",
        "details": [
            "À lancer après « 5. Cycle de planification » : les pièces jointes sont rattachées aux tâches synchronisées.",
            "Lecture seule dans CouchDB ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [_validated_field()],
    },
    {
        "name": "sync_subprojects_from_api",
        "title": "Sous-projets depuis l'API MIS",
        "summary": "Récupère les sous-projets (structures) d'un projet depuis l'API du MIS et crée ou met à jour les "
                   "investissements correspondants du LDP.",
        "details": [
            "Appelle l'API MIS (MIS_URL, MIS_API_KEY) page par page.",
            "Lecture seule côté MIS ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": _mis_fields(),
    },
    {
        "name": "update_subprojects_attachments_by_api_mis",
        "title": "Pièces jointes des sous-projets depuis l'API MIS",
        "summary": "Récupère depuis l'API du MIS les photos et documents des sous-projets d'un projet et les rattache "
                   "aux investissements du LDP.",
        "details": [
            "À lancer après « Sous-projets depuis l'API MIS ».",
            "Lecture seule côté MIS ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": _mis_fields(),
    },
    {
        "name": "align_sectors_with_mis",
        "title": "Aligner les types d'ouvrage et secteurs sur le MIS",
        "summary": "Remet les Sector (types d'ouvrage) et Category (secteurs) du LDP sur le référentiel du MIS, passe "
                   "chaque priorité sur le Sector de son type MIS et déduit le type de travaux manquant de son titre.",
        "details": [
            "Les anciennes catégories prennent le nom du secteur MIS (fusionnées s'il existe déjà) ; les 179 types "
            "d'ouvrage du MIS sont créés si besoin.",
            "Le titre des priorités ne change pas ; les Sector et Category devenus vides sont supprimés (jamais un "
            "Sector encore utilisé).",
            "Peut être relancée : elle ne refait que ce qui reste à faire. Lancer ensuite « Sous-projets depuis "
            "l'API MIS » pour que les priorités financées prennent le type exact de leur sous-projet.",
            "N'appelle ni CouchDB ni le MIS ; écrit dans la base du LDP.",
        ],
        "writes": "always",
        "duration": "quelques minutes",
        "fields": [],
    },
    {
        "name": "backup_postgres_db_sql",
        "title": "Sauvegarde PostgreSQL (.sql.gz) vers S3",
        "summary": "Exporte la base PostgreSQL du LDP en SQL compressé (.sql.gz, export_postgres_db_sql), l'envoie sur "
                   "S3 puis supprime le fichier du serveur.",
        "details": [
            "Réimport : télécharger le fichier, le décompresser si .sql.zip, puis import_postgres_db_sql.",
            "Lecture seule dans la base ; refuse de démarrer si le dossier temporaire n'a pas assez d'espace libre.",
        ],
        "writes": "unless:dry_run",
        "duration": "quelques minutes",
        "fields": _s3_postgres_fields(with_zip=True),
    },
    {
        "name": "backup_postgres_db",
        "title": "Sauvegarde PostgreSQL (.zip) vers S3",
        "summary": "Exporte la base PostgreSQL du LDP avec export_postgres_db (.zip), l'envoie sur S3 puis supprime le "
                   "fichier du serveur.",
        "details": [
            "Réimport : télécharger le zip puis import_postgres_db.",
            "Lecture seule dans la base ; refuse de démarrer si le dossier temporaire n'a pas assez d'espace libre.",
        ],
        "writes": "unless:dry_run",
        "duration": "quelques minutes",
        "fields": _s3_postgres_fields(with_zip=False),
    },
]

# Commandes de synchronisation : simulation par défaut (transaction annulée), écriture avec --apply
# (administrativelevels/management/commands/_apply.py).
APPLY_FIELD = {
    "key": "apply", "flag": "--apply", "type": "bool", "default": False, "apply": True,
    "label": "Écrire dans la base de données (sinon simulation : la commande s'exécute puis tout est annulé)",
}
for _command in COMMANDS:
    if _command["writes"] == "always":
        _command["writes"] = "if:apply"
        _command["details"] = _command["details"] + [
            "Sans « Écrire » : simulation complète (mêmes lectures, mêmes messages) dont tous les changements sont "
            "annulés à la fin."]
        _command["fields"] = _command["fields"] + [dict(APPLY_FIELD)]

BY_NAME = {c["name"]: c for c in COMMANDS}


def public_commands():
    """Description envoyée à la page (champs fixes masqués)."""
    out = []
    for c in COMMANDS:
        c = dict(c)
        c["fields"] = [f for f in c["fields"] if f["type"] != "fixed"]
        out.append(c)
    return out


# ----------------------------------------------------------------------------------------------------------------
# Validation des champs envoyés par la page
# ----------------------------------------------------------------------------------------------------------------
def _visible(field, raw_values):
    for other, wanted in (field.get("show_if") or {}).items():
        if raw_values.get(other) != wanted:
            return False
    return True


def clean(command, data):
    """`data` : QueryDict de la page. -> {clé: valeur}. Lève ValidationError({clé: message})."""
    from administrativelevels.models import Project

    values, errors = {}, {}
    for field in command["fields"]:
        key, kind, label = field["key"], field["type"], field["label"]
        try:
            if kind == "fixed":
                value = field["value"]
            elif kind == "bool":
                value = data.get(key) in ("1", "true", "on", "True")
            elif kind == "int":
                raw = (data.get(key) or "").strip()
                if raw == "":
                    value = None
                else:
                    try:
                        value = int(raw)
                    except ValueError:
                        raise ValidationError("nombre entier attendu.")
                    if field.get("min") is not None and value < field["min"]:
                        raise ValidationError(f"au moins {field['min']}.")
                    if field.get("max") is not None and value > field["max"]:
                        raise ValidationError(f"au plus {field['max']}.")
            elif kind == "text":
                value = (data.get(key) or "").strip()
                if len(value) > 500:
                    raise ValidationError("500 caractères au plus.")
                if any(c in value for c in "\r\n\x00"):
                    raise ValidationError("une seule ligne.")
            elif kind == "project":
                raw = (data.get(key) or "").strip()
                if raw and not raw.isdigit():
                    raise ValidationError("identifiant attendu.")
                value = Project.objects.filter(id=int(raw)).first() if raw else None
                if raw and value is None:
                    raise ValidationError("projet introuvable.")
            elif kind == "multichoice":
                allowed = [c[0] for c in field["choices"]]
                value = list(dict.fromkeys(v for v in data.getlist(key) if v))
                bad = [v for v in value if v not in allowed]
                if bad:
                    raise ValidationError(f"valeur inconnue : {', '.join(bad)}.")
            else:  # pragma: no cover - registre incohérent
                raise ValidationError(f"type de champ inconnu : {kind}")
        except ValidationError as exc:
            errors[key] = f"{label} : {' '.join(exc.messages)}"
            continue
        values[key] = value

    for field in command["fields"]:
        key = field["key"]
        if key in errors or not field.get("required") or not _visible(field, values):
            continue
        value = values.get(key)
        if value is None or value == "" or value == []:
            errors[key] = f"{field['label']} : obligatoire."

    if not errors and values.get("url_default") and not values["url_default"].startswith(("http://", "https://")):
        errors["url_default"] = "URL de l'API MIS : doit commencer par http:// ou https://."
    if not errors and values.get("s3_uri") is not None and not values["s3_uri"].startswith("s3://"):
        errors["s3_uri"] = "Destination S3 : doit commencer par s3://."
    if errors:
        raise ValidationError(errors)
    return values


# ----------------------------------------------------------------------------------------------------------------
# Arguments call_command et ligne de commande
# ----------------------------------------------------------------------------------------------------------------
def build(command, values):
    """-> (arguments positionnels, options call_command, réponses aux questions, ligne de commande, écrit ?)."""
    args, options, parts, answers = [], {}, ["python", "manage.py", command["name"]], []
    for field in command["fields"]:
        key, kind = field["key"], field["type"]
        value = values.get(key)
        if kind == "project":
            value = value.id if value is not None else None

        if field.get("positional"):
            if value is None or value == "":
                continue
            args.append(value)
            parts.append(str(value))
            continue

        dest = field.get("dest") or key
        if kind == "fixed":
            options[dest] = value
            parts.append(field["flag"])
            continue
        if kind == "bool":
            if value:
                options[dest] = True
                parts.append(field["flag"])
            continue
        if value is None or value == "" or value == []:
            continue
        options[dest] = value
        if value != field.get("default"):
            if isinstance(value, list):
                parts += [field["flag"]] + [str(v) for v in value]
            else:
                parts += [field["flag"], str(value)]

    writes = command["writes"]
    if writes.startswith("if:"):
        writes = bool(values.get(writes[3:]))
    elif writes.startswith("unless:"):
        writes = not values.get(writes[7:])
    else:
        writes = writes == "always"

    line = " ".join(shlex.quote(p) for p in parts)
    return args, options, answers, line, writes

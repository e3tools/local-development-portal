"""The most likely sector of a need, from the words of its title."""

import re
import unicodedata


def _norm_apos(s):
    return str(s or "").replace("’", "'").replace("ʼ", "'").replace("‘", "'")


def nk(s):
    s = _norm_apos(s).strip().lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# (keywords required, sector_name, category_name or None, confidence)
# category_name disambiguates the two Sector rows both named "Aménagement".
RULES = [
    (["hangar"], "Hangar de marché", "Infrastructure marchande", "high"),
    (["boutique"], "Boutique", "Infrastructure marchande", "high"),
    (["gare routiere"], "Gare routière à l'intérieur ou à proximité du marché", "Infrastructure marchande", "high"),
    (["auto gare"], "Gare routière à l'intérieur ou à proximité du marché", "Infrastructure marchande", "high"),
    (["autogare"], "Gare routière à l'intérieur ou à proximité du marché", "Infrastructure marchande", "high"),
    (["marche betail"], "Marché de bétail", "Infrastructure marchande", "high"),
    (["marche a betail"], "Marché de bétail", "Infrastructure marchande", "high"),
    (["parking", "marche"], "Passage d'accès à l'intérieur d'un marché", "Infrastructure marchande", "medium"),
    (["magasin", "stockage"], "Magasin de stockage", "Infrastructure marchande", "high"),

    (["latrine", "marche"], "Bloc de latrines pour les marchés locaux", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "ecole"], "Bloc de latrine pour les écoles maternelles et primaires", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "epp"], "Bloc de latrine pour les écoles maternelles et primaires", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "college"], "Bloc de latrine pour les collèges", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "lycee"], "Bloc de latrine pour les collèges", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "sante"], "Bloc de latrines pour les centres de santé et dispensaire isolés", "Hygiène et assainissement (WASH)", "high"),
    (["latrine", "dispensaire"], "Bloc de latrines pour les centres de santé et dispensaire isolés", "Hygiène et assainissement (WASH)", "high"),
    (["latrine"], "Blocs de latrines publiques modernes", "Hygiène et assainissement (WASH)", "medium"),
    (["toilette", "marche"], "Bloc de latrines pour les marchés locaux", "Hygiène et assainissement (WASH)", "medium"),
    (["toilette"], "Blocs de latrines publiques modernes", "Hygiène et assainissement (WASH)", "medium"),
    (["drainage", "marche"], "Ouvrage d'assainissement dans les marchés locaux", "Hygiène et assainissement (WASH)", "high"),
    (["hygiene"], "Hygiène des lieux publics", "Hygiène et assainissement (WASH)", "high"),

    (["parc", "vaccination"], "Parc de vaccination", "Production animale", "high"),
    (["pharmacie veterinaire"], "Pharmacie vétérinaire", "Production animale", "high"),
    (["couloir pastoral"], "Aménagement", "Production animale", "high"),
    (["espace pastoral"], "Aménagement", "Production animale", "high"),
    (["aire de paturage"], "Aménagement", "Production animale", "medium"),
    (["paturage"], "Aménagement", "Production animale", "medium"),
    (["elevage"], "Alimentation", "Production animale", "medium"),
    (["ruminant"], "Alimentation", "Production animale", "medium"),
    (["volaille"], "Alimentation", "Production animale", "medium"),
    (["porcin"], "Alimentation", "Production animale", "medium"),

    (["perimetre maraicher"], "Aménagement", "Production végétale", "medium"),
    (["maraich"], "Aménagement", "Production végétale", "medium"),
    (["plantation"], "Aménagement", "Production végétale", "medium"),

    (["chateau", "pea"], "Poste d'eau autonome (PEA)", "Accès à l'eau", "high"),
    (["poste d eau autonome"], "Poste d'eau autonome (PEA)", "Accès à l'eau", "high"),
    (["adduction"], "Adduction d'eau villageoise (AEV)", "Accès à l'eau", "high"),
    (["reseau", "eau potable"], "Système d'alimentation en eau potable (SAEP)", "Accès à l'eau", "medium"),
    (["forage", "agropastoral"], "Forage + abreuvoir", "Accès à l'eau", "high"),
    (["forage", "abreuvoir"], "Forage + abreuvoir", "Accès à l'eau", "high"),
    (["forage", "betail"], "Forage + abreuvoir", "Accès à l'eau", "high"),
    (["point d eau", "multifonctionnel"], "Forage + abreuvoir", "Accès à l'eau", "medium"),
    (["forage"], "Forage simple", "Accès à l'eau", "medium"),
    (["pompe"], "Forage simple", "Accès à l'eau", "medium"),

    (["terrain", "football"], "Terrain de football", "Sport et loisirs ", "high"),
    (["terrain", "foot"], "Terrain de football", "Sport et loisirs ", "high"),
    (["equipement sportif", "football"], "Kits de football (crampons, filets, ballon, maillots)", "Sport et loisirs ", "high"),
    (["equipement sportif"], "Terrain de football", "Sport et loisirs ", "medium"),
    (["basketball"], "Kits de basketball (crampons, filets, ballon, maillots)", "Sport et loisirs ", "high"),
    (["handball"], "Kits de handball (crampons, filets, ballon, maillots)", "Sport et loisirs ", "high"),
    (["lutte traditionnelle"], "Infrastructure", "Sport et loisirs ", "medium"),
    (["maison des jeunes"], "Infrastructure", "Sport et loisirs ", "medium"),
    (["maison de jeunes"], "Infrastructure", "Sport et loisirs ", "medium"),
    (["espace public de jeux"], "Jeu ludique", "Sport et loisirs ", "medium"),
    (["aire de jeu"], "Jeu ludique", "Sport et loisirs ", "medium"),

    (["alphabetis"], "Infrastructure d'alphabétisation", "Education", "high"),
    (["salle de lecture"], "Infrastructure d'alphabétisation", "Education", "medium"),
    (["module", "trois salle"], "Module de trois (3) salles de classes + bureau et magasins pour les écoles primaires", "Education", "high"),
    (["module", "3 salle"], "Module de trois (3) salles de classes + bureau et magasins pour les écoles primaires", "Education", "high"),
    (["salle de classe", "maternelle"], "Module de deux (2) salles de classe pour les écoles maternelles", "Education", "high"),
    (["salle de classe"], "Module de trois (3) salles de classes + bureau et magasins pour les écoles primaires", "Education", "medium"),
    (["module de classe"], "Module de trois (3) salles de classes + bureau et magasins pour les écoles primaires", "Education", "medium"),
    (["table", "banc", "maternelle"], "Table + chaises pour les écoles maternelles", "Education", "high"),
    (["table", "chaise", "maternelle"], "Table + chaises pour les écoles maternelles", "Education", "high"),
    (["table", "banc"], "Table + bancs pour les écoles primaires", "Education", "high"),
    (["cantine scolaire"], "Complexe pour les cantines scolaires", "Education", "high"),
    (["bureau d ecole"], "Bureau d'école primaire", "Education", "high"),
    (["magasin d ecole"], "Magasin d'école", "Education", "high"),
    (["logement", "enseignant"], "Logement pour les enseignants du primaire", "Education", "high"),

    (["eclairage public"], "Éclairage public solaire", "Énergie et éclairage", "high"),
    (["lampadaire"], "Éclairage public solaire", "Énergie et éclairage", "high"),
    (["electrification"], "Électrification rurale hors réseau", "Énergie et éclairage", "high"),
    (["extension", "reseau electrique"], "Extension du réseau électrique", "Énergie et éclairage", "high"),

    (["franchissement"], "Passage busé", "Transport rural (connectivité)", "high"),
    (["buse"], "Passage busé", "Transport rural (connectivité)", "high"),
    (["piste"], "Piste de desserte rurale", "Transport rural (connectivité)", "high"),
    (["caniveau"], "Caniveau", "Transport rural (connectivité)", "high"),
    (["dalot"], "Dalots", "Transport rural (connectivité)", "high"),

    (["maternite"], "Lits de maternité et d'hospitalisation", "Santé", "medium"),
    (["dispensaire"], "Dispensaire isolé", "Santé", "medium"),
    (["incinerateur"], "Incinérateur", "Santé", "high"),
    (["centre de sante"], "Centre de santé d'arrondissement (CSA) ou Centre de santé de commune (CSC)", "Santé", "medium"),

    (["transformation"], "Equipement", "Transformation", "medium"),
    (["materiel", "transformation"], "Equipement", "Transformation", "medium"),
]


def guess_sector(title_raw):
    text = nk(title_raw)
    best = None  # (num_matched_keywords, sector_name, category_name, confidence)
    for keywords, sector_name, category_name, confidence in RULES:
        if all(kw in text for kw in keywords):
            score = len(keywords)
            if best is None or score > best[0]:
                best = (score, sector_name, category_name, confidence)
    if best is None:
        return "Autre", None, "low"
    return best[1], best[2], best[3]

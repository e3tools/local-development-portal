# Flat estimated cost (FCFA) of a sub-project, by category then sector.
#
# Every investment of a sector shows the same cost, funded or not: the
# coordination prefers one price per category over the field budgets.
# Values revised 2026-11 from the median budget of the sub-projects COSO
# funded (dashboard 06/2026), in the sub-component where most needs of the
# sector sit (1.1 village infrastructure ≈ 35-45 M, 1.2b/1.3 group support
# ≈ 2.5-3 M), checked against public Beninese benchmarks. Sectors without
# field data keep their previous value.
#
# Keyed by category because two categories share a sector name
# ("Aménagement"). Look costs up with estimated_cost_for(), which also
# tolerates stray spaces in the names stored in the database.
SECTOR_ESTIMATED_COSTS = {
    "Accès à l'eau": {
        "Poste d'eau autonome (PEA)": 50_000_000,
        "Adduction d'eau villageoise (AEV)": 50_000_000,
        "Système d'alimentation en eau potable (SAEP)": 50_000_000,
        "Forage simple": 35_000_000,
        "Forage + abreuvoir": 42_000_000,
        "Retenue d'eau / surcreusement": 32_000_000,
    },
    "Infrastructure marchande": {
        # A need is one hangar in a village market; the market-wide
        # rehabilitations (≈ 90 M, one per arrondissement) are not priced here.
        "Hangar de marché": 25_000_000,
        "Boutique": 8_000_000,
        "Gare routière à l’intérieur ou à proximité du marché": 150_000_000,
        "Ponceau d'accès aux marchés": 22_000_000,
        "Passage d'accès à l'intérieur d'un marché": 17_000_000,
        "Magasin de stockage": 37_000_000,
        "Marché de bétail": 80_500_000,
        # One per arrondissement (sub-component 1.2a), the whole market.
        "Réhabilitation de marché d'arrondissement": 90_000_000,
    },
    "Transport rural (connectivité)": {
        "Piste de desserte rurale": 40_000_000,
        "Passage busé": 35_000_000,
        "Caniveau": 40_000_000,
        "Dalots": 45_000_000,
    },
    "Santé": {
        "Centre de santé d'arrondissement (CSA) ou Centre de santé de commune (CSC)": 40_000_000,
        "Dispensaire isolé": 45_000_000,
        "Paillote de pesée": 5_000_000,
        "Incinérateur": 17_000_000,
        "Lits de maternité et d’hospitalisation": 35_000_000,
    },
    "Education": {
        "Salles de classes pour les collèges et lycées": 50_000_000,
        "Clôture de collèges et lycées": 13_000_000,
        "Laboratoire pour les collèges et lycées": 60_000_000,
        "Centre multimédia dans les collèges": 27_000_000,
        "Bibliothèque pour les collèges et lycées": 38_000_000,
        "Table + bancs pour les collèges et lycées": 8_000_000,
        "Module de trois (3) salles de classes + bureau et magasins pour les écoles primaires": 38_000_000,
        "Module de deux (2) salles de classe pour les écoles maternelles": 35_000_000,
        "Bureau d’école primaire": 6_000_000,
        "Magasin d’école": 8_000_000,
        "Complexe pour les cantines scolaires": 28_000_000,
        "Logement pour les enseignants du primaire": 25_350_000,
        "Table + bancs pour les écoles primaires": 7_000_000,
        "Table + chaises pour les écoles maternelles": 5_000_000,
        "Infrastructures d'éclairage scolaires + équipements": 21_000_000,
        "Infrastructure d'alphabétisation": 4_000_000,
        "Mobilier/équipement d'alpahébisation": 7_000_000,
    },
    "Hygiène et assainissement (WASH)": {
        "Bloc de latrine pour les collèges": 23_050_000,
        "Construction de bloc de latrines modernes pour les centres de santé d’arrondissement ou communaux": 38_490_000,
        "Bloc de latrines modernes pour les marchés urbains ou régionaux": 8_000_000,
        "Blocs de latrines publiques modernes": 17_500_000,
        "Hygiène des lieux publics": 9_000_000,
        "Bloc de latrine pour les écoles maternelles et primaires": 23_050_000,
        "Bloc de latrines pour les centres de santé et dispensaire isolés": 23_050_000,
        "Bloc de latrines pour les marchés locaux": 8_000_000,
        "Ouvrage d’assainissement dans les marchés locaux": 10_000_000,
    },
    "Production végétale": {
        "Aménagement": 40_000_000,
    },
    "Production animale": {
        # Mostly group support (1.2b); corridors and dug ponds filed here are
        # moved to their own sectors by reclassify_sectors_bj.
        "Aménagement": 3_000_000,
        "Alimentation": 28_000_000,
        "Parc de vaccination": 45_000_000,
        "Pharmacie vétérinaire": 16_000_000,
        "Couloir de passage / aire de pâturage": 32_000_000,
    },
    "Transformation": {
        "Atelier": 3_000_000,
        "Mobilier": 15_250_000,
        "Equipement": 2_800_000,
    },
    "Sport et loisirs": {
        "Kits de football (crampons, filets, ballon, maillots)": 2_500_000,
        "Kits de basketball (crampons, filets, ballon, maillots)": 2_500_000,
        "Kits de handball (crampons, filets, ballon, maillots)": 2_500_000,
        "Terrain de football": 2_500_000,
        "Jeu ludique": 3_000_000,
        "Infrastructure": 3_000_000,
        "Équipement + panneaux photovoltaïques": 12_200_000,
    },
    "Énergie et éclairage": {
        "Éclairage public solaire": 25_000_000,
        "Électrification rurale hors réseau": 40_000_000,
        "Extension du réseau électrique": 40_000_000,
    },
    "Autre": {
        "Autre": 10_000_000,
    },
}

DEFAULT_ESTIMATED_COST = 10_000_000


def has_estimated_cost(category_name, sector_name):
    """True when the table has an explicit cost for this category/sector."""
    sectors = SECTOR_ESTIMATED_COSTS.get((category_name or "").strip(), {})
    return (sector_name or "").strip() in sectors


def estimated_cost_for(category_name, sector_name):
    """Flat cost of a sector, DEFAULT_ESTIMATED_COST when it is not listed."""
    sectors = SECTOR_ESTIMATED_COSTS.get((category_name or "").strip(), {})
    return sectors.get((sector_name or "").strip(), DEFAULT_ESTIMATED_COST)

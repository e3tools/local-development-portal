"""Alignement des Sector / Category du PDL sur le référentiel des types d'ouvrage du MIS.

    SubprojectType (MIS)   = Sector (PDL)    : le type d'ouvrage
    SubprojectSector (MIS) = Category (PDL)  : son secteur

Utilisé par :
- 2_syncpriorities (priorités CouchDB COSO, FA-COSO, FA2-COSO, PURS) : le libellé de priorité du formulaire
  (« Construction CMS »...) donne le type MIS (« CMS (Centre Médico-Social) ») ; le titre de l'Investment garde le
  libellé du village.
- sync_subprojects_from_api : le type du sous-projet MIS donne directement le Sector.
- align_sectors_with_mis : remise à niveau des données déjà en base.
"""
import re
import unicodedata

from administrativelevels.mis_subproject_types_data import MIS_SUBPROJECT_TYPES, MIS_OLD_TYPE_NAMES

OTHER = 'Autre'


def normalize(text):
    """Comparable : sans accents, minuscules, apostrophes, tirets et espaces uniformisés."""
    # apostrophes et tirets typographiques remplacés avant la conversion ASCII qui les supprimerait
    text = re.sub(r"[’‘'`´–—\-_]", ' ', str(text or ''))
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', text).strip()


TYPE_SECTOR = {name: sector for name, sector, _ in MIS_SUBPROJECT_TYPES}
MIS_SECTORS = sorted(set(TYPE_SECTOR.values()))
_TYPES_BY_KEY = {normalize(name): name for name in TYPE_SECTOR}
_OLD_NAMES_BY_KEY = {normalize(old): new for old, new in MIS_OLD_TYPE_NAMES.items()}
_SECTORS_BY_KEY = {normalize(s): s for s in MIS_SECTORS}

# Category du PDL (ancien nom) -> secteur du MIS
CATEGORY_RENAMES = {
    'Eau': 'Hydraulique',
    'Eau–Hydraulique': 'Hydraulique',
    'Pistes': 'Piste',
    'Route': 'Piste',
    'Developpement–a–la–Base': 'Action–sociale',
    'Appui Economique': 'Appui–economique',
    'Marché et commerce': 'Commerce',
    'Elevage': 'Agriculture',
    'Sante': 'Sante',
    'Securite': 'Securite',
    'Sécurité et gouvernance': 'Securite',
    'Sport–Loisir': 'Sport',
    'Jeunesse': 'Sport',
}
_CATEGORY_RENAMES_BY_KEY = {normalize(k): v for k, v in CATEGORY_RENAMES.items()}

# Libellés de priorité des formulaires CouchDB (1.1 / 1.3 COSO, FA-COSO, FA2-COSO ; Composantes 1/2/3 PURS)
# -> type d'ouvrage MIS. Un libellé large (« Construction Bâtiment scolaire EPP ») prend le type le plus courant.
# Absent ou None : pas de type MIS équivalent, le libellé reste son propre Sector (voir PRIORITY_LABEL_CATEGORY).
_STORE = 'Magasin de stockage en communauté (100 tonnes)'
_CMS = 'CMS (Centre Médico-Social)'
_USP = 'USP (Unité de soins périphériques)'
_TDE = 'Extension du réseau de la TdE'
_PONCEAU = 'Ponceau / dalot de franchissement sur piste'
_ELEC_EXT = 'Extension réseau électrique en communauté (Basse tension)'
PRIORITY_LABEL_TO_TYPE = {
    'Construction magasin de stockage': _STORE,
    'Réhabilitation magasin de stockage': _STORE,
    'Construction de zones de stockage': _STORE,
    'Réalisation Forage photovoltaïque Agri': 'Forage photovoltaïque pour le maraîchage + kit maraîcher',
    'Réalisation Forage photovoltaïque AEP': 'Forage photovoltaïque en communauté pour l’eau potable',
    'Equipement de forage': 'PMH (Pompe à motricité humaine)',
    "Travaux d'adduction et de distribution d'eau": _TDE,
    "Travaux de renouvellement et d'extension": _TDE,
    'Fourniture et pose de canalisation': _TDE,
    'Construction Centre communautaire': 'Centre communautaire',
    'Construction Maison des jeunes': 'Maison des jeunes',
    'Construction Latrine communautaire': 'Latrines communautaires',
    'Construction Bâtiment scolaire EPP': 'Bâtiment scolaire primaire',
    'Réhabilitation Bâtiment scolaire EPP': 'Bâtiment scolaire primaire',
    'Construction Bâtiment scolaire CEG': 'Bâtiment scolaire au CEG',
    'Réhabilitation Bâtiment scolaire CEG': 'Bâtiment scolaire au CEG',
    'Construction Bâtiment scolaire Lycée': 'Bâtiment scolaire au lycée',
    'Réhabilitation Bâtiment scolaire Lycée': 'Bâtiment scolaire au lycée',
    'Extention réseau électrique': _ELEC_EXT,
    'Extension réseau électrique': _ELEC_EXT,
    'Electrification avec Panneaux solaires': 'Électrification hors réseau avec lampadaires solaires en communauté',
    'Construction Ponts': 'Pont',
    'Construction Radier': 'Radier de franchissement sur piste',
    'Construction Ponceaux': _PONCEAU,
    'Construction de dalots multiple': _PONCEAU,
    'Amenagement Piste': 'Aménagement de pistes',
    'Aménagement Piste': 'Aménagement de pistes',
    'Construction CMS': _CMS,
    'Réhabilitation CMS': _CMS,
    'Construction USP': _USP,
    'Réhabilitation USP': _USP,
    'Réhabilitation CHP': 'CHP (Centre hospitalier préfectoral)',
    'Equipement CMS': 'Équipement du centre de santé',
    'Equipement USP': 'Équipement du centre de santé',
    'Réhabilitation/équipement terrain foot': 'Terrain de jeux',
    'Aménagement/équipement terrain de foot': 'Terrain de jeux',
    'Appui groupements maraichers': 'Appui aux groupements maraîchers',
    'Appui groupements éleveurs': 'Appui aux groupements d’éleveurs',
    'Appui groupements producteurs de Maïs': 'Appui aux groupements de producteurs de maïs',
    'Appui groupements producteurs de Riz': 'Appui aux groupements de producteurs de riz',
    'Appui aux jeunes producteurs de Soja': 'Appui aux jeunes producteurs de soja',
    'Appui groupements transformateurs': 'Appui aux groupements de transformateurs',
    'Appui groupements artisans': 'Appui aux groupements d’artisans',
    'Appui commerçants produits Agricoles/élevages': 'Appui aux commerçants de produits agricoles et d’élevage',
    'Appui commerçants de produits Agricoles/élevages': 'Appui aux commerçants de produits agricoles et d’élevage',
    'Appui Commerçants produits transformés': 'Appui aux commerçants de produits transformés',
    'Appui Commerçants de produits transformés': 'Appui aux commerçants de produits transformés',
    'Appui Commerçant produit artisanaux': 'Appui aux commerçants de produits artisanaux',
    'Appui aux semences certifiées': 'Appui aux semences certifiées',
    'Appui aux fertilisants et biopesticides': 'Appui aux fertilisants et biopesticides',
    "Appui aux équipements d'élevage": "Appui aux équipements d'élevage",
    'Appui matériel et technique': 'Appui matériel et technique',
    'Aménagement de ZAAP': "ZAAP (Zones d'Aménagement Agricole Planifiées)",
    "Installation de systèmes d'irrigation": "Systèmes d'irrigation",
    'Aménagement des bas-fonds': 'Aménagement des bas-fonds',
    "Réhabiliter des barrages et retenu d'eau": 'Retenue d’eau',
    'Mise en place de parcs agroforestiers': 'Parcs agroforestiers',
    'Mise en place d’une maison de justice': 'Maison de justice',
    'Construction des commissariats de Police': 'Commissariat de police',
    'Construction des Brigades de Gendarmerie': 'Brigades de gendarmerie',
}
_LABEL_TO_TYPE_BY_KEY = {normalize(k): v for k, v in PRIORITY_LABEL_TO_TYPE.items()}

# Libellés sans type MIS : leur Category (secteur MIS, ou catégorie propre au PDL quand le MIS n'en a pas)
PRIORITY_LABEL_CATEGORY = {
    'Renforcement et financement des coopératives de femmes et de jeunes': 'Appui–economique',
    "Equipement des jeunes en kits d'outillage": 'Appui–economique',
    'Besoin socio-économique': 'Appui–economique',
    'Construction de marché y compris les blocs latrines': 'Commerce',
    "Construction d'infrastructures de marché": 'Commerce',
    'Acquisition de photocopieurs pour écoles': 'Education',
    "Acquisition d'ordinateur": 'Education',
    'Formation des enseignants': 'Education',
    'Fournitures des repas chauds dans les écoles': 'Education',
    'Fournitures des repas chauds aux élèves': 'Education',
    'Réhabilitation des plateformes': 'Piste',
    "Aménagement des routes pour faciliter l'accès au marché": 'Piste',
    'Formation en techniques agricoles modernes': 'Agriculture',
    'Renforcer les capacités des éleveurs': 'Agriculture',
    'Reconnaissance de chef traditionnel': 'Gouvernance',
    'Sensibilisation sur la cohésion sociale': 'Gouvernance',
    'Formation des magistrats': 'Justice',
}
_LABEL_CATEGORY_BY_KEY = {normalize(k): v for k, v in PRIORITY_LABEL_CATEGORY.items()}

# Équipements de marché en texte libre (1.2a) : mot-clé -> type MIS du marché. Le premier qui correspond gagne.
MARKET_KEYWORD_TYPES = [
    (r'gare', 'Hangars de gare routière'),
    (r'hangar|apatam|appatame', 'Hangars de marché (type cantonal)'),
    (r'latrine|toilette|\bwc\b|sanitaire|urinoir', 'Bloc de latrines du marché'),
    (r'lampadaire|solaire|eclairage', 'Électrification hors réseau avec lampadaires solaires au marché'),
    (r'electri|courant', 'Extension réseau électrique au marché (Basse tension)'),
    (r'forage|\beau\b|fontaine|puits', 'Forage photovoltaïque au marché'),
    (r'caniveau', 'Caniveaux dans le marché'),
    (r'magasin|stockage|entrepot', 'Magasin de stockage du marché (75 tonnes)'),
    (r'boutique', 'Boutique'),
    (r'\bbox', 'Box individuel'),
    (r'boucherie|abattoir|abbatoir', 'Boucherie'),
    (r'betail', 'Marché à bétail'),
    (r'volaille.*ruminant|ruminant.*volaille', 'Abri pour volailles et petits ruminants'),
    (r'volaille', 'Abri pour volailles'),
    (r'ruminant', 'Abri pour petits ruminants'),
    (r'cloture|mur', 'Clôture de façade du marché'),
    (r'porte|portail', 'Portes de marché'),
    (r'parking.*moto|moto', 'Parking motos'),
    (r'parking|stationnement', 'Parking automobiles'),
    (r'dortoir', 'Dortoir du marché'),
    (r'infirmerie', 'Infirmerie du marché'),
    (r'ponceau|dalot', 'Ponceau / dalot d’accès au marché'),
    (r'depotoir|ordure|dechet|decharge', 'Décharge intermédiaire au marché (dépotoir)'),
    (r'bloc administratif|bureau|administration', 'Bloc administratif du marché'),
]
_MARKET_RULES = [(re.compile(pattern), type_name) for pattern, type_name in MARKET_KEYWORD_TYPES]


def mis_type_name(value):
    """Nom exact du type MIS pour un nom de type (nouveau ou ancien), sinon None."""
    key = normalize(value)
    return _TYPES_BY_KEY.get(key) or _OLD_NAMES_BY_KEY.get(key)


def type_for_priority_label(label):
    """Type MIS d'un libellé de priorité CouchDB (ou d'un nom de type MIS), sinon None."""
    return mis_type_name(label) or _LABEL_TO_TYPE_BY_KEY.get(normalize(label))


def type_for_market_item(label):
    """Type MIS d'un équipement de marché saisi en texte libre (1.2a), sinon None."""
    found = type_for_priority_label(label)
    if found:
        return found
    key = normalize(label)
    for pattern, type_name in _MARKET_RULES:
        if pattern.search(key):
            return type_name
    return None


def mis_category_name(name):
    """Nom de Category aligné sur le secteur MIS (renomme les anciennes catégories du PDL)."""
    if not name:
        return OTHER
    key = normalize(name)
    return _SECTORS_BY_KEY.get(key) or _CATEGORY_RENAMES_BY_KEY.get(key) or name


def category_for_label(label, fallback=OTHER):
    """Category d'un libellé sans type MIS."""
    return _LABEL_CATEGORY_BY_KEY.get(normalize(label)) or mis_category_name(fallback)


# ---------------------------------------------------------------------------------------------------------------
# Accès base (Sector / Category), avec cache par exécution
# ---------------------------------------------------------------------------------------------------------------
_category_cache = {}
_sector_cache = {}


def clear_cache():
    _category_cache.clear()
    _sector_cache.clear()
    _works_type_cache.clear()
    _known_works_types_cache.clear()


def get_category(name):
    from administrativelevels.models import Category

    name = mis_category_name(name)
    if name not in _category_cache:
        category = Category.objects.filter(name=name).order_by('id').first()
        if category is None:
            category = Category.objects.filter(name__iexact=name).order_by('id').first()
        if category is None:
            category = Category.objects.create(name=name)
        _category_cache[name] = category
    return _category_cache[name]


def get_sector(name, category_name):
    """Sector `name` rangé dans `category_name` : le retrouve (même nom, sinon même nom normalisé) ou le crée.
    Un Sector existant est déplacé dans la bonne Category s'il n'y est pas."""
    from administrativelevels.models import Sector

    name = (name or OTHER).strip()
    if name in _sector_cache:
        return _sector_cache[name]
    category = get_category(category_name)
    sector = Sector.objects.filter(name=name).order_by('id').first()
    if sector is None:
        key = normalize(name)
        sector = next((s for s in Sector.objects.filter(name__iexact=name).order_by('id')), None) or next(
            (s for s in Sector.objects.order_by('id') if normalize(s.name) == key), None)
    if sector is None:
        sector = Sector.objects.create(name=name, category=category)
    else:
        fields = []
        if sector.name != name and name in TYPE_SECTOR:
            # un type MIS écrit autrement dans le PDL prend l'orthographe exacte du MIS
            sector.name = name
            fields.append('name')
        if sector.category_id != category.id:
            sector.category = category
            fields.append('category')
        if fields:
            sector.save(update_fields=fields)
    _sector_cache[name] = sector
    return sector


def sector_for_type(type_name):
    """Sector du PDL pour un type MIS (nom exact du référentiel)."""
    return get_sector(type_name, TYPE_SECTOR[type_name])


def sector_for_priority_label(label, fallback_category=OTHER):
    """Sector d'une priorité CouchDB : son type MIS s'il en a un, sinon le libellé lui-même."""
    type_name = type_for_priority_label(label)
    if type_name:
        return sector_for_type(type_name)
    return get_sector(label or OTHER, category_for_label(label, fallback_category))


def sector_for_market_item(label):
    type_name = type_for_market_item(label)
    if type_name:
        return sector_for_type(type_name)
    return get_sector(label, 'Commerce')


def sector_for_subproject(type_name, mis_sector_name=None):
    """Sector d'un sous-projet MIS : son type (nouveau ou ancien nom). Un type inconnu du référentiel est créé
    tel quel, rangé dans le secteur envoyé par le MIS."""
    canonical = mis_type_name(type_name)
    if canonical:
        return sector_for_type(canonical)
    return get_sector(type_name or OTHER, mis_sector_name or OTHER)


# ---------------------------------------------------------------------------------------------------------------
# Type de travaux (WorksType, même liste que le MIS)
# ---------------------------------------------------------------------------------------------------------------
AMENAGEMENT, CONSTRUCTION, EQUIPEMENT, INSTALLATION, REHABILITATION = (
    'Aménagement', 'Construction', 'Equipement', 'Installation', 'Réhabilitation')

# combinaison de travaux -> nom MIS (l'ordre des mots suit la liste du MIS)
WORKS_TYPE_COMBINATIONS = {
    frozenset([AMENAGEMENT]): 'Aménagement',
    frozenset([CONSTRUCTION]): 'Construction',
    frozenset([EQUIPEMENT]): 'Equipement',
    frozenset([INSTALLATION]): 'Installation',
    frozenset([REHABILITATION]): 'Réhabilitation',
    frozenset([CONSTRUCTION, EQUIPEMENT]): 'Construction et équipement',
    frozenset([REHABILITATION, EQUIPEMENT]): 'Réhabilitation et équipement',
    frozenset([REHABILITATION, CONSTRUCTION]): 'Réhabilitation et construction',
    frozenset([CONSTRUCTION, REHABILITATION, EQUIPEMENT]): 'Construction, réhabilitation et équipement',
    # pas de combinaison MIS : le travail principal
    frozenset([AMENAGEMENT, EQUIPEMENT]): 'Aménagement',
    frozenset([INSTALLATION, EQUIPEMENT]): 'Installation',
}
MIS_WORKS_TYPES = sorted(set(WORKS_TYPE_COMBINATIONS.values()))

# mot (normalisé) -> travail. « Extension réseau » / « Electrification » : saisis « Installation » dans FA2-COSO.
_WORK_WORDS = [
    (r'contruction|construction|construire|construit|realisation|realiser|creation|edification', CONSTRUCTION),
    (r'rehabilitation|rehabiliter|refection|renovation', REHABILITATION),
    (r'equipement|equiper|equipements|acquisition|dotation', EQUIPEMENT),
    (r'amenagement|amenager', AMENAGEMENT),
    (r'installation|installer|extension|extention|electrification|mise en place', INSTALLATION),
]
_WORK_WORD = '|'.join(f'(?:{pattern})' for pattern, _ in _WORK_WORDS)
_LEADING_WORKS = re.compile(rf'^((?:{_WORK_WORD})(?:\s*(?:/|,|\+|&|\bet\b)\s*(?:{_WORK_WORD}))*)\b')


def _works_of(text):
    works = set()
    for word in re.findall(_WORK_WORD, text):
        for pattern, work in _WORK_WORDS:
            if re.fullmatch(pattern, word):
                works.add(work)
                break
    return works


def _works_type_from_set(works):
    if not works:
        return None
    found = WORKS_TYPE_COMBINATIONS.get(frozenset(works))
    if found:
        return found
    for main in (CONSTRUCTION, REHABILITATION, AMENAGEMENT, INSTALLATION, EQUIPEMENT):
        if main in works:
            return main
    return None


def works_type_name(value):
    """Nom MIS du type de travaux saisi (« Construction et équipement », ["Construction"], « Contruction + Equipement »...),
    sinon None."""
    if isinstance(value, (list, tuple)):
        works = set()
        for item in value:
            name = works_type_name(item)
            if name:
                works |= _works_of(normalize(name))
        return _works_type_from_set(works)
    key = normalize(value).replace('/', ' / ')
    if not key:
        return None
    exact = _known_works_types().get(key)
    return exact or _works_type_from_set(_works_of(key))


_known_works_types_cache = {}


def _known_works_types():
    """{nom normalisé: nom} des types de travaux connus : liste du MIS d'origine et ceux enregistrés dans le PDL
    (par exemple depuis l'onglet « Types de travaux du MIS » des Anomalies de données)."""
    if not _known_works_types_cache:
        names = list(MIS_WORKS_TYPES)
        try:
            from administrativelevels.models import WorksType
            names += list(WorksType.objects.values_list('name', flat=True))
        except Exception:  # base pas encore migrée
            pass
        _known_works_types_cache.update({normalize(name): name for name in names})
    return _known_works_types_cache


def works_type_from_label(label):
    """Type de travaux déduit du début d'un libellé (« Construction CMS », « Réhabilitation/équipement terrain foot »,
    « Réalisation d'un forage »), sinon None. Les nouveaux noms de types MIS n'ont plus ce début : None."""
    key = normalize(label).replace('/', ' / ')
    match = _LEADING_WORKS.match(key)
    return _works_type_from_set(_works_of(match.group(1))) if match else None


_works_type_cache = {}


def get_works_type(name):
    from administrativelevels.models import WorksType

    if not name:
        return None
    if name not in _works_type_cache:
        _works_type_cache[name] = WorksType.objects.get_or_create(name=name)[0]
    return _works_type_cache[name]


def works_type_for(*candidates):
    """Premier type de travaux trouvé parmi des valeurs saisies (TypeDeTravaux, works_type du MIS), sinon None.
    Les libellés se passent avec label_works_type()."""
    for value in candidates:
        name = works_type_name(value)
        if name:
            return get_works_type(name)
    return None


def label_works_type(*labels):
    """Premier type de travaux déduit du début d'un des libellés, sinon None."""
    for label in labels:
        name = works_type_from_label(label)
        if name:
            return get_works_type(name)
    return None


# ---------------------------------------------------------------------------------------------------------------
# Type d'ouvrage suggéré pour un intitulé libre (priorités « Autre ») : signalé dans « Anomalies de données »,
# jamais appliqué automatiquement.
# ---------------------------------------------------------------------------------------------------------------
COMMUNITY_KEYWORD_TYPES = [
    (r'plateforme multifonctionnelle|plate forme multifonctionnelle', 'Plateforme multifonctionnelle'),
    (r'paillote.*(sante|cms|usp)', 'Paillote du centre de santé'),
    (r'paillote', "Paillote à l'école"),
    (r'gendarmerie', 'Brigades de gendarmerie'),
    (r'commissariat|police', 'Commissariat de police'),
    (r'maison de justice|tribunal', 'Maison de justice'),
    (r'betail', 'Marché à bétail'),
    (r'\bmarche\b', None),  # équipement de marché : voir type_for_market_item
    (r'terrain|football|\bfoot\b|stade', 'Terrain de jeux'),
    (r'maternite', 'Maternité'),
    (r'\busp\b|unite de soins', 'USP (Unité de soins périphériques)'),
    (r'\bcms\b|centre medico|centre de sante|dispensaire|\bpsp\b', 'CMS (Centre Médico-Social)'),
    (r'\bchp\b|hopital', 'CHP (Centre hospitalier préfectoral)'),
    (r'pharmacie', 'Pharmacie communautaire'),
    (r'lycee', 'Bâtiment scolaire au lycée'),
    (r'\bceg\b|college', 'Bâtiment scolaire au CEG'),
    (r'prescolaire|pre scolaire|jardin d enfant|\bjep\b|maternelle', 'Bâtiment scolaire préscolaire'),
    (r'cantine', 'Bâtiment de cantine scolaire'),
    (r'\bepp\b|ecole|classe|scolaire|primaire', 'Bâtiment scolaire primaire'),
    (r'latrine|toilette|\bwc\b|sanitaire', 'Latrines communautaires'),
    (r'\bpmh\b|pompe', 'PMH (Pompe à motricité humaine)'),
    (r'\btde\b|adduction|reseau d eau|canalisation', 'Extension du réseau de la TdE'),
    (r'maraich', 'Forage photovoltaïque pour le maraîchage + kit maraîcher'),
    (r'forage|eau potable|eau de boisson|\bpuits\b|borne fontaine', 'Forage photovoltaïque en communauté pour l’eau potable'),
    (r'retenue|barrage', 'Retenue d’eau'),
    (r'lampadaire|eclairage|solaire', 'Électrification hors réseau avec lampadaires solaires en communauté'),
    (r'electri|courant|ceet', 'Extension réseau électrique en communauté (Basse tension)'),
    (r'\bpont\b', 'Pont'),
    (r'ponceau|dalot', 'Ponceau / dalot de franchissement sur piste'),
    (r'radier', 'Radier de franchissement sur piste'),
    (r'piste|route', 'Aménagement de pistes'),
    (r'magasin|stockage|entrepot', 'Magasin de stockage en communauté (100 tonnes)'),
    (r'maison des jeunes', 'Maison des jeunes'),
    (r'salle de reunion', 'Salle de réunion'),
    (r'centre communautaire|foyer', 'Centre communautaire'),
    (r'reboisement|arbre', 'Reboisement d’un site communautaire non boisé'),
    (r'moulin', 'Abris de moulin'),
    (r'sechage', 'Aire de séchage'),
]
_COMMUNITY_RULES = [(re.compile(pattern), type_name) for pattern, type_name in COMMUNITY_KEYWORD_TYPES]


def suggest_type_for_text(*texts):
    """Type MIS probable pour un intitulé libre (« Construction de trois blocs latrines dans le village »), sinon
    None. Le premier texte qui donne un type l'emporte."""
    for text in texts:
        if not text:
            continue
        found = type_for_priority_label(text)
        if found:
            return found
        key = normalize(text)
        for pattern, type_name in _COMMUNITY_RULES:
            if pattern.search(key):
                return type_name or type_for_market_item(text)
    return None

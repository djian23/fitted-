"""Domaines de prospection : pour chacun, où et quoi chercher.

hashtags   → Instagram (créateurs)
ig         → recherche de comptes Instagram (marques)
maps       → requêtes Google Maps
ads        → mots-clés Meta Ad Library
naf        → codes NAF du registre des sociétés
"""
import re
import unicodedata

DOMAINS = {
    "mode": {
        "label": "Mode",
        "hashtags": ["modefrancaise", "lookdujour", "tenuedujour", "ootdfrance", "blogueusemode", "modefemme"],
        "ig": ["marque de vêtements", "prêt-à-porter français", "marque mode"],
        "maps": ["boutique de vêtements", "créateur de mode", "concept store"],
        "ads": ["prêt-à-porter", "vêtements femme"],
        "naf": ["47.71Z", "14.13Z", "47.72A"],
    },
    "beaute": {
        "label": "Beauté",
        "hashtags": ["beautefrancaise", "routinebeaute", "maquillagefrance", "skincarefrance", "blogueusebeaute"],
        "ig": ["cosmétiques naturels", "marque de soins", "marque maquillage"],
        "maps": ["boutique cosmétiques", "institut de beauté", "parfumerie"],
        "ads": ["cosmétiques", "soin visage"],
        "naf": ["47.75Z", "20.42Z", "96.02B"],
    },
    "food": {
        "label": "Food",
        "hashtags": ["foodfrance", "recettefacile", "foodparis", "cuisinemaison", "foodiefrance"],
        "ig": ["épicerie fine", "marque alimentaire", "restaurant"],
        "maps": ["épicerie fine", "restaurant", "pâtisserie", "torréfacteur"],
        "ads": ["épicerie fine", "livraison repas"],
        "naf": ["47.29Z", "10.71C", "56.10A"],
    },
    "sport": {
        "label": "Sport & fitness",
        "hashtags": ["fitnessfrance", "sportfrance", "musculationfrance", "runningfrance", "coachsportif"],
        "ig": ["marque de sport", "vêtements de sport", "nutrition sportive"],
        "maps": ["salle de sport", "magasin de sport", "studio de yoga"],
        "ads": ["vêtements de sport", "nutrition sportive"],
        "naf": ["47.64Z", "93.13Z"],
    },
    "lifestyle": {
        "label": "Lifestyle",
        "hashtags": ["lifestylefrance", "parisienne", "viequotidienne", "slowlifefrance"],
        "ig": ["concept store", "marque lifestyle"],
        "maps": ["concept store", "boutique cadeaux"],
        "ads": ["lifestyle", "idée cadeau"],
        "naf": ["47.78C", "47.19B"],
    },
    "maison": {
        "label": "Maison & déco",
        "hashtags": ["decomaison", "decorationinterieure", "homedecorfrance", "decoaddict"],
        "ig": ["décoration intérieure", "marque de mobilier", "linge de maison"],
        "maps": ["magasin de décoration", "magasin de meubles"],
        "ads": ["décoration intérieure", "mobilier"],
        "naf": ["47.59B", "47.59A"],
    },
    "voyage": {
        "label": "Voyage",
        "hashtags": ["voyagefrance", "blogvoyage", "voyageuse", "roadtripfrance"],
        "ig": ["agence de voyage", "hôtel boutique"],
        "maps": ["agence de voyage", "hôtel de charme"],
        "ads": ["séjour", "week-end"],
        "naf": ["79.11Z", "55.10Z"],
    },
    "bijoux": {
        "label": "Bijoux & accessoires",
        "hashtags": ["bijouxfrancais", "bijouxcreateur", "bijouxfantaisie", "maroquineriefrancaise"],
        "ig": ["bijoux créateur", "marque de bijoux", "maroquinerie"],
        "maps": ["bijouterie créateur", "maroquinerie"],
        "ads": ["bijoux", "sac à main"],
        "naf": ["47.77Z", "32.12Z", "47.72B"],
    },
    "bienetre": {
        "label": "Bien-être",
        "hashtags": ["bienetre", "yogafrance", "naturopathie", "developpementpersonnel"],
        "ig": ["compléments alimentaires", "marque bien-être"],
        "maps": ["spa", "boutique bio", "studio de yoga"],
        "ads": ["compléments alimentaires", "bien-être"],
        "naf": ["47.73Z", "96.04Z"],
    },
    "famille": {
        "label": "Famille & enfants",
        "hashtags": ["mamanblogueuse", "viedemaman", "modeenfant", "parentalite"],
        "ig": ["marque enfant", "puériculture", "jouets en bois"],
        "maps": ["magasin de puériculture", "magasin de jouets"],
        "ads": ["vêtements bébé", "puériculture"],
        "naf": ["47.65Z", "47.71Z"],
    },
    "tech": {
        "label": "Tech",
        "hashtags": ["techfrance", "hightechfrance", "gamingfrance", "setupgaming"],
        "ig": ["accessoires high-tech", "marque tech"],
        "maps": ["magasin informatique", "magasin high-tech"],
        "ads": ["accessoires téléphone", "gaming"],
        "naf": ["47.41Z", "47.42Z", "62.01Z"],
    },
    "animaux": {
        "label": "Animaux",
        "hashtags": ["chienfrance", "chatfrance", "dogloversfrance", "animauxdecompagnie"],
        "ig": ["accessoires pour chien", "marque animaux"],
        "maps": ["animalerie", "toiletteur"],
        "ads": ["croquettes", "accessoires chien"],
        "naf": ["47.76Z"],
    },
}

# Villes proposées → département (pour le registre des sociétés)
CITIES = {
    "paris": "75", "lyon": "69", "marseille": "13", "bordeaux": "33", "lille": "59",
    "nantes": "44", "toulouse": "31", "nice": "06", "strasbourg": "67",
    "montpellier": "34", "rennes": "35",
}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())[:40]


def preset(domaine: str, keywords: list[str] | None = None) -> dict:
    """Paramètres de recherche d'un domaine, connu ou libre, + mots-clés ajoutés à la main."""
    keywords = [k.strip() for k in (keywords or []) if k and k.strip()]
    base = DOMAINS.get(domaine)
    if base:
        p = {k: list(v) if isinstance(v, list) else v for k, v in base.items()}
    else:
        p = {"label": domaine, "hashtags": [], "ig": [], "maps": [], "ads": [], "naf": []}
        keywords = keywords or [domaine]
    for kw in keywords:
        tag = slugify(kw.lstrip("#"))
        if tag and tag not in p["hashtags"]:
            p["hashtags"].insert(0, tag)
        if not kw.startswith("#"):
            for key in ("ig", "maps", "ads"):
                if kw not in p[key]:
                    p[key].insert(0, kw)
    return p

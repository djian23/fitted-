"""Domaines de prospection : pour chacun, où et quoi chercher.

group      → groupe d'affichage (voir GROUPS, dans l'ordre du dashboard)
hashtags   → Instagram (créateurs)
ig         → recherche de comptes Instagram (marques)
maps       → requêtes Google Maps
ads        → mots-clés Meta Ad Library
naf        → codes NAF rév. 2 du registre des sociétés ([] = pas de code assez précis :
             la recherche au registre répond alors de choisir un autre outil)
avertissement (facultatif) → secteur où l'influence est encadrée ou interdite en France :
             phrase affichée à l'utilisateur avant qu'il ne lance sa prospection

Les identifiants (clés) sont enregistrés en base : ne jamais les renommer.
La même liste existe côté dashboard : dashboard/src/lib/domains.js (mêmes identifiants,
mêmes libellés, mêmes groupes, même ordre).
"""
import re
import unicodedata

G_MODE = "Mode & accessoires"
G_BEAUTE = "Beauté & bien-être"
G_SANTE = "Santé & médical"
G_FOOD = "Alimentation & restauration"
G_MAISON = "Maison & quotidien"
G_FAMILLE = "Famille & animaux"
G_LOISIRS = "Sport & loisirs"
G_VOYAGE = "Voyage & sorties"
G_SERVICES = "Tech & services"
G_ENGAGE = "Engagé & local"
GROUPS = [G_MODE, G_BEAUTE, G_SANTE, G_FOOD, G_MAISON, G_FAMILLE, G_LOISIRS, G_VOYAGE, G_SERVICES, G_ENGAGE]

# Secteurs encadrés : on rappelle la règle, sans citer d'article précis
_CADRE = "Vérifie le cadre légal avant de proposer une collaboration."
_LOI_INFLUENCE = "la loi du 9 juin 2023 sur l’influence commerciale"
AVERT_SANTE = ("Secteur encadré : la publicité des professionnels de santé est réglementée, et "
               f"{_LOI_INFLUENCE} interdit aux influenceurs de promouvoir la médecine et la chirurgie esthétiques. {_CADRE}")
AVERT_SOIGNANTS = f"Secteur sensible : la publicité des professionnels de santé est réglementée. {_CADRE}"
AVERT_PHARMACIE = ("Secteur encadré : la publicité pour les médicaments et les produits de santé est réglementée, "
                   f"et les allégations de santé sont contrôlées. {_CADRE}")
AVERT_DISPOSITIFS = ("Secteur encadré : la publicité pour les dispositifs médicaux (appareils auditifs, orthopédie…) "
                     f"et celle des professionnels de santé sont réglementées. {_CADRE}")
AVERT_ESTHETIQUE = (f"Attention aux actes à visée esthétique : {_LOI_INFLUENCE} interdit aux influenceurs "
                    f"de promouvoir la médecine et la chirurgie esthétiques. {_CADRE}")
AVERT_COMPLEMENTS = ("Secteur encadré : les allégations de santé sur les compléments alimentaires et les produits minceur "
                     f"sont strictement réglementées. {_CADRE}")
AVERT_ALCOOL = ("Secteur encadré : la publicité pour l’alcool est strictement limitée par la loi Evin, "
                f"y compris sur les réseaux sociaux. {_CADRE}")
AVERT_FINANCE = (f"Secteur encadré : {_LOI_INFLUENCE} interdit ou encadre la promotion de certains produits financiers, "
                 f"dont les crypto-actifs. {_CADRE}")

DOMAINS = {
    # ───────── Mode & accessoires ─────────
    "mode": {
        "label": "Mode", "group": G_MODE,
        "hashtags": ["modefrancaise", "lookdujour", "tenuedujour", "ootdfrance", "blogueusemode", "modefemme"],
        "ig": ["marque de vêtements", "prêt-à-porter français", "marque mode"],
        "maps": ["boutique de vêtements", "créateur de mode", "concept store"],
        "ads": ["prêt-à-porter", "vêtements femme"],
        "naf": ["47.71Z", "14.13Z"],
    },
    "modehomme": {
        "label": "Mode homme", "group": G_MODE,
        "hashtags": ["modehomme", "stylehomme", "lookhomme", "tenuehomme", "modemasculine"],
        "ig": ["marque de vêtements homme", "prêt-à-porter homme", "mode masculine"],
        "maps": ["boutique de vêtements pour homme", "tailleur sur mesure", "magasin de costumes"],
        "ads": ["vêtements homme", "costume homme"],
        "naf": ["47.71Z", "14.13Z"],
    },
    "chaussures": {
        "label": "Chaussures & sneakers", "group": G_MODE,
        "hashtags": ["sneakersfrance", "sneakersaddict", "chaussuresfemme", "shoesaddict", "chaussuresaddict"],
        "ig": ["marque de chaussures", "sneakers françaises", "chausseur"],
        "maps": ["magasin de chaussures", "boutique de sneakers", "chausseur"],
        "ads": ["chaussures femme", "sneakers"],
        "naf": ["47.72A", "15.20Z"],
    },
    "maroquinerie": {
        "label": "Maroquinerie & sacs", "group": G_MODE,
        "hashtags": ["maroquineriefrancaise", "sacamain", "sacencuir", "maroquinerieartisanale", "sacaddict"],
        "ig": ["maroquinerie française", "marque de sacs", "sacs en cuir"],
        "maps": ["maroquinerie", "boutique de sacs", "atelier de maroquinerie"],
        "ads": ["sac à main", "maroquinerie"],
        "naf": ["47.72B", "15.12Z"],
    },
    "lingerie": {
        "label": "Lingerie & maillots", "group": G_MODE,
        "hashtags": ["lingeriefrancaise", "lingeriefine", "lingerieaddict", "maillotdebain", "bodypositivefrance"],
        "ig": ["marque de lingerie", "lingerie française", "maillots de bain"],
        "maps": ["boutique de lingerie", "magasin de maillots de bain"],
        "ads": ["lingerie", "maillot de bain"],
        "naf": ["14.14Z"],
    },
    "lunettes": {
        "label": "Lunettes & optique", "group": G_MODE,
        "hashtags": ["lunettesdesoleil", "lunettesdevue", "lunettes", "lunettesaddict", "opticien"],
        "ig": ["marque de lunettes", "lunettes de soleil", "opticien créateur"],
        "maps": ["opticien", "magasin de lunettes de soleil"],
        "ads": ["lunettes de soleil", "lunettes de vue"],
        "naf": ["47.78A", "32.50B"],
    },
    "bijoux": {
        "label": "Bijoux", "group": G_MODE,
        "hashtags": ["bijouxfrancais", "bijouxcreateur", "bijouxfantaisie", "bijouxfaitmain", "bijouxaddict"],
        "ig": ["bijoux créateur", "marque de bijoux", "joaillerie"],
        "maps": ["bijouterie", "bijouterie créateur", "joaillier"],
        "ads": ["bijoux", "collier femme"],
        "naf": ["47.77Z", "32.12Z", "32.13Z"],
    },
    "montres": {
        "label": "Montres", "group": G_MODE,
        "hashtags": ["montres", "horlogerie", "montrehomme", "montrefemme", "passionhorlogerie"],
        "ig": ["marque de montres", "horlogerie française", "montres homme"],
        "maps": ["horlogerie", "magasin de montres"],
        "ads": ["montre homme", "montre femme"],
        "naf": ["26.52Z", "47.77Z"],
    },
    "secondemain": {
        "label": "Seconde main & vintage", "group": G_MODE,
        "hashtags": ["secondemain", "vintagefrance", "friperie", "modevintage", "upcycling"],
        "ig": ["friperie en ligne", "boutique vintage", "mode de seconde main"],
        "maps": ["friperie", "dépôt-vente", "boutique vintage"],
        "ads": ["seconde main", "vêtements vintage"],
        "naf": ["47.79Z"],
    },
    "luxe": {
        "label": "Luxe", "group": G_MODE,
        "hashtags": ["luxe", "modeluxe", "hautecouture", "sacdeluxe", "luxefrancais"],
        "ig": ["maison de luxe", "prêt-à-porter de luxe", "marque haut de gamme"],
        "maps": ["boutique de luxe", "maison de couture", "haute joaillerie"],
        "ads": ["luxe", "haute couture"],
        "naf": [],     # le luxe n'est pas une activité du registre
    },

    # ───────── Beauté & bien-être ─────────
    "beaute": {
        "label": "Beauté", "group": G_BEAUTE,
        "hashtags": ["beautefrancaise", "routinebeaute", "maquillagefrance", "skincarefrance", "blogueusebeaute"],
        "ig": ["cosmétiques naturels", "marque de soins", "marque maquillage"],
        "maps": ["boutique cosmétiques", "institut de beauté", "magasin de maquillage"],
        "ads": ["cosmétiques", "soin visage"],
        "naf": ["47.75Z", "20.42Z", "96.02B"],
    },
    "parfums": {
        "label": "Parfums", "group": G_BEAUTE,
        "hashtags": ["parfumaddict", "parfumdeniche", "parfumfemme", "parfumhomme", "parfumerie"],
        "ig": ["maison de parfum", "parfumerie de niche", "marque de parfum"],
        "maps": ["parfumerie", "parfumerie de niche", "créateur de parfum"],
        "ads": ["parfum femme", "eau de parfum"],
        "naf": ["47.75Z", "20.42Z"],
    },
    "coiffure": {
        "label": "Coiffure & cheveux", "group": G_BEAUTE,
        "hashtags": ["coiffure", "coiffeuse", "cheveuxboucles", "routinecheveux", "soincheveux", "balayage"],
        "ig": ["salon de coiffure", "soins capillaires", "marque capillaire"],
        "maps": ["salon de coiffure", "barbier", "coiffeur coloriste"],
        "ads": ["soin cheveux", "shampoing"],
        "naf": ["96.02A"],
    },
    "ongles": {
        "label": "Ongles & esthétique", "group": G_BEAUTE,
        "hashtags": ["onglesengel", "nailartfrance", "prothesisteongulaire", "manucure", "estheticienne", "extensiondecils"],
        "ig": ["prothésiste ongulaire", "marque de vernis", "esthéticienne"],
        "maps": ["onglerie", "bar à ongles", "esthéticienne", "extension de cils"],
        "ads": ["vernis semi-permanent", "kit manucure"],
        "naf": ["96.02B"],
        "avertissement": AVERT_ESTHETIQUE,
    },
    "bienetre": {
        "label": "Bien-être", "group": G_BEAUTE,
        "hashtags": ["bienetre", "naturopathie", "developpementpersonnel", "sophrologie", "prendresoindesoi"],
        "ig": ["marque bien-être", "huiles essentielles", "boutique bien-être"],
        "maps": ["boutique bien-être", "naturopathe", "sophrologue"],
        "ads": ["bien-être", "huiles essentielles"],
        "naf": ["96.04Z"],
    },
    "yoga": {
        "label": "Yoga & méditation", "group": G_BEAUTE,
        "hashtags": ["yogafrance", "profdeyoga", "yogaparis", "pilatesfrance", "meditationguidee"],
        "ig": ["studio de yoga", "tapis de yoga", "vêtements de yoga"],
        "maps": ["studio de yoga", "cours de pilates", "centre de méditation"],
        "ads": ["cours de yoga", "tapis de yoga"],
        "naf": ["85.51Z"],
    },
    "nutrition": {
        "label": "Nutrition & compléments", "group": G_BEAUTE,
        "hashtags": ["reequilibragealimentaire", "mangersain", "complementsalimentaires", "nutritionsportive", "dieteticienne"],
        "ig": ["compléments alimentaires", "nutrition sportive", "marque healthy"],
        "maps": ["magasin de nutrition sportive", "boutique de compléments alimentaires", "diététicien"],
        "ads": ["compléments alimentaires", "protéines"],
        "naf": ["10.86Z", "10.89Z"],
        "avertissement": AVERT_COMPLEMENTS,
    },
    "spa": {
        "label": "Spa & massages", "group": G_BEAUTE,
        "hashtags": ["spa", "massagebienetre", "momentdetente", "hammam", "weekenddetente"],
        "ig": ["spa", "salon de massage", "thalasso"],
        "maps": ["spa", "salon de massage", "hammam", "thalassothérapie"],
        "ads": ["massage", "journée spa"],
        "naf": ["96.04Z"],
    },

    # ───────── Santé & médical ─────────
    "pharmacie": {
        "label": "Pharmacie & parapharmacie", "group": G_SANTE,
        "hashtags": ["parapharmacie", "pharmacie", "pharmacienne", "dermocosmetique", "conseilsante"],
        "ig": ["parapharmacie", "pharmacie", "dermocosmétique"],
        "maps": ["pharmacie", "parapharmacie"],
        "ads": ["parapharmacie", "dermocosmétique"],
        "naf": ["47.73Z"],
        "avertissement": AVERT_PHARMACIE,
    },
    "dentaire": {
        "label": "Dentaire", "group": G_SANTE,
        "hashtags": ["dentiste", "chirurgiendentiste", "orthodontie", "hygienedentaire", "sourire"],
        "ig": ["cabinet dentaire", "orthodontie", "hygiène bucco-dentaire"],
        "maps": ["dentiste", "orthodontiste", "centre dentaire"],
        "ads": ["brosse à dents électrique", "aligneurs dentaires"],
        "naf": ["86.23Z"],
        "avertissement": AVERT_SANTE,
    },
    "audition": {
        "label": "Audition", "group": G_SANTE,
        "hashtags": ["audition", "audioprothesiste", "appareilauditif", "santeauditive", "malentendant"],
        "ig": ["audioprothésiste", "appareils auditifs", "protection auditive"],
        "maps": ["audioprothésiste", "centre auditif"],
        "ads": ["appareil auditif", "bilan auditif"],
        "naf": ["47.74Z"],
        "avertissement": AVERT_DISPOSITIFS,
    },
    "kine": {
        "label": "Kiné & ostéo", "group": G_SANTE,
        "hashtags": ["kinesitherapie", "kine", "osteopathie", "osteopathe", "kinedusport", "reeducation"],
        "ig": ["cabinet de kinésithérapie", "ostéopathe", "kiné du sport"],
        "maps": ["kinésithérapeute", "ostéopathe", "chiropracteur"],
        "ads": ["ostéopathe", "mal de dos"],
        "naf": ["86.90E"],
        "avertissement": AVERT_SOIGNANTS,
    },
    "cliniques": {
        "label": "Cliniques & cabinets médicaux", "group": G_SANTE,
        "hashtags": ["sante", "medecine", "medecin", "infirmiere", "preventionsante"],
        "ig": ["clinique", "centre médical", "cabinet médical"],
        "maps": ["clinique", "centre médical", "cabinet médical", "centre de santé"],
        "ads": ["centre médical", "téléconsultation"],
        "naf": ["86.10Z", "86.21Z", "86.22C"],
        "avertissement": AVERT_SANTE,
    },
    "materielmedical": {
        "label": "Matériel médical", "group": G_SANTE,
        "hashtags": ["materielmedical", "maintienadomicile", "orthopedie", "handicap", "autonomie"],
        "ig": ["matériel médical", "orthopédie", "maintien à domicile"],
        "maps": ["magasin de matériel médical", "orthopédiste", "location de matériel médical"],
        "ads": ["matériel médical", "orthèse"],
        "naf": ["47.74Z", "32.50A"],
        "avertissement": AVERT_DISPOSITIFS,
    },
    "santementale": {
        "label": "Santé mentale & psy", "group": G_SANTE,
        "hashtags": ["santementale", "psychologie", "psychologue", "anxiete", "therapie", "burnout"],
        "ig": ["psychologue", "thérapie en ligne", "cabinet de psychologie"],
        "maps": ["psychologue", "psychothérapeute"],
        "ads": ["thérapie en ligne", "psychologue en ligne"],
        "naf": ["86.90F"],
        "avertissement": AVERT_SOIGNANTS,
    },

    # ───────── Alimentation & restauration ─────────
    "food": {
        "label": "Food", "group": G_FOOD,
        "hashtags": ["foodfrance", "recettefacile", "foodparis", "cuisinemaison", "foodiefrance"],
        "ig": ["marque alimentaire", "produits gourmands", "snacking"],
        "maps": ["magasin d'alimentation", "producteur local", "fromagerie"],
        "ads": ["livraison repas", "box repas"],
        "naf": ["10.89Z", "47.29Z"],
    },
    "restaurants": {
        "label": "Restaurants", "group": G_FOOD,
        "hashtags": ["restaurantparis", "bonnesadresses", "brunchparis", "restaurantlyon", "gastronomiefrancaise"],
        "ig": ["restaurant", "brunch", "bistrot"],
        "maps": ["restaurant", "brunch", "bistrot", "restaurant gastronomique"],
        "ads": ["restaurant", "brunch"],
        "naf": ["56.10A", "56.10C"],
    },
    "boulangerie": {
        "label": "Boulangerie & pâtisserie", "group": G_FOOD,
        "hashtags": ["patisseriefrancaise", "patisserie", "boulangerie", "cakedesign", "patissiere", "viennoiserie"],
        "ig": ["pâtisserie", "boulangerie artisanale", "cake design"],
        "maps": ["boulangerie", "pâtisserie", "cake designer"],
        "ads": ["pâtisserie", "gâteau sur mesure"],
        "naf": ["10.71C", "10.71D", "47.24Z"],
    },
    "epicerie": {
        "label": "Épicerie fine", "group": G_FOOD,
        "hashtags": ["epiceriefine", "produitsduterroir", "produitslocaux", "gastronomie", "chocolatartisanal"],
        "ig": ["épicerie fine", "produits du terroir", "chocolatier"],
        "maps": ["épicerie fine", "chocolatier", "confiserie"],
        "ads": ["épicerie fine", "coffret gourmand"],
        "naf": ["47.29Z", "10.82Z"],
    },
    "cafe": {
        "label": "Café & thé", "group": G_FOOD,
        "hashtags": ["cafedespecialite", "coffeeshopparis", "pausecafe", "salondethe", "theaddict"],
        "ig": ["torréfacteur", "coffee shop", "maison de thé"],
        "maps": ["torréfacteur", "coffee shop", "salon de thé", "boutique de thé"],
        "ads": ["café en grains", "thé bio"],
        "naf": ["10.83Z"],
    },
    "vins": {
        "label": "Vins & spiritueux", "group": G_FOOD,
        "hashtags": ["vinfrancais", "vinnature", "oenologie", "sommelier", "degustationvin", "champagne"],
        "ig": ["domaine viticole", "caviste", "maison de champagne"],
        "maps": ["caviste", "domaine viticole", "bar à vin", "brasserie artisanale"],
        "ads": ["vin", "champagne"],
        "naf": ["11.02B", "47.25Z", "01.21Z"],
        "avertissement": AVERT_ALCOOL,
    },
    "bio": {
        "label": "Bio & végétal", "group": G_FOOD,
        "hashtags": ["veganfrance", "recettevegan", "vegetarien", "mangerbio", "cuisinevegetale"],
        "ig": ["marque bio", "alimentation végétale", "produits vegan"],
        "maps": ["magasin bio", "épicerie vrac", "restaurant végétarien"],
        "ads": ["produits bio", "vegan"],
        "naf": [],     # le bio n'a pas de code d'activité à lui
    },
    "traiteur": {
        "label": "Traiteur", "group": G_FOOD,
        "hashtags": ["traiteur", "traiteurevenementiel", "traiteurmariage", "cocktaildinatoire", "chefadomicile"],
        "ig": ["traiteur", "traiteur événementiel", "chef à domicile"],
        "maps": ["traiteur", "chef à domicile", "traiteur mariage"],
        "ads": ["traiteur", "plateaux repas"],
        "naf": ["56.21Z"],
    },

    # ───────── Maison & quotidien ─────────
    "lifestyle": {
        "label": "Lifestyle", "group": G_MAISON,
        "hashtags": ["lifestylefrance", "parisienne", "viequotidienne", "slowlifefrance"],
        "ig": ["concept store", "marque lifestyle"],
        "maps": ["concept store", "boutique cadeaux"],
        "ads": ["lifestyle", "idée cadeau"],
        "naf": ["47.78C", "47.19B"],
    },
    "maison": {
        "label": "Maison & déco", "group": G_MAISON,
        "hashtags": ["decomaison", "decorationinterieure", "homedecorfrance", "decoaddict"],
        "ig": ["décoration intérieure", "linge de maison", "bougies parfumées"],
        "maps": ["magasin de décoration", "boutique de décoration", "magasin de linge de maison"],
        "ads": ["décoration intérieure", "linge de maison"],
        "naf": ["47.59B", "47.51Z"],
    },
    "mobilier": {
        "label": "Mobilier", "group": G_MAISON,
        "hashtags": ["mobilierdesign", "meublevintage", "meublesurmesure", "amenagementinterieur", "architectedinterieur"],
        "ig": ["marque de mobilier", "meubles design", "canapés"],
        "maps": ["magasin de meubles", "ébéniste", "magasin de literie"],
        "ads": ["canapé", "meubles design"],
        "naf": ["47.59A", "31.09B"],
    },
    "jardin": {
        "label": "Jardin & plantes", "group": G_MAISON,
        "hashtags": ["jardinage", "plantesvertes", "potager", "monjardin", "plantaddict", "fleuriste"],
        "ig": ["jardinerie", "plantes d'intérieur", "fleuriste"],
        "maps": ["jardinerie", "fleuriste", "pépinière", "paysagiste"],
        "ads": ["plantes d'intérieur", "jardinage"],
        "naf": ["47.76Z", "81.30Z"],
    },
    "bricolage": {
        "label": "Bricolage & rénovation", "group": G_MAISON,
        "hashtags": ["bricolage", "renovation", "renovationmaison", "travauxmaison", "diymaison", "avantapres"],
        "ig": ["outillage", "rénovation maison", "peinture décorative"],
        "maps": ["magasin de bricolage", "entreprise de rénovation", "cuisiniste", "magasin de peinture"],
        "ads": ["outillage", "rénovation"],
        "naf": ["47.52A", "47.52B"],
    },
    "cuisine": {
        "label": "Cuisine & arts de la table", "group": G_MAISON,
        "hashtags": ["artdelatable", "vaisselle", "ceramique", "jolietable", "ustensilesdecuisine"],
        "ig": ["arts de la table", "ustensiles de cuisine", "vaisselle artisanale"],
        "maps": ["magasin d'arts de la table", "magasin d'ustensiles de cuisine", "coutellerie"],
        "ads": ["vaisselle", "ustensiles de cuisine"],
        "naf": ["47.59B", "23.41Z"],
    },
    "electromenager": {
        "label": "Électroménager", "group": G_MAISON,
        "hashtags": ["electromenager", "petitelectromenager", "robotdecuisine", "airfryer", "cuisineequipee"],
        "ig": ["électroménager", "petit électroménager", "robot de cuisine"],
        "maps": ["magasin d'électroménager", "réparation électroménager"],
        "ads": ["électroménager", "aspirateur"],
        "naf": ["47.54Z", "27.51Z"],
    },

    # ───────── Famille & animaux ─────────
    "famille": {
        "label": "Famille & enfants", "group": G_FAMILLE,
        "hashtags": ["mamanblogueuse", "viedemaman", "modeenfant", "parentalite", "viedefamille"],
        "ig": ["marque enfant", "vêtements enfant", "activités en famille"],
        "maps": ["magasin de vêtements pour enfants", "magasin pour enfants"],
        "ads": ["vêtements enfant", "cadeau enfant"],
        "naf": ["47.71Z"],
    },
    "bebe": {
        "label": "Bébé & puériculture", "group": G_FAMILLE,
        "hashtags": ["bebe", "jeunemaman", "futuremaman", "grossesse", "puericulture", "listedenaissance"],
        "ig": ["puériculture", "marque bébé", "vêtements bébé"],
        "maps": ["magasin de puériculture", "boutique bébé"],
        "ads": ["puériculture", "vêtements bébé"],
        "naf": [],     # la puériculture n'a pas de code d'activité à elle
    },
    "jouets": {
        "label": "Jouets & jeux", "group": G_FAMILLE,
        "hashtags": ["jouets", "jouetsenbois", "jeuxdesociete", "montessori", "ideecadeauenfant"],
        "ig": ["jouets en bois", "jeux de société", "marque de jouets"],
        "maps": ["magasin de jouets", "boutique de jeux de société"],
        "ads": ["jouets", "jeux de société"],
        "naf": ["47.65Z", "32.40Z"],
    },
    "animaux": {
        "label": "Animaux", "group": G_FAMILLE,
        "hashtags": ["chienfrance", "chatfrance", "dogloversfrance", "animauxdecompagnie"],
        "ig": ["accessoires pour chien", "marque animaux"],
        "maps": ["animalerie", "toiletteur"],
        "ads": ["croquettes", "accessoires chien"],
        "naf": ["47.76Z", "10.92Z"],
    },

    # ───────── Sport & loisirs ─────────
    "sport": {
        "label": "Sport", "group": G_LOISIRS,
        "hashtags": ["sportfrance", "runningfrance", "courseapied", "sportive", "motivationsport"],
        "ig": ["marque de sport", "vêtements de sport", "équipement sportif"],
        "maps": ["magasin de sport", "club de sport", "complexe sportif"],
        "ads": ["vêtements de sport", "équipement de sport"],
        "naf": ["47.64Z", "32.30Z"],
    },
    "fitness": {
        "label": "Fitness & coaching", "group": G_LOISIRS,
        "hashtags": ["fitnessfrance", "musculationfrance", "coachsportif", "fitgirlfrance", "crossfitfrance"],
        "ig": ["salle de sport", "coach sportif", "vêtements de fitness"],
        "maps": ["salle de sport", "coach sportif", "salle de crossfit"],
        "ads": ["coaching sportif", "programme fitness"],
        "naf": ["93.13Z"],
    },
    "outdoor": {
        "label": "Outdoor & rando", "group": G_LOISIRS,
        "hashtags": ["randonnee", "randonneefrance", "trailfrance", "montagne", "bivouac", "outdoorfrance"],
        "ig": ["équipement de randonnée", "marque outdoor", "matériel de camping"],
        "maps": ["magasin de randonnée", "magasin de camping", "salle d'escalade"],
        "ads": ["randonnée", "équipement outdoor"],
        "naf": ["47.64Z", "32.30Z"],
    },
    "velo": {
        "label": "Vélo", "group": G_LOISIRS,
        "hashtags": ["cyclisme", "velotaf", "vtt", "gravel", "veloelectrique"],
        "ig": ["marque de vélos", "vélo électrique", "accessoires vélo"],
        "maps": ["magasin de vélos", "réparateur de vélos", "location de vélos"],
        "ads": ["vélo électrique", "accessoires vélo"],
        "naf": ["30.92Z", "47.64Z"],
    },
    "glisse": {
        "label": "Sports de glisse", "group": G_LOISIRS,
        "hashtags": ["surffrance", "skifrance", "snowboard", "kitesurf", "skatefrance"],
        "ig": ["surf shop", "marque de ski", "skate shop"],
        "maps": ["surf shop", "magasin de ski", "école de surf", "skate shop"],
        "ads": ["surf", "ski"],
        "naf": ["47.64Z", "77.21Z"],
    },
    "jeuxvideo": {
        "label": "Jeux vidéo", "group": G_LOISIRS,
        "hashtags": ["gamingfrance", "setupgaming", "jeuxvideo", "gameuse", "streamerfr"],
        "ig": ["accessoires gaming", "studio de jeux vidéo", "boutique jeux vidéo"],
        "maps": ["magasin de jeux vidéo", "salle de réalité virtuelle", "salle d'arcade"],
        "ads": ["gaming", "jeux vidéo"],
        "naf": ["58.21Z"],
    },
    "livres": {
        "label": "Livres & culture", "group": G_LOISIRS,
        "hashtags": ["bookstagramfrance", "livrestagram", "lecture", "livreaddict", "booktokfrance"],
        "ig": ["maison d'édition", "librairie indépendante", "box littéraire"],
        "maps": ["librairie", "maison d'édition", "théâtre"],
        "ads": ["livre", "roman"],
        "naf": ["47.61Z", "58.11Z"],
    },
    "musique": {
        "label": "Musique", "group": G_LOISIRS,
        "hashtags": ["musiquefrancaise", "musicien", "guitariste", "chanteuse", "homestudio", "beatmaker"],
        "ig": ["instruments de musique", "label de musique", "école de musique"],
        "maps": ["magasin d'instruments de musique", "école de musique", "studio d'enregistrement", "salle de concert"],
        "ads": ["instruments de musique", "cours de guitare"],
        "naf": ["59.20Z", "32.20Z"],
    },
    "photo": {
        "label": "Photo & vidéo", "group": G_LOISIRS,
        "hashtags": ["photographefrance", "photographie", "shootingphoto", "videaste", "photographeparis"],
        "ig": ["photographe", "matériel photo", "studio photo"],
        "maps": ["photographe", "studio photo", "magasin de photo"],
        "ads": ["shooting photo", "appareil photo"],
        "naf": ["74.20Z"],
    },
    "loisirscreatifs": {
        "label": "Loisirs créatifs", "group": G_LOISIRS,
        "hashtags": ["loisirscreatifs", "diyfrance", "coutureaddict", "tricotaddict", "broderie", "scrapbooking"],
        "ig": ["loisirs créatifs", "mercerie", "kit créatif"],
        "maps": ["magasin de loisirs créatifs", "mercerie", "magasin de laine", "atelier de poterie"],
        "ads": ["loisirs créatifs", "kit créatif"],
        "naf": ["47.51Z"],
    },

    # ───────── Voyage & sorties ─────────
    "voyage": {
        "label": "Voyage", "group": G_VOYAGE,
        "hashtags": ["voyagefrance", "blogvoyage", "voyageuse", "roadtripfrance"],
        "ig": ["agence de voyage", "voyages sur mesure", "bagages"],
        "maps": ["agence de voyage", "voyagiste"],
        "ads": ["séjour", "week-end"],
        "naf": ["79.11Z", "79.12Z"],
    },
    "hotels": {
        "label": "Hôtels & hébergements", "group": G_VOYAGE,
        "hashtags": ["hoteldecharme", "boutiquehotel", "chambredhotes", "gite", "logementinsolite", "weekendenamoureux"],
        "ig": ["hôtel de charme", "boutique hôtel", "gîte"],
        "maps": ["hôtel de charme", "chambre d'hôtes", "gîte", "camping"],
        "ads": ["hôtel", "nuit insolite"],
        "naf": ["55.10Z", "55.20Z", "55.30Z"],
    },
    "evenementiel": {
        "label": "Événementiel", "group": G_VOYAGE,
        "hashtags": ["evenementiel", "agenceevenementielle", "evenementdentreprise", "decorationevenementielle", "teambuilding"],
        "ig": ["agence événementielle", "location de salle", "décoration événementielle"],
        "maps": ["agence événementielle", "salle de réception", "location de matériel événementiel"],
        "ads": ["organisation d'événements", "team building"],
        "naf": ["82.30Z", "93.29Z"],
    },
    "mariage": {
        "label": "Mariage", "group": G_VOYAGE,
        "hashtags": ["mariage", "futuremariee", "robedemariee", "mariagechampetre", "weddingplanner", "photographemariage"],
        "ig": ["robes de mariée", "wedding planner", "faire-part mariage"],
        "maps": ["boutique de robes de mariée", "wedding planner", "lieu de réception mariage"],
        "ads": ["robe de mariée", "alliances"],
        "naf": [],     # les métiers du mariage sont éparpillés dans le registre
    },

    # ───────── Tech & services ─────────
    "tech": {
        "label": "Tech", "group": G_SERVICES,
        "hashtags": ["techfrance", "hightechfrance", "objetsconnectes", "smartphone", "domotique"],
        "ig": ["accessoires high-tech", "marque tech"],
        "maps": ["magasin informatique", "magasin high-tech"],
        "ads": ["accessoires téléphone", "objets connectés"],
        "naf": ["47.41Z", "47.42Z", "47.43Z"],
    },
    "applications": {
        "label": "Applications & logiciels", "group": G_SERVICES,
        "hashtags": ["frenchtech", "startupfrance", "applicationmobile", "saas", "nocode"],
        "ig": ["application mobile", "startup", "logiciel en ligne"],
        "maps": ["éditeur de logiciels", "agence web", "startup"],
        "ads": ["application mobile", "essai gratuit"],
        "naf": ["58.29C", "62.01Z"],
    },
    "ecommerce": {
        "label": "E-commerce", "group": G_SERVICES,
        "hashtags": ["boutiqueenligne", "ecommercefrance", "eshop", "shoppingenligne", "marquefrancaise"],
        "ig": ["boutique en ligne", "e-shop", "marque en ligne"],
        "maps": ["boutique en ligne", "site de vente en ligne"],
        "ads": ["boutique en ligne", "livraison offerte"],
        "naf": ["47.91A", "47.91B"],
    },
    "immobilier": {
        "label": "Immobilier", "group": G_SERVICES,
        "hashtags": ["immobilier", "agentimmobilier", "investissementimmobilier", "achatimmobilier", "immobilierdeluxe"],
        "ig": ["agence immobilière", "promoteur immobilier", "immobilier de prestige"],
        "maps": ["agence immobilière", "promoteur immobilier", "home staging"],
        "ads": ["achat appartement", "estimation immobilière"],
        "naf": ["68.31Z", "41.10A"],
    },
    "auto": {
        "label": "Automobile & moto", "group": G_SERVICES,
        "hashtags": ["automobile", "passionauto", "voituredecollection", "motarde", "motofrance", "detailing"],
        "ig": ["concessionnaire automobile", "accessoires moto", "detailing auto"],
        "maps": ["concessionnaire automobile", "concessionnaire moto", "garage automobile"],
        "ads": ["voiture d'occasion", "équipement moto"],
        "naf": ["45.11Z", "45.40Z", "45.32Z"],
    },
    "finance": {
        "label": "Finance & assurance", "group": G_SERVICES,
        "hashtags": ["financespersonnelles", "educationfinanciere", "epargne", "investissement", "bourse", "gestiondebudget"],
        "ig": ["néobanque", "assurance en ligne", "application de budget"],
        "maps": ["courtier en assurance", "conseiller en gestion de patrimoine", "courtier en crédit immobilier"],
        "ads": ["assurance", "épargne"],
        "naf": ["66.22Z", "64.19Z", "66.19B"],
        "avertissement": AVERT_FINANCE,
    },
    "formation": {
        "label": "Formation & éducation", "group": G_SERVICES,
        "hashtags": ["formationenligne", "formationprofessionnelle", "reconversionprofessionnelle", "soutienscolaire", "vieetudiante"],
        "ig": ["formation en ligne", "organisme de formation", "soutien scolaire"],
        "maps": ["organisme de formation", "soutien scolaire", "école de langues", "auto-école"],
        "ads": ["formation en ligne", "cours d'anglais"],
        "naf": ["85.59A", "85.59B"],
    },
    "emploi": {
        "label": "Emploi & RH", "group": G_SERVICES,
        "hashtags": ["recrutement", "marqueemployeur", "rechercheemploi", "ressourceshumaines", "carriere"],
        "ig": ["cabinet de recrutement", "agence d'intérim", "marque employeur"],
        "maps": ["cabinet de recrutement", "agence d'intérim"],
        "ads": ["offres d'emploi", "recrutement"],
        "naf": ["78.10Z", "78.20Z"],
    },
    "b2b": {
        "label": "Services B2B", "group": G_SERVICES,
        "hashtags": ["entrepreneuriat", "entrepreneurfrancais", "freelancefrance", "marketingdigital", "tpepme"],
        "ig": ["agence de communication", "expert-comptable", "cabinet de conseil"],
        "maps": ["agence de communication", "expert-comptable", "cabinet de conseil", "espace de coworking"],
        "ads": ["logiciel de facturation", "expert-comptable en ligne"],
        "naf": ["70.22Z", "73.11Z", "69.20Z"],
    },

    # ───────── Engagé & local ─────────
    "ecologie": {
        "label": "Écologie & zéro déchet", "group": G_ENGAGE,
        "hashtags": ["zerodechet", "ecoresponsable", "ecologie", "consommationresponsable", "vrac"],
        "ig": ["marque écoresponsable", "zéro déchet", "cosmétiques solides"],
        "maps": ["boutique zéro déchet", "épicerie vrac", "ressourcerie"],
        "ads": ["zéro déchet", "écoresponsable"],
        "naf": [],     # l'écoresponsabilité n'est pas une activité du registre
    },
    "associations": {
        "label": "Associations & causes", "group": G_ENGAGE,
        "hashtags": ["association", "benevolat", "solidarite", "engagement", "ong"],
        "ig": ["association", "fondation", "ONG"],
        "maps": ["association caritative", "fondation", "association de protection animale"],
        "ads": ["faire un don", "association"],
        "naf": [],     # le registre ne cherche que des sociétés commerciales : les associations n'y sont pas
    },
    "artisans": {
        "label": "Artisanat & made in France", "group": G_ENGAGE,
        "hashtags": ["artisanatfrancais", "artisanat", "faitmain", "madeinfrance", "savoirfaire", "createurfrancais"],
        "ig": ["artisan créateur", "fabrication française", "atelier artisanal"],
        "maps": ["atelier d'artisan", "céramiste", "savonnerie artisanale", "boutique de créateurs"],
        "ads": ["fabrication française", "fait main"],
        "naf": [],     # l'artisanat regroupe trop de métiers différents pour un code d'activité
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

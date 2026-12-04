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
signaux    → mots ou expressions qui, dans une bio ou une description, signalent un bon prospect
             de ce domaine (« argent 925 », « fait main »…) ; complètent les signaux communs de keywords.py
negatifs   → mots qui écartent un compte dans ce domaine, avant tout appel payant (« rachat d'or »…) ;
             complètent les exclusions communes de keywords.py
Dans signaux et negatifs, « a|b|c » regroupe des variantes : « a » est le libellé retenu.
Les listes hashtags, ig, maps et ads tournent : keywords.order_keywords les classe par rendement.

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

AVERT_ENFANTS = f"Secteur sensible : l’image des enfants sur les réseaux est encadrée (loi du 19 octobre 2020), et la publicité pour les laits infantiles est interdite. {_CADRE}"
AVERT_ANIMAUX = f"Secteur encadré : la vente d’animaux en ligne est réglementée et {_LOI_INFLUENCE} interdit de promouvoir les animaux non domestiques. {_CADRE}"
AVERT_JEUX = f"Public jeune : {_LOI_INFLUENCE} interdit de promouvoir les jeux d’argent auprès des mineurs ; vérifie l’âge de l’audience du créateur. {_CADRE}"
AVERT_FORMATION = f"Secteur encadré : le démarchage pour le CPF est interdit, et {_LOI_INFLUENCE} encadre la promotion de certaines formations et conseils. {_CADRE}"
AVERT_ECOLOGIE = f"Attention aux allégations environnementales : « neutre en carbone », « écologique »… sont encadrées par la loi Climat et résilience. {_CADRE}"

DOMAINS = {
    # ───────── Mode & accessoires ─────────
    "mode": {
        "label": "Mode", "group": G_MODE,
        "hashtags": ["modefrancaise", "modefemme", "lookdujour", "tenuedujour", "ootdfrance", "blogueusemode",
                     "styleparisien", "createurfrancais", "marquefrancaise", "modeethique", "slowfashionfrance", "inspirationmode"],
        "ig": ["marque de vêtements", "prêt-à-porter français", "marque mode", "créatrice de mode", "marque de vêtements éthique"],
        "maps": ["boutique de vêtements", "créateur de mode", "concept store", "boutique de prêt-à-porter", "atelier de couture"],
        "ads": ["prêt-à-porter", "vêtements femme", "robe femme", "nouvelle collection"],
        "naf": ["47.71Z", "14.13Z"],
        "signaux": ["petites séries", "slow fashion", "collection capsule", "pièces uniques", "matières naturelles",
                    "coton bio", "upcycling", "look du jour|looks du jour|ootd", "conseils mode", "styliste",
                    "grande taille|grandes tailles|curvy"],
        # « nouvel arrivage » n'élimine pas : les boutiques multimarques locales sont des commerces prospectables
        "negatifs": ["dupe|dupes", "replica|réplique|répliques", "contrefaçon|contrefaçons", "prix usine"],
    },
    "modehomme": {
        "label": "Mode homme", "group": G_MODE,
        "hashtags": ["modehomme", "stylehomme", "lookhomme", "tenuehomme", "modemasculine", "stylemasculin",
                     "elegancemasculine", "blogueurmode", "modehommefrance", "menswearfrance"],
        "ig": ["marque de vêtements homme", "prêt-à-porter homme", "mode masculine", "chemises homme", "marque homme française"],
        "maps": ["boutique de vêtements pour homme", "tailleur sur mesure", "magasin de costumes", "chemiserie", "boutique homme"],
        "ads": ["vêtements homme", "costume homme", "chemise homme", "pull homme"],
        "naf": ["47.71Z", "14.13Z"],
        "signaux": ["sur mesure", "savoir-faire", "chemiserie", "tailleur", "style masculin", "conseils style",
                    "denim brut|selvedge", "laine mérinos", "vestiaire masculin"],
        "negatifs": ["dupe|dupes", "replica|réplique|répliques", "contrefaçon|contrefaçons"],
    },
    "chaussures": {
        "label": "Chaussures & sneakers", "group": G_MODE,
        "hashtags": ["sneakersfrance", "sneakersaddict", "chaussuresfemme", "chaussureshomme", "shoesaddict", "chaussuresaddict",
                     "baskets", "sneakersfr", "escarpins", "bottines", "chaussuresfrancaises"],
        "ig": ["marque de chaussures", "sneakers françaises", "chausseur", "baskets made in france", "chaussures artisanales"],
        "maps": ["magasin de chaussures", "boutique de sneakers", "chausseur", "cordonnier", "bottier"],
        "ads": ["chaussures femme", "sneakers", "baskets", "bottines"],
        "naf": ["47.72A", "15.20Z"],
        "signaux": ["cuir tanné|tannerie", "cousu main|cousu goodyear|cousu blake", "fabrication artisanale", "sneakers vegan|baskets vegan",
                    "semelle|semelles", "confort", "drop|drops", "ressemelage", "bottier"],
        "negatifs": ["resell|reseller|resellers|revente", "legit check", "reps|replica|réplique|répliques", "dupe|dupes"],
    },
    "maroquinerie": {
        "label": "Maroquinerie & sacs", "group": G_MODE,
        "hashtags": ["maroquineriefrancaise", "sacamain", "sacencuir", "maroquinerieartisanale", "sacaddict", "maroquinerie",
                     "sacfemme", "cuirfrancais", "petitemaroquinerie", "sacmadeinfrance", "artisancuir"],
        "ig": ["maroquinerie française", "marque de sacs", "sacs en cuir", "maroquinerie artisanale", "sacs vegan"],
        "maps": ["maroquinerie", "boutique de sacs", "atelier de maroquinerie", "artisan maroquinier"],
        "ads": ["sac à main", "maroquinerie", "sac en cuir", "portefeuille"],
        "naf": ["47.72B", "15.12Z"],
        "signaux": ["cuir pleine fleur", "cousu main", "tannerie française", "cuir végétal|cuir vegan", "atelier",
                    "fabrication artisanale", "petites séries", "personnalisable|gravure|initiales", "maroquinier|maroquinière"],
        "negatifs": ["replica|réplique|répliques", "dupe|dupes", "inspiration luxe"],
    },
    "lingerie": {
        "label": "Lingerie & maillots", "group": G_MODE,
        "hashtags": ["lingeriefrancaise", "lingeriefine", "lingerieaddict", "maillotdebain", "bodypositivefrance", "lingeriefemme",
                     "lingeriemadeinfrance", "soutiengorge", "maillotdebainfemme", "lingeriegrandetaille", "bodypositive"],
        "ig": ["marque de lingerie", "lingerie française", "maillots de bain", "lingerie grande taille", "maillots de bain made in france"],
        "maps": ["boutique de lingerie", "magasin de maillots de bain", "corsetterie", "boutique de lingerie grande taille"],
        "ads": ["lingerie", "maillot de bain", "soutien-gorge", "culotte menstruelle"],
        "naf": ["14.14Z"],
        "signaux": ["toutes les morphologies|toutes morphologies", "grande taille|grandes tailles", "bonnets", "culotte menstruelle|culottes menstruelles",
                    "dentelle de calais|dentelle", "body positive|bodypositive", "inclusive|inclusif", "confort", "corsetière|corsetterie"],
        "negatifs": ["sex shop|sexshop", "sextoy|sextoys|sex toy|sex toys", "love shop|loveshop"],
    },
    "lunettes": {
        "label": "Lunettes & optique", "group": G_MODE,
        "hashtags": ["lunettesdesoleil", "lunettesdevue", "lunettes", "lunettesaddict", "opticien", "lunetier",
                     "lunettesfrancaises", "montureslunettes", "opticienne", "lunettesmadeinfrance"],
        "ig": ["marque de lunettes", "lunettes de soleil", "opticien créateur", "lunettes made in france"],
        "maps": ["opticien", "magasin de lunettes de soleil", "opticien indépendant", "lunetier"],
        "ads": ["lunettes de soleil", "lunettes de vue", "montures", "lunettes polarisées"],
        "naf": ["47.78A", "32.50B"],
        "signaux": ["lunetier|lunetière", "jura|fabriqué dans le jura", "acétate", "monture|montures", "verres polarisés|polarisées",
                    "opticien indépendant|opticienne indépendante", "essayage virtuel|essayage à domicile", "protection uv"],
        "negatifs": ["replica|réplique|répliques", "dupe|dupes", "contrefaçon|contrefaçons"],
    },
    "bijoux": {
        "label": "Bijoux", "group": G_MODE,
        "hashtags": ["bijouxfrancais", "bijouxcreateur", "bijouxfantaisie", "bijouxfaitmain", "bijouxaddict", "bijouxfemme",
                     "bijouxor", "bijouxargent", "bijouxpersonnalises", "createuredebijoux", "joaillerie", "bijouxmadeinfrance"],
        "ig": ["bijoux créateur", "marque de bijoux", "joaillerie", "bijoux fait main", "bijoux en argent"],
        "maps": ["bijouterie", "bijouterie créateur", "joaillier", "atelier de bijoux", "bijouterie fantaisie"],
        "ads": ["bijoux", "collier femme", "bague", "boucles d'oreilles"],
        "naf": ["47.77Z", "32.12Z", "32.13Z"],
        "signaux": ["fait main|faits main", "argent 925|argent massif", "plaqué or", "or 18 carats|or 18k|or 750", "vermeil",
                    "acier inoxydable|acier inox", "pierres naturelles|pierres fines|pierres semi-précieuses", "or recyclé|argent recyclé",
                    "personnalisable|personnalisé|personnalisés|gravure", "laiton doré", "créatrice de bijoux|créateur de bijoux", "pièces uniques"],
        "negatifs": ["rachat d'or|rachat or|achat d'or|achat or", "lingot|lingots", "bijoux en gros|lot de bijoux",
                     "replica|réplique|répliques", "dupe|dupes"],
    },
    "montres": {
        "label": "Montres", "group": G_MODE,
        "hashtags": ["montres", "horlogerie", "montrehomme", "montrefemme", "passionhorlogerie", "horlogeriefrancaise",
                     "montrefrancaise", "montreautomatique", "montrevintage", "horloger"],
        "ig": ["marque de montres", "horlogerie française", "montres homme", "montres femme", "montres automatiques"],
        "maps": ["horlogerie", "magasin de montres", "horloger", "réparation de montres"],
        "ads": ["montre homme", "montre femme", "montre automatique"],
        "naf": ["26.52Z", "47.77Z"],
        "signaux": ["mouvement automatique|automatique", "assemblée en france|assemblé en france|assemblées en france",
                    "horlogerie française", "verre saphir|saphir", "bracelet cuir|bracelets", "besançon", "microbrand|micro-marque", "étanche"],
        "negatifs": ["replica|réplique|répliques", "rachat de montres|rachat cash|achat cash", "achat vente", "dupe|dupes"],
    },
    "secondemain": {
        "label": "Seconde main & vintage", "group": G_MODE,
        "hashtags": ["secondemain", "vintagefrance", "friperie", "modevintage", "upcycling", "fripes", "friperieenligne",
                     "modecirculaire", "depotvente", "modedurable", "chineuse"],
        "ig": ["friperie en ligne", "boutique vintage", "mode de seconde main", "upcycling mode", "dépôt-vente en ligne"],
        "maps": ["friperie", "dépôt-vente", "boutique vintage", "ressourcerie", "friperie solidaire"],
        "ads": ["seconde main", "vêtements vintage", "friperie", "upcycling"],
        "naf": ["47.79Z"],
        "signaux": ["pièces uniques", "sélection vintage", "chiné|chinées|pièces chinées", "upcycling|upcyclé|upcyclée",
                    "seconde vie", "mode circulaire", "dépôt-vente|depot vente", "années 90|90s|y2k", "retouches|réparation"],
        "negatifs": ["vide dressing|videdressing", "balle de fripes|balles de fripes", "fripes en gros", "lot de vêtements"],
    },
    "luxe": {
        "label": "Luxe", "group": G_MODE,
        "hashtags": ["luxe", "modeluxe", "hautecouture", "sacdeluxe", "luxefrancais", "luxeparis", "hautejoaillerie",
                     "savoirfairefrancais", "maisonfrancaise", "luxuryfrance"],
        "ig": ["maison de luxe", "prêt-à-porter de luxe", "marque haut de gamme", "maroquinerie de luxe", "joaillerie de luxe"],
        "maps": ["boutique de luxe", "maison de couture", "haute joaillerie", "boutique haut de gamme"],
        "ads": ["luxe", "haute couture", "sac de luxe", "haute joaillerie"],
        "naf": [],     # le luxe n'est pas une activité du registre
        "signaux": ["savoir-faire", "maison fondée", "sur mesure", "haute couture", "pièces uniques", "atelier parisien|ateliers parisiens",
                    "ateliers français", "artisans d'art", "entreprise du patrimoine vivant|epv", "cousu main"],
        "negatifs": ["replica|réplique|répliques", "dupe|dupes", "1:1", "inspiration luxe"],
    },

    # ───────── Beauté & bien-être ─────────
    "beaute": {
        "label": "Beauté", "group": G_BEAUTE,
        "hashtags": ["beautefrancaise", "routinebeaute", "maquillagefrance", "skincarefrance", "blogueusebeaute", "cosmetiquesnaturels",
                     "soinvisage", "routinesoin", "cosmetiquebio", "makeupfrance", "crueltyfree", "cosmetiquefrancaise"],
        "ig": ["cosmétiques naturels", "marque de soins", "marque maquillage", "cosmétiques bio", "marque skincare française"],
        "maps": ["boutique cosmétiques", "institut de beauté", "magasin de maquillage", "boutique de cosmétiques naturels"],
        "ads": ["cosmétiques", "soin visage", "sérum visage", "maquillage"],
        "naf": ["47.75Z", "20.42Z", "96.02B"],
        "signaux": ["cosmétiques naturels|cosmétique naturelle", "cosmétique bio|cosmétiques bio", "vegan", "cruelty free|cruelty-free",
                    "clean beauty", "slow cosmétique", "formulé en france|formulés en france", "ingrédients naturels",
                    "peau sensible|peaux sensibles", "cosmétique solide|cosmétiques solides", "nouveau soin|nouveaux soins",
                    "routine|routines"],
        "negatifs": ["blanchiment de la peau|dépigmentant|dépigmentation|hydroquinone", "dupe|dupes", "contrefaçon|contrefaçons"],
    },
    "parfums": {
        "label": "Parfums", "group": G_BEAUTE,
        "hashtags": ["parfumaddict", "parfumdeniche", "parfumfemme", "parfumhomme", "parfumerie", "parfumeriedeniche",
                     "parfumfrancais", "eaudeparfum", "parfumeur", "grasse", "parfumsdeniche"],
        "ig": ["maison de parfum", "parfumerie de niche", "marque de parfum", "bougies parfumées", "parfumeur créateur"],
        "maps": ["parfumerie", "parfumerie de niche", "créateur de parfum", "atelier de parfum"],
        "ads": ["parfum femme", "eau de parfum", "parfum homme", "coffret parfum"],
        "naf": ["47.75Z", "20.42Z"],
        "signaux": ["parfum de niche|parfumerie de niche|parfums de niche", "eau de parfum|extrait de parfum", "grasse|fabriqué à grasse",
                    "parfumeur|parfumeuse|nez", "atelier parfum|création de parfum", "rechargeable|recharge", "coffret découverte|échantillons",
                    "ingrédients naturels"],
        "negatifs": ["inspiré de|inspirés de|inspirée de|inspirées de", "équivalence|équivalences", "parfums génériques|parfum générique",
                     "decant|decants", "dupe|dupes", "contrefaçon|contrefaçons"],
    },
    "coiffure": {
        "label": "Coiffure & cheveux", "group": G_BEAUTE,
        "hashtags": ["coiffure", "coiffeuse", "cheveuxboucles", "routinecheveux", "soincheveux", "balayage", "coiffeur",
                     "cheveuxnaturels", "methodecurly", "coloriste", "barbier", "salondecoiffure"],
        "ig": ["salon de coiffure", "soins capillaires", "marque capillaire", "barbier", "coloriste"],
        "maps": ["salon de coiffure", "barbier", "coiffeur coloriste", "salon de coiffure afro", "coiffeur à domicile"],
        "ads": ["soin cheveux", "shampoing", "masque cheveux", "sérum cheveux"],
        "naf": ["96.02A"],
        "signaux": ["coloriste|coloration végétale", "cheveux bouclés|boucles|curly", "cheveux naturels|cheveux crépus",
                    "sans sulfate|sans sulfates|sans silicone", "soins naturels", "méthode curly", "planity|réservation en ligne",
                    "shampoing solide"],
        "negatifs": ["perruques en gros", "mèches en gros", "location de fauteuil"],
    },
    "ongles": {
        "label": "Ongles & esthétique", "group": G_BEAUTE,
        "hashtags": ["onglesengel", "nailartfrance", "prothesisteongulaire", "manucure", "estheticienne", "extensiondecils",
                     "ongles", "semipermanent", "nailart", "vernissemipermanent", "institutdebeaute"],
        "ig": ["prothésiste ongulaire", "marque de vernis", "esthéticienne", "nail art", "extension de cils"],
        "maps": ["onglerie", "bar à ongles", "esthéticienne", "extension de cils", "institut de beauté"],
        "ads": ["vernis semi-permanent", "kit manucure", "vernis à ongles", "press on nails"],
        "naf": ["96.02B"],
        "avertissement": AVERT_ESTHETIQUE,
        "signaux": ["nail art", "semi-permanent|semi permanent", "capsules américaines", "prothésiste ongulaire",
                    "vernis vegan|vernis 10-free|vernis 12-free", "sur rendez-vous|sur rdv", "rehaussement de cils"],
        "negatifs": ["hyaluron pen", "microneedling", "épilation laser|épilation définitive", "lipolaser"],
    },
    "bienetre": {
        "label": "Bien-être", "group": G_BEAUTE,
        "hashtags": ["bienetre", "naturopathie", "developpementpersonnel", "sophrologie", "prendresoindesoi", "aromatherapie",
                     "huilesessentielles", "naturopathe", "momentpoursoi", "routinebienetre"],
        "ig": ["marque bien-être", "huiles essentielles", "boutique bien-être", "naturopathe", "bougies naturelles"],
        "maps": ["boutique bien-être", "naturopathe", "sophrologue", "magasin d'huiles essentielles", "réflexologue"],
        "ads": ["bien-être", "huiles essentielles", "aromathérapie", "gestion du stress"],
        "naf": ["96.04Z"],
        "signaux": ["naturopathe", "sophrologue|sophrologie", "aromathérapie|huiles essentielles", "rituel|rituels", "atelier|ateliers",
                    "sommeil", "gestion du stress", "réflexologie|réflexologue", "prendre soin de soi|self-care|selfcare"],
        "negatifs": ["voyance|voyant|voyante", "médium", "guérison|guérir", "désenvoûtement", "retour affectif", "marabout"],
    },
    "yoga": {
        "label": "Yoga & méditation", "group": G_BEAUTE,
        "hashtags": ["yogafrance", "profdeyoga", "yogaparis", "pilatesfrance", "meditationguidee", "yogaenligne", "yogalyon",
                     "meditation", "pilates", "yogini", "yogaaddict", "coursdeyoga"],
        "ig": ["studio de yoga", "tapis de yoga", "vêtements de yoga", "prof de yoga", "cours de yoga en ligne"],
        "maps": ["studio de yoga", "cours de pilates", "centre de méditation", "studio de pilates"],
        "ads": ["cours de yoga", "tapis de yoga", "yoga en ligne", "pilates"],
        "naf": ["85.51Z"],
        "signaux": ["prof de yoga|professeure de yoga|professeur de yoga", "retraite yoga|retraites yoga|retraite|retraites",
                    "cours en ligne", "vinyasa|hatha|yin yoga|ashtanga", "méditation guidée",
                    "tapis écoresponsable|tapis en liège", "yoga prénatal", "ateliers"],
        "negatifs": ["guérison|guérir", "voyance", "secte"],
    },
    "nutrition": {
        "label": "Nutrition & compléments", "group": G_BEAUTE,
        "hashtags": ["reequilibragealimentaire", "mangersain", "complementsalimentaires", "nutritionsportive", "dieteticienne",
                     "nutritionniste", "alimentationsaine", "mangerequilibre", "recettehealthy", "microbiote"],
        "ig": ["compléments alimentaires", "nutrition sportive", "marque healthy", "protéines végétales", "diététicienne"],
        "maps": ["magasin de nutrition sportive", "boutique de compléments alimentaires", "diététicien", "nutritionniste"],
        "ads": ["compléments alimentaires", "protéines", "vitamines", "collagène"],
        "naf": ["10.86Z", "10.89Z"],
        "avertissement": AVERT_COMPLEMENTS,
        "signaux": ["laboratoire français", "sans additifs|sans additif", "vegan", "protéines végétales",
                    "diététicienne|diététicien|nutritionniste", "rééquilibrage alimentaire", "testé en laboratoire|analyses",
                    "bio"],
        "negatifs": ["perte de poids garantie", "maigrir vite", "brûle-graisse|brûle graisse|fat burner", "coupe-faim",
                     "minceur rapide|détox minceur", "herbalife", "stéroïdes|anabolisant|anabolisants|sarms", "dopage"],
    },
    "spa": {
        "label": "Spa & massages", "group": G_BEAUTE,
        "hashtags": ["spa", "massagebienetre", "momentdetente", "hammam", "weekenddetente", "spaparis", "massage",
                     "thalasso", "soinducorps", "detente"],
        "ig": ["spa", "salon de massage", "thalasso", "institut spa", "spa de luxe"],
        "maps": ["spa", "salon de massage", "hammam", "thalassothérapie", "institut de massage"],
        "ads": ["massage", "journée spa", "carte cadeau spa", "soin du corps"],
        "naf": ["96.04Z"],
        "signaux": ["soins du corps|soin du corps", "carte cadeau|bon cadeau|coffret cadeau",
                    "rituel|rituels", "privatisation", "jacuzzi|sauna", "produits naturels"],
        "negatifs": ["massage tantrique", "massage érotique|érotique", "naturiste", "happy ending"],
    },

    # ───────── Santé & médical ─────────
    "pharmacie": {
        "label": "Pharmacie & parapharmacie", "group": G_SANTE,
        "hashtags": ["parapharmacie", "pharmacie", "pharmacienne", "pharmacien", "dermocosmetique", "conseilsante",
                     "conseilpharmacie", "soinpeau", "routinepeau", "peausensible"],
        "ig": ["parapharmacie", "pharmacie", "dermocosmétique", "pharmacie en ligne", "parapharmacie en ligne"],
        "maps": ["pharmacie", "parapharmacie", "grande pharmacie", "pharmacie et parapharmacie"],
        "ads": ["parapharmacie", "dermocosmétique", "crème solaire", "soins bébé"],
        "naf": ["47.73Z"],
        "avertissement": AVERT_PHARMACIE,
        "signaux": ["parapharmacie", "dermocosmétique|dermo-cosmétique", "conseil pharmacien|conseils pharmacie",
                    "click and collect|click & collect", "peau sensible|peaux sensibles"],
        "negatifs": ["viagra|cialis", "testostérone", "médicaments en ligne|vente de médicaments"],
    },
    "dentaire": {
        "label": "Dentaire", "group": G_SANTE,
        "hashtags": ["dentiste", "chirurgiendentiste", "orthodontie", "orthodontiste", "hygienedentaire", "santedentaire",
                     "sourire", "cabinetdentaire", "brosseadents", "aligneurs"],
        "ig": ["cabinet dentaire", "orthodontie", "hygiène bucco-dentaire", "brosse à dents", "dentifrice naturel"],
        "maps": ["dentiste", "orthodontiste", "centre dentaire", "cabinet dentaire"],
        "ads": ["brosse à dents électrique", "aligneurs dentaires", "dentifrice", "fil dentaire"],
        "naf": ["86.23Z"],
        "avertissement": AVERT_SANTE,
        "signaux": ["hygiène bucco-dentaire", "prévention", "brosse à dents|brosses à dents", "dentifrice naturel|dentifrice solide",
                    "aligneurs|gouttières", "fil dentaire", "bambou"],
        "negatifs": ["turquie|istanbul", "tourisme dentaire", "facettes dentaires|hollywood smile"],
    },
    "audition": {
        "label": "Audition", "group": G_SANTE,
        "hashtags": ["audition", "audioprothesiste", "appareilauditif", "santeauditive", "malentendant", "protectionauditive",
                     "acouphenes", "surdite", "aidesauditives", "bouchonsdoreilles"],
        "ig": ["audioprothésiste", "appareils auditifs", "protection auditive", "bouchons d'oreilles", "centre auditif"],
        "maps": ["audioprothésiste", "centre auditif", "magasin d'appareils auditifs"],
        "ads": ["appareil auditif", "bilan auditif", "bouchons d'oreilles", "protection auditive"],
        "naf": ["47.74Z"],
        "avertissement": AVERT_DISPOSITIFS,
        "signaux": ["protection auditive", "bouchons d'oreilles|bouchons sur mesure", "bilan auditif", "100% santé",
                    "rechargeable|appareils rechargeables", "acouphènes", "audioprothésiste", "prévention"],
        "negatifs": ["guérir les acouphènes|guérison", "miracle"],
    },
    "kine": {
        "label": "Kiné & ostéo", "group": G_SANTE,
        "hashtags": ["kinesitherapie", "kine", "kinesitherapeute", "osteopathie", "osteopathe", "kinedusport", "reeducation",
                     "maldedos", "posture", "etirements"],
        "ig": ["cabinet de kinésithérapie", "ostéopathe", "kiné du sport", "préparateur physique", "matériel de rééducation"],
        "maps": ["kinésithérapeute", "ostéopathe", "chiropracteur", "centre de rééducation"],
        "ads": ["ostéopathe", "mal de dos", "rééducation", "posture"],
        "naf": ["86.90E"],
        "avertissement": AVERT_SOIGNANTS,
        "signaux": ["kiné du sport|kinésithérapeute du sport", "rééducation", "prévention", "posture", "étirements", "mobilité",
                    "préparation physique|préparateur physique", "ergonomie"],
        "negatifs": ["guérison|guérir", "miracle", "magnétiseur|magnétiseuse|magnétisme"],
    },
    "cliniques": {
        "label": "Cliniques & cabinets médicaux", "group": G_SANTE,
        "hashtags": ["sante", "medecine", "medecin", "infirmiere", "preventionsante", "centredesante", "teleconsultation",
                     "prevention", "depistage", "santepublique"],
        "ig": ["clinique", "centre médical", "cabinet médical", "centre de santé", "téléconsultation"],
        "maps": ["clinique", "centre médical", "cabinet médical", "centre de santé", "maison de santé"],
        "ads": ["centre médical", "téléconsultation", "bilan de santé", "dépistage"],
        "naf": ["86.10Z", "86.21Z", "86.22C"],
        "avertissement": AVERT_SANTE,
        "signaux": ["téléconsultation", "prévention", "centre de santé|maison de santé", "dépistage",
                    "prise de rendez-vous|doctolib", "éducation à la santé", "vaccination"],
        "negatifs": ["greffe de cheveux|greffe capillaire", "liposuccion", "rhinoplastie", "augmentation mammaire", "bbl",
                     "turquie|istanbul"],
    },
    "materielmedical": {
        "label": "Matériel médical", "group": G_SANTE,
        "hashtags": ["materielmedical", "maintienadomicile", "orthopedie", "handicap", "autonomie", "aidant", "aidantfamilial",
                     "fauteuilroulant", "handicapmoteur", "seniors"],
        "ig": ["matériel médical", "orthopédie", "maintien à domicile", "aides techniques", "fauteuil roulant"],
        "maps": ["magasin de matériel médical", "orthopédiste", "location de matériel médical", "orthopédiste orthésiste"],
        "ads": ["matériel médical", "orthèse", "fauteuil roulant", "aide à la mobilité"],
        "naf": ["47.74Z", "32.50A"],
        "avertissement": AVERT_DISPOSITIFS,
        "signaux": ["maintien à domicile", "autonomie", "aides techniques|aide technique", "orthèse|orthèses",
                    "fauteuil roulant|fauteuils roulants", "livraison à domicile", "mobilité réduite|handicap", "seniors", "aidants|aidant"],
        "negatifs": ["guérison|guérir", "miracle"],
    },
    "santementale": {
        "label": "Santé mentale & psy", "group": G_SANTE,
        "hashtags": ["santementale", "psychologie", "psychologue", "anxiete", "therapie", "burnout", "bienetrementale",
                     "psychotherapie", "gestiondustress", "chargementale"],
        "ig": ["psychologue", "thérapie en ligne", "cabinet de psychologie", "application de méditation", "santé mentale"],
        "maps": ["psychologue", "psychothérapeute", "centre de psychologie", "cabinet de psychothérapie"],
        "ads": ["thérapie en ligne", "psychologue en ligne", "gestion du stress", "méditation"],
        "naf": ["86.90F"],
        "avertissement": AVERT_SOIGNANTS,
        "signaux": ["psychologue clinicienne|psychologue clinicien|psychologue", "tcc|thérapie cognitive", "thérapie en ligne",
                    "gestion du stress", "prévention", "podcast", "charge mentale", "bien-être mental"],
        "negatifs": ["voyance|voyant|voyante", "médium", "guérison|guérir", "retour affectif", "marabout"],
    },

    # ───────── Alimentation & restauration ─────────
    "food": {
        "label": "Food", "group": G_FOOD,
        "hashtags": ["foodfrance", "recettefacile", "foodparis", "cuisinemaison", "foodiefrance", "faitmaison", "recetterapide",
                     "gourmandise", "cuisinefrancaise", "bonnebouffe"],
        "ig": ["marque alimentaire", "produits gourmands", "snacking", "biscuiterie", "marque de sauces"],
        "maps": ["magasin d'alimentation", "producteur local", "fromagerie", "magasin de producteurs", "biscuiterie"],
        "ads": ["livraison repas", "box repas", "produits gourmands", "snacking sain"],
        "naf": ["10.89Z", "47.29Z"],
        "signaux": ["fait maison", "produits locaux|local", "artisanal|artisanale", "recette|recettes", "sans gluten", "circuit court",
                    "producteur|producteurs|productrice", "sans additifs|sans additif", "box|abonnement", "nouvelle recette",
                    "dégustation|dégustations", "coffret|coffrets|coffret cadeau"],
        # une simple présence sur Uber Eats ou Deliveroo n'élimine pas : ce sont des commerces locaux prospectables
        "negatifs": ["dark kitchen|ghost kitchen", "devenir franchisé|réseau de franchise|master franchise"],
    },
    "restaurants": {
        "label": "Restaurants", "group": G_FOOD,
        "hashtags": ["restaurantparis", "bonnesadresses", "bonneadresse", "brunchparis", "restaurantlyon", "restaurantbordeaux",
                     "restaurantmarseille", "restaurantlille", "bistronomie", "gastronomiefrancaise"],
        "ig": ["restaurant", "brunch", "bistrot", "restaurant bistronomique", "pizzeria"],
        "maps": ["restaurant", "brunch", "bistrot", "restaurant gastronomique", "pizzeria"],
        "ads": ["restaurant", "brunch", "réservation restaurant"],
        "naf": ["56.10A", "56.10C"],
        "signaux": ["réservation|réservations|réserver", "brunch", "terrasse", "fait maison", "produits frais", "chef|cheffe",
                    "privatisation", "nouvelle carte", "bistronomie|bistronomique", "produits de saison", "click and collect"],
        "negatifs": ["dark kitchen|ghost kitchen", "devenir franchisé|réseau de franchise|master franchise"],
    },
    "boulangerie": {
        "label": "Boulangerie & pâtisserie", "group": G_FOOD,
        "hashtags": ["patisseriefrancaise", "patisserie", "boulangerie", "cakedesign", "patissiere", "viennoiserie", "boulanger",
                     "painaulevain", "artisanboulanger", "patisseriemaison", "patissier", "gateaupersonnalise"],
        "ig": ["pâtisserie", "boulangerie artisanale", "cake design", "pâtissier", "gâteaux sur mesure"],
        "maps": ["boulangerie", "pâtisserie", "cake designer", "boulangerie bio"],
        "ads": ["pâtisserie", "gâteau sur mesure", "gâteau d'anniversaire", "galette des rois"],
        "naf": ["10.71C", "10.71D", "47.24Z"],
        "signaux": ["artisan boulanger|artisan pâtissier", "levain|pain au levain", "fait maison", "sur commande",
                    "gâteau personnalisé|gâteaux personnalisés", "meilleur ouvrier de france|mof", "viennoiseries|viennoiserie",
                    "farine bio|farines locales", "pâtisserie artisanale", "cake design"],
        "negatifs": ["terminal de cuisson", "devenir franchisé|réseau de franchise|master franchise"],
    },
    "epicerie": {
        "label": "Épicerie fine", "group": G_FOOD,
        "hashtags": ["epiceriefine", "produitsduterroir", "produitslocaux", "gastronomie", "chocolatartisanal", "artisanchocolatier",
                     "terroirfrancais", "coffretgourmand", "epicerie", "consommerlocal"],
        "ig": ["épicerie fine", "produits du terroir", "chocolatier", "coffrets gourmands", "épicerie en ligne"],
        "maps": ["épicerie fine", "chocolatier", "confiserie", "fromagerie"],
        "ads": ["épicerie fine", "coffret gourmand", "chocolat artisanal", "produits du terroir"],
        "naf": ["47.29Z", "10.82Z"],
        "signaux": ["produits du terroir", "coffret|coffrets|coffrets cadeaux", "producteurs locaux|producteurs", "artisanal|artisanale",
                    "aop|igp|label rouge", "chocolat artisanal|bean to bar", "fait main"],
        "negatifs": ["cash and carry", "centrale d'achat|centrale d'achats", "import alimentaire"],
    },
    "cafe": {
        "label": "Café & thé", "group": G_FOOD,
        "hashtags": ["cafedespecialite", "coffeeshopparis", "coffeeshoplyon", "pausecafe", "salondethe", "theaddict", "torrefacteur",
                     "cafeartisanal", "baristafrance", "cafeengrains"],
        "ig": ["torréfacteur", "coffee shop", "maison de thé", "café de spécialité", "thé bio"],
        "maps": ["torréfacteur", "coffee shop", "salon de thé", "boutique de thé", "brûlerie"],
        "ads": ["café en grains", "thé bio", "café de spécialité", "abonnement café"],
        "naf": ["10.83Z"],
        "signaux": ["torréfaction artisanale|torréfié|torréfiés|torréfacteur", "café de spécialité|cafés de spécialité", "en grains|grains",
                    "thé bio|thés bio", "dégustation", "abonnement", "barista", "origine|origines|single origin"],
        "negatifs": ["distributeurs automatiques|distribution automatique", "cbd"],
    },
    "vins": {
        "label": "Vins & spiritueux", "group": G_FOOD,
        "hashtags": ["vinfrancais", "vinnature", "oenologie", "sommelier", "degustationvin", "champagne", "vigneron", "vignoble",
                     "vinbio", "caviste", "oenotourisme", "vindefrance"],
        "ig": ["domaine viticole", "caviste", "maison de champagne", "vigneron", "brasserie artisanale"],
        "maps": ["caviste", "domaine viticole", "bar à vin", "brasserie artisanale", "cave à vin"],
        "ads": ["vin", "champagne", "vin bio", "coffret vin"],
        "naf": ["11.02B", "47.25Z", "01.21Z"],
        "avertissement": AVERT_ALCOOL,
        "signaux": ["vin nature|vins nature|vin naturel", "biodynamie|biodynamique", "domaine familial", "vigneron|vigneronne|vignerons",
                    "dégustation|dégustations", "bio", "cuvée|cuvées", "œnotourisme|visite de cave|visites de cave", "vente directe"],
        # loi Evin : pas d'association à la fête
        "negatifs": ["happy hour", "open bar", "beer pong", "shots"],
    },
    "bio": {
        "label": "Bio & végétal", "group": G_FOOD,
        "hashtags": ["veganfrance", "recettevegan", "vegetarien", "vegetalien", "mangerbio", "cuisinevegetale", "alimentationbio",
                     "recettevegetarienne", "produitsbio", "vegan", "consommerbio"],
        "ig": ["marque bio", "alimentation végétale", "produits vegan", "épicerie vrac", "cuisine végétale"],
        "maps": ["magasin bio", "épicerie vrac", "restaurant végétarien", "restaurant vegan"],
        "ads": ["produits bio", "vegan", "alimentation bio", "recettes végétariennes"],
        "naf": [],     # le bio n'a pas de code d'activité à lui
        "signaux": ["zéro déchet", "vrac", "circuit court|local", "sans gluten", "de saison", "producteurs", "anti-gaspi|antigaspi",
                    "fait maison"],
        "negatifs": ["détox miracle", "guérison|guérir", "jeûne thérapeutique"],
    },
    "traiteur": {
        "label": "Traiteur", "group": G_FOOD,
        "hashtags": ["traiteur", "traiteurevenementiel", "traiteurmariage", "traiteurparis", "cocktaildinatoire", "aperodinatoire",
                     "chefadomicile", "buffet", "boxapero", "plateauxrepas"],
        "ig": ["traiteur", "traiteur événementiel", "chef à domicile", "traiteur mariage", "box apéro"],
        "maps": ["traiteur", "chef à domicile", "traiteur mariage", "traiteur événementiel"],
        "ads": ["traiteur", "plateaux repas", "cocktail dînatoire", "chef à domicile"],
        "naf": ["56.21Z"],
        "signaux": ["cocktail dînatoire", "sur devis", "fait maison", "produits frais", "produits locaux", "chef à domicile",
                    "box apéro|planches apéro", "brunch"],
        "negatifs": ["restauration collective", "cantine scolaire", "restauration d'entreprise"],
    },

    # ───────── Maison & quotidien ─────────
    "lifestyle": {
        "label": "Lifestyle", "group": G_MAISON,
        "hashtags": ["lifestylefrance", "parisienne", "viequotidienne", "slowlifefrance", "slowliving", "blogueuselifestyle",
                     "artdevivre", "ideecadeau", "conceptstore", "jolieschoses", "petitsbonheurs"],
        "ig": ["concept store", "marque lifestyle", "boutique cadeaux", "idées cadeaux", "boutique de créateurs"],
        "maps": ["concept store", "boutique cadeaux", "boutique de créateurs"],
        "ads": ["lifestyle", "idée cadeau", "cadeau original", "coffret cadeau"],
        "naf": ["47.78C", "47.19B"],
        "signaux": ["concept store", "idées cadeaux|idée cadeau", "créateurs français|créateurs locaux", "art de vivre", "jolies choses",
                    "slow living|slow life", "box", "papeterie"],
        "negatifs": ["produits viraux|produit viral", "gadget|gadgets"],
    },
    "maison": {
        "label": "Maison & déco", "group": G_MAISON,
        "hashtags": ["decomaison", "decorationinterieure", "homedecorfrance", "decoaddict", "deco", "decoration", "inspirationdeco",
                     "interieurdeco", "decointerieur", "bougieartisanale", "lingedemaison"],
        "ig": ["décoration intérieure", "linge de maison", "bougies parfumées", "marque déco", "objets déco"],
        "maps": ["magasin de décoration", "boutique de décoration", "magasin de linge de maison", "décorateur d'intérieur"],
        "ads": ["décoration intérieure", "linge de maison", "bougie parfumée", "déco"],
        "naf": ["47.59B", "47.51Z"],
        "signaux": ["bougie artisanale|bougies artisanales|cire végétale", "linge de maison", "fait main", "lin lavé",
                    "céramique", "objets chinés|chiné|chinés", "home tour", "avant après|avant/après",
                    "showroom", "petites séries|pièces uniques", "matières naturelles"],
        "negatifs": ["produits viraux|produit viral", "import chine|importé de chine"],
    },
    "mobilier": {
        "label": "Mobilier", "group": G_MAISON,
        "hashtags": ["mobilierdesign", "meublevintage", "meublesurmesure", "amenagementinterieur", "architectedinterieur", "meubles",
                     "ebeniste", "designfrancais", "mobiliervintage", "meublerelooke", "mobilierfrancais"],
        "ig": ["marque de mobilier", "meubles design", "canapés", "mobilier made in france", "meubles vintage"],
        "maps": ["magasin de meubles", "ébéniste", "magasin de literie", "magasin de meubles vintage", "tapissier"],
        "ads": ["canapé", "meubles design", "meubles en bois", "matelas"],
        "naf": ["47.59A", "31.09B"],
        "signaux": ["sur mesure", "ébéniste|ébénisterie", "bois massif", "atelier", "upcycling", "meubles chinés|vintage",
                    "design français", "fait main", "showroom"],
        "negatifs": ["débarras|débarrassage", "vide maison", "rachat de meubles"],
    },
    "jardin": {
        "label": "Jardin & plantes", "group": G_MAISON,
        "hashtags": ["jardinage", "plantesvertes", "potager", "monjardin", "plantaddict", "fleuriste", "jardin", "plantesdinterieur",
                     "permaculture", "jardinpotager", "fleurs", "potagerbio"],
        "ig": ["jardinerie", "plantes d'intérieur", "fleuriste", "pépinière", "graines bio"],
        "maps": ["jardinerie", "fleuriste", "pépinière", "paysagiste", "magasin de plantes"],
        "ads": ["plantes d'intérieur", "jardinage", "potager", "livraison de fleurs"],
        "naf": ["47.76Z", "81.30Z"],
        "signaux": ["pépinière|pépiniériste", "fleurs de saison|fleurs françaises", "potager", "permaculture",
                    "graines|semences", "bio", "local", "livraison de fleurs"],
        "negatifs": ["élagage", "abattage", "déneigement"],
    },
    "bricolage": {
        "label": "Bricolage & rénovation", "group": G_MAISON,
        "hashtags": ["bricolage", "renovation", "renovationmaison", "renovationappartement", "travauxmaison", "diymaison",
                     "avantapres", "relookingmeuble", "maisonarenover", "bricoleuse"],
        "ig": ["outillage", "rénovation maison", "peinture décorative", "papier peint", "quincaillerie"],
        "maps": ["magasin de bricolage", "entreprise de rénovation", "cuisiniste", "magasin de peinture", "quincaillerie"],
        "ads": ["outillage", "rénovation", "peinture murale", "papier peint"],
        "naf": ["47.52A", "47.52B"],
        "signaux": ["avant après|avant/après", "diy|do it yourself", "tuto|tutos|tutoriel", "relooking", "home tour"],
        "negatifs": ["sous-traitance", "marchés publics", "gros œuvre"],
    },
    "cuisine": {
        "label": "Cuisine & arts de la table", "group": G_MAISON,
        "hashtags": ["artdelatable", "vaisselle", "ceramique", "ceramiqueartisanale", "jolietable", "decorationdetable", "tabledefete",
                     "ustensilesdecuisine", "vaisselleartisanale", "coutellerie"],
        "ig": ["arts de la table", "ustensiles de cuisine", "vaisselle artisanale", "céramiste", "coutellerie française"],
        "maps": ["magasin d'arts de la table", "magasin d'ustensiles de cuisine", "coutellerie", "céramiste"],
        "ads": ["vaisselle", "ustensiles de cuisine", "couteaux de cuisine", "céramique"],
        "naf": ["47.59B", "23.41Z"],
        "signaux": ["fait main", "céramique artisanale|céramiste", "art de la table|arts de la table", "pièces uniques",
                    "atelier", "coutellerie|thiers", "grès|faïence"],
        "negatifs": ["matériel chr|équipement chr", "réservé aux professionnels"],
    },
    "electromenager": {
        "label": "Électroménager", "group": G_MAISON,
        "hashtags": ["electromenager", "petitelectromenager", "robotdecuisine", "airfryer", "recetteairfryer", "thermomix",
                     "recettethermomix", "cookeo", "robotpatissier", "cuisineequipee"],
        "ig": ["électroménager", "petit électroménager", "robot de cuisine", "airfryer"],
        "maps": ["magasin d'électroménager", "réparation électroménager", "magasin de petit électroménager"],
        "ads": ["électroménager", "aspirateur", "robot cuiseur", "airfryer"],
        "naf": ["47.54Z", "27.51Z"],
        "signaux": ["garantie", "réparable|réparabilité", "recettes|recette", "démonstration|démo", "économies d'énergie", "sav"],
        # « pièces détachées disponibles » est un bon signe (réparabilité) : seuls les vendeurs de pièces sont écartés
        "negatifs": ["vente de pièces détachées|magasin de pièces détachées|spécialiste des pièces détachées",
                     "électroménager professionnel"],
    },

    # ───────── Famille & animaux ─────────
    "famille": {
        "label": "Famille & enfants", "group": G_FAMILLE,
        "avertissement": AVERT_ENFANTS,
        "hashtags": ["mamanblogueuse", "viedemaman", "viedefamille", "parentalite", "modeenfant", "mamande2", "mamande3",
                     "papapoule", "famillenombreuse", "educationbienveillante", "activitesenfants"],
        "ig": ["marque enfant", "vêtements enfant", "activités en famille", "mode enfant", "accessoires enfant"],
        "maps": ["magasin de vêtements pour enfants", "magasin pour enfants", "parc de jeux couvert"],
        "ads": ["vêtements enfant", "cadeau enfant", "activités enfants"],
        "naf": ["47.71Z"],
        "signaux": ["maman de|mère de", "papa de|père de", "famille nombreuse", "parentalité", "montessori", "coton bio",
                    "éducation positive|éducation bienveillante", "fratrie", "vêtements enfant|vêtements enfants"],
        "negatifs": ["assistante maternelle", "garde d'enfants"],
    },
    "bebe": {
        "label": "Bébé & puériculture", "group": G_FAMILLE,
        "avertissement": AVERT_ENFANTS,
        "hashtags": ["bebe", "jeunemaman", "futuremaman", "grossesse", "puericulture", "listedenaissance", "naissance",
                     "portagebebe", "allaitement", "couchelavables", "chambrebebe"],
        "ig": ["puériculture", "marque bébé", "vêtements bébé", "couches lavables", "portage bébé"],
        "maps": ["magasin de puériculture", "boutique bébé", "boutique de naissance"],
        "ads": ["puériculture", "vêtements bébé", "liste de naissance", "porte-bébé"],
        "naf": [],     # la puériculture n'a pas de code d'activité à elle
        "signaux": ["liste de naissance", "puériculture", "coton bio", "portage|porte-bébé", "allaitement", "couches lavables",
                    "montessori", "future maman|jeune maman"],
        # la publicité pour les préparations pour nourrissons est interdite
        "negatifs": ["lait infantile|lait 1er âge|préparation pour nourrissons|préparations pour nourrissons", "assistante maternelle"],
    },
    "jouets": {
        "label": "Jouets & jeux", "group": G_FAMILLE,
        "avertissement": AVERT_ENFANTS,
        "hashtags": ["jouets", "jouetsenbois", "jouetseducatifs", "jeuxdesociete", "jeudesociete", "jeuxenfants", "montessori",
                     "activitemontessori", "ideecadeauenfant", "jouetsmadeinfrance"],
        "ig": ["jouets en bois", "jeux de société", "marque de jouets", "jouets éducatifs", "éditeur de jeux"],
        "maps": ["magasin de jouets", "boutique de jeux de société", "bar à jeux", "ludothèque"],
        "ads": ["jouets", "jeux de société", "jouets en bois", "cadeau enfant"],
        "naf": ["47.65Z", "32.40Z"],
        "signaux": ["jouets en bois|jouet en bois", "montessori", "écoresponsable|éco-responsable", "jeux de société|jeu de société",
                    "éveil", "fait main", "éducatif|éducatifs", "éditeur de jeux|maison d'édition de jeux"],
        "negatifs": ["lot de jouets|jouets en gros", "fidget|fidgets"],
    },
    "animaux": {
        "label": "Animaux", "group": G_FAMILLE,
        "avertissement": AVERT_ANIMAUX,
        "hashtags": ["chienfrance", "chatfrance", "dogloversfrance", "animauxdecompagnie", "monchien", "monchat", "chiot",
                     "chaton", "educationcanine", "toilettage"],
        "ig": ["accessoires pour chien", "marque animaux", "croquettes naturelles", "éducateur canin", "toilettage"],
        "maps": ["animalerie", "toiletteur", "éducateur canin", "pension pour chiens"],
        "ads": ["croquettes", "accessoires chien", "jouets chien", "arbre à chat"],
        "naf": ["47.76Z", "10.92Z"],
        "signaux": ["croquettes naturelles|alimentation naturelle", "toilettage|toiletteuse|toiletteur",
                    "éducateur canin|éducatrice canine", "comportementaliste", "sans céréales", "adoption|adopté|adoptée"],
        # vente d'animaux et animaux non domestiques : hors cible (et interdits en promotion pour les seconds)
        # « élevage » seul écartait aussi les marques de croquettes « viande d'élevage français »
        "negatifs": ["chiots à vendre|chatons à vendre|chiots disponibles|chatons disponibles", "portée disponible",
                     "élevage canin|élevage félin|élevage familial|éleveur canin|éleveuse canine", "animaux exotiques|nac exotiques"],
    },

    # ───────── Sport & loisirs ─────────
    "sport": {
        "label": "Sport", "group": G_LOISIRS,
        "hashtags": ["sportfrance", "runningfrance", "courseapied", "sportive", "sportif", "motivationsport", "sportaddict",
                     "marathon", "sportsante", "triathlon"],
        "ig": ["marque de sport", "vêtements de sport", "équipement sportif", "marque running", "textile technique"],
        "maps": ["magasin de sport", "club de sport", "complexe sportif", "magasin de running"],
        "ads": ["vêtements de sport", "équipement de sport", "chaussures de running", "legging sport"],
        "naf": ["47.64Z", "32.30Z"],
        "signaux": ["textile technique", "recyclé|recyclés", "club", "coach|coachs", "performance", "marque engagée",
                    "running|trail", "testé par des athlètes|testés par des athlètes|testé par nos athlètes", "réparable|garantie à vie"],
        "negatifs": ["revente de billets", "dopage", "stéroïdes|anabolisant|anabolisants"],
    },
    "fitness": {
        "label": "Fitness & coaching", "group": G_LOISIRS,
        "hashtags": ["fitnessfrance", "musculationfrance", "musculation", "coachsportif", "coachingsportif", "fitgirlfrance",
                     "crossfitfrance", "remiseenforme", "sportalamaison", "salledesport", "transformationphysique"],
        "ig": ["salle de sport", "coach sportif", "vêtements de fitness", "studio de fitness", "programme fitness"],
        "maps": ["salle de sport", "coach sportif", "salle de crossfit", "studio de fitness", "salle de boxe"],
        "ads": ["coaching sportif", "programme fitness", "abonnement salle de sport", "musculation"],
        "naf": ["93.13Z"],
        "signaux": ["coach sportif|coach diplômé|coach diplômée", "remise en forme",
                    "cours collectifs", "séance d'essai", "rééquilibrage", "transformation", "coaching en ligne"],
        "negatifs": ["stéroïdes|anabolisant|anabolisants|sarms", "dopage", "perte de poids garantie", "maigrir vite"],
    },
    "outdoor": {
        "label": "Outdoor & rando", "group": G_LOISIRS,
        "hashtags": ["randonnee", "randonneefrance", "trailfrance", "montagne", "bivouac", "outdoorfrance", "escalade",
                     "alpinisme", "trekking", "alpes", "pyrenees"],
        "ig": ["équipement de randonnée", "marque outdoor", "matériel de camping", "vêtements outdoor", "matériel d'escalade"],
        "maps": ["magasin de randonnée", "magasin de camping", "salle d'escalade", "magasin de montagne"],
        "ads": ["randonnée", "équipement outdoor", "sac à dos", "tente"],
        "naf": ["47.64Z", "32.30Z"],
        "signaux": ["bivouac", "durable|réparable",
                    "accompagnateur en montagne|guide de haute montagne", "sac à dos", "recyclé|recyclés"],
        "negatifs": ["armurerie", "armes à feu"],
    },
    "velo": {
        "label": "Vélo", "group": G_LOISIRS,
        "hashtags": ["cyclisme", "cyclismefrance", "velo", "velotaf", "vtt", "vttae", "gravel", "veloelectrique", "cyclotourisme",
                     "bikepacking"],
        "ig": ["marque de vélos", "vélo électrique", "accessoires vélo", "atelier vélo", "vêtements cyclisme"],
        "maps": ["magasin de vélos", "réparateur de vélos", "location de vélos", "atelier vélo"],
        "ads": ["vélo électrique", "accessoires vélo", "vélo cargo", "vélo"],
        "naf": ["30.92Z", "47.64Z"],
        "signaux": ["vélo électrique|vae", "vélotaf", "atelier|réparation", "assemblé en france|assemblés en france", "vélo cargo"],
        "negatifs": ["débridage|kit de débridage"],
    },
    "glisse": {
        "label": "Sports de glisse", "group": G_LOISIRS,
        "hashtags": ["surffrance", "skifrance", "skatefrance", "surf", "ski", "snowboard", "kitesurf", "wingfoil", "bodyboard",
                     "freeride", "hossegor"],
        "ig": ["surf shop", "marque de ski", "skate shop", "école de surf", "shaper"],
        "maps": ["surf shop", "magasin de ski", "école de surf", "skate shop", "location de ski"],
        "ads": ["surf", "ski", "combinaison surf", "snowboard"],
        "naf": ["47.64Z", "77.21Z"],
        "signaux": ["surf shop|skate shop", "école de surf", "shaper|shapeur|planches", "fabrication artisanale", "riders"],
        "negatifs": ["revente de forfaits"],
    },
    "jeuxvideo": {
        "label": "Jeux vidéo", "group": G_LOISIRS,
        "avertissement": AVERT_JEUX,
        "hashtags": ["gamingfrance", "gamerfr", "setupgaming", "jeuxvideo", "jeuvideo", "gameuse", "streamerfr", "twitchfr",
                     "retrogaming", "esportfr"],
        "ig": ["accessoires gaming", "studio de jeux vidéo", "boutique jeux vidéo", "jeu indépendant", "chaise gaming"],
        "maps": ["magasin de jeux vidéo", "salle de réalité virtuelle", "salle d'arcade", "bar gaming"],
        "ads": ["gaming", "jeux vidéo", "accessoires gaming", "casque gaming"],
        "naf": ["58.21Z"],
        "signaux": ["setup", "accessoires gaming", "streamer|streameuse", "twitch", "esport|e-sport",
                    "studio indépendant|jeu indépendant|indé", "kickstarter"],
        "negatifs": ["skins gratuits|free skins", "vbucks gratuits|robux gratuits", "cheat|cheats|triche|hack", "comptes à vendre",
                     "boost|boosting"],
    },
    "livres": {
        "label": "Livres & culture", "group": G_LOISIRS,
        "hashtags": ["bookstagramfrance", "bookstagramfr", "livrestagram", "booktokfrance", "lecture", "livreaddict",
                     "lecturedumoment", "chroniquelitteraire", "bibliophile", "servicepresse", "auteurfrancais"],
        "ig": ["maison d'édition", "librairie indépendante", "box littéraire", "autrice", "éditeur jeunesse"],
        "maps": ["librairie", "maison d'édition", "théâtre", "librairie indépendante", "bouquinerie"],
        "ads": ["livre", "roman", "nouveau roman", "box lecture"],
        "naf": ["47.61Z", "58.11Z"],
        "signaux": ["maison d'édition", "librairie indépendante", "autrice|auteur|auteure", "premier roman", "box littéraire",
                    "service presse|services presse", "parution|nouvelle parution", "chronique|chroniques", "rentrée littéraire", "dédicace|dédicaces"],
        "negatifs": ["pdf gratuit|ebook gratuit|ebooks gratuits", "téléchargement gratuit"],
    },
    "musique": {
        "label": "Musique", "group": G_LOISIRS,
        "hashtags": ["musiquefrancaise", "musicien", "guitariste", "chanteuse", "chanteur", "homestudio", "beatmaker", "musiquelive",
                     "artisteindependant", "pianiste", "rapfrancais", "nouveausingle"],
        "ig": ["instruments de musique", "label de musique", "école de musique", "luthier", "home studio"],
        "maps": ["magasin d'instruments de musique", "école de musique", "studio d'enregistrement", "salle de concert", "luthier"],
        "ads": ["instruments de musique", "cours de guitare", "cours de piano", "concert"],
        "naf": ["59.20Z", "32.20Z"],
        "signaux": ["cours de guitare|cours de piano|cours de musique", "luthier|lutherie", "home studio", "label indépendant",
                    "nouveau single|nouvel album", "école de musique", "concert|concerts", "fait main"],
        "negatifs": ["achat de streams|boost streams", "promo spotify|playlist placement"],
    },
    "photo": {
        "label": "Photo & vidéo", "group": G_LOISIRS,
        "hashtags": ["photographefrance", "photographe", "photographie", "photographeparis", "photographelyon", "shootingphoto",
                     "seancephoto", "photoportrait", "argentique", "videaste"],
        "ig": ["photographe", "matériel photo", "studio photo", "vidéaste", "photographe portrait"],
        "maps": ["photographe", "studio photo", "magasin de photo", "laboratoire photo"],
        "ads": ["shooting photo", "appareil photo", "séance photo", "objectif photo"],
        "naf": ["74.20Z"],
        "signaux": ["studio photo", "shooting|séance photo", "portrait|portraits", "mariage", "argentique",
                    "matériel photo", "vidéaste", "tirages|tirage"],
        "negatifs": ["banque d'images|stock photo", "tfp"],
    },
    "loisirscreatifs": {
        "label": "Loisirs créatifs", "group": G_LOISIRS,
        "hashtags": ["loisirscreatifs", "diyfrance", "coutureaddict", "tricotaddict", "broderie", "scrapbooking", "crochet",
                     "couture", "tricot", "faitmain", "creationfaitmain", "crochetaddict"],
        "ig": ["loisirs créatifs", "mercerie", "kit créatif", "patrons de couture", "laine"],
        "maps": ["magasin de loisirs créatifs", "mercerie", "magasin de laine", "atelier de poterie", "atelier créatif"],
        "ads": ["loisirs créatifs", "kit créatif", "patron de couture", "kit broderie"],
        "naf": ["47.51Z"],
        "signaux": ["fait main", "tuto|tutos|tutoriel", "kit|kits", "atelier|ateliers", "mercerie", "patron de couture|patrons de couture|patron pdf",
                    "créatrice"],
        "negatifs": ["fournitures en gros"],
    },

    # ───────── Voyage & sorties ─────────
    "voyage": {
        "label": "Voyage", "group": G_VOYAGE,
        "hashtags": ["voyagefrance", "voyage", "blogvoyage", "blogueusevoyage", "voyageuse", "voyageur", "roadtripfrance",
                     "explorefrance", "carnetdevoyage", "voyagerautrement"],
        "ig": ["agence de voyage", "voyages sur mesure", "bagages", "conciergerie de voyage"],
        "maps": ["agence de voyage", "voyagiste", "agence de voyage sur mesure"],
        "ads": ["séjour", "week-end", "voyage sur mesure", "circuit"],
        "naf": ["79.11Z", "79.12Z"],
        "signaux": ["voyages sur mesure|voyage sur mesure", "road trip|roadtrip",
                    "slow travel|voyager autrement", "écotourisme", "carnet de voyage", "bagages", "petits groupes"],
        # « visa » seul écartait les agences de voyage qui aident aux formalités
        "negatifs": ["erreur de prix", "demande de visa en ligne|visa express|obtention de visa", "immigration"],
    },
    "hotels": {
        "label": "Hôtels & hébergements", "group": G_VOYAGE,
        "hashtags": ["hoteldecharme", "boutiquehotel", "hotelparis", "chambredhotes", "maisondhotes", "gite", "giteinsolite",
                     "logementinsolite", "cabanedanslesarbres", "weekendenamoureux", "hotelspa"],
        "ig": ["hôtel de charme", "boutique hôtel", "gîte", "chambre d'hôtes", "logement insolite"],
        "maps": ["hôtel de charme", "chambre d'hôtes", "gîte", "camping", "hébergement insolite"],
        "ads": ["hôtel", "nuit insolite", "week-end en amoureux", "séjour spa"],
        "naf": ["55.10Z", "55.20Z", "55.30Z"],
        "signaux": ["chambre d'hôtes|maison d'hôtes|chambres d'hôtes", "gîte|gîtes", "hôtel de charme", "réservation directe|réservez en direct",
                    "spa", "petit-déjeuner|petit déjeuner", "piscine", "insolite|cabane", "séminaire|séminaires"],
        "negatifs": ["conciergerie airbnb", "gestion locative", "investissement locatif"],
    },
    "evenementiel": {
        "label": "Événementiel", "group": G_VOYAGE,
        "hashtags": ["evenementiel", "agenceevenementielle", "evenementdentreprise", "organisationevenement", "decorationevenementielle",
                     "teambuilding", "seminaire", "salledereception", "photobooth", "decorationanniversaire"],
        "ig": ["agence événementielle", "location de salle", "décoration événementielle", "photobooth", "organisation de séminaires"],
        "maps": ["agence événementielle", "salle de réception", "location de matériel événementiel", "location de salle"],
        "ads": ["organisation d'événements", "team building", "location de salle", "séminaire"],
        "naf": ["82.30Z", "93.29Z"],
        "signaux": ["location de salle", "séminaire|séminaires", "team building", "mariage", "sur devis", "photobooth", "privatisation"],
        "negatifs": ["soirée étudiante|soirées étudiantes", "open bar"],
    },
    "mariage": {
        "label": "Mariage", "group": G_VOYAGE,
        "hashtags": ["mariage", "mariagefrance", "futuremariee", "futursmaries", "robedemariee", "mariagechampetre", "mariageboheme",
                     "decorationmariage", "weddingplanner", "photographemariage", "fairepartmariage"],
        "ig": ["robes de mariée", "wedding planner", "faire-part mariage", "fleuriste mariage", "lieu de réception"],
        "maps": ["boutique de robes de mariée", "wedding planner", "lieu de réception mariage", "domaine pour mariage"],
        "ads": ["robe de mariée", "alliances", "faire-part", "wedding planner"],
        "naf": [],     # les métiers du mariage sont éparpillés dans le registre
        "signaux": ["robe de mariée|robes de mariée", "wedding planner", "futurs mariés|futures mariées", "sur mesure", "faire-part",
                    "lieu de réception", "photographe de mariage", "salon du mariage", "fait main"],
        "negatifs": ["agence matrimoniale", "retour affectif", "marabout"],
    },

    # ───────── Tech & services ─────────
    "tech": {
        "label": "Tech", "group": G_SERVICES,
        "hashtags": ["techfrance", "hightech", "hightechfrance", "objetsconnectes", "maisonconnectee", "domotique", "smartphone",
                     "unboxing", "testproduit", "innovation"],
        "ig": ["accessoires high-tech", "marque tech", "objets connectés", "accessoires téléphone", "électronique reconditionnée"],
        "maps": ["magasin informatique", "magasin high-tech", "magasin d'électronique"],
        "ads": ["accessoires téléphone", "objets connectés", "coque téléphone", "écouteurs"],
        "naf": ["47.41Z", "47.42Z", "47.43Z"],
        "signaux": ["reconditionné|reconditionnés", "garantie", "objets connectés", "domotique", "kickstarter", "test|unboxing"],
        "negatifs": ["iptv|abonnement iptv", "déblocage", "comptes netflix", "crack|cracks"],
    },
    "applications": {
        "label": "Applications & logiciels", "group": G_SERVICES,
        "hashtags": ["frenchtech", "startupfrance", "startup", "startupnation", "applicationmobile", "application", "saas", "nocode",
                     "productivite", "innovationfrancaise"],
        "ig": ["application mobile", "startup", "logiciel en ligne", "appli", "saas"],
        "maps": ["éditeur de logiciels", "agence web", "startup", "incubateur"],
        "ads": ["application mobile", "essai gratuit", "télécharger l'application", "logiciel"],
        "naf": ["58.29C", "62.01Z"],
        "signaux": ["essai gratuit", "télécharger|téléchargez", "app store|google play", "startup", "bêta|beta", "french tech", "saas",
                    "nouvelle fonctionnalité|nouvelles fonctionnalités"],
        "negatifs": ["argent facile", "revenus passifs", "iptv", "crack|cracks"],
    },
    "ecommerce": {
        "label": "E-commerce", "group": G_SERVICES,
        "hashtags": ["boutiqueenligne", "ecommercefrance", "eshop", "shoppingenligne", "marquefrancaise", "madeinfrance", "petitemarque",
                     "marqueindependante", "petitecreatrice", "soutenezlespetitscreateurs", "codepromo"],
        "ig": ["boutique en ligne", "e-shop", "marque en ligne", "petite marque française"],
        "maps": ["boutique en ligne", "site de vente en ligne", "showroom"],
        "ads": ["boutique en ligne", "livraison offerte", "code promo", "nouvelle collection"],
        "naf": ["47.91A", "47.91B"],
        "signaux": ["retours gratuits|retour gratuit|retours offerts", "satisfait ou remboursé", "avis clients|trustpilot",
                    "petite marque|marque indépendante", "expédié sous|expédition rapide", "programme de fidélité", "paiement sécurisé"],
        "negatifs": ["formation e-commerce|formation shopify", "coaching e-commerce", "produit gagnant|produits gagnants",
                     "business en ligne", "revenus passifs"],
    },
    "immobilier": {
        "label": "Immobilier", "group": G_SERVICES,
        "hashtags": ["immobilier", "agentimmobilier", "investissementimmobilier", "achatimmobilier", "immobilierdeluxe", "homestaging",
                     "agenceimmobiliere", "immobilierparis", "mandataireimmobilier", "conseillerimmobilier", "primoaccedant"],
        "ig": ["agence immobilière", "promoteur immobilier", "immobilier de prestige", "home staging", "mandataire immobilier"],
        "maps": ["agence immobilière", "promoteur immobilier", "home staging", "agence immobilière de prestige"],
        "ads": ["achat appartement", "estimation immobilière", "programme neuf", "maison à vendre"],
        "naf": ["68.31Z", "41.10A"],
        "signaux": ["home staging", "estimation gratuite|estimation offerte", "programme neuf", "immobilier de prestige",
                    "visite virtuelle|visites virtuelles", "mandataire|conseiller immobilier|conseillère immobilière", "primo-accédants|primo accédant"],
        "negatifs": ["devenir rentier", "formation immobilier|formation immobilière", "revenus passifs", "crowdfunding immobilier"],
    },
    "auto": {
        "label": "Automobile & moto", "group": G_SERVICES,
        "hashtags": ["automobile", "voiture", "passionauto", "voituredecollection", "voitureelectrique", "detailing", "moto",
                     "motofrance", "passionmoto", "motarde", "motard"],
        "ig": ["concessionnaire automobile", "accessoires moto", "detailing auto", "garage automobile", "équipement moto"],
        "maps": ["concessionnaire automobile", "concessionnaire moto", "garage automobile", "centre de detailing", "magasin d'équipement moto"],
        "ads": ["voiture d'occasion", "équipement moto", "voiture électrique", "casque moto"],
        "naf": ["45.11Z", "45.40Z", "45.32Z"],
        "signaux": ["concession|concessionnaire", "véhicules d'occasion", "detailing",
                    "accessoires moto|équipement moto", "électrique|électriques", "essai|essais"],
        "negatifs": ["rachat cash|rachat de véhicules", "suppression fap|défap", "débridage"],
    },
    "finance": {
        "label": "Finance & assurance", "group": G_SERVICES,
        "hashtags": ["financespersonnelles", "educationfinanciere", "epargne", "budget", "gestiondebudget", "budgetfamilial",
                     "investissement", "bourse", "assurance", "patrimoine"],
        "ig": ["néobanque", "assurance en ligne", "application de budget", "courtier en assurance", "éducation financière"],
        "maps": ["courtier en assurance", "conseiller en gestion de patrimoine", "courtier en crédit immobilier", "agence d'assurance"],
        "ads": ["assurance", "épargne", "assurance habitation", "crédit immobilier"],
        "naf": ["66.22Z", "64.19Z", "66.19B"],
        "avertissement": AVERT_FINANCE,
        "signaux": ["agréé amf|amf", "orias", "conseiller en investissements financiers|cif", "courtier|courtière",
                    "néobanque", "éducation financière", "cabinet indépendant"],
        "negatifs": ["rendement garanti|rendements garantis", "liberté financière", "argent facile", "copy trading"],
    },
    "formation": {
        "label": "Formation & éducation", "group": G_SERVICES,
        "avertissement": AVERT_FORMATION,
        "hashtags": ["formationenligne", "formation", "formationprofessionnelle", "reconversionprofessionnelle", "reconversion",
                     "elearning", "coursenligne", "soutienscolaire", "apprendrelanglais", "vieetudiante"],
        "ig": ["formation en ligne", "organisme de formation", "soutien scolaire", "école de langues", "cours en ligne"],
        "maps": ["organisme de formation", "soutien scolaire", "école de langues", "auto-école", "centre de formation"],
        "ads": ["formation en ligne", "cours d'anglais", "soutien scolaire", "code de la route"],
        "naf": ["85.59A", "85.59B"],
        "signaux": ["qualiopi", "certifiante|certification|rncp", "organisme de formation", "e-learning|cours en ligne", "reconversion",
                    "soutien scolaire|cours particuliers", "bilan de compétences", "alternance"],
        "negatifs": ["cpf gratuit|formation cpf gratuite", "argent facile", "revenus passifs", "devenir riche"],
    },
    "emploi": {
        "label": "Emploi & RH", "group": G_SERVICES,
        "hashtags": ["recrutement", "marqueemployeur", "emploi", "offredemploi", "rechercheemploi", "alternance", "carriere",
                     "ressourceshumaines", "entretiendembauche", "conseilcarriere"],
        "ig": ["cabinet de recrutement", "agence d'intérim", "marque employeur", "job board"],
        "maps": ["cabinet de recrutement", "agence d'intérim", "agence de travail temporaire"],
        "ads": ["offres d'emploi", "recrutement", "job étudiant", "alternance"],
        "naf": ["78.10Z", "78.20Z"],
        "signaux": ["marque employeur", "offres d'emploi|offre d'emploi", "intérim|intérimaire|intérimaires",
                    "cdi", "alternance", "qvt|qualité de vie au travail"],
        "negatifs": ["travail à domicile", "argent facile", "complément de revenu|complément de revenus", "gagner de l'argent"],
    },
    "b2b": {
        "label": "Services B2B", "group": G_SERVICES,
        "hashtags": ["entrepreneuriat", "entrepreneurfrancais", "entrepreneur", "entrepreneuse", "freelancefrance", "marketingdigital",
                     "tpepme", "creationdentreprise", "autoentrepreneur", "petiteentreprise", "communicationdigitale"],
        "ig": ["agence de communication", "expert-comptable", "cabinet de conseil", "espace de coworking", "logiciel de facturation"],
        "maps": ["agence de communication", "expert-comptable", "cabinet de conseil", "espace de coworking", "imprimerie"],
        "ads": ["logiciel de facturation", "expert-comptable en ligne", "création d'entreprise", "coworking"],
        "naf": ["70.22Z", "73.11Z", "69.20Z"],
        "signaux": ["tpe|pme", "accompagnement", "coworking", "création d'entreprise", "freelance|freelances", "community manager",
                    "agence de communication"],
        "negatifs": ["argent facile", "revenus passifs", "liberté financière"],
    },

    # ───────── Engagé & local ─────────
    "ecologie": {
        "label": "Écologie & zéro déchet", "group": G_ENGAGE,
        "avertissement": AVERT_ECOLOGIE,
        "hashtags": ["zerodechet", "zerowastefrance", "ecoresponsable", "ecologie", "consommationresponsable", "consommerautrement",
                     "vrac", "reutilisable", "developpementdurable", "upcycling", "recyclage"],
        "ig": ["marque écoresponsable", "zéro déchet", "cosmétiques solides", "produits réutilisables", "mode durable"],
        "maps": ["boutique zéro déchet", "épicerie vrac", "ressourcerie", "recyclerie"],
        "ads": ["zéro déchet", "écoresponsable", "réutilisable", "produits durables"],
        "naf": [],     # l'écoresponsabilité n'est pas une activité du registre
        "signaux": ["zéro déchet", "vrac", "réutilisable|réutilisables", "recyclé|recyclés|recyclée", "upcycling",
                    "économie circulaire", "b corp|bcorp", "1% for the planet", "éco-conçu|écoconçu|écoconçus", "cosmétiques solides",
                    "seconde vie"],
        # allégations interdites ou très encadrées en France
        "negatifs": ["neutre en carbone|neutralité carbone", "crédits carbone|crédit carbone"],
    },
    "associations": {
        "label": "Associations & causes", "group": G_ENGAGE,
        "hashtags": ["association", "associationloi1901", "benevolat", "benevole", "solidarite", "entraide", "humanitaire",
                     "engagement", "ong", "protectionanimale", "causeanimale"],
        "ig": ["association", "fondation", "ONG", "association caritative", "protection animale"],
        "maps": ["association caritative", "fondation", "association de protection animale", "refuge pour animaux"],
        "ads": ["faire un don", "association", "bénévolat", "collecte"],
        "naf": [],     # le registre ne cherche que des sociétés commerciales : les associations n'y sont pas
        "signaux": ["bénévoles|bénévolat", "solidarité|solidaire", "collecte", "reconnue d'utilité publique",
                    "loi 1901", "dons|faire un don", "cagnotte"],
        "negatifs": ["parti politique", "campagne électorale", "élection|élections"],
    },
    "artisans": {
        "label": "Artisanat & made in France", "group": G_ENGAGE,
        "hashtags": ["artisanatfrancais", "artisanat", "artisanfrancais", "artisandart", "faitmain", "faitmainfrance", "madeinfrance",
                     "fabricationfrancaise", "savoirfaire", "createurfrancais", "creatricefrancaise", "ateliercreatif"],
        "ig": ["artisan créateur", "fabrication française", "atelier artisanal", "artisan d'art", "créatrice française"],
        "maps": ["atelier d'artisan", "céramiste", "savonnerie artisanale", "boutique de créateurs", "souffleur de verre"],
        "ads": ["fabrication française", "fait main", "artisanat", "made in france"],
        "naf": [],     # l'artisanat regroupe trop de métiers différents pour un code d'activité
        "signaux": ["fait main|faits main", "atelier", "savoir-faire", "pièces uniques", "artisan d'art|artisane d'art", "petites séries",
                    "sur mesure", "entreprise du patrimoine vivant|epv", "local"],
        "negatifs": ["produits importés", "impression à la demande|print on demand", "sublimation"],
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
    """Paramètres de recherche d'un domaine, connu ou libre, + mots-clés ajoutés à la main.

    Les mots-clés ajoutés à la main sont placés en tête des listes et rappelés dans
    p["manuels"] (par liste) : ils restent prioritaires quand les mots-clés sont classés par rendement."""
    keywords = [k.strip() for k in (keywords or []) if k and k.strip()]
    base = DOMAINS.get(domaine)
    if base:
        p = {k: list(v) if isinstance(v, list) else v for k, v in base.items()}
    else:
        p = {"label": domaine, "hashtags": [], "ig": [], "maps": [], "ads": [], "naf": []}
        keywords = keywords or [domaine]
    p.setdefault("signaux", [])
    p.setdefault("negatifs", [])
    manual = {"hashtags": set(), "ig": set(), "maps": set(), "ads": set()}
    for kw in keywords:
        tag = slugify(kw.lstrip("#"))
        if tag:
            manual["hashtags"].add(tag)
            if tag not in p["hashtags"]:
                p["hashtags"].insert(0, tag)
        if not kw.startswith("#"):
            for key in ("ig", "maps", "ads"):
                manual[key].add(kw)
                if kw not in p[key]:
                    p[key].insert(0, kw)
    p["manuels"] = {key: [v for v in p[key] if v in vals] for key, vals in manual.items()}
    return p

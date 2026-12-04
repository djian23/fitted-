"""Mots-clés de ciblage.

1. Signaux : expressions qui, dans une bio ou une description, signalent un bon prospect
   (« code promo », « collab », « argent 925 »…). find_signals() → colonne `signaux` (+3 points chacun au score).
2. Exclusions : expressions qui écartent un compte AVANT de payer un appel de plus
   (revendeur, agence, média, refus affiché, hors France, mineur…). exclusion_reason() → raison ou None.
3. Liste d'opposition : table `suppressions` (email, domaine, compte Instagram), jamais recontactés.
4. Rendement des mots-clés : table `keyword_runs`. Les mots-clés d'un domaine sont classés par
   nouveaux prospects par appel (30 derniers jours) et chaque recherche reprend à la page suivante.

Les comparaisons se font sans accents, sans majuscules et sur des mots entiers :
« collab » ne trouve pas « collaborateur », « média » ne trouve pas « médiathèque ».
Dans les listes, « a|b|c » regroupe des variantes d'un même mot-clé : « a » est le libellé retenu.
Les fonctions de texte sont pures ; seules celles des parties 3 et 4 lisent ou écrivent en base.
"""
import re
import unicodedata
from datetime import date
from functools import lru_cache

from domains import DOMAINS

MAX_SIGNALS = 6

# ── Normalisation et motifs ───────────────────────────────────────────────────

_SEP = r"[\s\-_'.·/]*"        # « e-shop », « e shop » et « eshop » (hashtag) sont le même mot-clé
_SPLIT = re.compile(r"[\s\-_'.·/]+")


def normalize(text) -> str:
    """Minuscules, sans accents (les émojis et la ponctuation sont gardés)."""
    t = unicodedata.normalize("NFKD", str(text or "")).lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.replace("’", "'").replace("œ", "oe").replace("æ", "ae")


def _pattern(phrase: str) -> str:
    tokens = [t for t in _SPLIT.split(normalize(phrase)) if t]
    return r"(?<![a-z0-9])" + _SEP.join(re.escape(t) for t in tokens) + r"(?![a-z0-9])"


def _rule(entry) -> tuple[str, re.Pattern]:
    """« a|b|c » → (« a », motif) ; (libellé, expression régulière) pour un motif écrit à la main."""
    if isinstance(entry, tuple):
        return entry[0], re.compile(entry[1])
    variants = [v.strip() for v in entry.split("|") if v.strip()]
    return variants[0], re.compile("|".join(f"(?:{_pattern(v)})" for v in variants))


def _rules(entries) -> list[tuple[str, re.Pattern]]:
    return [_rule(e) for e in entries]


def _key(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize(label))


# ── Signaux communs à tous les domaines ───────────────────────────────────────

SIGNAUX_COMMUNS = [
    "code promo|codes promo|code de réduction|code réduction|codepromo",
    "collab|collabs|collaboration|collaborations",
    "partenariat|partenariats",
    "ambassadeur|ambassadrice|ambassadeurs|ambassadrices|programme ambassadeur",
    "made in France|fabriqué en France|fabriqués en France|fabriquée en France|fabrication française|conçu en France",
    "DM pour collab|dm pour collaboration|mp pour collab|dm for collab|dm pour partenariat",
    "contact pro|contact professionnel|demandes pro",
    "media kit|kit média|mediakit",
    "UGC",
]
SIGNAUX_MARQUES = [
    "livraison offerte|livraison gratuite|frais de port offerts",
    "e-shop|boutique en ligne|shop en ligne",
    "nouvelle collection|nouvelles collections|nouveauté|nouveautés|new collection",
    "précommande|précommandes|pré-commande|bientôt disponible",
    "lancement|nouveau lancement",
    "édition limitée|éditions limitées|série limitée",
    "marque française|marque francaise",
    "nous recrutons|on recrute|rejoignez l'équipe|recrutement en cours",
    "Ulule|KissKiss|KissKissBankBank|financement participatif|crowdfunding",
    "paiement en 3x|paiement en 3 fois|paiement en plusieurs fois",
    "influenceurs|influenceuses|programme d'affiliation|affiliation",
    "parrainage|offre de bienvenue",
    ("contact presse", r"(?<![a-z0-9])(?:presse|press|partenariat|partenariats|collab|collabs|influence|marketing)@"),
]
SIGNAUX_CREATEURS = [
    "pour toute collaboration|pour toute demande de collaboration|demandes de collaboration|pour collaborer",
    "booking|bookings",
    "business inquiries|business enquiries|business inquiry",
    "collaboration commerciale|partenariat rémunéré|produit offert|produits offerts",
    "créatrice de contenu|créateur de contenu|créatrice de contenus|créateur de contenus|content creator",
    ("contact en bio", "📩|✉|📧"),
]

# ── Exclusions communes ───────────────────────────────────────────────────────
# (catégorie, cibles, entrées). L'ordre compte : la première trouvée est la raison retenue.
BOTH, BRAND, CREATOR = ("brand", "creator"), ("brand",), ("creator",)

REFUS = "refus affiché"
REFUS_ENTRIES = [
    "pas de collab|pas de collabs|pas de collaboration|pas de collaborations|aucune collab|aucune collaboration",
    "no collab|no collabs|no collaboration|no collaborations|no collabs please",
    "no dm|no dms|pas de dm|pas de mp|pas de dm pro",
    "pas de démarchage|démarchage interdit|non au démarchage",
    "pas de sollicitation|pas de sollicitations|aucune sollicitation",
    "pas de partenariat|pas de partenariats|no partnership|no partnerships",
]
INTERDITS = [   # secteurs dont la promotion par un influenceur est interdite en France
    "chirurgie esthétique|médecine esthétique",
    "botox|injection de botox|injections de botox|injection d'acide hyaluronique|injections d'acide hyaluronique|filler|fillers|lip filler|hyaluron pen",
    "lipofilling|liposuccion|rhinoplastie|augmentation mammaire|bbl",
    "vape|vapes|vapoteuse|vapoteuses|puffs|puff jetable|e-cigarette|e-cigarettes|cigarette électronique|e-liquide|e-liquides",
    "sachets de nicotine|nicotine pouches|snus",
    "chicha|chichas|narguilé|bar à chicha",
    "paris sportifs|pari sportif|parieur|pronostic|pronostics|prono|pronos|betting|bookmaker",
    "casino en ligne|casinos en ligne|machines à sous|machine à sous|jeux de casino",
    "crypto|cryptos|cryptomonnaie|cryptomonnaies|bitcoin|nft|nfts",
    ("trading", r"(?<![a-z0-9])(?:trading|trader|traders|tradeur|tradeuse|forex|options binaires)(?![a-z0-9])(?!\s*cards?)"),
    "onlyfans|mym|contenu adulte|18+|escort girl|escorts|escorting",
]
REVENDEURS = [
    "grossiste|grossistes",
    "dropshipping|dropshippeur|dropshippeuse|drop shipping",
    "revendeur|revendeurs|revendeuse|revendeuses|revendeur officiel|revendeur agréé",
    "distributeur officiel|distributeur exclusif|distributeur agréé",
    "déstockage|destockage|déstockeur",
    "aliexpress",
    "wholesale",
    "vente en gros|prix de gros|achat en gros|commande en gros",
    "import export|import-export",
    "centrale d'achat",
    # vente en réseau (VDI, MLM) : pas de marque propre ni de budget
    "mlm|vdi|vendeuse à domicile|vendeur à domicile|conseillère indépendante|conseiller indépendant",
    "rejoins mon équipe|rejoins ma team|deviens conseillère|deviens ambassadrice de ma team",
]
AGENCES = [   # concurrents ou intermédiaires (à traiter à part)
    "agence d'influence|agence influence|agence marketing d'influence|influence agency|influencer agency|influencer marketing agency",
    "agence de communication|agence de com|agence com",
    "agence marketing|agence de marketing|marketing agency",
    "agence digitale|agence web|agence social media|digital agency|creative agency|agence créative",
    "talent management|talent manager|gestion de talents",
    "plateforme d'influence|marketing d'influence",
    "régie publicitaire",
]
MEDIAS = [
    "magazine|magazines|webzine|e-mag",
    "média|le média|média indépendant",
    "page d'actu|compte d'actu|toute l'actu|toute l'actualité|actualités du jour|infos du jour",
    "repost|reposts|reposting",
    "citation du jour|citations du jour|page de citations|compte de citations",
    "memes|meme|mèmes",
    "compte fan|fan page|fanpage|fan account|fanclub|fan club|page fan|fan officiel",
    "page bons plans|bons plans du jour|deals du jour|codes promo du jour|page de deals",
    "compte parodique|parodie",
]
# retirés du texte avant de chercher un média : « media kit » ou « vu dans les médias » ne sont pas des médias
MEDIA_OK = re.compile("|".join(_pattern(p) for p in (
    "media kit", "kit media", "mediakit", "social media", "vu dans les medias", "vus dans les medias", "multimedia")))
PAS_UNE_MARQUE = [   # recherche de marques : comptes de créateurs
    "créatrice de contenu|créateur de contenu|créatrice de contenus|créateur de contenus|content creator",
    "ugc creator|créatrice ugc|créateur ugc",
    "influenceuse|influenceur|blogueuse|blogueur",
    "personnalité publique",
]
PAS_UN_CREATEUR = [   # recherche de créateurs : boutiques et commerces (à basculer en prospect marque)
    "livraison offerte|livraison gratuite|frais de port offerts",
    "e-shop|boutique en ligne",
    "click and collect|click & collect|click et collect",
    "expédition sous 24h|expédition sous 48h|expédition 24h|expédition 48h|expédié sous 24h|expédié sous 48h",
    "horaires d'ouverture|ouvert du lundi au",
    "showroom",
    "sur devis|devis gratuit",
]

_GLOBAL_NEG = [
    (REFUS, BOTH, _rules(REFUS_ENTRIES)),
    ("secteur interdit", BOTH, _rules(INTERDITS)),
    ("revendeur", BOTH, _rules(REVENDEURS)),
    ("agence", BOTH, _rules(AGENCES)),
    # beaucoup de micro-influenceurs sont aussi CM indépendants : on n'écarte que les marques
    ("agence", BRAND, _rules(["community manager|community managers|social media manager|smm"])),
    ("média ou compte non commercial", BOTH, _rules(MEDIAS)),
    ("pas une marque", BRAND, _rules(PAS_UNE_MARQUE)),
    ("pas un créateur", CREATOR, _rules(PAS_UN_CREATEUR)),
]
# un domaine qui CHERCHE ces mots (ex. « agence de communication » en Services B2B) les réautorise
_OVERRIDABLE = {"revendeur", "agence", "média ou compte non commercial", "pas une marque"}

# Hors France : seulement des formulations claires. « Livraison en Belgique » n'exclut pas une marque française.
_PLACES = ("belgique|bruxelles|liege|namur|charleroi|anvers|gand|mons|suisse|geneve|lausanne|zurich|neuchatel|"
           "quebec|montreal|canada|maroc|casablanca|rabat|marrakech|tanger|agadir|algerie|alger|oran|tunisie|tunis|sfax|"
           "sousse|senegal|dakar|cote d'ivoire|abidjan|luxembourg|cameroun|douala")
_NATIONS = "belge|suisse|quebecoise?|canadienne?|marocaine?|algerienne?|tunisienne?|senegalaise?|ivoirienne?|luxembourgeoise?"
_FOREIGN = [re.compile(r) for r in (
    rf"(?<![a-z0-9])(?:basee?s?|installee?s?|situee?s?|implantee?s?|etablie?s?)\s+(?:a|en|au|aux|sur)\s+(?:{_PLACES})(?![a-z0-9])",
    rf"(?<![a-z0-9])(?:based|located)\s+in\s+(?:{_PLACES}|belgium|switzerland|morocco|algeria|tunisia|senegal|ivory coast)(?![a-z0-9])",
    rf"(?<![a-z0-9])(?:marque|createur|createurs|creatrice|creatrices|entreprise|blogueuse|influenceuse|boutique)\s+(?:{_NATIONS})(?![a-z0-9])",
    r"(?<![\d+])\+(?:32|41|212|213|216|221|225|352)[\s.]?\d",                  # téléphones belges, suisses, maghrébins…
    r"(?<![\d+])\+1[\s.(]*(?:514|438|418|450|819|581|367|873)\b",               # indicatifs du Québec
    r"(?:https?://|www\.)[^\s]*?\.(?:be|ch|ca|ma|dz|tn|sn|ci|lu)(?:[/?#\s]|$)",  # site d'un autre pays
)]
_FLAGS = {"🇧🇪": "Belgique", "🇨🇭": "Suisse", "🇨🇦": "Canada", "🇲🇦": "Maroc", "🇩🇿": "Algérie", "🇹🇳": "Tunisie",
          "🇸🇳": "Sénégal", "🇨🇮": "Côte d'Ivoire", "🇱🇺": "Luxembourg", "🇨🇲": "Cameroun"}
_FR_HINT = re.compile(r"🇫🇷|\+33|(?<![a-z0-9])(?:france|francaise?|paris|lyon|marseille|bordeaux|lille|nantes|toulouse|"
                      r"nice|strasbourg|montpellier|rennes|bretagne|provence)(?![a-z0-9])|\.fr(?![a-z0-9])")


def _foreign(t: str) -> str | None:
    for rx in _FOREIGN:
        m = rx.search(t)
        if m:
            return m.group(0).strip()
    flags = [name for flag, name in _FLAGS.items() if flag in t]
    if flags and not _FR_HINT.search(t):        # drapeau étranger seul, sans aucun signe de France
        return f"drapeau {flags[0]}"
    return None


# Mineurs (créateurs) : protection des mineurs, exclusion systématique
_YEAR = date.today().year
_MINOR_YEARS = "|".join(str(y) for y in range(_YEAR - 17, _YEAR + 1))
_MINOR = [re.compile(r, re.M) for r in (
    r"(?<![a-z0-9])j'?ai\s*(?:1[0-7]|[1-9])\s*ans(?![a-z0-9])(?!\s*(?:d'|de\s))",
    r"^[\W_]*1[3-7]\s*ans(?![a-z0-9])(?!\s*(?:d'|de\s|d\s|et\s|que\s|deja))",
    r"(?<![a-z0-9])(?:1[0-7])\s*(?:yo|y/o|years old)(?![a-z0-9])",
    r"(?<![a-z0-9])(?:collegien|collegienne|lyceen|lyceenne)(?![a-z0-9])",
    rf"(?:je suis |^[\W_]*)nee?\s+en\s+(?:{_MINOR_YEARS})(?![0-9])",
)]

# Grandes chaînes (comparées au NOM seul : « disponible chez Sephora » dans une bio reste un bon signe)
CHAINES = {
    "sephora", "zara", "h&m", "decathlon", "shein", "temu", "carrefour", "leclerc", "e.leclerc", "amazon", "fnac", "darty",
    "ikea", "kiabi", "primark", "lidl", "aldi", "auchan", "intermarche", "monoprix", "boulanger", "leroy merlin", "castorama",
    "conforama", "gifi", "cdiscount", "zalando", "asos", "uniqlo", "mango", "celio", "galeries lafayette", "nocibe",
    "marionnaud", "yves rocher", "afflelou", "optic 2000", "krys", "atol", "grandoptical", "jd sports", "foot locker",
    "courir", "action", "picard", "nature & decouvertes", "maisons du monde", "but", "la redoute", "vinted", "wish",
}
_CHAIN_SUFFIX = re.compile(r"\s+(?:france|fr|officiel|official|store|shop|paris)$")
STRUCTURES = _rules(["holding", "sci", "société civile|societe civile", "participations"])


def _chain(name: str) -> str | None:
    n = re.sub(r"\s+", " ", normalize(name)).strip(" .-_")
    n = _CHAIN_SUFFIX.sub("", n)
    return n if n in CHAINES else None


# ── Règles d'un domaine ───────────────────────────────────────────────────────

@lru_cache(maxsize=256)
def _domain_rules(domaine: str | None) -> tuple[list, list, frozenset]:
    """(signaux du domaine, négatifs du domaine, libellés communs réautorisés par le domaine)."""
    d = DOMAINS.get(domaine or "") or {}
    sig = _rules(d.get("signaux") or [])
    neg = _rules(d.get("negatifs") or [])
    terms = normalize(" | ".join(d.get("ig", []) + d.get("maps", []) + d.get("ads", []) + d.get("signaux", [])))
    allowed = frozenset(label for cat, _, rules in _GLOBAL_NEG if cat in _OVERRIDABLE
                        for label, rx in rules if terms and rx.search(terms))
    return sig, neg, allowed


_REFUS_RULES = _GLOBAL_NEG[0][2]
_SIG_RULES = {"both": _rules(SIGNAUX_COMMUNS), "brand": _rules(SIGNAUX_MARQUES), "creator": _rules(SIGNAUX_CREATEURS)}


def find_signals(text, domaine: str | None = None, kind: str | None = None) -> list[str]:
    """Signaux trouvés dans le texte (communs, puis du domaine), sans doublon, 6 au plus.
    kind = 'brand' | 'creator' | None (les deux)."""
    t = normalize(text)
    if not t.strip():
        return []
    for _, rx in _REFUS_RULES:            # « pas de collab » ne doit pas compter comme « collab »
        t = rx.sub(" ", t)
    rules = list(_SIG_RULES["both"])
    for k in ("brand", "creator"):
        if kind in (None, k):
            rules += _SIG_RULES[k]
    rules += _domain_rules(domaine)[0]
    out, seen = [], set()
    for label, rx in rules:
        k = _key(label)
        if k not in seen and rx.search(t):
            seen.add(k)
            out.append(label)
            if len(out) >= MAX_SIGNALS:
                break
    return out


def exclusion_reason(text, domaine: str | None = None, kind: str = "brand", name: str | None = None) -> str | None:
    """Raison d'écarter ce compte (« revendeur : grossiste »), ou None.
    text : tout ce qu'on sait déjà (nom, bio, catégorie, site) ; name : nom seul, comparé aux grandes chaînes.
    kind = 'brand' | 'creator'."""
    t = normalize(f"{name or ''} {text or ''}")
    if not t.strip():
        return None
    _, domain_neg, allowed = _domain_rules(domaine)
    for cat, kinds, rules in _GLOBAL_NEG[:2]:            # refus affiché, secteur interdit
        for label, rx in rules:
            if kind in kinds and rx.search(t):
                return f"{cat} : {label}"
    if kind == "creator":
        for rx in _MINOR:
            m = rx.search(t)
            if m:
                return f"mineur : {m.group(0).strip()}"
    where = _foreign(t)
    if where:
        return f"hors France : {where}"
    for cat, kinds, rules in _GLOBAL_NEG[2:]:
        if kind not in kinds:
            continue
        tt = MEDIA_OK.sub(" ", t) if cat.startswith("média") else t
        for label, rx in rules:
            if label not in allowed and rx.search(tt):
                return f"{cat} : {label}"
    for label, rx in domain_neg:
        if rx.search(t):
            return f"hors cible : {label}"
    if name and kind == "brand":
        chain = _chain(name)
        if chain:
            return f"grande chaîne : {chain}"
        for label, rx in STRUCTURES:
            if rx.search(normalize(name)):
                return f"structure sans activité : {label}"
    return None


def is_refusal(reason: str | None) -> bool:
    return bool(reason) and reason.startswith(REFUS)


# ── Liste d'opposition (table suppressions) ───────────────────────────────────

WEBMAILS = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.fr", "live.com",
            "yahoo.com", "yahoo.fr", "icloud.com", "me.com", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net",
            "proton.me", "protonmail.com", "gmx.fr", "aol.com", "msn.com", "neuf.fr", "bbox.fr"}


def _clean(kind: str, values) -> list[str]:
    from textutils import web_domain
    if isinstance(values, str) or values is None:
        values = [values]
    out = []
    for v in values:
        v = (v or "").strip().lower()
        if not v:
            continue
        if kind in ("instagram", "tiktok"):
            v = v.lstrip("@").strip(".")
        elif kind == "domain":
            v = v.split("@", 1)[1] if "@" in v and "/" not in v else v
            v = web_domain(v) or ""
        if v and v not in out:
            out.append(v)
    return out


def is_suppressed(kind: str, values) -> bool:
    """Une des valeurs est-elle dans la liste d'opposition ? kind = 'email' | 'domain' | 'instagram'."""
    vals = _clean(kind, values)
    if not vals:
        return False
    from database import fetchone
    return fetchone("SELECT 1 AS x FROM suppressions WHERE kind = %s AND value = ANY(%s) LIMIT 1", [kind, vals]) is not None


def suppressed(email=None, domain=None, website=None, instagram=None, tiktok=None) -> str | None:
    """Raison d'opposition d'un prospect (email, domaine de son email ou de son site, compte Instagram ou TikTok), ou None."""
    emails = _clean("email", email)
    domains = _clean("domain", [domain, website] + [e for e in emails if e.split("@")[-1] not in WEBMAILS])
    handles = _clean("instagram", instagram)
    tiktoks = _clean("tiktok", tiktok)
    if not (emails or domains or handles or tiktoks):
        return None
    from database import fetchone
    row = fetchone(
        "SELECT kind, value FROM suppressions WHERE (kind = 'email' AND value = ANY(%s)) "
        "OR (kind = 'domain' AND value = ANY(%s)) OR (kind = 'instagram' AND value = ANY(%s)) "
        "OR (kind = 'tiktok' AND value = ANY(%s)) LIMIT 1",
        [emails, domains, handles, tiktoks])
    return f"{row['kind']} {row['value']}" if row else None


def suppressed_handles(handles, kind: str = "instagram") -> set[str]:
    vals = _clean(kind, list(handles))
    if not vals:
        return set()
    from database import fetchall
    return {r["value"] for r in fetchall("SELECT value FROM suppressions WHERE kind = %s AND value = ANY(%s)", [kind, vals])}


def add_suppression(kind: str, value: str, reason: str) -> None:
    vals = _clean(kind, value)
    if vals:
        from database import execute
        execute("INSERT INTO suppressions (kind, value, reason) VALUES (%s, %s, %s) ON CONFLICT (kind, value) DO NOTHING",
                [kind, vals[0], reason])


# ── Rendement et rotation des mots-clés (table keyword_runs) ──────────────────

WINDOW_DAYS = 30            # fenêtre du rendement
# au-delà, une page suivante mémorisée est jugée périmée et on repart du début
REST_DAYS = {"instagram_hashtag": 14, "instagram_search": 30, "google_maps": 60, "meta_ads": 7, "registre": 30,
             "tiktok_hashtag": 7, "tiktok_search": 7}


def _history(target: str, domaine: str, source: str, keywords: list[str]) -> dict:
    if not keywords:
        return {}
    from database import fetchall
    rest = REST_DAYS.get(source, 30)
    rows = fetchall(
        """SELECT keyword, COALESCE(SUM(calls), 0) AS calls, COALESCE(SUM(new_count), 0) AS new, COUNT(*) AS runs,
                  MAX(ran_at) AS last_at
           FROM keyword_runs WHERE target = %s AND domaine = %s AND source = %s AND keyword = ANY(%s)
             AND ran_at > NOW() - make_interval(days => %s)
           GROUP BY keyword""", [target, domaine, source, keywords, WINDOW_DAYS])
    out = {r["keyword"]: {**r, "cursor": None, "fresh": False} for r in rows}
    for r in fetchall(
            """SELECT DISTINCT ON (keyword) keyword, next_cursor, ran_at FROM keyword_runs
               WHERE target = %s AND domaine = %s AND source = %s AND keyword = ANY(%s)
                 AND ran_at > NOW() - make_interval(days => %s)
               ORDER BY keyword, ran_at DESC""", [target, domaine, source, keywords, rest]):
        h = out.setdefault(r["keyword"], {"keyword": r["keyword"], "calls": 0, "new": 0, "runs": 0, "last_at": None})
        h.update(cursor=r["next_cursor"], fresh=True)
    return out


def order_keywords(target: str, domaine: str, source: str, keywords, manual=()) -> list[str]:
    """Ordre de passage des mots-clés d'un domaine pour une source.

    1. mots-clés saisis à la main (dans l'ordre donné) ;
    2. ceux qui rapportent : nouveaux prospects par appel sur 30 jours, du meilleur au moins bon ;
    3. ceux jamais essayés (dans l'ordre de domains.py) ;
    4. ceux qui n'ont rien rapporté, le plus anciennement essayé d'abord ;
    5. ceux dont on a déjà parcouru toutes les pages récemment (repartir du début repaierait les mêmes pages)."""
    keywords = list(dict.fromkeys(k for k in keywords if k))
    manual = [k for k in dict.fromkeys(manual or []) if k in keywords]
    rest = [k for k in keywords if k not in manual]
    hist = _history(target, domaine, source, rest)

    def rank(item):
        i, k = item
        h = hist.get(k)
        if not h or not h.get("runs"):
            return (2, 0, i) if not (h and h.get("fresh") and h.get("cursor") is None) else (4, 0, i)
        if h.get("fresh") and h.get("cursor") is None and h["calls"]:
            return (4, h["last_at"].timestamp(), i)
        rate = h["new"] / max(1, h["calls"])
        if rate > 0:
            return (1, -rate, i)
        return (3, h["last_at"].timestamp(), i)

    return manual + [k for _, k in sorted(enumerate(rest), key=rank)]


def last_cursors(target: str, domaine: str, source: str, keywords) -> dict[str, str]:
    """Page suivante mémorisée pour chaque mot-clé (si elle n'est pas périmée)."""
    hist = _history(target, domaine, source, list(dict.fromkeys(k for k in keywords if k)))
    return {k: h["cursor"] for k, h in hist.items() if h.get("fresh") and h.get("cursor")}


class Runs:
    """Compteurs d'une recherche, par mot-clé ; save() écrit une ligne keyword_runs par mot-clé utilisé."""

    def __init__(self, search: dict, target: str, source: str):
        self.search_id = search.get("id")
        self.domaine = search.get("domaine")
        self.target, self.source = target, source
        self.rows: dict[str, dict] = {}

    def add(self, keyword: str, calls=0, found=0, new=0, excluded=0):
        r = self.rows.setdefault(keyword, {"calls": 0, "found": 0, "new": 0, "excluded": 0, "cursor": None})
        r["calls"] += calls
        r["found"] += found
        r["new"] += new
        r["excluded"] += excluded

    def cursor(self, keyword: str, value):
        self.add(keyword)
        self.rows[keyword]["cursor"] = str(value) if value not in (None, "") else None

    def save(self):
        if not self.rows:
            return
        from database import cursor as db_cursor
        with db_cursor() as cur:
            for kw, r in self.rows.items():
                cur.execute(
                    "INSERT INTO keyword_runs (search_id, target, domaine, source, keyword, next_cursor, calls, found, "
                    "new_count, excluded) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    [self.search_id, self.target, self.domaine, self.source, kw, r["cursor"], r["calls"], r["found"],
                     r["new"], r["excluded"]])
        self.rows = {}

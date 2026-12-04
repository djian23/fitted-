"""Petits outils texte : emails, domaines web, détection du français."""
import html as htmllib
import re
from urllib.parse import unquote, urlparse

EMAIL_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._%+\-]*@[a-zA-Z0-9][a-zA-Z0-9.\-]*\.[a-zA-Z]{2,24}")
_BAD_EMAIL_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js", ".avif")
_BAD_EMAIL_PARTS = ("sentry", "wixpress", "example.", "schema.org", "w3.org", "@2x", "@3x",
                    "godaddy", "noreply", "no-reply", "votre@", "nom@", "email@", "@domaine")

# Domaines qui ne sont pas le site de la marque
AGGREGATORS = {
    "linktr.ee", "linkin.bio", "beacons.ai", "bio.link", "lnk.bio", "taplink.cc", "campsite.bio",
    "instagram.com", "facebook.com", "fb.com", "tiktok.com", "youtube.com", "youtu.be", "wa.me",
    "whatsapp.com", "bit.ly", "msha.ke", "linkr.bio", "allmylinks.com", "snipfeed.co", "stan.store",
    "google.com", "apple.com", "spotify.com", "amazon.fr", "amzn.to", "etsy.com", "vinted.fr",
    "shopmy.us", "ltk.app", "liketk.it", "calendly.com", "doctolib.fr", "planity.com",
    "solo.to", "tap.bio", "hoo.be", "bio.site", "linkpop.com", "komi.io", "flow.page", "lnk.to", "withkoji.com",
    "linkfly.to", "msha.ke", "url.bio", "direct.me", "tr.ee",
}

_MULTI_TLD = {"co.uk", "com.au", "co.nz", "com.br", "co.jp", "com.tr", "co.za", "com.mx"}

# Hébergements partagés : chaque sous-domaine est un site différent (une boutique, un blog…).
# On garde donc l'hôte complet, sinon toutes les boutiques Shopify deviendraient « myshopify.com ».
SHARED_HOSTS = (
    "myshopify.com", "wixsite.com", "wix.com", "editorx.io", "business.site", "square.site", "squarespace.com",
    "webflow.io", "carrd.co", "jimdofree.com", "jimdosite.com", "jimdo.com", "e-monsite.com", "wordpress.com",
    "blogspot.com", "blogspot.fr", "over-blog.com", "company.site", "bigcartel.com", "sumupstore.com",
    "netlify.app", "vercel.app", "github.io", "gitlab.io", "pages.dev", "mystrikingly.com", "strikingly.com",
    "weebly.com", "webnode.fr", "webnode.page", "site123.me", "ueniweb.com", "godaddysites.com", "hubspotpagebuilder.com",
    "wizishop.com", "shopify.com", "tumblr.com", "substack.com", "framer.website", "framer.app", "notion.site",
    "sellfy.store", "gumroad.com", "teachable.com", "systeme.io", "simplesite.com", "ecwid.com", "onepage.website",
)

# Messageries grand public : une adresse chez elles peut appartenir à n'importe qui (jamais un « domaine » de marque)
WEBMAIL = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.com", "live.fr",
    "msn.com", "yahoo.com", "yahoo.fr", "ymail.com", "icloud.com", "me.com", "mac.com", "orange.fr", "wanadoo.fr",
    "free.fr", "sfr.fr", "neuf.fr", "laposte.net", "bbox.fr", "aol.com", "aol.fr", "gmx.fr", "gmx.com", "gmx.net",
    "protonmail.com", "proton.me", "pm.me", "numericable.fr", "club-internet.fr", "aliceadsl.fr", "cegetel.net",
}

_UNICODE_ESC = re.compile(r"\\u00([0-9a-f]{2})", re.I)
_CFEMAIL = re.compile(r"(?:data-cfemail=[\"']|/cdn-cgi/l/email-protection#)([0-9a-f]{8,200})", re.I)


def _cf_decode(hexa: str) -> str:
    """Adresse masquée par Cloudflare (data-cfemail) : octets XOR la première paire."""
    try:
        key = int(hexa[:2], 16)
        return "".join(chr(int(hexa[i:i + 2], 16) ^ key) for i in range(2, len(hexa) - 1, 2))
    except ValueError:
        return ""


def decode_emails_text(text: str) -> str:
    """Rend lisibles les adresses encodées dans une page : %20, \\u003e (JSON Shopify), &#64;, Cloudflare."""
    text = text or ""
    text = _UNICODE_ESC.sub(lambda m: chr(int(m.group(1), 16)), text)
    hidden = [_cf_decode(h) for h in _CFEMAIL.findall(text)]
    if "%" in text:
        text = re.sub(r"%[0-9a-fA-F]{2}", lambda m: unquote(m.group(0)), text)
    if "&" in text:
        text = htmllib.unescape(text)
    return text + (" " + " ".join(h for h in hidden if "@" in h) if hidden else "")


def email_domain(email: str | None) -> str:
    return (email or "").rsplit("@", 1)[-1].lower().strip(".") if email and "@" in email else ""


def is_webmail(email_or_domain: str | None) -> bool:
    d = email_domain(email_or_domain) if "@" in (email_or_domain or "") else (email_or_domain or "").lower()
    return d in WEBMAIL


def clean_emails(text: str) -> list[str]:
    out = []
    for e in EMAIL_RE.findall(decode_emails_text(text)):
        e = e.lower().strip(".")
        if len(e) > 80 or e.endswith(_BAD_EMAIL_SUFFIX) or any(p in e for p in _BAD_EMAIL_PARTS):
            continue
        if e not in out:
            out.append(e)
    return out


def first_email(text: str) -> str | None:
    emails = clean_emails(text)
    return emails[0] if emails else None


def web_domain(url: str | None) -> str | None:
    """Domaine enregistrable d'une URL (sans dépendance réseau), None pour un agrégateur de liens."""
    if not url:
        return None
    url = url.strip()
    if "//" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower().strip(".")
    if not host or "." not in host:
        return None
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    domain = ".".join(parts[-3:]) if ".".join(parts[-2:]) in _MULTI_TLD and len(parts) >= 3 else ".".join(parts[-2:])
    if domain in AGGREGATORS or host in AGGREGATORS:
        return None
    for shared in SHARED_HOSTS:
        if host.endswith("." + shared):
            return host                 # boutique.myshopify.com : le sous-domaine EST le site
        if host == shared:
            return None                 # la plateforme elle-même n'est le site de personne
    return domain


_FR = set("je tu il elle nous vous ils elles et les des une un le la du de pour avec sur dans mon ma mes "
          "ton ta tes notre votre est suis sommes êtes sont pas plus très bien chez aux au ce cette ces qui que "
          "où maman créatrice créateur marque française français boutique livraison bienvenue".split())
_EN = set("the and for with you your my our is are this that from of to in on at by we it be have has "
          "shop worldwide shipping welcome based love life mom creator brand".split())
_FR_HINTS = ("france", "paris", "lyon", "marseille", "bordeaux", "lille", "nantes", "toulouse", "nice",
             "🇫🇷", "+33", ".fr", "français", "française", "bretagne", "provence")


def french_signal(text: str) -> int:
    """> 0 : français ; < 0 : autre langue ; 0 : impossible à dire."""
    t = (text or "").lower()
    if not t.strip():
        return 0
    score = 3 * sum(1 for h in _FR_HINTS if h in t)
    words = re.findall(r"[a-zàâäçéèêëîïôöùûüœ']+", t)
    score += sum(1 for w in words if w in _FR)
    score -= sum(1 for w in words if w in _EN)
    score += min(3, sum(1 for c in t if c in "éèêàçùœ") // 2)
    return score


TIKTOK_RE = re.compile(r"tiktok\.com/@([a-zA-Z0-9_.]{2,30})", re.I)
YOUTUBE_RE = re.compile(r"https?://(?:www\.)?youtube\.com/(?:@[\w.\-]{2,40}|channel/[\w\-]{10,40}|c/[\w.\-]{2,40}|user/[\w.\-]{2,40})", re.I)
FACEBOOK_RE = re.compile(r"https?://(?:www\.|fr-fr\.|m\.)?facebook\.com/(?!sharer|share\b|tr\b|plugins|dialog|login|policy|help|privacy|legal)[a-zA-Z0-9.\-]{3,60}", re.I)
PHONE_RE = re.compile(r"tel:\s*(\+?[\d][\d\s().\-]{7,20}\d)", re.I)


def socials(text: str) -> dict:
    """Réseaux sociaux et téléphone cités dans un texte ou une page (clés absentes si rien trouvé)."""
    text = text or ""
    out = {}
    m = TIKTOK_RE.search(text)
    if m:
        out["tiktok_handle"] = m.group(1).lower().strip(".")
    m = YOUTUBE_RE.search(text)
    if m:
        out["youtube_url"] = m.group(0)
    m = FACEBOOK_RE.search(text)
    if m:
        out["facebook_url"] = m.group(0)
    m = PHONE_RE.search(text)
    if m:
        out["telephone"] = re.sub(r"\s+", " ", m.group(1)).strip()
    return out


def render(template: str, variables: dict) -> str:
    """Remplace {prenom}, {marque}… ; une variable vide ne laisse pas de trou."""
    out = template or ""
    for k, v in variables.items():
        out = out.replace("{" + k + "}", str(v or "").strip())
    out = re.sub(r"\{[a-z_]+\}", "", out)
    out = re.sub(r"[ \t]+([,.])", r"\1", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out.strip()

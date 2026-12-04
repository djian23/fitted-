"""Visite le site d'une marque (simple requête HTTP, sans navigateur) pour y trouver
le vrai nom de la marque, un email de contact, le téléphone, un WhatsApp publié, les réseaux sociaux,
la page contact, la description, les mentions légales (SIREN), et repérer une boutique en ligne.
L'identité légale (raison sociale, siège, dirigeant) vient ensuite de l'API publique de l'État (enrichment/legal.py)."""
import html as htmllib
import ipaddress
import json
import logging
import re
import socket
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import httpx

from config import USER_AGENT
from database import execute, fetchall, fetchone, update_brand
from enrichment import legal
from textutils import (LINKEDIN_ANY_RE, PINTEREST_RE, clean_emails, email_domain, find_whatsapp, is_webmail, socials,
                       web_domain)

logger = logging.getLogger(__name__)

INSTAGRAM_RE = re.compile(r"instagram\.com/([a-zA-Z0-9_.]{2,30})")
LINKEDIN_RE = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[a-zA-Z0-9_\-%.]+")
MAILTO_RE = re.compile(r"mailto:([^\"'?>\s]+)", re.I)
LINK_RE = re.compile(r"href=[\"']([^\"'#]+)[\"']", re.I)
CONTACT_HINTS = ("contact", "nous-contacter", "mentions-legales", "mentions", "a-propos", "about")
IG_EXCLUDE = {"p", "share", "sharer", "login", "stories", "explore", "reel", "reels", "accounts", "tv", "about"}
ECOMMERCE = ("cdn.shopify.com", "woocommerce", "add-to-cart", "addtocart", "ajouter au panier",
             "prestashop", "/panier", "/cart", "wix-ecommerce", "bigcommerce", "magento")
PRIORITY = ("contact", "hello", "bonjour", "info", "collab", "partenariat", "presse", "press", "marketing", "pr@")
MAX_BYTES = 1_500_000
PLATFORMS = (("Shopify", ("cdn.shopify.com", "myshopify.com")), ("WooCommerce", ("woocommerce",)),
             ("PrestaShop", ("prestashop",)), ("Magento", ("magento", "mage/cookies")), ("Wix", ("wixstatic.com", "wix.com")),
             ("Squarespace", ("squarespace",)), ("Webflow", ("webflow",)), ("WiziShop", ("wizishop",)),
             ("BigCommerce", ("bigcommerce",)), ("WordPress", ("wp-content",)))
META_DESC_RE = re.compile(
    r"<meta[^>]+(?:name|property)=[\"'](?:description|og:description)[\"'][^>]*?content=[\"']([^\"']{20,600})[\"']"
    r"|<meta[^>]+content=[\"']([^\"']{20,600})[\"'][^>]*?(?:name|property)=[\"'](?:description|og:description)[\"']", re.I)


def pick_description(page: str) -> str | None:
    m = META_DESC_RE.search(page)
    if not m:
        return None
    text = re.sub(r"\s+", " ", htmllib.unescape(m.group(1) or m.group(2))).strip()
    return text[:400] or None


def pick_platform(page: str) -> str | None:
    low = page.lower()
    return next((name for name, marks in PLATFORMS if any(k in low for k in marks)), None)


def _safe_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().strip(".")
    if not host or "." not in host or host.endswith((".internal", ".local", ".localhost", ".lan", ".home", ".corp")):
        return False
    try:
        ipaddress.ip_address(host)
        return False            # jamais d'adresse IP brute
    except ValueError:
        return True


def _resolve(host: str) -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo(host, None)]
    except (socket.gaierror, UnicodeError, OSError):
        return []               # nom introuvable : la requête échouera d'elle-même


def _public_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    return addr.is_global and not addr.is_multicast


def guard_request(request: httpx.Request):
    """Contrôle CHAQUE requête, redirections comprises : jamais vers une adresse interne (SSRF)."""
    url = str(request.url)
    if request.url.scheme not in ("http", "https") or not _safe_host(url):
        raise httpx.RequestError(f"Adresse refusée : {request.url.host}", request=request)
    ips = _resolve(request.url.host)
    if ips and not all(_public_ip(ip) for ip in ips):
        raise httpx.RequestError(f"Adresse interne refusée : {request.url.host}", request=request)


def fetch(client: httpx.Client, url: str) -> str | None:
    if not _safe_host(url):
        return None
    try:
        r = client.get(url)
        if r.status_code != 200 or "html" not in r.headers.get("content-type", "html"):
            return None
        return r.text[:MAX_BYTES]
    except (httpx.HTTPError, UnicodeError, ValueError):
        return None


def _label(domain: str) -> str:
    """« maison-lune.fr » → « maisonlune » (pour reconnaître maison-lune.com et maisonlune.fr)."""
    parts = (domain or "").lower().split(".")
    core = parts[-3] if len(parts) >= 3 and parts[-2] in ("co", "com") else (parts[-2] if len(parts) >= 2 else parts[0])
    return re.sub(r"[^a-z0-9]", "", core)


def pick_email(html: str, domain: str) -> str | None:
    """Adresse de la marque. Une adresse d'un autre domaine (agence web en pied de page…) n'est retenue
    que si c'est une messagerie grand public (gmail, orange…) ou un domaine au même nom que le site."""
    mailtos = clean_emails(" ".join(MAILTO_RE.findall(html)))
    emails = mailtos + [e for e in clean_emails(html) if e not in mailtos]
    if not emails:
        return None
    same = [e for e in emails if e.endswith("@" + domain) or e.endswith("." + domain)]
    label = _label(domain)
    pool = same or [e for e in emails if is_webmail(e) or (e in mailtos and len(label) >= 4
                                                               and _label(email_domain(e)) == label)]
    if not pool:
        return None
    return next((e for e in pool if any(p in e for p in PRIORITY)), pool[0])


def pick_instagram(html: str) -> str | None:
    for handle in INSTAGRAM_RE.findall(html):
        handle = handle.lower().strip(".")
        if handle not in IG_EXCLUDE and len(handle) > 2:
            return handle
    return None


def contact_links(html: str, base: str) -> list[str]:
    host = urlparse(base).hostname
    out = []
    for href in LINK_RE.findall(html):
        if any(h in href.lower() for h in CONTACT_HINTS):
            url = urljoin(base, href)
            if urlparse(url).hostname == host and url not in out:
                out.append(url)
    return out[:2] or [urljoin(base, "/contact")]


def same_site_links(html: str, base: str) -> list[str]:
    host = urlparse(base).hostname
    out = []
    for href in LINK_RE.findall(html):
        url = urljoin(base, href.strip())
        if urlparse(url).hostname == host and url not in out:
            out.append(url)
    return out


def contact_page(html: str, base: str) -> str | None:
    """Vraie page contact (pas les mentions légales ni « à propos »)."""
    return next((u for u in same_site_links(html, base)
                 if re.search(r"contact", urlparse(u).path, re.I)), None)


# ── Nom de la marque ──────────────────────────────────────────────────────────
ATTR_RE = re.compile(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")
META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
LDJSON_RE = re.compile(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)
SEPARATORS = re.compile(r"\s+[|\-–—·•:»/]\s+|\s*\|\s*")
GENERIC_NAMES = {"accueil", "home", "homepage", "page d accueil", "bienvenue", "boutique", "boutique en ligne", "shop",
                 "site officiel", "official site", "official website", "e shop", "eshop", "store", "my store",
                 "ma boutique", "mon site", "mon blog", "shopify", "wordpress", "wix", "squarespace", "prestashop",
                 "woocommerce", "webflow", "just another wordpress site", "un site utilisant wordpress", "contact",
                 "nouveautes", "nouvelle collection", "collections", "produits", "panier", "site"}
ORG_TYPES = ("organization", "brand", "corporation", "store", "business", "shop")


def _fold(text) -> str:
    t = unicodedata.normalize("NFD", str(text or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", re.sub("[̀-ͯ]", "", t)).strip()


def _compact(text) -> str:
    return _fold(text).replace(" ", "")


def metas(page: str) -> dict:
    """{nom ou propriété : contenu} des balises <meta> (la première l'emporte)."""
    out = {}
    for tag in META_TAG_RE.findall(page[:400_000]):
        attrs = {k.lower(): (a or b) for k, a, b in ATTR_RE.findall(tag)}
        key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        content = htmllib.unescape(attrs.get("content") or "").strip()
        if key and content and key not in out:
            out[key] = content
    return out


def ld_items(page: str) -> list[dict]:
    """Objets JSON-LD de la page (graphes et listes dépliés)."""
    items = []
    for block in LDJSON_RE.findall(page[:800_000]):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = [data]
        while stack and len(items) < 60:
            x = stack.pop()
            if isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, dict):
                items.append(x)
                stack.extend(v for k, v in x.items() if k in ("@graph", "publisher", "brand", "provider", "seller")
                             and isinstance(v, (dict, list)))
    return items


def _types(item: dict) -> str:
    t = item.get("@type")
    return " ".join(t if isinstance(t, list) else [str(t or "")]).lower()


def ld_organization(page: str) -> dict:
    """Premier objet Organization / Brand / Store du JSON-LD ({} sinon)."""
    for item in ld_items(page):
        if any(t in _types(item) for t in ORG_TYPES) and isinstance(item.get("name"), str):
            return item
    return {}


def matches_domain(name: str, domain: str) -> bool:
    """« Maison Lune » et maison-lune.fr / maisonlune.com : même nom."""
    compact, label = _compact(name), _label(domain)
    if len(label) < 3 or len(compact) < 3:
        return False
    return compact == label or label in compact or (len(compact) >= 4 and compact in label)


def clean_name(raw: str | None, domain: str, from_title: bool = False) -> str | None:
    """Nom lisible tiré d'un titre ou d'une balise : « Accueil – Maison Lune | Bijoux » → « Maison Lune ».
    Un <title> n'est retenu que s'il correspond au domaine du site."""
    text = re.sub(r"\s+", " ", htmllib.unescape(raw or "")).strip()
    if not text:
        return None
    text = re.sub(r"^(bienvenue (sur|chez|à)|welcome to)\s+", "", text, flags=re.I)
    parts = [p.strip(" -–—|·•:»") for p in SEPARATORS.split(text)]
    parts = [p for p in parts if p and _fold(p) not in GENERIC_NAMES]
    if not parts:
        return None
    match = [p for p in parts if matches_domain(p, domain)]
    if match:
        name = min(match, key=len)
    elif from_title or len(parts) > 1:
        return None
    else:
        name = parts[0]
    name = re.sub(r"\s*[-–|]?\s*(site officiel|boutique officielle|official( site| website)?|e-?shop)$", "", name, flags=re.I).strip()
    if not 2 <= len(name) <= 50 or _fold(name) in GENERIC_NAMES or re.search(r"https?:|www\.|\.(fr|com)\b", name, re.I):
        return None
    return name


def pick_name(page: str, domain: str) -> str | None:
    """Nom de la marque d'après son site : og:site_name, JSON-LD Organization / Brand, application-name, <title>."""
    m = metas(page)
    org = ld_organization(page)
    candidates = [(m.get("og:site_name"), False), (org.get("name"), False), (m.get("application-name"), False),
                  (m.get("apple-mobile-web-app-title"), False)]
    title = TITLE_RE.search(page[:200_000])
    candidates.append((title.group(1) if title else None, True))
    for raw, from_title in candidates:
        name = clean_name(raw, domain, from_title)
        if name:
            return name
    return None


LEGAL_FORM_RE = re.compile(r"\b(sas|sasu|sarl|eurl|sa|sci|snc|selarl|eirl|holding)\b", re.I)


def weak_name(name: str, domain: str | None) -> bool:
    """Nom provisoire à remplacer dès qu'on trouve mieux : domaine, compte Instagram, raison sociale en
    capitales, titre de page à rallonge, emoji."""
    n = (name or "").strip()
    if not n:
        return True
    if domain and (n.lower() == domain.lower() or n.lower() == (domain.split(".")[0] if domain else "")):
        return True
    if " " not in n and re.search(r"[._@]", n):
        return True
    if (n.isupper() and len(n) > 4) or LEGAL_FORM_RE.search(n):
        return True
    if len(n) > 45 or SEPARATORS.search(n):
        return True
    return bool(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", n))


def better_name(current: str | None, candidate: str | None, domain: str | None) -> str | None:
    """Nouveau nom à enregistrer, ou None pour garder le nom actuel (toujours gardé s'il est meilleur)."""
    if not candidate:
        return None
    cur = (current or "").strip()
    if not cur:
        return candidate
    if _compact(cur) == _compact(candidate):
        # même nom, meilleure écriture : « MAISON LUNE » ou « maisonlune » → « Maison Lune »
        nicer = cur.isupper() or (cur == cur.lower() and candidate != candidate.lower()) or (" " not in cur and " " in candidate)
        return candidate if nicer and cur != candidate else None
    return candidate if weak_name(cur, domain) else None


def pick_socials(text: str) -> dict:
    """Réseaux cités dans une page ou une liste de liens (sameAs du JSON-LD)."""
    found = socials(text)
    pin = PINTEREST_RE.search(text)
    li = LINKEDIN_ANY_RE.search(text)
    return {
        "instagram_handle": pick_instagram(text),
        "tiktok_handle": found.get("tiktok_handle"),
        "facebook_url": found.get("facebook_url"),
        "youtube_url": found.get("youtube_url"),
        "pinterest_url": pin.group(0) if pin else None,
        "linkedin_url": li.group(0) if li else None,
    }


def analyse(client: httpx.Client, domain: str) -> dict:
    base = f"https://{domain}"
    home = fetch(client, base) or fetch(client, f"https://www.{domain}")
    if not home:
        return {}
    org = ld_organization(home)
    same_as = org.get("sameAs") if isinstance(org.get("sameAs"), list) else [org.get("sameAs")] if org.get("sameAs") else []
    nets = pick_socials(home + " " + " ".join(str(u) for u in same_as))
    found = socials(home)
    address = org.get("address") if isinstance(org.get("address"), dict) else {}
    info = {
        "email_contact": pick_email(home, domain),
        **nets,
        "est_ecommerce": any(s in home.lower() for s in ECOMMERCE),
        "plateforme": pick_platform(home),
        "description": pick_description(home),
        "telephone": found.get("telephone") or (str(org["telephone"]).strip() if isinstance(org.get("telephone"), str) else None),
        "contact_url": contact_page(home, base),
        "code_postal": str(address.get("postalCode") or "").strip() or None,
        "_name": pick_name(home, domain),
    }
    wa = find_whatsapp(home)
    if wa:
        info["whatsapp"], info["whatsapp_source"] = wa, "site"
    siren, siret = legal.find_siren(home + " " + str(org.get("taxID") or "") + " " + str(org.get("vatID") or ""))
    links = contact_links(home, base)
    for url in links:
        if info["email_contact"] and info["telephone"] and info.get("whatsapp"):
            break
        page = fetch(client, url)
        if not page:
            continue
        info["contact_url"] = info.get("contact_url") or url
        info["email_contact"] = info["email_contact"] or pick_email(page, domain)
        info["instagram_handle"] = info["instagram_handle"] or pick_instagram(page)
        info["telephone"] = info["telephone"] or socials(page).get("telephone")
        if not info.get("whatsapp") and find_whatsapp(page):
            info["whatsapp"], info["whatsapp_source"] = find_whatsapp(page), "site (page contact)"
        if not siren:
            siren, siret = legal.find_siren(page)
    if not siren:                                  # mentions légales : SIREN, RCS, n° de TVA
        for url in legal.legal_links(same_site_links(home, base)):
            if url in links:
                continue
            page = fetch(client, url)
            if page:
                siren, siret = legal.find_siren(page)
                if siren:
                    break
    info["_siren"], info["_siret"] = siren, siret
    return info


def legal_patch(client: httpx.Client, b: dict, info: dict) -> dict:
    """Identité légale de la marque (registre de l'État), à vérifier au plus une fois tous les 6 mois."""
    checked = b.get("legal_checked_at")
    if checked and checked > datetime.now(timezone.utc) - timedelta(days=180):
        return {}
    siren = b.get("siren") or info.get("_siren")
    found = legal.lookup(client, siren, b.get("nom"), b.get("code_postal") or info.get("code_postal"))
    patch = {"legal_checked_at": datetime.now(timezone.utc)}
    if not found:
        return patch
    if found.get("siren") and not b.get("siren"):
        other = fetchone("SELECT nom FROM brands WHERE siren = %s AND id <> %s", [found["siren"], b["id"]])
        if other:                                   # une autre fiche porte déjà ce SIREN : doublon probable, on n'écrase rien
            execute("INSERT INTO activities (brand_id, type, body) VALUES (%s, 'system', %s)",
                    [b["id"], f"Même SIREN ({found['siren']}) que la fiche « {other['nom']} » : doublon possible"])
            return patch
    elif found.get("siren") != b.get("siren"):
        found.pop("siren", None)
    if info.get("_siret") and not found.get("siret"):
        found["siret"] = info["_siret"]
    patch.update(found)
    return patch


def make_client() -> httpx.Client:
    return httpx.Client(timeout=12, follow_redirects=True, max_redirects=4,
                        event_hooks={"request": [guard_request]},
                        headers={"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"})


# Site injoignable (panne, 403, délai dépassé) : on réessaie 1, 3 puis 7 jours plus tard avant d'abandonner.
# Les essais sont notés dans le journal de la fiche, ce qui évite d'ajouter une colonne.
SITE_DOWN = "Site injoignable"
MAX_SITE_TRIES = 4
RETRY_SQL = """
  LEFT JOIN LATERAL (SELECT COUNT(*) AS n, MAX(a.created_at) AS last FROM activities a
                     WHERE a.{col} = t.id AND a.type = 'system' AND a.body LIKE '{label}%%') f ON TRUE"""
RETRY_WHEN = ("(f.n = 0 OR f.last < NOW() - CASE f.n WHEN 1 THEN interval '1 day' WHEN 2 THEN interval '3 days' "
              "ELSE interval '7 days' END)")


def note_down(kind: str, row_id, tries: int) -> bool:
    """Note l'échec ; renvoie True quand on abandonne (la fiche ne sera plus réessayée)."""
    col = "brand_id" if kind == "brand" else "creator_id"
    give_up = tries >= MAX_SITE_TRIES
    nxt = {1: "demain", 2: "dans 3 jours"}.get(tries, "dans 7 jours")
    execute(f"INSERT INTO activities ({col}, type, body) VALUES (%s, 'system', %s)",
            [row_id, f"{SITE_DOWN} (essai {tries}) : " + ("abandon après plusieurs essais" if give_up else f"nouvel essai {nxt}")])
    return give_up


def enrich_brands(limit: int = 40, search_id=None, client: httpx.Client | None = None) -> int:
    cond, params = "", []
    if search_id:
        cond, params = "AND t.search_id = %s", [search_id]
    # Jamais analysées (ou injoignables à réessayer), puis rafraîchissement des fiches analysées il y a plus de 90 jours
    brands = fetchall(
        f"SELECT t.*, f.n AS site_tries FROM brands t {RETRY_SQL.format(col='brand_id', label=SITE_DOWN)} "
        f"WHERE t.domaine IS NOT NULL {cond} "
        f"AND ((t.enriched_at IS NULL AND {RETRY_WHEN}) OR t.enriched_at < NOW() - interval '90 days') "
        "ORDER BY t.enriched_at NULLS FIRST, t.created_at LIMIT %s",
        params + [limit],
    )
    if not brands:
        return 0
    own = client is None
    client = client or make_client()

    def work(b):
        manual = set(b.get("champs_manuels") or [])      # saisi à la main dans le CRM : jamais écrasé
        domain = web_domain(b["domaine"]) or b["domaine"]
        info = analyse(client, domain)
        if not info:                    # le site n'a pas répondu : ce n'est pas « analysé »
            if b.get("enriched_at"):    # rafraîchissement raté : on garde l'analyse précédente
                update_brand(b["id"], {"enriched_at": datetime.now(timezone.utc)})
            elif note_down("brand", b["id"], (b.get("site_tries") or 0) + 1):
                update_brand(b["id"], {"enriched_at": datetime.now(timezone.utc)})
            return False
        try:
            info.update(legal_patch(client, b, info))
        except Exception as e:          # registre indisponible : le reste de l'analyse est gardé
            logger.info(f"Identité légale de {domain} : {e}")
        if b.get("prenom_decideur") or b.get("nom_decideur") or b.get("email_decideur"):
            info.pop("prenom_decideur", None), info.pop("nom_decideur", None)
        patch = {k: v for k, v in info.items()
                 if v and not k.startswith("_") and k not in manual and (not b.get(k) or k == "legal_checked_at")}
        if patch.get("whatsapp") is None:
            patch.pop("whatsapp_source", None)
        if "nom" not in manual and b.get("source") != "manuel":
            nom = better_name(b.get("nom"), info.get("_name"), domain)
            if nom:
                patch["nom"] = nom
        if domain != b["domaine"] and "domaine" not in manual and \
                not fetchone("SELECT 1 FROM brands WHERE lower(domaine) = lower(%s) AND id <> %s", [domain, b["id"]]):
            patch["domaine"] = domain                     # « https://www.Lune.fr/boutique » → « lune.fr »
        patch["enriched_at"] = datetime.now(timezone.utc)
        try:
            update_brand(b["id"], patch)
        except Exception as e:          # course avec une autre fiche (même SIREN / même site) : on garde le reste
            if "uq_brands" not in str(e):
                raise
            update_brand(b["id"], {k: v for k, v in patch.items() if k not in ("siren", "domaine")})
        return len(set(patch) - {"enriched_at", "legal_checked_at"}) > 0

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            done = sum(1 for ok in pool.map(work, brands) if ok)
    finally:
        if own:
            client.close()
    logger.info(f"Sites analysés : {len(brands)}, enrichis : {done}")
    return done

"""Visite le site d'une marque (simple requête HTTP, sans navigateur) pour y trouver
un email de contact, le téléphone, les réseaux sociaux, la description, et repérer une boutique en ligne."""
import html as htmllib
import ipaddress
import logging
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx

from config import USER_AGENT
from database import execute, fetchall, update_brand
from textutils import clean_emails, email_domain, is_webmail, socials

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


def analyse(client: httpx.Client, domain: str) -> dict:
    base = f"https://{domain}"
    home = fetch(client, base) or fetch(client, f"https://www.{domain}")
    if not home:
        return {}
    found = socials(home)
    info = {
        "email_contact": pick_email(home, domain),
        "instagram_handle": pick_instagram(home),
        "linkedin_url": (LINKEDIN_RE.search(home) or [None])[0],
        "est_ecommerce": any(s in home.lower() for s in ECOMMERCE),
        "plateforme": pick_platform(home),
        "description": pick_description(home),
        "tiktok_handle": found.get("tiktok_handle"),
        "facebook_url": found.get("facebook_url"),
        "telephone": found.get("telephone"),
    }
    links = contact_links(home, base)
    if not info["email_contact"] or not info["telephone"]:
        for url in links:
            page = fetch(client, url)
            if not page:
                continue
            info["contact_url"] = info.get("contact_url") or url
            info["email_contact"] = info["email_contact"] or pick_email(page, domain)
            info["instagram_handle"] = info["instagram_handle"] or pick_instagram(page)
            info["telephone"] = info["telephone"] or socials(page).get("telephone")
            if info["email_contact"] and info["telephone"]:
                break
    return info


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
        info = analyse(client, b["domaine"])
        if not info:                    # le site n'a pas répondu : ce n'est pas « analysé »
            if b.get("enriched_at"):    # rafraîchissement raté : on garde l'analyse précédente
                update_brand(b["id"], {"enriched_at": datetime.now(timezone.utc)})
            elif note_down("brand", b["id"], (b.get("site_tries") or 0) + 1):
                update_brand(b["id"], {"enriched_at": datetime.now(timezone.utc)})
            return False
        patch = {k: v for k, v in info.items() if v and not b.get(k)}
        patch["enriched_at"] = datetime.now(timezone.utc)
        update_brand(b["id"], patch)
        return len(patch) > 1

    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            done = sum(1 for ok in pool.map(work, brands) if ok)
    finally:
        if own:
            client.close()
    logger.info(f"Sites analysés : {len(brands)}, enrichis : {done}")
    return done

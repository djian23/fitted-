"""Visite le site d'une marque (simple requête HTTP, sans navigateur) pour y trouver
un email de contact, le téléphone, les réseaux sociaux, la description, et repérer une boutique en ligne."""
import html as htmllib
import ipaddress
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx

from config import USER_AGENT
from database import fetchall, update_brand
from textutils import clean_emails, socials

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
    host = (urlparse(url).hostname or "").lower()
    if not host or "." not in host or host.endswith((".internal", ".local", ".localhost")):
        return False
    try:
        ipaddress.ip_address(host)
        return False            # jamais d'adresse IP brute
    except ValueError:
        return True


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


def pick_email(html: str, domain: str) -> str | None:
    mailtos = clean_emails(" ".join(MAILTO_RE.findall(html)))
    emails = mailtos + [e for e in clean_emails(html) if e not in mailtos]
    if not emails:
        return None
    same = [e for e in emails if e.endswith("@" + domain) or e.endswith("." + domain)]
    pool = same or emails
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
                        headers={"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"})


def enrich_brands(limit: int = 40, search_id=None, client: httpx.Client | None = None) -> int:
    cond, params = "", []
    if search_id:
        cond, params = "AND search_id = %s", [search_id]
    brands = fetchall(
        f"SELECT * FROM brands "
        f"WHERE enriched_at IS NULL AND domaine IS NOT NULL {cond} ORDER BY created_at LIMIT %s",
        params + [limit],
    )
    if not brands:
        return 0
    own = client is None
    client = client or make_client()

    def work(b):
        info = analyse(client, b["domaine"])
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

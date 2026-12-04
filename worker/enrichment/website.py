"""
Enrichit les marques en crawlant leur site web :
- Email de contact
- @instagram / LinkedIn
- Détection e-commerce (Shopify, WooCommerce)
"""
import re
import logging
import asyncio
from crawl4ai import AsyncWebCrawler
from database import get_db

logger = logging.getLogger(__name__)

EMAIL_RE     = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
INSTAGRAM_RE = re.compile(r'instagram\.com/([a-zA-Z0-9_.]{2,30})')
LINKEDIN_RE  = re.compile(r'linkedin\.com/company/([a-zA-Z0-9_\-]+)')

ECOMMERCE_SIGNALS = [
    "cdn.shopify.com",
    "shopify.com/s/files",
    "woocommerce",
    "panier",
    "add-to-cart",
    "checkout",
    "boutique",
]

def detect_ecommerce(html: str) -> bool:
    html_lower = html.lower()
    return any(signal in html_lower for signal in ECOMMERCE_SIGNALS)

def extract_instagram(html: str) -> str | None:
    matches = INSTAGRAM_RE.findall(html)
    # Exclure les handles génériques
    exclude = {"p", "share", "sharer", "login", "stories", "explore", "reel", "reels"}
    for handle in matches:
        if handle.lower() not in exclude and len(handle) > 2:
            return handle.lower()
    return None

def extract_emails(html: str) -> list[str]:
    emails = EMAIL_RE.findall(html)
    # Filtrer les emails génériques
    exclude_domains = {"sentry.io", "example.com", "schema.org", "w3.org", "font"}
    return [
        e.lower() for e in set(emails)
        if not any(d in e.lower() for d in exclude_domains)
        and len(e) < 80
    ]

async def crawl_website(url: str) -> dict:
    if not url.startswith("http"):
        url = f"https://{url}"
    try:
        async with AsyncWebCrawler(verbose=False) as crawler:
            result = await crawler.arun(url=url, timeout=15)
            html = result.html or ""
            markdown = result.markdown or ""
            combined = html + " " + markdown
            emails = extract_emails(combined)
            # Préférer les emails de contact (contact@, hello@, info@, bonjour@)
            contact_email = next(
                (e for e in emails if any(p in e for p in ["contact", "hello", "info", "bonjour", "collab"])),
                emails[0] if emails else None
            )
            return {
                "email_contact": contact_email,
                "all_emails": emails[:5],
                "instagram_handle": extract_instagram(combined),
                "linkedin_url": (LINKEDIN_RE.search(combined) or type("m", (), {"group": lambda s, n: None})()).group(1),
                "est_ecommerce": detect_ecommerce(html),
            }
    except Exception as e:
        logger.debug(f"crawl_website {url}: {e}")
        return {}

def enrich_brands_websites(limit: int = 50):
    """Enrichit les marques avec un domaine mais sans email."""
    db = get_db()
    result = (
        db.table("brands")
        .select("id, domaine")
        .is_("email_contact", "null")
        .not_.is_("domaine", "null")
        .limit(limit)
        .execute()
    )
    brands = result.data or []
    if not brands:
        logger.info("Aucune marque à enrichir")
        return 0

    async def run_all():
        enriched = 0
        for brand in brands:
            domain = brand.get("domaine")
            if not domain:
                continue
            info = await crawl_website(domain)
            if info:
                update = {k: v for k, v in info.items() if v and k != "all_emails"}
                if update:
                    db.table("brands").update(update).eq("id", brand["id"]).execute()
                    enriched += 1
        return enriched

    enriched = asyncio.run(run_all())
    logger.info(f"Enrichissement sites web: {enriched} marques mises à jour")
    return enriched

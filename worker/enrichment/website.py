import re
import logging
import asyncio
from crawl4ai import AsyncWebCrawler
from database import get_brands_for_enrichment, update_brand

logger = logging.getLogger(__name__)

EMAIL_RE     = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
INSTAGRAM_RE = re.compile(r'instagram\.com/([a-zA-Z0-9_.]{2,30})')
LINKEDIN_RE  = re.compile(r'linkedin\.com/company/([a-zA-Z0-9_\-]+)')
ECOMMERCE_SIGNALS = ["cdn.shopify.com", "shopify.com/s/files", "woocommerce", "add-to-cart", "panier"]

def detect_ecommerce(html: str) -> bool:
    return any(s in html.lower() for s in ECOMMERCE_SIGNALS)

def extract_instagram(html: str) -> str | None:
    exclude = {"p", "share", "sharer", "login", "stories", "explore", "reel", "reels"}
    for handle in INSTAGRAM_RE.findall(html):
        if handle.lower() not in exclude and len(handle) > 2:
            return handle.lower()
    return None

def extract_contact_email(html: str) -> str | None:
    emails = set(EMAIL_RE.findall(html))
    exclude_domains = {"sentry.io", "example.com", "schema.org", "w3.org"}
    clean = [
        e.lower() for e in emails
        if not any(d in e.lower() for d in exclude_domains) and len(e) < 80
    ]
    priority = ["contact", "hello", "info", "bonjour", "collab", "partenariat"]
    return next((e for e in clean if any(p in e for p in priority)), clean[0] if clean else None)

async def crawl_website(url: str) -> dict:
    if not url.startswith("http"):
        url = f"https://{url}"
    try:
        async with AsyncWebCrawler(verbose=False) as crawler:
            result  = await crawler.arun(url=url, timeout=15)
            combined = (result.html or "") + " " + (result.markdown or "")
            m = LINKEDIN_RE.search(combined)
            return {
                "email_contact":    extract_contact_email(combined),
                "instagram_handle": extract_instagram(combined),
                "linkedin_url":     m.group(0) if m else None,
                "est_ecommerce":    detect_ecommerce(result.html or ""),
                "enriched_at":      "NOW()",
            }
    except Exception as e:
        logger.debug(f"crawl_website {url}: {e}")
        return {}

def enrich_brands_websites(limit: int = 50):
    brands = get_brands_for_enrichment(limit)
    if not brands:
        return 0

    async def run_all():
        enriched = 0
        for brand in brands:
            info = await crawl_website(brand["domaine"])
            update = {k: v for k, v in info.items() if v and v != "NOW()"}
            if info.get("enriched_at"):
                update["enriched_at"] = "NOW()"
            if update:
                update_brand(brand["id"], {k: v for k, v in update.items() if v != "NOW()"})
                enriched += 1
        return enriched

    enriched = asyncio.run(run_all())
    logger.info(f"Enrichissement sites: {enriched} marques mises à jour")
    return enriched

"""
Scrape les marques actives sur Meta Ad Library (pubs actives en France).
Nécessite META_ACCESS_TOKEN (token utilisateur Meta).
"""
import httpx
import time
import logging
from config import META_ACCESS_TOKEN
from database import upsert_brand

logger = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com/v19.0/ads_archive"

SEARCH_TERMS = [
    "mode", "beauté", "cosmétiques", "lifestyle", "sport",
    "food", "nutrition", "accessoires", "déco", "maison",
]

def fetch_ads(search_term: str, after_cursor: str = None) -> dict:
    params = {
        "access_token": META_ACCESS_TOKEN,
        "search_terms": search_term,
        "ad_reached_countries": '["FR"]',
        "ad_active_status": "ACTIVE",
        "ad_type": "ALL",
        "fields": "page_name,page_id,ad_creative_body,ad_snapshot_url",
        "limit": 50,
    }
    if after_cursor:
        params["after"] = after_cursor
    resp = httpx.get(GRAPH_URL, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()

def scrape_ad_library(max_per_term: int = 200):
    """Récupère les pages qui diffusent des pubs en France et les marque."""
    if not META_ACCESS_TOKEN:
        logger.warning("META_ACCESS_TOKEN non configuré, skip Ad Library")
        return 0

    seen_page_ids = set()
    total = 0

    for term in SEARCH_TERMS:
        cursor = None
        fetched = 0
        while fetched < max_per_term:
            try:
                data = fetch_ads(term, cursor)
                ads = data.get("data", [])
                if not ads:
                    break

                for ad in ads:
                    page_id = ad.get("page_id")
                    if not page_id or page_id in seen_page_ids:
                        continue
                    seen_page_ids.add(page_id)

                    page_name = ad.get("page_name", "")
                    brand = {
                        "nom": page_name,
                        "instagram_handle": None,
                        "a_pub_meta": True,
                        "source": "ad_library",
                        "status": "discovered",
                        "score": 1,
                    }
                    upsert_brand(brand)
                    fetched += 1
                    total += 1

                paging = data.get("paging", {})
                cursor = paging.get("cursors", {}).get("after")
                if not cursor:
                    break

                time.sleep(0.5)

            except httpx.HTTPStatusError as e:
                logger.error(f"Ad Library error term={term}: {e.response.status_code}")
                break
            except Exception as e:
                logger.error(f"Ad Library error term={term}: {e}")
                break

    logger.info(f"Ad Library: {total} marques importées")
    return total

"""
Scrape les commerces via Outscraper Google Maps API.
500 résultats gratuits/mois, ~$3/1000 ensuite.
"""
import httpx
import time
import logging
from config import OUTSCRAPER_API_KEY, TARGET_CITIES
from database import upsert_brand

logger = logging.getLogger(__name__)

OUTSCRAPER_URL = "https://api.app.outscraper.com/maps/search-v3"

SEARCH_QUERIES = [
    "boutique mode", "cosmétiques", "beauté", "sport",
    "concept store", "épicerie fine", "accessoires mode",
]

def search_places(query: str, city: str, limit: int = 20) -> list:
    headers = {"X-API-KEY": OUTSCRAPER_API_KEY}
    params = {
        "query": f"{query} {city} France",
        "limit": limit,
        "language": "fr",
        "region": "FR",
        "fields": "name,site,phone,full_address,rating,reviews,category",
    }
    resp = httpx.get(OUTSCRAPER_URL, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data.get("data", [[]])[0] if data.get("data") else []

def extract_domain(url: str) -> str | None:
    if not url:
        return None
    try:
        import tldextract
        ext = tldextract.extract(url)
        if ext.domain and ext.suffix:
            return f"{ext.domain}.{ext.suffix}"
    except Exception:
        pass
    return None

def scrape_google_maps(max_per_query: int = 20):
    if not OUTSCRAPER_API_KEY:
        logger.warning("OUTSCRAPER_API_KEY non configuré, skip Google Maps")
        return 0

    total = 0
    for query in SEARCH_QUERIES:
        for city in TARGET_CITIES[:3]:  # Limiter les villes pour rester dans le quota gratuit
            try:
                places = search_places(query, city, max_per_query)
                for place in places:
                    site = place.get("site", "")
                    rating = place.get("rating", 0) or 0
                    reviews = place.get("reviews", 0) or 0

                    # Filtre qualité
                    if rating < 3.5 or reviews < 10 or not site:
                        continue

                    brand = {
                        "nom": place.get("name", ""),
                        "domaine": extract_domain(site),
                        "ville": city,
                        "source": "google_maps",
                        "status": "discovered",
                        "score": 1,
                    }
                    if brand["nom"] and brand["domaine"]:
                        upsert_brand(brand)
                        total += 1

                time.sleep(1)
            except Exception as e:
                logger.error(f"Google Maps error query={query} city={city}: {e}")

    logger.info(f"Google Maps: {total} marques importées")
    return total

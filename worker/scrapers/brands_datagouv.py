"""
Scrape les entreprises françaises via l'API data.gouv (Recherche Entreprises).
Gratuit, sans clé, ~7 req/s.
"""
import httpx
import time
import logging
from config import TARGET_NAF_CODES, TARGET_CITIES
from database import upsert_brand

logger = logging.getLogger(__name__)

API_URL = "https://recherche-entreprises.api.gouv.fr/search"

# Formes juridiques : SAS, SARL, SA (exclut micro-entreprises et associations)
TARGET_LEGAL_FORMS = ["5505", "5710", "5720", "5499", "5443"]

def fetch_companies(naf_code: str, page: int = 1) -> dict:
    params = {
        "activite_principale": naf_code,
        "categorie_juridique": ",".join(TARGET_LEGAL_FORMS),
        "etat_administratif": "A",  # Actives seulement
        "limite": 25,
        "page": page,
    }
    resp = httpx.get(API_URL, params=params, timeout=10)
    resp.raise_for_status()
    return resp.json()

def extract_dirigeant(dirigeants: list) -> tuple[str, str]:
    """Retourne (prenom, nom) du premier dirigeant personne physique."""
    for d in dirigeants:
        if d.get("type_dirigeant") == "personne physique":
            return d.get("prenoms", ""), d.get("nom", "")
    return "", ""

def scrape_new_companies(max_per_naf: int = 100):
    """Scrape les sociétés récentes par code NAF et les insère dans Supabase."""
    total = 0
    for naf in TARGET_NAF_CODES:
        page = 1
        fetched = 0
        while fetched < max_per_naf:
            try:
                data = fetch_companies(naf, page)
                results = data.get("results", [])
                if not results:
                    break

                for company in results:
                    siege = company.get("siege", {})
                    dirigeants = company.get("dirigeants", [])
                    prenom, nom_dir = extract_dirigeant(dirigeants)

                    brand = {
                        "siren": company.get("siren"),
                        "nom": company.get("nom_complet", ""),
                        "code_naf": naf,
                        "secteur": company.get("libelle_activite_principale", ""),
                        "ville": siege.get("libelle_commune", ""),
                        "date_creation": company.get("date_creation"),
                        "prenom_decideur": prenom,
                        "nom_decideur": nom_dir,
                        "source": "data_gouv",
                        "status": "discovered",
                        "score": 0,
                    }

                    # Domaine depuis adresse email éventuelle ou site
                    if siege.get("siret"):
                        brand["siren"] = company.get("siren")

                    upsert_brand(brand)
                    fetched += 1
                    total += 1

                page += 1
                time.sleep(0.15)  # ~7 req/s max

            except Exception as e:
                logger.error(f"data.gouv error naf={naf} page={page}: {e}")
                break

    logger.info(f"data.gouv: {total} sociétés importées")
    return total

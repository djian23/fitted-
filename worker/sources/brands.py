"""Recherche de marques d'un domaine, sur 4 sources au choix :
instagram (comptes pro via HikerAPI), google_maps (Outscraper), meta_ads (Meta Ad Library),
registre (Recherche d'entreprises, data.gouv — gratuit et sans clé)."""
import logging
import time

import httpx

from config import USER_AGENT
from database import fetchall, upsert_brand
from domains import CITIES
from sources.creators import remember
from textutils import first_email, french_signal, web_domain

logger = logging.getLogger(__name__)

OUTSCRAPER_URL = "https://api.outscraper.cloud/google-maps-search"
META_URL = "https://graph.facebook.com/v23.0/ads_archive"
REGISTRE_URL = "https://recherche-entreprises.api.gouv.fr/search"
# SAS, SASU, SARL, EURL, SA à conseil d'administration
LEGAL_FORMS = "5710,5720,5499,5498,5599"


class SourceError(RuntimeError):
    """Erreur lisible par l'utilisateur (clé manquante, quota…)."""


def _save(brand: dict, search: dict, stats: dict):
    brand.update(secteur=search["domaine"], search_id=search["id"])
    row, created = upsert_brand(brand)
    seen = search.setdefault("_seen", set())          # une marque ne compte qu'une fois par recherche
    if row and row["id"] not in seen:
        seen.add(row["id"])
        stats["found"] += 1
        stats["new"] += int(created)


# ── Instagram ─────────────────────────────────────────────────────────────────

def from_instagram(hiker, search: dict, preset: dict, limit: int) -> dict:
    stats = {"checked": 0, "found": 0, "new": 0}
    ville = (search.get("ville") or "").strip()
    seen: dict[str, None] = {}
    for q in preset["ig"]:
        users, _ = hiker.search_accounts(f"{q} {ville}".strip())
        for u in users:
            handle = (u.get("username") or "").lower()
            if handle and not u.get("is_private"):
                seen.setdefault(handle)
        if len(seen) >= limit * 4:
            break
    handles = list(seen)
    known = {r["h"] for r in fetchall(
        "SELECT lower(instagram_handle) AS h FROM brands WHERE lower(instagram_handle) = ANY(%s) "
        "UNION SELECT handle FROM instagram_checked WHERE handle = ANY(%s) AND checked_at > NOW() - interval '30 days'",
        [handles, handles])} if handles else set()
    for handle in handles:
        if stats["found"] >= limit or stats["checked"] >= limit * 4:
            break
        if handle in known:
            continue
        p = hiker.user(handle)
        stats["checked"] += 1
        if not p:
            continue
        followers = p.get("follower_count") or 0
        bio = p.get("biography") or ""
        is_pro = p.get("is_business") or p.get("account_type") == 2
        if not is_pro or followers < 1000 or p.get("is_private"):
            remember(handle, followers, "pas_une_marque")
            continue
        if french_signal(f"{bio} {p.get('city_name') or ''} {p.get('external_url') or ''}") < 0:
            remember(handle, followers, "etranger")
            continue
        _save({
            "nom": p.get("full_name") or handle,
            "instagram_handle": handle,
            "instagram_pk": str(p.get("pk") or p.get("id") or ""),
            "instagram_followers": followers,
            "domaine": web_domain(p.get("external_url")),
            "email_contact": (p.get("public_email") or "").lower() or first_email(bio),
            "telephone": p.get("public_phone_number") or p.get("contact_phone_number"),
            "ville": p.get("city_name") or ville or None,
            "categorie": p.get("category_name") or p.get("category") or p.get("business_category_name"),
            "description": bio or None,
            "adresse": p.get("address_street") or None,
            "source": "instagram",
        }, search, stats)
    return stats


# ── Google Maps (Outscraper) ──────────────────────────────────────────────────

def maps_places(client: httpx.Client, key: str, query: str, limit: int) -> list[dict]:
    headers = {"X-API-KEY": key}
    r = client.get(OUTSCRAPER_URL, headers=headers, timeout=150, params={
        "query": query, "limit": limit, "language": "fr", "region": "FR", "async": "false"})
    if r.status_code in (401, 403):
        raise SourceError("Clé Outscraper refusée")
    if r.status_code == 402:
        raise SourceError("Crédit Outscraper épuisé")
    if r.status_code == 204:
        return []
    if r.status_code not in (200, 202):
        raise SourceError(f"Outscraper a répondu {r.status_code}")
    body = r.json()
    for _ in range(18):                       # réponse asynchrone : on attend le résultat
        if body.get("status") != "Pending" or not body.get("results_location"):
            break
        time.sleep(5)
        body = client.get(body["results_location"], headers=headers, timeout=30).json()
    data = body.get("data") or []
    return [p for group in data for p in (group if isinstance(group, list) else [group]) if isinstance(p, dict)]


def from_google_maps(client: httpx.Client, key: str, search: dict, preset: dict, limit: int) -> dict:
    if not key:
        raise SourceError("Clé Outscraper manquante (Réglages → Intégrations)")
    stats = {"checked": 0, "found": 0, "new": 0}
    ville = (search.get("ville") or "France").strip()
    queries = preset["maps"][:3]
    per_query = max(10, -(-limit // max(1, len(queries))))
    for q in queries:
        if stats["found"] >= limit:
            break
        for place in maps_places(client, key, f"{q}, {ville}, France" if ville != "France" else f"{q}, France", per_query):
            stats["checked"] += 1
            domain = web_domain(place.get("site") or place.get("website"))
            rating = place.get("rating") or 0
            if not place.get("name") or not domain or (rating and rating < 3.5):
                continue
            if place.get("business_status") not in (None, "", "OPERATIONAL"):
                continue
            _save({
                "nom": place["name"],
                "domaine": domain,
                "telephone": place.get("phone"),
                "ville": place.get("city") or (ville if ville != "France" else None),
                "categorie": place.get("category") or place.get("type"),
                "description": place.get("description") or None,
                "adresse": place.get("full_address") or None,
                "note_google": rating or None,
                "avis_google": place.get("reviews") or None,
                "source": "google_maps",
            }, search, stats)
    return stats


# ── Meta Ad Library ───────────────────────────────────────────────────────────

def from_meta_ads(client: httpx.Client, token: str, search: dict, preset: dict, limit: int) -> dict:
    if not token:
        raise SourceError("Jeton Meta manquant (Réglages → Intégrations)")
    stats = {"checked": 0, "found": 0, "new": 0}
    pages: dict[str, str] = {}
    for term in preset["ads"][:3]:
        r = client.get(META_URL, timeout=30, params={
            "access_token": token, "search_terms": term, "ad_reached_countries": '["FR"]',
            "ad_active_status": "ACTIVE", "ad_type": "ALL", "fields": "page_id,page_name", "limit": 100})
        if r.status_code != 200:
            try:
                msg = r.json()["error"]["message"]
            except Exception:
                msg = f"code {r.status_code}"
            raise SourceError(f"Meta Ad Library : {msg}")
        for ad in r.json().get("data", []):
            stats["checked"] += 1
            if ad.get("page_id") and ad.get("page_name"):
                pages.setdefault(str(ad["page_id"]), ad["page_name"])
        if len(pages) >= limit:
            break
    for page_id, name in list(pages.items())[:limit]:
        _save({"nom": name, "meta_page_id": page_id, "a_pub_meta": True, "source": "meta_ads"}, search, stats)
    return stats


# ── Registre des sociétés (data.gouv) ─────────────────────────────────────────

def _dirigeant(dirigeants: list) -> tuple[str | None, str | None]:
    for d in dirigeants or []:
        if d.get("type_dirigeant") == "personne physique" and d.get("nom"):
            prenom = (d.get("prenoms") or "").split(" ")[0].split(",")[0].strip().title() or None
            return prenom, d["nom"].title()
    return None, None


def from_registre(client: httpx.Client, search: dict, preset: dict, limit: int) -> dict:
    if not preset["naf"]:
        raise SourceError("Pas de code d'activité connu pour ce domaine : choisis une autre source")
    stats = {"checked": 0, "found": 0, "new": 0}
    params = {"activite_principale": ",".join(preset["naf"]), "nature_juridique": LEGAL_FORMS,
              "etat_administratif": "A", "per_page": 25}
    dep = CITIES.get((search.get("ville") or "").strip().lower())
    if dep:
        params["departement"] = dep
    for page in range(1, 9):
        if stats["found"] >= limit:
            break
        r = client.get(REGISTRE_URL, params={**params, "page": page}, timeout=20,
                       headers={"User-Agent": USER_AGENT})
        if r.status_code == 429:
            time.sleep(2)
            continue
        if r.status_code != 200:
            raise SourceError(f"Registre des sociétés : réponse {r.status_code}")
        body = r.json()
        for c in body.get("results", []):
            if stats["found"] >= limit:
                break
            stats["checked"] += 1
            siege = c.get("siege") or {}
            prenom, nom = _dirigeant(c.get("dirigeants"))
            name = siege.get("nom_commercial") or (siege.get("liste_enseignes") or [None])[0] or c.get("nom_complet")
            if not c.get("siren") or not name:
                continue
            _save({
                "siren": c["siren"], "nom": name.title() if name.isupper() else name,
                "code_naf": (c.get("activite_principale") or "")[:6] or None,
                "ville": (siege.get("libelle_commune") or "").title() or None,
                "adresse": (siege.get("adresse") or "").title() or None,
                "date_creation": c.get("date_creation"),
                "prenom_decideur": prenom, "nom_decideur": nom,
                "source": "registre",
            }, search, stats)
        if page >= (body.get("total_pages") or 1):
            break
        time.sleep(0.2)
    return stats

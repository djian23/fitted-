"""Recherche de marques d'un domaine, sur 4 sources au choix :
instagram (comptes pro via HikerAPI), google_maps (Outscraper), meta_ads (Meta Ad Library),
registre (Recherche d'entreprises, data.gouv — gratuit et sans clé)."""
import logging
import re
import time
from collections import Counter
from datetime import datetime, timezone

import httpx

import keywords as kw
from config import USER_AGENT
from database import fetchall, upsert_brand
from domains import CITIES
from sources.creators import remember
from textutils import first_email, french_signal, socials, web_domain

logger = logging.getLogger(__name__)

OUTSCRAPER_URL = "https://api.outscraper.cloud/google-maps-search"
META_URL = "https://graph.facebook.com/v23.0/ads_archive"
REGISTRE_URL = "https://recherche-entreprises.api.gouv.fr/search"
# SAS, SASU, SARL, EURL, SA à conseil d'administration
LEGAL_FORMS = "5710,5720,5499,5498,5599"


class SourceError(RuntimeError):
    """Erreur lisible par l'utilisateur (clé manquante, quota…)."""


def _save(brand: dict, search: dict, stats: dict) -> tuple[bool, bool]:
    """Enregistre la marque (jamais si elle est sur la liste d'opposition). Retourne (comptée, créée)."""
    if kw.suppressed(email=brand.get("email_contact"), domain=brand.get("domaine"), instagram=brand.get("instagram_handle")):
        stats["opposition"] = stats.get("opposition", 0) + 1
        return False, False
    brand.update(secteur=search["domaine"], search_id=search["id"])
    row, created = upsert_brand(brand)
    seen = search.setdefault("_seen", set())          # une marque ne compte qu'une fois par recherche
    if row and row["id"] not in seen:
        seen.add(row["id"])
        stats["found"] += 1
        stats["new"] += int(created)
        return True, bool(created)
    return False, False


def _excluded(stats: dict, runs, keyword: str, why: str | None) -> bool:
    if why:
        stats["excluded"] = stats.get("excluded", 0) + 1
        runs.add(keyword, excluded=1)
    return bool(why)


def _plan(search: dict, preset: dict, key: str, source: str, fmt=lambda q: q) -> tuple[list[str], dict]:
    """Requêtes de la source, dans l'ordre de passage (à la main d'abord, puis par rendement), et pages à reprendre."""
    queries = list(dict.fromkeys(fmt(q) for q in preset.get(key) or []))
    manual = [fmt(q) for q in (preset.get("manuels") or {}).get(key) or []]
    order = kw.order_keywords("brand", search.get("domaine"), source, queries, manual)
    return order, kw.last_cursors("brand", search.get("domaine"), source, order)


# ── Instagram ─────────────────────────────────────────────────────────────────

def from_instagram(hiker, search: dict, preset: dict, limit: int) -> dict:
    stats = {"checked": 0, "found": 0, "new": 0, "excluded": 0}
    ville = (search.get("ville") or "").strip()
    domaine = search.get("domaine")
    order, cursors = _plan(search, preset, "ig", "instagram_search", lambda q: f"{q} {ville}".strip())
    runs = kw.Runs(search, "brand", "instagram_search")
    seen: dict[str, str] = {}                       # compte → requête qui l'a trouvé
    rejected: set[str] = set()
    try:
        for q in order:
            before = hiker.requests
            users, token = hiker.search_accounts(q, cursors.get(q))
            if not users and cursors.get(q):            # page mémorisée périmée : on repart du début
                users, token = hiker.search_accounts(q)
            runs.add(q, calls=hiker.requests - before)
            runs.cursor(q, token)
            for u in users:
                handle = (u.get("username") or "").lower()
                if not handle or u.get("is_private") or handle in seen or handle in rejected:
                    continue
                # niveau 0 : le nom suffit parfois à écarter le compte, sans payer son profil
                if _excluded(stats, runs, q, kw.exclusion_reason(handle.replace(".", " "), domaine, "brand",
                                                                 name=u.get("full_name"))):
                    rejected.add(handle)
                    continue
                seen[handle] = q
            if len(seen) >= limit * 4:
                break
        handles = list(seen)
        # déjà en base, déjà écarté par la recherche de marques (pas par celle de créateurs : bug B5), ou en opposition
        known = {r["h"] for r in fetchall(
            "SELECT lower(instagram_handle) AS h FROM brands WHERE lower(instagram_handle) = ANY(%s) "
            "UNION SELECT handle FROM instagram_checked WHERE handle = ANY(%s) AND checked_at > NOW() - interval '30 days' "
            "AND COALESCE(verdict, '') <> 'hors_taille' AND COALESCE(verdict, '') NOT LIKE 'exclu:%%'",
            [handles, handles])} if handles else set()
        known |= kw.suppressed_handles(handles)
        for handle in handles:
            if stats["found"] >= limit or stats["checked"] >= limit * 4:
                break
            if handle in known:
                continue
            q = seen[handle]
            before = hiker.requests
            p = hiker.user(handle)
            runs.add(q, calls=hiker.requests - before)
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
            categorie = p.get("category_name") or p.get("category") or p.get("business_category_name")
            why = kw.exclusion_reason(f"{bio} {categorie or ''} {p.get('external_url') or ''}", domaine, "brand",
                                      name=p.get("full_name") or handle)
            if _excluded(stats, runs, q, why):
                remember(handle, followers, f"exclu_marque:{why}")
                if kw.is_refusal(why):
                    kw.add_suppression("instagram", handle, "refus affiché dans la bio")
                continue
            links = " ".join((l.get("url") or "") for l in (p.get("bio_links") or []) if isinstance(l, dict))
            saved, created = _save({
                "nom": p.get("full_name") or handle,
                "instagram_handle": handle,
                "instagram_pk": str(p.get("pk") or p.get("id") or ""),
                "instagram_followers": followers,
                "domaine": web_domain(p.get("external_url")) or next(
                    (d for d in (web_domain(l.get("url")) for l in (p.get("bio_links") or []) if isinstance(l, dict)) if d), None),
                "email_contact": (p.get("public_email") or "").lower() or first_email(bio),
                "telephone": p.get("public_phone_number") or p.get("contact_phone_number"),
                "ville": p.get("city_name") or ville or None,
                "categorie": categorie,
                "description": bio or None,
                "adresse": p.get("address_street") or None,
                "code_postal": p.get("zip") or None,
                "tiktok_handle": socials(f"{bio} {links}").get("tiktok_handle"),
                "signaux": kw.find_signals(f"{bio} {categorie or ''}", domaine, "brand") or None,
                "source_keyword": q,
                "source": "instagram",
            }, search, stats)
            if saved:
                runs.add(q, found=1, new=int(created))
    finally:
        runs.save()
    return stats


# ── Google Maps (Outscraper) ──────────────────────────────────────────────────

def maps_places(client: httpx.Client, key: str, query: str, limit: int, skip: int = 0) -> list[dict]:
    headers = {"X-API-KEY": key}
    params = {"query": query, "limit": limit, "language": "fr", "region": "FR", "async": "false"}
    if skip:
        params["skip"] = skip                 # reprise : les premiers résultats ont déjà été payés
    r = client.get(OUTSCRAPER_URL, headers=headers, timeout=150, params=params)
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
    stats = {"checked": 0, "found": 0, "new": 0, "excluded": 0}
    ville = (search.get("ville") or "France").strip()
    domaine = search.get("domaine")
    fmt = (lambda q: f"{q}, {ville}, France") if ville != "France" else (lambda q: f"{q}, France")
    order, cursors = _plan(search, preset, "maps", "google_maps", fmt)
    queries = order[:3]                          # 3 requêtes par passage ; les autres tournent aux passages suivants
    per_query = max(10, -(-limit // max(1, len(queries))))
    runs = kw.Runs(search, "brand", "google_maps")
    try:
        for q in queries:
            if stats["found"] >= limit:
                break
            skip = int(cursors.get(q) or 0) if str(cursors.get(q) or "").isdigit() else 0
            places = maps_places(client, key, q, per_query, skip)
            runs.add(q, calls=len(places))        # Outscraper facture au résultat renvoyé
            # page suivante (Outscraper avance par multiples de 20) ; aucune si la liste est épuisée
            runs.cursor(q, -(-(skip + len(places)) // 20) * 20 if len(places) >= per_query else None)
            for place in places:
                stats["checked"] += 1
                domain = web_domain(place.get("site") or place.get("website"))
                rating = place.get("rating") or 0
                if not place.get("name") or not domain or (rating and rating < 3.5):
                    continue
                if place.get("business_status") not in (None, "", "OPERATIONAL"):
                    continue
                categorie = place.get("category") or place.get("type")
                text = f"{categorie or ''} {place.get('description') or ''} {place.get('site') or ''}"
                if _excluded(stats, runs, q, kw.exclusion_reason(text, domaine, "brand", name=place["name"])):
                    continue
                saved, created = _save({
                    "nom": place["name"],
                    "domaine": domain,
                    "telephone": place.get("phone"),
                    "ville": place.get("city") or (ville if ville != "France" else None),
                    "categorie": categorie,
                    "description": place.get("description") or None,
                    "adresse": place.get("full_address") or None,
                    "note_google": rating or None,
                    "avis_google": place.get("reviews") or None,
                    "code_postal": str(place.get("postal_code") or "") or None,
                    "google_maps_url": place.get("location_link") or None,
                    "email_contact": first_email(str(place.get("email_1") or "")),
                    "facebook_url": place.get("facebook") or None,
                    "instagram_handle": socials_instagram(place.get("instagram")),
                    "signaux": kw.find_signals(f"{categorie or ''} {place.get('description') or ''}", domaine, "brand") or None,
                    "source_keyword": q,
                    "source": "google_maps",
                }, search, stats)
                if saved:
                    runs.add(q, found=1, new=int(created))
    finally:
        runs.save()
    return stats


def socials_instagram(url) -> str | None:
    m = re.search(r"instagram\.com/([a-zA-Z0-9_.]{2,30})", str(url or ""))
    return m.group(1).lower().strip(".") if m else None


# ── Meta Ad Library ───────────────────────────────────────────────────────────

DOMAIN_LIKE = re.compile(r"^[a-z0-9][a-z0-9.\-]*\.[a-z]{2,12}(/\S*)?$")
META_FIELDS = "page_id,page_name,ad_creative_link_captions"


def _meta_ads(client: httpx.Client, token: str, term: str, fields: str, after: str | None = None) -> httpx.Response:
    params = {"access_token": token, "search_terms": term, "ad_reached_countries": '["FR"]',
              "ad_active_status": "ACTIVE", "ad_type": "ALL", "fields": fields, "limit": 100}
    if after:
        params["after"] = after               # reprise à la page suivante
    return client.get(META_URL, timeout=30, params=params)


def from_meta_ads(client: httpx.Client, token: str, search: dict, preset: dict, limit: int) -> dict:
    if not token:
        raise SourceError("Jeton Meta manquant (Réglages → Intégrations)")
    stats = {"checked": 0, "found": 0, "new": 0, "excluded": 0}
    domaine = search.get("domaine")
    order, cursors = _plan(search, preset, "ads", "meta_ads")
    runs = kw.Runs(search, "brand", "meta_ads")
    pages: dict[str, str] = {}
    page_term: dict[str, str] = {}
    ads_count: Counter = Counter()
    sites: dict[str, Counter] = {}
    fields = META_FIELDS
    try:
        for term in order[:3]:
            after = cursors.get(term)
            r = _meta_ads(client, token, term, fields, after)
            calls = 1
            if r.status_code == 400 and after:            # page mémorisée périmée : on repart du début
                after = None
                r = _meta_ads(client, token, term, fields)
                calls += 1
            if r.status_code == 400 and fields != "page_id,page_name":
                fields = "page_id,page_name"          # champ refusé : on garde l'essentiel
                r = _meta_ads(client, token, term, fields, after)
                calls += 1
            runs.add(term, calls=calls)
            if r.status_code != 200:
                try:
                    msg = r.json()["error"]["message"]
                except Exception:
                    msg = f"code {r.status_code}"
                raise SourceError(f"Meta Ad Library : {msg}")
            body = r.json()
            paging = body.get("paging") or {}
            runs.cursor(term, (paging.get("cursors") or {}).get("after") if paging.get("next") else None)
            for ad in body.get("data", []):
                stats["checked"] += 1
                if ad.get("page_id") and ad.get("page_name"):
                    pid = str(ad["page_id"])
                    pages.setdefault(pid, ad["page_name"])
                    page_term.setdefault(pid, term)
                    ads_count[pid] += 1
                    for cap in ad.get("ad_creative_link_captions") or []:      # le site affiché sous la pub
                        cap = str(cap).strip().lower()
                        domain = web_domain(cap) if DOMAIN_LIKE.match(cap) else None
                        if domain:
                            sites.setdefault(pid, Counter())[domain] += 1
            if len(pages) >= limit:
                break
        kept = 0
        for page_id, name in pages.items():
            if kept >= limit:
                break
            term = page_term[page_id]
            # grandes enseignes (Temu, Shein…), agences, médias : écartés avant d'entrer dans la base
            if _excluded(stats, runs, term, kw.exclusion_reason("", domaine, "brand", name=name)):
                continue
            kept += 1
            site = sites[page_id].most_common(1)[0][0] if page_id in sites else None
            saved, created = _save({"nom": name, "meta_page_id": page_id, "a_pub_meta": True, "nb_pubs_meta": ads_count[page_id],
                                    "domaine": site, "source_keyword": term, "source": "meta_ads"}, search, stats)
            if saved:
                runs.add(term, found=1, new=int(created))
    finally:
        runs.save()
    return stats


# ── Registre des sociétés (data.gouv) ─────────────────────────────────────────

def _dirigeant(dirigeants: list) -> tuple[str | None, str | None]:
    for d in dirigeants or []:
        if d.get("type_dirigeant") == "personne physique" and d.get("nom"):
            prenom = (d.get("prenoms") or "").split(" ")[0].split(",")[0].strip().title() or None
            return prenom, d["nom"].title()
    return None, None


EFFECTIFS = {"NN": "Aucun salarié", "00": "Aucun salarié", "01": "1 à 2 salariés", "02": "3 à 5 salariés",
             "03": "6 à 9 salariés", "11": "10 à 19 salariés", "12": "20 à 49 salariés", "21": "50 à 99 salariés",
             "22": "100 à 199 salariés", "31": "200 à 249 salariés", "32": "250 à 499 salariés",
             "41": "500 à 999 salariés", "42": "1 000 à 1 999 salariés", "51": "2 000 à 4 999 salariés",
             "52": "5 000 à 9 999 salariés", "53": "10 000 salariés et plus"}


def _legal_title(text: str | None) -> str | None:
    return (text.title() if text and text.isupper() else text) or None


def _finances(finances) -> tuple[int | None, int | None]:
    """(chiffre d'affaires, année) du dernier exercice publié."""
    if not isinstance(finances, dict):
        return None, None
    for year in sorted(finances, reverse=True):
        ca = (finances[year] or {}).get("ca")
        if isinstance(ca, (int, float)) and ca > 0 and str(year).isdigit():
            return int(ca), int(year)
    return None, None


def from_registre(client: httpx.Client, search: dict, preset: dict, limit: int) -> dict:
    if not preset.get("naf"):
        raise SourceError("Pas de code d'activité connu pour ce domaine : choisis une autre source")
    stats = {"checked": 0, "found": 0, "new": 0, "excluded": 0}
    domaine = search.get("domaine")
    params = {"activite_principale": ",".join(preset["naf"]), "nature_juridique": LEGAL_FORMS,
              "etat_administratif": "A", "per_page": 25}
    dep = CITIES.get((search.get("ville") or "").strip().lower())
    if dep:
        params["departement"] = dep
    # une seule « requête » par domaine et département : on reprend à la page suivante au prochain passage
    key = f"naf {params['activite_principale']}" + (f" dep {dep}" if dep else "")
    cursor = kw.last_cursors("brand", domaine, "registre", [key]).get(key)
    start = int(cursor) if cursor and cursor.isdigit() else 1
    runs = kw.Runs(search, "brand", "registre")
    next_page = None
    try:
        for page in range(start, start + 8):
            if stats["found"] >= limit:
                next_page = page
                break
            for attempt in (1, 2):                         # 429 : on réessaie LA MÊME page (avant : sautée pour de bon)
                r = client.get(REGISTRE_URL, params={**params, "page": page}, timeout=20,
                               headers={"User-Agent": USER_AGENT})
                runs.add(key, calls=1)
                if r.status_code != 429 or attempt == 2:
                    break
                time.sleep(2)
            if r.status_code == 429:                       # toujours limité : on reprendra à cette page
                next_page = page
                break
            if r.status_code == 400 and page > 1:          # page au-delà de la fin : on repartira du début
                next_page = None
                break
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
                # holdings, SCI, grandes enseignes : pas des marques à démarcher
                if _excluded(stats, runs, key, kw.exclusion_reason("", domaine, "brand", name=name)):
                    continue
                ca, annee = _finances(c.get("finances"))
                saved, created = _save({
                    "siren": c["siren"], "nom": name.title() if name.isupper() else name,
                    "code_naf": (c.get("activite_principale") or "")[:6] or None,
                    "ville": (siege.get("libelle_commune") or "").title() or None,
                    "adresse": (siege.get("adresse") or "").title() or None,
                    "date_creation": c.get("date_creation"),
                    "prenom_decideur": prenom, "nom_decideur": nom,
                    "code_postal": siege.get("code_postal") or None,
                    "effectif": EFFECTIFS.get(str(c.get("tranche_effectif_salarie") or siege.get("tranche_effectif_salarie") or "")),
                    "chiffre_affaires": ca, "annee_ca": annee,
                    # identité légale, affichée sur la fiche (raison sociale, siège, dirigeant)
                    "raison_sociale": _legal_title(c.get("nom_raison_sociale") or c.get("nom_complet")),
                    "siret": siege.get("siret") or None,
                    "adresse_siege": (siege.get("adresse") or "").title() or None,
                    "dirigeant": " ".join(x for x in (prenom, nom) if x) or None,
                    "legal_checked_at": datetime.now(timezone.utc),
                    "source_keyword": key,
                    "source": "registre",
                }, search, stats)
                if saved:
                    runs.add(key, found=1, new=int(created))
            if page >= (body.get("total_pages") or 1):
                next_page = None
                break
            next_page = page + 1
            time.sleep(0.2)
    finally:
        runs.cursor(key, next_page)
        runs.save()
    return stats

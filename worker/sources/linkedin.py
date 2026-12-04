"""Source « LinkedIn » du prospecteur de marques, par Unipile (compte LinkedIn connecté dans Réglages → Messageries).

1. Recherche d'entreprises (POST /linkedin/search, catégorie companies) : Sales Navigator si le compte l'a, sinon
   LinkedIn classique. Mots-clés du domaine, lieu résolu par GET /linkedin/search/parameters, tranche d'effectif.
2. Page entreprise (GET /linkedin/company/{id}) : site (→ domaine), secteur, effectif, siège.
3. Fiche marque source « linkedin » : dédoublonnage par domaine, puis URL LinkedIn, puis nom ; liste d'exclusion
   respectée ; un champ saisi à la main n'est jamais remplacé.
4. Option : décideurs de chaque marque trouvée (fondateur, CEO, marketing, communication, partenariats, influence).

Plafonds (quotas LinkedIn) : ≈ 80 pages entreprise par jour et par compte, 1 000 lignes de recherche par jour en
classique (2 500 avec Sales Navigator), compteurs du jour dans unipile_usage.
"""
import logging
import random
import time

import database as db
import keywords as kw
import unipile as up
from database import fetchone
from sources.brands import SourceError, _excluded, _plan
from textutils import web_domain

logger = logging.getLogger(__name__)

# Tranches d'effectif proposées dans le formulaire → valeurs acceptées par LinkedIn (min / max)
HEADCOUNTS = {"1-10": (1, 10), "11-50": (11, 50), "51-200": (51, 200), "201-500": (201, 500), "501-1000": (501, 1000)}
EFFECTIF_LABEL = {"1-10": "1 à 10 salariés", "11-50": "11 à 50 salariés", "51-200": "51 à 200 salariés",
                  "201-500": "201 à 500 salariés", "501-1000": "501 à 1 000 salariés"}
PAUSE = (1.0, 3.0)                     # entre deux appels : on ne martèle pas LinkedIn


def _effectif(company: dict, item: dict) -> str | None:
    r = company.get("employee_count_range") or item.get("employee_count_range") or {}
    lo, hi = r.get("from"), r.get("to")
    if lo and hi:
        return f"{lo} à {hi} salariés"
    n = company.get("employee_count")
    if n:
        return f"environ {n} salariés"
    return item.get("headcount") or None


def _hq(company: dict) -> dict:
    locs = [x for x in company.get("locations") or [] if isinstance(x, dict)]
    hq = next((x for x in locs if x.get("is_headquarter")), locs[0] if locs else {})
    street = hq.get("street")
    if isinstance(street, list):
        street = " ".join(s for s in street if s)
    return {"ville": hq.get("city") or None, "code_postal": hq.get("postalCode") or None,
            "adresse": street or None, "country": (hq.get("country") or "").upper() or None}


def company_identifier(item: dict) -> str | None:
    return up.company_identifier(item.get("profile_url") or item.get("public_profile_url")) or \
        (str(item["id"]) if item.get("id") else None)


def brand_from(item: dict, company: dict) -> dict:
    site = company.get("website") or item.get("website")
    industry = company.get("industry") or item.get("industry")
    if isinstance(industry, list):
        industry = ", ".join(x for x in industry if x)
    url = company.get("profile_url") or item.get("profile_url")
    ident = company.get("public_identifier") or up.company_identifier(url)
    hq = _hq(company)
    return {"nom": (company.get("name") or item.get("name") or "").strip()[:200] or None,
            "domaine": web_domain(site) if site else None, "site_web": site or None,
            "linkedin_url": f"https://www.linkedin.com/company/{ident}/" if ident else url,
            "linkedin_id": str(company.get("id") or item.get("id") or "") or None,
            "effectif": _effectif(company, item), "ville": hq["ville"], "code_postal": hq["code_postal"],
            "description": (company.get("tagline") or company.get("description") or item.get("summary") or "")[:500] or None,
            "categorie": industry or None}


def _match(brand: dict) -> dict | None:
    """Fiche déjà connue : domaine, puis URL LinkedIn, puis identifiant de page, puis nom."""
    if brand.get("domaine"):
        row = fetchone("SELECT * FROM brands WHERE lower(domaine) = lower(%s) LIMIT 1", [brand["domaine"]])
        if row:
            return row
    if brand.get("linkedin_url"):
        ident = up.company_identifier(brand["linkedin_url"])
        if ident:
            row = fetchone("SELECT * FROM brands WHERE lower(linkedin_url) LIKE %s LIMIT 1",
                           [f"%linkedin.com/company/{ident.lower()}%"])
            if row:
                return row
    if brand.get("linkedin_id"):
        row = fetchone("SELECT * FROM brands WHERE linkedin_id = %s LIMIT 1", [brand["linkedin_id"]])
        if row:
            return row
    if brand.get("nom"):
        return fetchone("SELECT * FROM brands WHERE lower(nom) = lower(%s) LIMIT 1", [brand["nom"]])
    return None


def _columns() -> set:
    rows = db.fetchall("SELECT column_name FROM information_schema.columns WHERE table_name = 'brands' "
                       "AND table_schema = current_schema()")
    return {r["column_name"] for r in rows}


def from_linkedin(search: dict, preset: dict, limit: int, cl=None, sleep=time.sleep) -> dict:
    acc = up.usable_account(db, "LINKEDIN")
    if not acc:
        raise SourceError("Aucun compte LinkedIn connecté et actif (Réglages → Messageries)")
    own = cl is None
    cl = cl or up.Unipile.from_keys(db.get_key)
    if cl is None:
        raise SourceError("Unipile n'est pas configuré (Réglages → Messageries)")
    options = search.get("options") or {}
    api = "sales_navigator" if "sales_navigator" in (acc.get("premium") or []) else "classic"
    row_cap = up.LIMITS[f"search_rows_{api}"]
    stats = {"checked": 0, "found": 0, "new": 0, "excluded": 0, "decideurs": 0}
    domaine = search.get("domaine")
    order, cursors = _plan(search, preset, "ig", "linkedin")
    runs = kw.Runs(search, "brand", "linkedin")
    cols = _columns()
    found_brands = []
    try:
        location = None
        ville = (search.get("ville") or "").strip() or "France"
        try:
            params = cl.search_parameters(acc["account_id"], "LOCATION", ville,
                                          service="SALES_NAVIGATOR" if api == "sales_navigator" else None, limit=1)
            location = str(params[0]["id"]) if params else None
        except up.RecipientError:
            location = None
        headcount = [{"min": HEADCOUNTS[h][0], "max": HEADCOUNTS[h][1]} for h in options.get("effectif") or []
                     if h in HEADCOUNTS]
        for q in order:
            if stats["found"] >= limit:
                break
            if up.used(db, acc["account_id"], "search_rows") >= row_cap:
                stats["plafond"] = f"{row_cap} résultats de recherche LinkedIn par jour"
                break
            body = {"api": api, "category": "companies", "keywords": q}
            if location:
                body["location"] = {"include": [location]} if api == "sales_navigator" else [location]
            if headcount:
                body["headcount"] = headcount
            res = cl.linkedin_search(acc["account_id"], body, limit=25 if api == "sales_navigator" else 10,
                                     cursor=cursors.get(q))
            items = res.get("items") or []
            up.bump(db, acc["account_id"], "search_rows", max(1, len(items)))
            runs.add(q, calls=1)
            runs.cursor(q, res.get("cursor"))
            for item in items:
                if stats["found"] >= limit:
                    break
                stats["checked"] += 1
                name = item.get("name") or ""
                if _excluded(stats, runs, q, kw.exclusion_reason(item.get("summary") or "", domaine, "brand", name=name)):
                    continue
                ident = company_identifier(item)
                company = {}
                if ident and up.used(db, acc["account_id"], "linkedin_company") < up.LIMITS["linkedin_company"]:
                    try:
                        company = cl.company(ident, acc["account_id"])
                        up.bump(db, acc["account_id"], "linkedin_company")
                    except up.RecipientError:
                        company = {}
                    sleep(random.uniform(*PAUSE))
                brand = brand_from(item, company)
                if not brand["nom"]:
                    continue
                brand = {k: v for k, v in brand.items() if k in cols}
                if kw.suppressed(domain=brand.get("domaine")):
                    stats["opposition"] = stats.get("opposition", 0) + 1
                    continue
                brand.update(source="linkedin", source_keyword=q)
                existing = _match(brand)
                saved, created = _save_matched(brand, search, stats, existing)
                if saved:
                    runs.add(q, found=1, new=int(created))
                    found_brands.append(saved)
            sleep(random.uniform(*PAUSE))
        if options.get("decideurs"):
            for b in found_brands:
                try:
                    stats["decideurs"] += len(up.find_decision_makers(cl, db, b, acc))
                except up.QuotaError as e:
                    stats["plafond"] = str(e)
                    break
                except up.RecipientError:
                    continue
                sleep(random.uniform(*PAUSE))
    except up.AccountError as e:
        from outreach.unipile_send import account_failed
        account_failed(acc, e)
        raise SourceError(f"Compte LinkedIn en pause : {e}")
    except up.QuotaError as e:
        stats["plafond"] = str(e)
    except up.TransientError as e:
        if not stats["found"]:
            raise SourceError(str(e))
    finally:
        runs.save()
        if own:
            cl.close()
    return stats


def _save_matched(brand: dict, search: dict, stats: dict, existing: dict | None):
    """Comme brands._save, mais avec la fiche déjà rapprochée (domaine → URL LinkedIn → nom)."""
    if kw.suppressed(email=brand.get("email_contact"), domain=brand.get("domaine"), instagram=brand.get("instagram_handle")):
        stats["opposition"] = stats.get("opposition", 0) + 1
        return None, False
    brand.update(secteur=search["domaine"], search_id=search["id"])
    row, created = db.upsert_brand(brand, existing=existing)
    seen = search.setdefault("_seen", set())
    if row and row["id"] not in seen:
        seen.add(row["id"])
        stats["found"] += 1
        stats["new"] += int(created)
        return row, bool(created)
    return None, False

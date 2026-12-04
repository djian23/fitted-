"""Exécute les recherches demandées depuis le dashboard.

Mots-clés (voir keywords.py) : chaque source classe les mots-clés du domaine par rendement (ceux saisis
à la main d'abord), reprend chaque mot-clé à la page où le passage précédent s'était arrêté (utile pour
les recherches récurrentes relancées chaque nuit), écarte les mauvais prospects avant les appels payants
et écrit une ligne keyword_runs par mot-clé utilisé."""
import json
import logging

import httpx

from config import DEFAULT_FOLLOWERS_MAX, DEFAULT_FOLLOWERS_MIN
from database import execute, get_key
from domains import preset as domain_preset
from enrichment.scoring import score_all
from enrichment.profiles import enrich_brand_instagram, enrich_creator_links
from enrichment.website import enrich_brands
from sources import brands as brand_sources
from sources.apify import Apify, ApifyError
from sources.creators import search_creators
from sources.hiker import Hiker, HikerError
from sources.tiktok import search_tiktok_creators

logger = logging.getLogger(__name__)

SOURCE_LABELS = {"instagram": "Instagram", "tiktok": "TikTok", "google_maps": "Google Maps",
                 "meta_ads": "Meta Ad Library", "registre": "Registre des sociétés", "linkedin": "LinkedIn"}


def claim() -> dict | None:
    return execute("""
        UPDATE searches SET status = 'running', started_at = NOW(), finished_at = NULL, error = NULL,
                            checked_count = 0, found_count = 0, new_count = 0, details = '{}'
        WHERE id = (SELECT id FROM searches WHERE status = 'pending'
                    ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
        RETURNING *""")


def _progress(search_id):
    def update(checked=0, found=0, new=0):
        execute("UPDATE searches SET checked_count = %s, found_count = %s, new_count = %s WHERE id = %s",
                [checked, found, new, search_id])
    return update


def _finish(search_id, totals: dict, details: dict, error: str | None):
    status = "failed" if error and not totals["found"] else "done"
    execute(
        "UPDATE searches SET status = %s, error = %s, checked_count = %s, found_count = %s, new_count = %s, "
        "details = %s, finished_at = NOW() WHERE id = %s",
        [status, error, totals["checked"], totals["found"], totals["new"], json.dumps(details), search_id],
    )


CREATOR_SOURCES = ("instagram", "tiktok")


def run_creator_search(search: dict, hiker=None, apify=None) -> None:
    """Créateurs : Instagram (HikerAPI), TikTok (Apify) ou les deux ; chaque source cherche sa part du total."""
    search["followers_min"] = search.get("followers_min") or DEFAULT_FOLLOWERS_MIN
    search["followers_max"] = search.get("followers_max") or DEFAULT_FOLLOWERS_MAX
    sources = [s for s in CREATOR_SOURCES if s in (search.get("sources") or [])] or ["instagram"]
    preset = domain_preset(search["domaine"], search.get("keywords"))
    if sources == ["instagram"]:
        hiker = hiker or Hiker(get_key("hiker_api_key"))
        stats = search_creators(hiker, search, preset, progress=_progress(search["id"]))
        totals, details, errors = stats, {"instagram": stats}, []
    else:
        totals, details, errors = {"checked": 0, "found": 0, "new": 0}, {}, []
        share = max(5, -(-search["max_results"] // len(sources)))
        for source in sources:
            sub = {**search, "max_results": share}
            base = dict(totals)

            def progress(checked=0, found=0, new=0, base=base):
                _progress(search["id"])(base["checked"] + checked, base["found"] + found, base["new"] + new)
            try:
                if source == "instagram":
                    s = search_creators(hiker or Hiker(get_key("hiker_api_key")), sub, preset, progress=progress)
                else:
                    s = search_tiktok_creators(apify or Apify(get_key("apify_api_token")), sub, preset, progress=progress)
            except (HikerError, ApifyError, ValueError) as e:
                s = {"error": str(e)}
            if s.get("error"):
                errors.append(f"{SOURCE_LABELS[source]} : {s['error']}")
            details[source] = s
            for k in totals:
                totals[k] += s.get(k, 0)
            _progress(search["id"])(**totals)
    try:
        enrich_creator_links(limit=min(200, totals["found"] or 1), search_id=search["id"])
    except Exception:
        logger.exception("Recherche d'emails dans les liens en bio en échec")
    score_all()
    _finish(search["id"], totals, details, " · ".join(errors) or None)


def run_brand_search(search: dict, hiker=None, client: httpx.Client | None = None) -> None:
    p = domain_preset(search["domaine"], search.get("keywords"))
    sources = search.get("sources") or ["registre"]
    share = max(5, -(-search["max_results"] // len(sources)))
    own_client = client is None
    client = client or httpx.Client()
    try:
        totals, details, errors = _brand_sources(search, p, sources, share, hiker, client)
    finally:
        if own_client:
            client.close()
    if totals["found"]:
        try:
            enrich_brands(limit=min(200, totals["found"]), search_id=search["id"])
            enrich_brand_instagram(limit=min(60, totals["found"]), search_id=search["id"], hiker=hiker)
        except Exception:
            logger.exception("Enrichissement après recherche en échec")
        score_all()
    _finish(search["id"], totals, details, " · ".join(errors) or None)


def _brand_sources(search: dict, p: dict, sources: list, share: int, hiker, client: httpx.Client):
    totals, details, errors = {"checked": 0, "found": 0, "new": 0}, {}, []
    for source in sources:
        try:
            if source == "instagram":
                s = brand_sources.from_instagram(hiker or Hiker(get_key("hiker_api_key")), search, p, share)
            elif source == "google_maps":
                s = brand_sources.from_google_maps(client, get_key("outscraper_api_key"), search, p, share)
            elif source == "meta_ads":
                s = brand_sources.from_meta_ads(client, get_key("meta_access_token"), search, p, share)
            elif source == "registre":
                s = brand_sources.from_registre(client, search, p, share)
            elif source == "linkedin":                  # par Unipile, compte LinkedIn connecté (Réglages → Messageries)
                from sources.linkedin import from_linkedin
                s = from_linkedin(search, p, share)
            else:
                continue
        except (brand_sources.SourceError, HikerError) as e:
            s = {"error": str(e)}
            errors.append(f"{SOURCE_LABELS.get(source, source)} : {e}")
        except httpx.HTTPError as e:
            s = {"error": f"réseau : {e}"}
            errors.append(f"{SOURCE_LABELS.get(source, source)} : service injoignable")
        details[source] = s
        for k in totals:
            totals[k] += s.get(k, 0)
        _progress(search["id"])(**totals)
    return totals, details, errors


def run_pending() -> int:
    done = 0
    while True:
        search = claim()
        if not search:
            return done
        logger.info(f"Recherche {search['target']} / {search['domaine']} ({search['id']})")
        import errorlog
        try:
            with errorlog.scope(search_id=search["id"], target=search.get("target"), domaine=search.get("domaine")):
                if search["target"] == "creator":
                    run_creator_search(search)
                else:
                    run_brand_search(search)
        except (HikerError, ApifyError, ValueError, brand_sources.SourceError) as e:
            _finish(search["id"], {"checked": 0, "found": 0, "new": 0}, {}, str(e))
        except Exception as e:
            from errorlog import ctx
            logger.exception("Recherche en échec", extra=ctx(search_id=search["id"], target=search.get("target"),
                                                            domaine=search.get("domaine")))
            execute("UPDATE searches SET status = 'failed', error = %s, finished_at = NOW() WHERE id = %s",
                    [f"Erreur inattendue : {e}"[:500], search["id"]])
        done += 1


def requeue_recurring() -> None:
    execute("UPDATE searches SET status = 'pending' WHERE recurrente AND status IN ('done', 'failed')")


def fail_interrupted() -> None:
    execute("UPDATE searches SET status = 'failed', error = 'Interrompue par un redémarrage du worker', "
            "finished_at = NOW() WHERE status = 'running'")

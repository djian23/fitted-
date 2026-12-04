"""Complète les fiches après coup :
- marques dont on connaît le compte Instagram mais pas l'audience (une requête HikerAPI par marque) ;
- créateurs sans email : on cherche une adresse dans leur lien en bio (Linktree, site perso…)."""
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from database import fetchall, get_key, update_brand, update_creator
from enrichment.website import MAILTO_RE, RETRY_SQL, RETRY_WHEN, SITE_DOWN, fetch, make_client, note_down
from sources.creators import remember
from sources.hiker import Hiker, HikerError
from textutils import clean_emails, first_email, socials

logger = logging.getLogger(__name__)

SOCIAL_HOSTS = ("instagram.com", "tiktok.com", "youtube.com", "youtu.be", "facebook.com", "snapchat.com",
                "twitter.com", "x.com", "pinterest.", "spotify.com", "wa.me", "whatsapp.com", "amazon.", "amzn.to")


def enrich_brand_instagram(limit: int = 20, search_id=None, hiker: Hiker | None = None) -> int:
    """Abonnés, bio, catégorie, email et téléphone publics du compte Instagram d'une marque."""
    if hiker is None:
        key = get_key("hiker_api_key")
        if not key:
            return 0
        hiker = Hiker(key)
    cond, params = "", []
    if search_id:
        cond, params = "AND b.search_id = %s", [search_id]
    brands = fetchall(
        f"SELECT b.* FROM brands b WHERE b.instagram_handle IS NOT NULL AND b.instagram_followers IS NULL {cond} "
        # Seul un compte déjà introuvable est sauté : un verdict de la recherche de créateurs (« hors_taille »…)
        # ne dit rien de la marque (B5).
        "AND NOT EXISTS (SELECT 1 FROM instagram_checked c WHERE c.handle = lower(b.instagram_handle) "
        "                AND c.verdict IN ('introuvable', 'prive') AND c.checked_at > NOW() - interval '30 days') "
        "ORDER BY b.score DESC, b.created_at LIMIT %s",
        params + [limit])
    done = 0
    for b in brands:
        handle = b["instagram_handle"].lower()
        try:
            p = hiker.user(handle)
        except HikerError as e:
            logger.warning(f"Audience Instagram des marques interrompue : {e}")
            break
        if not p:
            remember(handle, None, "introuvable")      # verdict neutre, valable pour les deux recherches
            continue
        bio = p.get("biography") or ""
        found = {
            "instagram_followers": p.get("follower_count"),
            "instagram_pk": str(p.get("pk") or p.get("id") or "") or None,
            "email_contact": (p.get("public_email") or "").lower() or first_email(bio),
            "telephone": p.get("public_phone_number") or p.get("contact_phone_number"),
            "categorie": p.get("category_name") or p.get("category"),
            "description": bio or None,
            "ville": p.get("city_name"),
            "tiktok_handle": socials(bio).get("tiktok_handle"),
        }
        patch = {k: v for k, v in found.items() if v not in (None, "") and b.get(k) in (None, "")}
        if patch:
            update_brand(b["id"], patch)
            done += 1
    if brands:
        logger.info(f"Comptes Instagram de marques consultés : {len(brands)}, complétés : {done}")
    return done


def _email_in(page: str) -> str | None:
    mailtos = clean_emails(" ".join(MAILTO_RE.findall(page)))
    return (mailtos or clean_emails(page) or [None])[0]


def enrich_creator_links(limit: int = 40, search_id=None, client: httpx.Client | None = None) -> int:
    """Cherche l'email des créateurs dans leur lien en bio. Chaque créateur n'est essayé qu'une fois."""
    cond, params = "", []
    if search_id:
        cond, params = "AND search_id = %s", [search_id]
    if search_id:
        cond = "AND t.search_id = %s"
    creators = fetchall(
        f"SELECT t.id, t.website, t.liens, f.n AS site_tries FROM creators t "
        f"{RETRY_SQL.format(col='creator_id', label=SITE_DOWN)} "
        f"WHERE t.email IS NULL AND t.enriched_at IS NULL AND {RETRY_WHEN} "
        f"AND (t.website IS NOT NULL OR t.liens IS NOT NULL) {cond} ORDER BY t.score DESC, t.created_at LIMIT %s",
        params + [limit])
    if not creators:
        return 0
    own = client is None
    client = client or make_client()
    done = 0
    try:
        for c in creators:
            urls = list(dict.fromkeys([c["website"]] + (c["liens"] or [])))
            patch = {"enriched_at": datetime.now(timezone.utc)}
            tried = reached = 0
            for url in [u for u in urls if u][:3]:
                if "//" not in url:
                    url = "https://" + url
                host = (urlparse(url).hostname or "").lower()
                if any(s in host for s in SOCIAL_HOSTS):
                    continue
                tried += 1
                page = fetch(client, url)
                if not page:
                    continue
                reached += 1
                email = _email_in(page)
                found = socials(page)
                for k in ("tiktok_handle", "youtube_url"):
                    if found.get(k):
                        patch.setdefault(k, found[k])
                if email:
                    patch["email"] = email
                    done += 1
                    break
            if tried and not reached and not note_down("creator", c["id"], (c.get("site_tries") or 0) + 1):
                patch.pop("enriched_at")        # aucun lien n'a répondu : on réessaiera plus tard (B16)
            update_creator(c["id"], patch)
    finally:
        if own:
            client.close()
    logger.info(f"Liens en bio visités : {len(creators)}, emails trouvés : {done}")
    return done

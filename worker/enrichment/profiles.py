"""Complète les fiches après coup :
- marques dont on connaît le compte Instagram mais pas l'audience (une requête HikerAPI par marque) ;
- créateurs sans email : on cherche une adresse dans leur lien en bio (Linktree, site perso…)."""
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from database import fetchall, get_key, update_brand, update_creator
from enrichment.website import MAILTO_RE, fetch, make_client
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
        "AND NOT EXISTS (SELECT 1 FROM instagram_checked c WHERE c.handle = lower(b.instagram_handle) "
        "                AND c.checked_at > NOW() - interval '30 days') ORDER BY b.score DESC, b.created_at LIMIT %s",
        params + [limit])
    done = 0
    for b in brands:
        handle = b["instagram_handle"].lower()
        try:
            p = hiker.user(handle)
        except HikerError as e:
            logger.warning(f"Audience Instagram des marques interrompue : {e}")
            break
        remember(handle, (p or {}).get("follower_count"), "marque" if p else "introuvable")
        if not p:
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
    creators = fetchall(
        f"SELECT id, website, liens FROM creators WHERE email IS NULL AND enriched_at IS NULL "
        f"AND (website IS NOT NULL OR liens IS NOT NULL) {cond} ORDER BY score DESC, created_at LIMIT %s",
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
            for url in [u for u in urls if u][:3]:
                if "//" not in url:
                    url = "https://" + url
                host = (urlparse(url).hostname or "").lower()
                if any(s in host for s in SOCIAL_HOSTS):
                    continue
                page = fetch(client, url)
                if not page:
                    continue
                email = _email_in(page)
                found = socials(page)
                for k in ("tiktok_handle", "youtube_url"):
                    if found.get(k):
                        patch.setdefault(k, found[k])
                if email:
                    patch["email"] = email
                    done += 1
                    break
            update_creator(c["id"], patch)
    finally:
        if own:
            client.close()
    logger.info(f"Liens en bio visités : {len(creators)}, emails trouvés : {done}")
    return done

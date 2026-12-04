"""
Scrape les créateurs Instagram via HikerAPI (~$0.60/1000).
Découverte par hashtags, puis enrichissement profil complet.
"""
import httpx
import time
import re
import logging
from config import HIKER_API_KEY
from database import upsert_creator

logger = logging.getLogger(__name__)

BASE_URL = "https://api.hikerapi.com"
HEADERS  = {"x-access-key": HIKER_API_KEY}

TARGET_HASHTAGS = [
    "mode", "modefrancaise", "stylefrancais", "beautefrancaise",
    "foodparis", "fitnessfrance", "lifestylefrance", "decomaison",
    "parisienne", "marquefrancaise",
]

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

def get_hashtag_posts(hashtag: str, limit: int = 50) -> list:
    resp = httpx.get(
        f"{BASE_URL}/v1/hashtag/posts/recent",
        headers=HEADERS,
        params={"name": hashtag, "amount": limit},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("items", [])

def get_profile(username: str) -> dict | None:
    try:
        resp = httpx.get(
            f"{BASE_URL}/v1/user/by/username",
            headers=HEADERS,
            params={"username": username},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.debug(f"Profil {username} non récupéré: {e}")
        return None

def get_recent_posts(user_pk: str, amount: int = 12) -> list:
    try:
        resp = httpx.get(
            f"{BASE_URL}/v1/user/medias/chunk",
            headers=HEADERS,
            params={"user_id": user_pk, "amount": amount},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json().get("response", {}).get("items", [])
    except Exception:
        return []

def compute_engagement(posts: list, followers: int) -> tuple[float, int, int, int]:
    """Retourne (engagement_rate, avg_likes, avg_comments, avg_views)."""
    if not posts or followers == 0:
        return 0.0, 0, 0, 0
    likes    = [p.get("like_count", 0) or 0 for p in posts]
    comments = [p.get("comment_count", 0) or 0 for p in posts]
    views    = [p.get("play_count", 0) or p.get("view_count", 0) or 0 for p in posts]
    avg_l = sum(likes) // len(likes)
    avg_c = sum(comments) // len(comments)
    avg_v = sum(views) // len(views)
    rate  = round((avg_l + avg_c) / followers * 100, 3)
    return rate, avg_l, avg_c, avg_v

def count_paid_partnerships(posts: list) -> tuple[int, list]:
    """Détecte les posts avec 'partenariat rémunéré' et extrait les marques."""
    count  = 0
    brands = []
    for p in posts:
        caption = (p.get("caption_text") or "").lower()
        if "partenariat rémunéré" in caption or "paid partnership" in caption:
            count += 1
            for tag in (p.get("usertags") or []):
                handle = tag.get("username") or (tag.get("user") or {}).get("username")
                if handle:
                    brands.append(handle)
    return count, list(set(brands))

def extract_email(bio: str) -> str | None:
    if not bio:
        return None
    match = EMAIL_RE.search(bio)
    return match.group(0).lower() if match else None

def process_profile(profile: dict) -> dict | None:
    """Transforme un profil HikerAPI en objet créateur pour Supabase."""
    followers = profile.get("follower_count") or 0
    if not (10_000 <= followers <= 100_000):
        return None
    if profile.get("is_private"):
        return None

    posts = get_recent_posts(str(profile.get("pk", "")))
    eng_rate, avg_l, avg_c, avg_v = compute_engagement(posts, followers)
    partnerships, partner_brands = count_paid_partnerships(posts)
    email = extract_email(profile.get("biography", "")) or profile.get("public_email")

    return {
        "instagram_handle": profile.get("username"),
        "instagram_pk": str(profile.get("pk", "")),
        "nom": profile.get("full_name"),
        "bio": profile.get("biography"),
        "website": profile.get("external_url"),
        "email": email,
        "followers": followers,
        "following": profile.get("following_count"),
        "media_count": profile.get("media_count"),
        "engagement_rate": eng_rate,
        "avg_likes": avg_l,
        "avg_comments": avg_c,
        "avg_views": avg_v,
        "est_business": profile.get("is_business", False),
        "partenariats_count": partnerships,
        "marques_partenaires": partner_brands,
        "pays": "FR",
        "status": "discovered",
        "score": 0,
    }

def scrape_hashtag_creators(max_per_hashtag: int = 50):
    if not HIKER_API_KEY:
        logger.warning("HIKER_API_KEY non configuré, skip HikerAPI")
        return 0

    seen = set()
    total = 0

    for hashtag in TARGET_HASHTAGS:
        try:
            posts = get_hashtag_posts(hashtag, max_per_hashtag)
            for post in posts:
                username = (post.get("user") or {}).get("username")
                if not username or username in seen:
                    continue
                seen.add(username)

                profile = get_profile(username)
                if not profile:
                    continue

                creator = process_profile(profile)
                if creator:
                    upsert_creator(creator)
                    total += 1

                time.sleep(0.5)

            logger.info(f"HikerAPI hashtag #{hashtag}: {total} créateurs total")
            time.sleep(2)

        except Exception as e:
            logger.error(f"HikerAPI error hashtag={hashtag}: {e}")

    logger.info(f"HikerAPI: {total} créateurs importés")
    return total

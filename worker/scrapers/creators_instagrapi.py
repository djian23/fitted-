"""
Découverte complémentaire via instagrapi (compte secondaire).
Utilisé pour explorer les followers de marques et les mentions.
"""
import time
import logging
import re
from config import INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD
from database import upsert_creator

logger = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

_client = None

def get_client():
    global _client
    if _client is not None:
        return _client
    if not INSTAGRAM_USERNAME or not INSTAGRAM_PASSWORD:
        raise RuntimeError("INSTAGRAM_USERNAME/PASSWORD non configurés")
    from instagrapi import Client
    cl = Client()
    cl.login(INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD)
    _client = cl
    return cl

def explore_brand_followers(brand_username: str, max_creators: int = 50) -> int:
    """Explore les followers d'une marque pour trouver des créateurs."""
    try:
        cl = get_client()
        user_id = cl.user_id_from_username(brand_username)
        followers = cl.user_followers(user_id, amount=500)
        total = 0
        for uid, user in followers.items():
            if total >= max_creators:
                break
            followers_count = user.follower_count or 0
            if not (10_000 <= followers_count <= 100_000):
                continue
            if user.is_private:
                continue
            full = cl.user_info(uid)
            bio = full.biography or ""
            email_match = EMAIL_RE.search(bio)
            creator = {
                "instagram_handle": user.username,
                "instagram_pk": str(uid),
                "nom": user.full_name,
                "bio": bio,
                "email": email_match.group(0).lower() if email_match else None,
                "followers": followers_count,
                "following": user.following_count,
                "media_count": user.media_count,
                "est_business": user.is_business,
                "pays": "FR",
                "status": "discovered",
                "score": 0,
            }
            upsert_creator(creator)
            total += 1
            time.sleep(1.5)
        return total
    except Exception as e:
        logger.error(f"instagrapi explore_brand_followers {brand_username}: {e}")
        return 0

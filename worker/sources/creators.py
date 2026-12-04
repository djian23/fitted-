"""Recherche de créateurs Instagram d'un domaine, dans une tranche d'abonnés."""
import logging
import re
from collections import Counter
from datetime import datetime, timezone

from database import execute, fetchall, upsert_creator
from textutils import first_email, french_signal, socials

logger = logging.getLogger(__name__)

PAID_MARKERS = ("partenariat rémunéré", "paid partnership", "collaboration commerciale", "#collaborationcommerciale",
                "#sponsorisé", "#sponsorise", "#sponsored", "#partenariat", "#publicité", "#publicite", "#pub ", "#ad ",
                "#gifted", "produit offert", "produits offerts", "code promo")
MENTION_RE = re.compile(r"@([a-zA-Z0-9_.]{2,30})")
FRANCE = {"france", "fr"}


def caption(m: dict) -> str:
    c = m.get("caption")
    return (c.get("text") if isinstance(c, dict) else c) or m.get("caption_text") or ""


def _num(v) -> int | None:
    return v if isinstance(v, int) and v >= 0 else None


def media_stats(items: list, followers: int) -> dict:
    """Engagement moyen sur les 12 dernières publications non épinglées."""
    recent = [m for m in items if not m.get("timeline_pinned_user_ids")][:12] or items[:12]
    likes = [n for n in (_num(m.get("like_count")) for m in recent) if n is not None]
    comments = [n for n in (_num(m.get("comment_count")) for m in recent) if n is not None]
    views = [n for n in (_num(m.get("play_count") or m.get("ig_play_count") or m.get("view_count")) for m in recent) if n]
    avg_l = sum(likes) // len(likes) if likes else 0
    avg_c = sum(comments) // len(comments) if comments else 0
    rate = round((avg_l + avg_c) / followers * 100, 3) if followers else 0.0
    return {"engagement_rate": min(rate, 999.0), "avg_likes": avg_l, "avg_comments": avg_c,
            "avg_views": sum(views) // len(views) if views else 0}


def partnerships(items: list, own_handle: str = "") -> tuple[int, list[str]]:
    count, brands = 0, []
    for m in items[:18]:
        text = caption(m).lower() + " "
        sponsors = m.get("sponsor_tags") or []
        if not (m.get("is_paid_partnership") or sponsors or any(k in text for k in PAID_MARKERS)):
            continue
        count += 1
        for s in sponsors:
            brands.append(((s.get("sponsor") or s).get("username") or "").lower())
        for t in ((m.get("usertags") or {}).get("in") or []) if isinstance(m.get("usertags"), dict) else []:
            brands.append(((t.get("user") or {}).get("username") or "").lower())
        brands += [h.lower().strip(".") for h in MENTION_RE.findall(caption(m))]
    brands = [b for b in dict.fromkeys(brands) if b and b != own_handle.lower()]
    return count, brands[:15]


HASHTAG_RE = re.compile(r"#([\wàâäçéèêëîïôöùûüœ]{3,40})", re.I)


def activity(items: list) -> dict:
    """Rythme de publication, part de vidéos et hashtags favoris, sur les dernières publications."""
    recent = [m for m in items if not m.get("timeline_pinned_user_ids")][:18] or items[:18]
    dates = sorted((m["taken_at"] for m in recent if isinstance(m.get("taken_at"), (int, float)) and m["taken_at"] > 0), reverse=True)
    out = {}
    if dates:
        out["dernier_post_at"] = datetime.fromtimestamp(dates[0], tz=timezone.utc)
    if len(dates) >= 3 and dates[0] > dates[-1]:
        out["posts_par_semaine"] = min(99.9, round((len(dates) - 1) / ((dates[0] - dates[-1]) / 86400) * 7, 1))
    if recent:
        videos = sum(1 for m in recent if m.get("product_type") == "clips" or m.get("media_type") == 2)
        out["part_reels"] = round(100 * videos / len(recent))
    tags = Counter(t.lower() for m in recent for t in HASHTAG_RE.findall(caption(m)))
    if tags:
        out["hashtags"] = ["#" + t for t, _ in tags.most_common(8)]
    return out


def profile_links(profile: dict) -> list[str]:
    urls = [profile.get("external_url")] + [l.get("url") for l in (profile.get("bio_links") or []) if isinstance(l, dict)]
    return list(dict.fromkeys(u.strip() for u in urls if isinstance(u, str) and u.strip()))[:6]


def known_handles(handles: list[str]) -> set[str]:
    """Comptes déjà en base, ou déjà écartés il y a moins de 30 jours : inutile de repayer un appel."""
    if not handles:
        return set()
    rows = fetchall(
        "SELECT instagram_handle AS h FROM creators WHERE instagram_handle = ANY(%s) "
        "AND last_scraped_at > NOW() - interval '14 days' "
        "UNION SELECT handle FROM instagram_checked WHERE handle = ANY(%s) AND checked_at > NOW() - interval '30 days'",
        [handles, handles],
    )
    return {r["h"] for r in rows}


def remember(handle: str, followers: int | None, verdict: str):
    execute(
        "INSERT INTO instagram_checked (handle, followers, verdict) VALUES (%s, %s, %s) "
        "ON CONFLICT (handle) DO UPDATE SET followers = EXCLUDED.followers, verdict = EXCLUDED.verdict, checked_at = NOW()",
        [handle, followers, verdict],
    )


def collect_candidates(hiker, tags: list[str], wanted: int) -> dict[str, str]:
    """handle → hashtag d'origine, en piochant dans les publications de chaque hashtag."""
    found: dict[str, str] = {}
    for tag in tags:
        page = None
        for _ in range(3):
            items, page = hiker.hashtag_medias(tag, page)
            for m in items:
                u = m.get("user") or {}
                handle = (u.get("username") or "").lower()
                if handle and not u.get("is_private") and handle not in found:
                    found[handle] = tag
            if not page or len(found) >= wanted:
                break
        if len(found) >= wanted:
            break
    return found


def build_creator(hiker, profile: dict, fmin: int, fmax: int) -> tuple[dict | None, str]:
    """(fiche créateur, verdict). Verdict ≠ 'ok' → profil écarté."""
    followers = profile.get("follower_count") or 0
    if profile.get("is_private"):
        return None, "prive"
    if not fmin <= followers <= fmax:
        return None, "hors_taille"
    pk = str(profile.get("pk") or profile.get("id") or "")
    handle = (profile.get("username") or "").lower()
    bio = profile.get("biography") or ""
    items = hiker.medias(pk) if pk else []
    signal = french_signal(bio + " " + " ".join(caption(m) for m in items[:8]))
    pays = "FR" if signal > 0 else None
    if pays is None and pk:
        country = hiker.country(pk)
        if country:
            if country.lower() not in FRANCE:
                return None, "etranger"
            pays = "FR"
        elif signal < 0:
            return None, "etranger"
    count, brands = partnerships(items, handle)
    links = profile_links(profile)
    social = socials(bio + " " + " ".join(links))
    return {
        "instagram_handle": handle,
        "instagram_pk": pk,
        "nom": profile.get("full_name") or None,
        "bio": bio or None,
        "website": profile.get("external_url") or (links[0] if links else None),
        "liens": links or None,
        "tiktok_handle": social.get("tiktok_handle"),
        "youtube_url": social.get("youtube_url"),
        "email": (profile.get("public_email") or "").lower() or first_email(bio),
        "followers": followers,
        "following": profile.get("following_count"),
        "media_count": profile.get("media_count"),
        "est_business": bool(profile.get("is_business")),
        "est_verifie": bool(profile.get("is_verified")),
        "telephone": profile.get("public_phone_number") or profile.get("contact_phone_number") or None,
        "categorie": profile.get("category_name") or profile.get("category") or None,
        "ville": profile.get("city_name") or None,
        "pays": pays,
        "partenariats_count": count,
        "marques_partenaires": brands,
        **media_stats(items, followers),
        **activity(items),
    }, "ok"


def search_creators(hiker, search: dict, preset: dict, progress=lambda **kw: None) -> dict:
    fmin, fmax, wanted = search["followers_min"], search["followers_max"], search["max_results"]
    tags = preset["hashtags"]
    if not tags:
        raise ValueError("Aucun hashtag pour ce domaine : ajoute des mots-clés")
    candidates = collect_candidates(hiker, tags, wanted * 8)
    skip = known_handles(list(candidates))
    todo = [(h, t) for h, t in candidates.items() if h not in skip]
    checked = found = new = 0
    for handle, tag in todo:
        if found >= wanted or checked >= wanted * 8:
            break
        profile = hiker.user(handle)
        checked += 1
        if not profile:
            remember(handle, None, "introuvable")
            continue
        creator, verdict = build_creator(hiker, profile, fmin, fmax)
        if not creator:
            remember(handle, profile.get("follower_count"), verdict)
            continue
        creator.update(niche=search["domaine"], source_tag=tag, search_id=search["id"])
        _, inserted = upsert_creator(creator)
        found += 1
        new += int(inserted)
        if checked % 5 == 0:
            progress(checked=checked, found=found, new=new)
    return {"checked": checked, "found": found, "new": new,
            "candidats": len(candidates), "deja_connus": len(skip), "appels_api": hiker.requests}

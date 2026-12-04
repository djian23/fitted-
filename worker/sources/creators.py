"""Recherche de créateurs Instagram d'un domaine, dans une tranche d'abonnés."""
import logging
import re
from collections import Counter
from datetime import datetime, timezone

import keywords as kw
from database import execute, fetchall, update_creator, upsert_creator
from textutils import find_whatsapp, first_email, french_signal, phone_e164, socials

logger = logging.getLogger(__name__)

PAID_MARKERS = ("partenariat rémunéré", "paid partnership", "collaboration commerciale", "#collaborationcommerciale",
                "#sponsorisé", "#sponsorise", "#sponsored", "#partenariat", "#publicité", "#publicite", "#pub ", "#ad ",
                "#gifted", "produit offert", "produits offerts", "code promo")
MENTION_RE = re.compile(r"@([a-zA-Z0-9_.]{2,30})")
FRANCE = {"france", "fr"}
SOURCE = "instagram_hashtag"          # nom de la source dans keyword_runs
# verdicts propres à la recherche de marques : ils ne disent rien d'un créateur (bug B5)
BRAND_ONLY_VERDICTS = ("pas_une_marque", "marque")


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


def profile_whatsapp(profile: dict, bio: str = "", links: list | None = None) -> tuple[str | None, str | None]:
    """(numéro E.164, source) d'un WhatsApp PUBLIÉ par le compte : lien wa.me en bio, mention dans la bio,
    ou bouton WhatsApp du profil. Jamais vérifié auprès de WhatsApp."""
    n = find_whatsapp(" ".join(links or []))
    if n:
        return n, "lien en bio Instagram"
    n = find_whatsapp(bio or "")
    if n:
        return n, "bio Instagram"
    n = phone_e164(profile.get("whatsapp_number")) if profile.get("whatsapp_number") else None
    return (n, "bouton WhatsApp du profil Instagram") if n else (None, None)


def known_handles(handles: list[str]) -> set[str]:
    """Comptes déjà en base, ou déjà écartés il y a moins de 30 jours : inutile de repayer un appel.
    Les verdicts de la recherche de marques (« pas une marque »…) ne comptent pas ici."""
    if not handles:
        return set()
    rows = fetchall(
        "SELECT instagram_handle AS h FROM creators WHERE instagram_handle = ANY(%s) "
        "AND last_scraped_at > NOW() - interval '14 days' "
        "UNION SELECT handle FROM instagram_checked WHERE handle = ANY(%s) AND checked_at > NOW() - interval '30 days' "
        "AND COALESCE(verdict, '') <> ALL(%s) AND COALESCE(verdict, '') NOT LIKE 'exclu_marque:%%'",
        [handles, handles, list(BRAND_ONLY_VERDICTS)],
    )
    return {r["h"] for r in rows}


def remember(handle: str, followers: int | None, verdict: str):
    execute(
        "INSERT INTO instagram_checked (handle, followers, verdict) VALUES (%s, %s, %s) "
        "ON CONFLICT (handle) DO UPDATE SET followers = EXCLUDED.followers, verdict = EXCLUDED.verdict, checked_at = NOW()",
        [handle, followers, verdict],
    )


def collect_candidates(hiker, tags: list[str], wanted: int, *, domaine: str | None = None,
                       cursors: dict | None = None, runs: "kw.Runs | None" = None, pages: int = 3) -> dict[str, str]:
    """handle → hashtag d'origine, en piochant dans les publications de chaque hashtag.

    Reprend chaque hashtag à la page mémorisée (cursors) et note la page suivante dans runs.
    Les comptes dont le nom trahit un mauvais prospect (revendeur, agence, compte fan…) sont écartés
    ici, avec les seules données déjà payées : on ne paiera pas leur profil."""
    found: dict[str, str] = {}
    rejected: set[str] = set()
    for tag in tags:
        page = (cursors or {}).get(tag)
        for i in range(pages):
            before = hiker.requests
            items, nxt = hiker.hashtag_medias(tag, page)
            if not items and page and i == 0:          # page mémorisée périmée : on repart du début
                items, nxt = hiker.hashtag_medias(tag, None)
            if runs is not None:
                runs.add(tag, calls=hiker.requests - before)
                runs.cursor(tag, nxt)
            for m in items:
                u = m.get("user") or {}
                handle = (u.get("username") or "").lower()
                if not handle or u.get("is_private") or handle in found or handle in rejected:
                    continue
                if kw.exclusion_reason(f"{handle.replace('.', ' ')} {u.get('full_name') or ''}", domaine, "creator"):
                    rejected.add(handle)
                    if runs is not None:
                        runs.add(tag, excluded=1)
                    continue
                found[handle] = tag
            page = nxt
            if not page or len(found) >= wanted:
                break
        if len(found) >= wanted:
            break
    return found


def build_creator(hiker, profile: dict, fmin: int, fmax: int, domaine: str | None = None) -> tuple[dict | None, str]:
    """(fiche créateur, verdict). Verdict ≠ 'ok' → profil écarté.
    Les exclusions et la liste d'opposition sont vérifiées AVANT d'acheter les publications."""
    followers = profile.get("follower_count") or 0
    if profile.get("is_private"):
        return None, "prive"
    if not fmin <= followers <= fmax:
        return None, "hors_taille"
    pk = str(profile.get("pk") or profile.get("id") or "")
    handle = (profile.get("username") or "").lower()
    bio = profile.get("biography") or ""
    category = profile.get("category_name") or profile.get("category") or ""
    why = kw.exclusion_reason(f"{bio} {category} {profile.get('external_url') or ''}", domaine, "creator",
                              name=profile.get("full_name") or handle)
    if why:
        if kw.is_refusal(why):
            kw.add_suppression("instagram", handle, "refus affiché dans la bio")
        return None, f"exclu:{why}"
    email = (profile.get("public_email") or "").lower() or first_email(bio)
    if kw.suppressed(email=email, website=profile.get("external_url"), instagram=handle):
        return None, "opposition"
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
    wa, wa_source = profile_whatsapp(profile, bio, links)
    return {
        "instagram_handle": handle,
        "instagram_pk": pk,
        "nom": profile.get("full_name") or None,
        "bio": bio or None,
        "website": profile.get("external_url") or (links[0] if links else None),
        "liens": links or None,
        "tiktok_handle": social.get("tiktok_handle"),
        "youtube_url": social.get("youtube_url"),
        "email": email,
        "followers": followers,
        "following": profile.get("following_count"),
        "media_count": profile.get("media_count"),
        "est_business": bool(profile.get("is_business")),
        "est_verifie": bool(profile.get("is_verified")),
        "telephone": profile.get("public_phone_number") or profile.get("contact_phone_number") or None,
        "whatsapp": wa, "whatsapp_source": wa_source,
        "categorie": category or None,
        "signaux": kw.find_signals(f"{bio} {category}", domaine, "creator") or None,
        "ville": profile.get("city_name") or None,
        "pays": pays,
        "partenariats_count": count,
        "marques_partenaires": brands,
        **media_stats(items, followers),
        **activity(items),
    }, "ok"


def search_creators(hiker, search: dict, preset: dict, progress=lambda **_: None) -> dict:
    """Cherche des créateurs dans les hashtags du domaine.

    Les hashtags passent dans l'ordre de keywords.order_keywords (saisis à la main, puis par rendement),
    chacun repris à la page où le passage précédent s'était arrêté ; une ligne keyword_runs est écrite
    par hashtag utilisé (appels payés, trouvés, nouveaux, exclus, page suivante)."""
    fmin, fmax, wanted = search["followers_min"], search["followers_max"], search["max_results"]
    domaine = search.get("domaine")
    if not preset.get("hashtags"):
        raise ValueError("Aucun hashtag pour ce domaine : ajoute des mots-clés")
    manual = (preset.get("manuels") or {}).get("hashtags") or []
    tags = kw.order_keywords("creator", domaine, SOURCE, preset["hashtags"], manual)
    runs = kw.Runs(search, "creator", SOURCE)
    checked = found = new = excluded = opposed = 0
    candidates, skip = {}, set()
    try:
        candidates = collect_candidates(hiker, tags, wanted * 8, domaine=domaine,
                                        cursors=kw.last_cursors("creator", domaine, SOURCE, tags), runs=runs)
        excluded = sum(r["excluded"] for r in runs.rows.values())
        blocked = kw.suppressed_handles(list(candidates))          # liste d'opposition : jamais de fiche
        skip = known_handles(list(candidates)) | blocked
        opposed = len(blocked)
        todo = [(h, t) for h, t in candidates.items() if h not in skip]
        for handle, tag in todo:
            if found >= wanted or checked >= wanted * 8:
                break
            before = hiker.requests
            profile = hiker.user(handle)
            checked += 1
            if not profile:
                runs.add(tag, calls=hiker.requests - before)
                remember(handle, None, "introuvable")
                continue
            creator, verdict = build_creator(hiker, profile, fmin, fmax, domaine=domaine)
            runs.add(tag, calls=hiker.requests - before)
            if not creator:
                remember(handle, profile.get("follower_count"), verdict)
                if verdict.startswith("exclu:"):
                    excluded += 1
                    runs.add(tag, excluded=1)
                elif verdict == "opposition":
                    opposed += 1
                continue
            creator.update(niche=domaine, source_tag=tag, source_keyword=tag, search_id=search.get("id"))
            row, inserted = upsert_creator(creator)
            if row and not inserted and creator.get("signaux") and row.get("signaux") != creator["signaux"]:
                update_creator(row["id"], {"signaux": creator["signaux"]})      # la bio a pu changer
            found += 1
            new += int(inserted)
            runs.add(tag, found=1, new=int(inserted))
            if checked % 5 == 0:
                progress(checked=checked, found=found, new=new)
    finally:
        runs.save()
    return {"checked": checked, "found": found, "new": new, "exclus": excluded, "opposition": opposed,
            "candidats": len(candidates), "deja_connus": len(skip), "appels_api": hiker.requests}

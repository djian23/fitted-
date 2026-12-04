"""Recherche de créateurs TikTok (par Apify), au même niveau que la recherche Instagram.

Deux appels Apify par recherche, bornés en nombre de résultats et en dollars (voir sources/apify.py) :
1. clockworks~tiktok-scraper : les vidéos récentes des hashtags du domaine (et des mots-clés saisis à la main,
   en recherche de vidéos), vues depuis la France. Chaque vidéo donne son auteur (authorMeta) : on en tire la
   liste des comptes candidats, et on écarte tout de suite, sans rien payer de plus, les comptes privés, hors
   tranche d'abonnés, exclus par leur nom ou leur bio, dans la liste d'opposition ou déjà vus récemment.
2. clockworks~tiktok-profile-scraper : les 8 dernières vidéos (hors épinglées) des candidats retenus, pour
   calculer leurs chiffres et vérifier pays et activité.

Champs lus (schéma de sortie des deux acteurs) : authorMeta.name / nickName / signature / bioLink / fans / video /
privateAccount / verified / region / profileUrl, et par vidéo playCount, diggCount, commentCount, shareCount,
createTime / createTimeISO, textLanguage, locationCreated, isPinned, text. Un champ absent ne fait jamais planter :
il est simplement ignoré (un compte sans nombre d'abonnés n'est pas retenu).

Engagement TikTok (tiktok_engagement, en %) : médiane, sur les dernières vidéos non épinglées qui ont des vues,
de (j'aime + commentaires + partages) / vues × 100. Médiane plutôt que moyenne : une vidéo virale isolée ne gonfle
pas le chiffre. Rapporté aux vues et non aux abonnés, car sur TikTok la plupart des vues viennent du fil « Pour toi ».

Fusion : un compte TikTok déjà en base (même pseudo) est mis à jour ; sinon, un compte Instagram cité dans la bio
qui est déjà en base, ou à défaut le même email, désigne la fiche existante, qui gagne les champs TikTok. Les champs
saisis à la main (champs_manuels) ne sont jamais remplacés."""
import logging
import re
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

import keywords as kw
from database import execute, fetchall, fetchone
from sources.apify import PROFILE_ACTOR, SEARCH_ACTOR, ApifyError, BudgetError
from textutils import find_whatsapp, first_email, french_signal, socials

logger = logging.getLogger(__name__)

SOURCE_HASHTAG = "tiktok_hashtag"       # noms des sources dans keyword_runs
SOURCE_SEARCH = "tiktok_search"
MAX_HASHTAGS = 3                        # hashtags du domaine par recherche (ils tournent d'une recherche à l'autre)
MAX_QUERIES = 2                         # mots-clés saisis à la main, cherchés en vidéos
VIDEOS_PER_KEYWORD = 25                 # vidéos lues par hashtag ou mot-clé (1er appel)
VIDEOS_PER_PROFILE = 8                  # dernières vidéos lues par créateur (2e appel)
MAX_PROFILES = 40                       # créateurs analysés au plus par recherche
DISCOVERY_BUDGET_USD = 0.60             # plafond du 1er appel (Apify exige au moins 0,50 $ pour cet acteur)
PROFILE_BUDGET_USD = 1.00               # plafond du 2e appel
DEFAULT_ACTIVE_DAYS = 60                # dernière vidéo il y a moins de 60 jours
DEFAULT_COUNTRY = "FR"                  # « FR » : France seulement ; « all » : tous pays

IG_URL_RE = re.compile(r"instagram\.com/([a-zA-Z0-9_.]{2,30})", re.I)
IG_TEXT_RE = re.compile(r"(?<![a-z0-9])(?:ig|insta|instagram)\s*(?:[:=>\-–—/|]+\s*@?|@)\s*([a-zA-Z0-9_.]{2,30})", re.I)
IG_RESERVED = {"p", "reel", "reels", "explore", "stories", "accounts", "tv", "direct"}
CITIES = ["paris", "lyon", "marseille", "bordeaux", "lille", "nantes", "toulouse", "nice", "montpellier",
          "strasbourg", "rennes", "grenoble", "toulon", "angers", "dijon", "reims", "le havre", "brest", "tours",
          "annecy", "biarritz", "la rochelle", "rouen", "metz", "nancy", "clermont-ferrand", "caen", "avignon"]
CITY_RE = re.compile(r"(?<![a-z])(" + "|".join(re.escape(c) for c in CITIES) + r")(?![a-z])", re.I)
HASHTAG_RE = re.compile(r"#([\wàâäçéèêëîïôöùûüœ]{3,40})", re.I)

TIKTOK_STATS = ["tiktok_url", "tiktok_followers", "tiktok_videos", "tiktok_engagement", "tiktok_avg_views",
                "tiktok_last_post_at", "tiktok_posts_semaine", "tiktok_checked_at"]
FILL_IF_EMPTY = ["nom", "email", "bio", "website", "ville", "pays", "niche", "youtube_url", "whatsapp",
                 "whatsapp_source", "search_id", "source_tag", "source_keyword", "signaux", "hashtags"]


# ── Lecture défensive des résultats Apify ────────────────────────────────────

def _int(v) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and v >= 0:
        return int(v)
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def _str(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def author_of(item: dict) -> dict:
    a = item.get("authorMeta")
    return a if isinstance(a, dict) else {}


def handle_of(author: dict) -> str:
    return _str(author.get("name") or author.get("uniqueId")).lower().lstrip("@")


def bio_link(author: dict) -> str | None:
    """Lien en bio (une chaîne dans les exemples d'Apify ; accepté aussi sous forme {link: …})."""
    v = author.get("bioLink")
    if isinstance(v, dict):
        v = v.get("link") or v.get("url")
    v = _str(v)
    return v or None


def posted_at(item: dict) -> datetime | None:
    t = item.get("createTime")
    if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0:
        return datetime.fromtimestamp(t, tz=timezone.utc)
    iso = _str(item.get("createTimeISO"))
    if iso:
        try:
            d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def is_error(item: dict) -> bool:
    return bool(item.get("error") or item.get("errorCode")) or not author_of(item)


def instagram_in_bio(bio: str, link: str | None = None) -> str | None:
    """Compte Instagram cité dans la bio TikTok (« insta : @lea », lien instagram.com/lea), ou None."""
    for text in (link or "", bio or ""):
        m = IG_URL_RE.search(text)
        if m and m.group(1).lower() not in IG_RESERVED:
            return m.group(1).lower().strip(".")
    m = IG_TEXT_RE.search(bio or "")
    if m:
        h = m.group(1).lower().strip(".")
        if h and h not in IG_RESERVED and len(h) >= 2:
            return h
    return None


# ── Chiffres ──────────────────────────────────────────────────────────────────

def engagement(videos: list[dict]) -> float | None:
    """Médiane de (j'aime + commentaires + partages) / vues, en %, sur les vidéos qui ont des vues."""
    rates = []
    for v in videos:
        views = _int(v.get("playCount"))
        if not views:
            continue
        inter = sum(_int(v.get(k)) or 0 for k in ("diggCount", "commentCount", "shareCount"))
        rates.append(inter / views)
    if not rates:
        return None
    return min(999.0, round(statistics.median(rates) * 100, 2))


def video_stats(videos: list[dict]) -> dict:
    """videos : dernières vidéos non épinglées, de la plus récente à la plus ancienne."""
    out = {}
    eng = engagement(videos)
    if eng is not None:
        out["tiktok_engagement"] = eng
    views = [n for n in (_int(v.get("playCount")) for v in videos) if n is not None]
    if views:
        out["tiktok_avg_views"] = sum(views) // len(views)
    dates = [d for d in (posted_at(v) for v in videos) if d]
    if dates:
        out["tiktok_last_post_at"] = dates[0]
    if len(dates) >= 3 and dates[0] > dates[-1]:
        days = (dates[0] - dates[-1]).total_seconds() / 86400
        out["tiktok_posts_semaine"] = min(99.9, round((len(dates) - 1) / days * 7, 1))
    tags = Counter()
    for v in videos:
        names = [t.get("name") for t in (v.get("hashtags") or []) if isinstance(t, dict)]
        tags.update(n.lower() for n in names if isinstance(n, str) and n)
        if not names:
            tags.update(t.lower() for t in HASHTAG_RE.findall(_str(v.get("text"))))
    if tags:
        out["hashtags"] = ["#" + t for t, _ in tags.most_common(8)]
    return out


def country(author: dict, videos: list[dict], bio: str) -> str | None:
    """« FR », « etranger » ou None (impossible à dire). Dans l'ordre : région du compte, pays d'où les vidéos ont
    été publiées, langue des légendes, puis mots français de la bio et des légendes."""
    region = _str(author.get("region")).upper()
    if region:
        return "FR" if region == "FR" else "etranger"
    locs = Counter(_str(v.get("locationCreated")).upper() for v in videos if _str(v.get("locationCreated")))
    if locs:
        top, n = locs.most_common(1)[0]
        if n * 2 >= sum(locs.values()):
            return "FR" if top == "FR" else "etranger"
    langs = [_str(v.get("textLanguage")).lower() for v in videos]
    langs = [l for l in langs if l and l not in ("un", "und")]
    if langs:
        fr = sum(1 for l in langs if l == "fr")
        if fr * 2 >= len(langs):
            return "FR"
    signal = french_signal(" ".join([bio, _str(author.get("nickName"))] + [_str(v.get("text")) for v in videos[:8]]))
    if signal > 0:
        return "FR"
    if signal < 0 or langs:
        return "etranger"
    return None


def city(text: str) -> str | None:
    m = CITY_RE.search(text or "")
    return m.group(1).title() if m else None


# ── Un créateur ───────────────────────────────────────────────────────────────

def build_tiktok_creator(author: dict, videos: list[dict], fmin: int, fmax: int, domaine: str | None = None,
                         pays: str = DEFAULT_COUNTRY, active_days: int = DEFAULT_ACTIVE_DAYS,
                         now: datetime | None = None) -> tuple[dict | None, str]:
    """(fiche créateur, verdict). Verdict ≠ 'ok' → compte écarté."""
    now = now or datetime.now(timezone.utc)
    handle = handle_of(author)
    if not handle:
        return None, "introuvable"
    if author.get("privateAccount") is True:
        return None, "prive"
    followers = _int(author.get("fans"))
    if followers is None:
        return None, "sans_chiffres"
    if not fmin <= followers <= fmax:
        return None, "hors_taille"
    bio = _str(author.get("signature"))
    link = bio_link(author)
    nickname = _str(author.get("nickName"))
    why = kw.exclusion_reason(f"{bio} {link or ''}", domaine, "creator", name=nickname or handle)
    if why:
        if kw.is_refusal(why):
            kw.add_suppression("tiktok", handle, "refus affiché dans la bio")
        return None, f"exclu:{why}"
    email = first_email(bio)
    ig = instagram_in_bio(bio, link)
    if kw.suppressed(email=email, website=link, instagram=ig, tiktok=handle):
        return None, "opposition"
    vids = [v for v in videos if v.get("isPinned") is not True]
    vids.sort(key=lambda v: posted_at(v) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    if not vids:
        return None, "sans_video"
    last = posted_at(vids[0])
    if not last or now - last > timedelta(days=active_days):
        return None, "inactif"
    where = country(author, vids, bio)
    if pays == "FR" and where == "etranger":
        return None, "etranger"
    links = [link] if link else []
    social = socials(bio + " " + " ".join(links))
    wa = find_whatsapp(" ".join(links)) or find_whatsapp(bio)
    profile_url = _str(author.get("profileUrl"))
    return {
        "tiktok_handle": handle,
        "tiktok_url": profile_url if "tiktok.com" in profile_url else f"https://www.tiktok.com/@{handle}",
        "tiktok_followers": followers,
        "tiktok_videos": _int(author.get("video")),
        "tiktok_checked_at": now,
        "instagram_handle": ig,
        "nom": nickname or None,
        "bio": bio or None,
        "website": link,
        "liens": links or None,
        "email": email,
        "youtube_url": social.get("youtube_url"),
        "whatsapp": wa, "whatsapp_source": "bio TikTok" if wa else None,
        "ville": city(bio),
        "pays": "FR" if where == "FR" else None,
        "signaux": kw.find_signals(bio, domaine, "creator") or None,
        **video_stats(vids[:VIDEOS_PER_PROFILE]),
    }, "ok"


# ── Mémoire des comptes vus ──────────────────────────────────────────────────

def known_tiktok(handles: list[str]) -> set[str]:
    """Comptes déjà analysés récemment (fiche rafraîchie il y a moins de 14 jours, ou écartés il y a moins de 30
    jours) : inutile de repayer leurs vidéos."""
    if not handles:
        return set()
    rows = fetchall(
        "SELECT lower(tiktok_handle) AS h FROM creators WHERE lower(tiktok_handle) = ANY(%s) "
        "AND tiktok_checked_at > NOW() - interval '14 days' "
        "UNION SELECT handle FROM tiktok_checked WHERE handle = ANY(%s) AND checked_at > NOW() - interval '30 days'",
        [handles, handles])
    return {r["h"] for r in rows}


def remember(handle: str, followers: int | None, verdict: str) -> None:
    execute("INSERT INTO tiktok_checked (handle, followers, verdict) VALUES (%s, %s, %s) "
            "ON CONFLICT (handle) DO UPDATE SET followers = EXCLUDED.followers, verdict = EXCLUDED.verdict, "
            "checked_at = NOW()", [handle, followers, verdict])


# ── Enregistrement et fusion ─────────────────────────────────────────────────

def _empty(v) -> bool:
    return v is None or v == "" or v == []


def find_existing(c: dict) -> tuple[dict | None, str | None]:
    """(fiche, par quoi) : même compte TikTok, puis compte Instagram cité dans la bio, puis même email."""
    row = fetchone("SELECT * FROM creators WHERE lower(tiktok_handle) = %s", [c["tiktok_handle"]])
    if row:
        return row, "tiktok"
    if c.get("instagram_handle"):
        row = fetchone("SELECT * FROM creators WHERE lower(instagram_handle) = %s", [c["instagram_handle"]])
        if row:
            return row, "instagram"
    if c.get("email"):
        row = fetchone("SELECT * FROM creators WHERE lower(email) = %s ORDER BY created_at LIMIT 1", [c["email"].lower()])
        if row:
            return row, "email"
    return None, None


def merge_into(row: dict, c: dict) -> dict:
    """Ajoute à une fiche existante les chiffres TikTok (toujours rafraîchis) et les informations qui lui manquent.
    Rien de ce qui a été saisi à la main n'est remplacé."""
    manual = set(row.get("champs_manuels") or [])
    patch = {}
    for k in TIKTOK_STATS:
        if k in c and k not in manual and c[k] is not None:
            patch[k] = c[k]
    if not row.get("tiktok_handle") and "tiktok_handle" not in manual:
        patch["tiktok_handle"] = c["tiktok_handle"]
    ig = c.get("instagram_handle")
    if ig and not row.get("instagram_handle") and "instagram_handle" not in manual \
            and not fetchone("SELECT 1 AS x FROM creators WHERE lower(instagram_handle) = %s", [ig]):
        patch["instagram_handle"] = ig
    for k in FILL_IF_EMPTY:
        if not _empty(c.get(k)) and _empty(row.get(k)) and k not in manual:
            patch[k] = c[k]
    new_links = [l for l in (c.get("liens") or []) if l not in (row.get("liens") or [])]
    if new_links and "liens" not in manual:
        patch["liens"] = list(row.get("liens") or []) + new_links
        if not row.get("email") and not patch.get("email"):
            patch["enriched_at"] = None            # nouveau lien en bio : on y cherchera l'email
    patch["last_scraped_at"] = datetime.now(timezone.utc)
    sets = ", ".join(f"{k} = %s" for k in patch)
    return execute(f"UPDATE creators SET {sets} WHERE id = %s RETURNING *", list(patch.values()) + [str(row["id"])])


def save_tiktok_creator(c: dict) -> tuple[dict | None, str]:
    """Enregistre un créateur TikTok. Retourne (fiche, 'nouveau' | 'fusionne' | 'mis_a_jour')."""
    row, by = find_existing(c)
    if row and by != "tiktok" and row.get("tiktok_handle") and row["tiktok_handle"].lower() != c["tiktok_handle"]:
        row = None                     # la fiche trouvée a déjà un autre compte TikTok : on ne mélange pas
        c = {**c, "instagram_handle": None}
    if row:
        return merge_into(row, c), ("mis_a_jour" if by == "tiktok" else "fusionne")
    data = {k: v for k, v in c.items() if v is not None}
    if data.get("instagram_handle") and fetchone("SELECT 1 AS x FROM creators WHERE lower(instagram_handle) = %s",
                                                 [data["instagram_handle"]]):
        data.pop("instagram_handle")
    data["source"] = "tiktok"
    cols = list(data)
    new = execute(f"INSERT INTO creators ({', '.join(cols)}, last_scraped_at) VALUES ({', '.join(['%s'] * len(cols))}, NOW()) "
                  "ON CONFLICT DO NOTHING RETURNING *", list(data.values()))
    if new:
        return new, "nouveau"
    row = fetchone("SELECT * FROM creators WHERE lower(tiktok_handle) = %s", [c["tiktok_handle"]])
    return (merge_into(row, c), "mis_a_jour") if row else (None, "introuvable")


# ── Recherche ─────────────────────────────────────────────────────────────────

def keywords_for(search: dict, preset: dict) -> tuple[list[str], list[str]]:
    """(hashtags, recherches) de cette recherche : hashtags du domaine classés par rendement (saisis à la main
    d'abord), et mots-clés saisis à la main (hors #) cherchés en vidéos."""
    domaine = search.get("domaine")
    manuels = preset.get("manuels") or {}
    tags = kw.order_keywords("creator", domaine, SOURCE_HASHTAG, preset.get("hashtags") or [],
                             manuels.get("hashtags") or [])[:MAX_HASHTAGS]
    typed = [k.strip() for k in (search.get("keywords") or []) if isinstance(k, str) and k.strip() and not k.startswith("#")]
    queries = kw.order_keywords("creator", domaine, SOURCE_SEARCH, typed, typed)[:MAX_QUERIES] if typed else []
    return tags, queries


def _origin(item: dict, tags: list[str], queries: list[str]) -> tuple[str, str]:
    """(source, mot-clé) qui a fait remonter cette vidéo."""
    h = item.get("searchHashtag")
    name = _str(h.get("name") if isinstance(h, dict) else h).lstrip("#").lower()
    if name:
        for t in tags:
            if t.lower() == name:
                return SOURCE_HASHTAG, t
    q = _str(item.get("searchQuery")).lower()
    if q:
        for t in queries:
            if t.lower() == q:
                return SOURCE_SEARCH, t
    inp = _str(item.get("input")).lstrip("#").lower()
    for t in tags:
        if t.lower() == inp:
            return SOURCE_HASHTAG, t
    for t in queries:
        if t.lower() == inp:
            return SOURCE_SEARCH, t
    return (SOURCE_HASHTAG, tags[0]) if tags else (SOURCE_SEARCH, queries[0])


def search_tiktok_creators(apify, search: dict, preset: dict, progress=lambda **_: None) -> dict:
    fmin, fmax, wanted = search["followers_min"], search["followers_max"], search["max_results"]
    domaine = search.get("domaine")
    opts = search.get("options") or {}
    pays = opts.get("pays") or DEFAULT_COUNTRY
    try:
        active_days = max(7, min(365, int(opts.get("actif_jours") or DEFAULT_ACTIVE_DAYS)))
    except (TypeError, ValueError):
        active_days = DEFAULT_ACTIVE_DAYS
    tags, queries = keywords_for(search, preset)
    if not tags and not queries:
        raise ValueError("Aucun hashtag pour ce domaine : ajoute des mots-clés")
    runs = {SOURCE_HASHTAG: kw.Runs(search, "creator", SOURCE_HASHTAG),
            SOURCE_SEARCH: kw.Runs(search, "creator", SOURCE_SEARCH)}
    stats = {"checked": 0, "found": 0, "new": 0, "fusionnes": 0, "exclus": 0, "opposition": 0, "candidats": 0,
             "deja_connus": 0, "hashtags": tags, "recherches": queries}
    try:
        # 1. Vidéos des hashtags et mots-clés → comptes candidats
        payload = {"resultsPerPage": VIDEOS_PER_KEYWORD, "excludePinnedPosts": True,
                   "shouldDownloadVideos": False, "shouldDownloadCovers": False}
        if tags:
            payload["hashtags"] = tags
        if queries:
            payload.update(searchQueries=queries, searchSection="/video")
        if pays == "FR":
            payload["proxyCountryCode"] = "FR"
        items = apify.run(SEARCH_ACTOR, payload, max_items=VIDEOS_PER_KEYWORD * (len(tags) + len(queries)),
                          budget_usd=DISCOVERY_BUDGET_USD, country=pays == "FR")
        candidates: dict[str, dict] = {}
        rejected: set[str] = set()
        for it in items:
            if is_error(it):
                continue
            author = author_of(it)
            handle = handle_of(author)
            source, keyword = _origin(it, tags, queries)
            runs[source].add(keyword, calls=1)
            if not handle or handle in candidates or handle in rejected:
                continue
            fans = _int(author.get("fans"))
            if author.get("privateAccount") is True or (fans is not None and not fmin <= fans <= fmax):
                rejected.add(handle)
                continue
            if kw.exclusion_reason(f"{handle.replace('.', ' ')} {_str(author.get('signature'))}", domaine, "creator",
                                   name=_str(author.get("nickName")) or handle):
                rejected.add(handle)
                stats["exclus"] += 1
                runs[source].add(keyword, excluded=1)
                continue
            candidates[handle] = {"author": author, "source": source, "keyword": keyword}
        stats["candidats"] = len(candidates)
        blocked = kw.suppressed_handles(list(candidates), kind="tiktok")
        known = known_tiktok(list(candidates))
        stats["opposition"] += len(blocked)
        stats["deja_connus"] = len(known)
        todo = [h for h in candidates if h not in blocked and h not in known][:min(MAX_PROFILES, wanted + 10)]
        if not todo:
            return stats
        # 2. Dernières vidéos des candidats → chiffres, pays, activité
        try:
            videos = apify.run(PROFILE_ACTOR, {"profiles": todo, "resultsPerPage": VIDEOS_PER_PROFILE,
                                               "profileSorting": "latest", "excludePinnedPosts": True,
                                               "profileScrapeSections": ["videos"], "shouldDownloadVideos": False,
                                               "shouldDownloadCovers": False},
                               max_items=len(todo) * VIDEOS_PER_PROFILE, budget_usd=PROFILE_BUDGET_USD)
        except BudgetError as e:
            stats["error"] = str(e)
            return stats
        by_handle: dict[str, list] = {}
        for v in videos:
            if not is_error(v):
                by_handle.setdefault(handle_of(author_of(v)), []).append(v)
        for handle in todo:
            if stats["found"] >= wanted:
                break
            cand = candidates[handle]
            vids = by_handle.get(handle) or []
            stats["checked"] += 1
            if not vids:
                remember(handle, _int(cand["author"].get("fans")), "introuvable")
                continue
            author = {**cand["author"], **{k: v for k, v in author_of(vids[0]).items() if v not in (None, "")}}
            creator, verdict = build_tiktok_creator(author, vids, fmin, fmax, domaine, pays, active_days)
            if not creator:
                remember(handle, _int(author.get("fans")), verdict)
                if verdict.startswith("exclu:"):
                    stats["exclus"] += 1
                    runs[cand["source"]].add(cand["keyword"], excluded=1)
                elif verdict == "opposition":
                    stats["opposition"] += 1
                continue
            creator.update(niche=domaine, source_tag=("#" if cand["source"] == SOURCE_HASHTAG else "") + cand["keyword"], source_keyword=cand["keyword"],
                           search_id=search.get("id"))
            row, how = save_tiktok_creator(creator)
            if not row:
                continue
            remember(handle, creator["tiktok_followers"], "ok")
            stats["found"] += 1
            stats["new"] += int(how == "nouveau")
            stats["fusionnes"] += int(how == "fusionne")
            runs[cand["source"]].add(cand["keyword"], found=1, new=int(how == "nouveau"))
            if stats["checked"] % 5 == 0:
                progress(checked=stats["checked"], found=stats["found"], new=stats["new"])
    finally:
        for r in runs.values():
            r.save()
        stats.update(resultats_apify=apify.items, cout_usd=round(apify.cost, 2))
    return stats


__all__ = ["search_tiktok_creators", "build_tiktok_creator", "engagement", "instagram_in_bio", "save_tiktok_creator",
           "ApifyError"]

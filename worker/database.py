import json
import re
from contextlib import contextmanager

import psycopg2
import psycopg2.extras

import vault
from config import DATABASE_URL

psycopg2.extras.register_uuid()


@contextmanager
def cursor():
    conn = psycopg2.connect(DATABASE_URL)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetchall(sql, params=None) -> list[dict]:
    with cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def fetchone(sql, params=None) -> dict | None:
    with cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


def execute(sql, params=None) -> dict | None:
    with cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            row = cur.fetchone()
            return dict(row) if row else None
        return None


def _update(table: str, row_id, data: dict):
    if not data:
        return
    sets = ", ".join(f"{k} = %s" for k in data)
    execute(f"UPDATE {table} SET {sets} WHERE id = %s", list(data.values()) + [row_id])


# ── Réglages ──────────────────────────────────────────────────────────────────

def get_setting(key: str) -> tuple[dict, dict]:
    row = fetchone("SELECT value FROM settings WHERE key = %s", [key])
    return vault.read(row["value"] if row else None)


def set_setting(key: str, public: dict, secret: dict | None = None):
    if secret is None:
        secret = get_setting(key)[1]
    execute(
        "INSERT INTO settings (key, value, updated_at) VALUES (%s, %s, NOW()) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()",
        [key, json.dumps(vault.pack(public, secret))],
    )


def get_key(name: str) -> str:
    """Clé d'API : réglages du dashboard d'abord, variable d'environnement sinon."""
    import os
    _, secret = get_setting("integrations")
    return (secret.get(name.lower()) or os.environ.get(name.upper(), "") or "").strip()


# ── Marques ───────────────────────────────────────────────────────────────────
# Une recherche ne doit jamais écraser le travail commercial : statut, score et
# notes d'une marque déjà connue restent intacts, on ne fait que compléter.

BRAND_KEYS = [
    ("domaine", "lower(domaine) = lower(%s)"),
    ("siren", "siren = %s"),
    ("meta_page_id", "meta_page_id = %s"),
    ("instagram_handle", "lower(instagram_handle) = lower(%s)"),
    ("linkedin_url", "lower(rtrim(linkedin_url, '/')) = lower(rtrim(%s, '/'))"),   # page entreprise LinkedIn
]


def find_brand(data: dict) -> dict | None:
    for key, cond in BRAND_KEYS:
        if data.get(key):
            row = fetchone(f"SELECT * FROM brands WHERE {cond} LIMIT 1", [data[key]])
            if row:
                return row
    if data.get("nom") and not data.get("domaine") and not data.get("siren"):
        return fetchone("SELECT * FROM brands WHERE lower(nom) = lower(%s) LIMIT 1", [data["nom"]])
    return None


def upsert_brand(data: dict, existing: dict | None = None) -> tuple[dict | None, bool]:
    """Retourne (marque, créée ?). existing : fiche déjà rapprochée par l'appelant (ex. par le nom)."""
    data = {k: v for k, v in data.items() if v not in (None, "", [])}
    if not data.get("nom"):
        return None, False
    existing = existing or find_brand(data)
    if existing:
        patch = {}
        manual = set(existing.get("champs_manuels") or [])     # saisi à la main : jamais remplacé
        for k, v in data.items():
            if k in ("status", "score", "search_id", "source", "nom") or k in manual:
                continue
            if k in ("a_pub_meta", "est_ecommerce"):
                if v and not existing.get(k):
                    patch[k] = True
            elif existing.get(k) in (None, ""):
                patch[k] = v
        _update("brands", existing["id"], patch)
        return {**existing, **patch}, False
    cols = list(data.keys())
    row = execute(
        f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        "ON CONFLICT DO NOTHING RETURNING *",
        list(data.values()),
    )
    return row, row is not None


def update_brand(brand_id, data: dict):
    _update("brands", brand_id, data)


# ── Créateurs ─────────────────────────────────────────────────────────────────

CREATOR_REFRESH = [
    "instagram_pk", "nom", "bio", "website", "followers", "following", "media_count",
    "engagement_rate", "avg_likes", "avg_comments", "avg_views", "est_business",
    "partenariats_count", "marques_partenaires", "ville", "pays", "est_verifie", "categorie",
    "liens", "hashtags", "dernier_post_at", "posts_par_semaine", "part_reels",
]


def upsert_creator(data: dict) -> tuple[dict | None, bool]:
    """Retourne (créateur, créé ?). Rafraîchit les chiffres, garde statut / niche / email connus."""
    data = {k: v for k, v in data.items() if v is not None}
    if data.get("tiktok_handle") and data.get("instagram_handle"):
        _link_tiktok(data)
    cols = list(data.keys())
    # un champ saisi à la main dans le CRM (champs_manuels) n'est jamais remplacé par un nouveau passage
    keep = "'{c}' = ANY(creators.champs_manuels)"
    updates = [f"{c} = CASE WHEN {keep.format(c=c)} THEN creators.{c} ELSE EXCLUDED.{c} END"
               for c in cols if c in CREATOR_REFRESH]
    for c in ("email", "telephone", "niche", "source_tag", "search_id", "tiktok_handle", "youtube_url", "whatsapp",
              "whatsapp_source"):
        if c in cols:
            updates.append(f"{c} = CASE WHEN {keep.format(c=c)} THEN creators.{c} ELSE COALESCE(creators.{c}, EXCLUDED.{c}) END")
    updates.append("last_scraped_at = NOW()")
    row = execute(
        f"INSERT INTO creators ({', '.join(cols)}, last_scraped_at) "
        f"VALUES ({', '.join(['%s'] * len(cols))}, NOW()) "
        f"ON CONFLICT (instagram_handle) DO UPDATE SET {', '.join(updates)} "
        "RETURNING *, (xmax = 0) AS inserted",
        list(data.values()),
    )
    if not row:
        return None, False
    return row, bool(row.pop("inserted"))


def tiktok_owner(handle: str | None, except_id=None) -> dict | None:
    """Fiche qui porte déjà ce compte TikTok (un compte TikTok = une seule fiche)."""
    if not handle:
        return None
    cond, params = "", [handle.lower().lstrip("@")]
    if except_id:
        cond, params = "AND id <> %s", params + [except_id]
    return fetchone(f"SELECT id, instagram_handle FROM creators WHERE lower(tiktok_handle) = %s {cond} LIMIT 1", params)


def _link_tiktok(data: dict) -> None:
    """Créateur Instagram dont la bio cite un compte TikTok déjà en base : si c'est une fiche TikTok seule, elle gagne
    ce compte Instagram (les deux fiches n'en font qu'une) ; si le compte TikTok appartient à une autre fiche
    Instagram, il n'est pas recopié."""
    data["tiktok_handle"] = data["tiktok_handle"].lower().lstrip("@")
    owner = tiktok_owner(data["tiktok_handle"])
    if not owner or (owner["instagram_handle"] or "").lower() == data["instagram_handle"].lower():
        return
    if owner["instagram_handle"] is None and not fetchone("SELECT 1 FROM creators WHERE instagram_handle = %s",
                                                          [data["instagram_handle"]]):
        execute("UPDATE creators SET instagram_handle = %s WHERE id = %s", [data["instagram_handle"], owner["id"]])
    else:
        data.pop("tiktok_handle")


def update_creator(creator_id, data: dict):
    _update("creators", creator_id, data)


def creator_label(p: dict | None) -> str:
    """Compte principal d'un créateur, avec sa plateforme quand ce n'est pas Instagram : « @lea » ou « @lea · TikTok ».
    Copie : api/crm.py (creator_label) et dashboard/src/lib/tiktok.js (creatorLabel)."""
    p = p or {}
    if p.get("instagram_handle"):
        return f"@{p['instagram_handle']}"
    if p.get("tiktok_handle"):
        return f"@{p['tiktok_handle']} · TikTok"
    return "le créateur"


# ── Journal ───────────────────────────────────────────────────────────────────

def log_activity(kind: str, prospect_id, type_: str, body: str):
    col = "brand_id" if kind == "brand" else "creator_id"
    execute(f"INSERT INTO activities ({col}, type, body) VALUES (%s, %s, %s)", [prospect_id, type_, body])


def save_message(data: dict) -> dict | None:
    cols = list(data.keys())
    return execute(
        f"INSERT INTO messages ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
        list(data.values()),
    )


# ── Liste d'exclusion permanente ──────────────────────────────────────────────
# Une adresse, un domaine ou un compte Instagram qui a dit STOP (ou dont l'adresse n'existe pas)
# n'est plus jamais contacté, même si la fiche est supprimée puis retrouvée par une recherche.

SUPPRESSION_KINDS = ("email", "domain", "instagram", "linkedin", "whatsapp", "tiktok")
_EMAIL_OK = re.compile(r"^[^@\s<>]+@[a-z0-9.\-]+\.[a-z]{2,24}$")
_DOMAIN_OK = re.compile(r"^[a-z0-9][a-z0-9.\-]*\.[a-z]{2,24}$")
_HANDLE_OK = re.compile(r"^[a-z0-9_.]{1,30}$")


def normalize_suppression(kind: str, value: str | None) -> str | None:
    """Forme canonique (minuscules, sans « mailto: », sans « www. », sans @) ; None si la valeur est invalide."""
    v = (value or "").strip().lower()
    if kind == "email":
        v = re.sub(r"^mailto:", "", v).split("?")[0].strip("<> ")
        return v if _EMAIL_OK.match(v) else None
    if kind == "domain":
        v = v.split("@")[-1]
        v = re.sub(r"^[a-z]+://", "", v).split("/")[0].split(":")[0].strip(".")
        v = re.sub(r"^www\.", "", v)
        return v if _DOMAIN_OK.match(v) else None
    if kind == "instagram":
        v = re.sub(r"^(?:https?://)?(?:www\.)?instagram\.com/", "", v).strip("/ ").lstrip("@").split("/")[0].split("?")[0]
        return v if _HANDLE_OK.match(v) else None
    if kind == "tiktok":
        v = re.sub(r"^(?:https?://)?(?:www\.|m\.)?tiktok\.com/", "", v).strip("/ ").lstrip("@").split("/")[0].split("?")[0]
        return v if _HANDLE_OK.match(v) else None
    if kind == "linkedin":                       # identifiant public du profil (linkedin.com/in/<identifiant>)
        from unipile import public_identifier
        return public_identifier(value)
    if kind == "whatsapp":                       # numéro au format E.164
        from textutils import phone_e164
        return phone_e164(value)
    return None


def add_suppression(kind: str, value: str | None, reason: str) -> bool:
    """Ajoute une entrée (idempotent). Renvoie True si elle est nouvelle."""
    v = normalize_suppression(kind, value)
    if not v:
        return False
    row = execute("INSERT INTO suppressions (kind, value, reason) VALUES (%s, %s, %s) "
                  "ON CONFLICT (kind, value) DO NOTHING RETURNING id", [kind, v, reason])
    return row is not None


def _email_domains(email: str) -> list[str]:
    from textutils import web_domain
    host = email.rsplit("@", 1)[-1]
    return list(dict.fromkeys(d for d in (host, web_domain(host)) if d))


def find_suppression(emails=(), domains=(), handles=(), linkedin=(), whatsapp=(), tiktok=()) -> dict | None:
    """Première entrée de la liste qui concerne l'une de ces adresses, l'un de ces domaines ou comptes."""
    em = [v for v in (normalize_suppression("email", e) for e in emails) if v]
    dom = []
    for d in (v for v in (normalize_suppression("domain", d) for d in domains) if v):
        dom += _email_domains("x@" + d)          # le domaine et son domaine principal (boutique.lune.fr → lune.fr)
    for e in em:
        dom += _email_domains(e)
    ig = [v for v in (normalize_suppression("instagram", h) for h in handles) if v]
    li = [v for v in (normalize_suppression("linkedin", x) for x in linkedin) if v]
    wa = [v for v in (normalize_suppression("whatsapp", x) for x in whatsapp) if v]
    tt = [v for v in (normalize_suppression("tiktok", x) for x in tiktok) if v]
    if not (em or dom or ig or li or wa or tt):
        return None
    return fetchone(
        "SELECT * FROM suppressions WHERE (kind = 'email' AND value = ANY(%s)) "
        "OR (kind = 'domain' AND value = ANY(%s)) OR (kind = 'instagram' AND value = ANY(%s)) "
        "OR (kind = 'linkedin' AND value = ANY(%s)) OR (kind = 'whatsapp' AND value = ANY(%s)) "
        "OR (kind = 'tiktok' AND value = ANY(%s)) "
        "ORDER BY created_at LIMIT 1", [em, list(dict.fromkeys(dom)), ig, li, wa, tt])


def prospect_suppression(kind: str, p: dict, email: str | None = None, linkedin=(), whatsapp=()) -> dict | None:
    """Le prospect (ou l'adresse, le profil LinkedIn, le numéro qu'on s'apprête à utiliser) est-il dans la liste d'exclusion ?"""
    domains = [p.get("domaine")] if kind == "brand" else []
    return find_suppression(emails=[email] if email else [], domains=domains, handles=[p.get("instagram_handle")],
                            linkedin=linkedin, whatsapp=whatsapp, tiktok=[p.get("tiktok_handle")] if kind == "creator" else [])


def suppress_prospect(kind: str, p: dict, reason: str, emails=(), whole: bool = True, linkedin=(), whatsapp=()) -> int:
    """Met le prospect dans la liste : ses adresses, son compte Instagram et, pour une marque, son domaine
    (whole=False : seulement les adresses données, par exemple après un rebond). linkedin / whatsapp : le profil ou
    le numéro qui a demandé à ne plus être contacté (réponse reçue par LinkedIn ou WhatsApp)."""
    from textutils import is_webmail
    added = 0
    for x in dict.fromkeys(x for x in linkedin if x):
        added += add_suppression("linkedin", x, reason)
    for x in dict.fromkeys(x for x in whatsapp if x):
        added += add_suppression("whatsapp", x, reason)
    pool = list(emails)
    if whole:
        pool += [p.get("email_contact"), p.get("email_decideur")] if kind == "brand" else [p.get("email")]
    for e in dict.fromkeys(x for x in pool if x):
        added += add_suppression("email", e, reason)
    if whole:
        added += add_suppression("instagram", p.get("instagram_handle"), reason)
        if kind == "creator":
            added += add_suppression("tiktok", p.get("tiktok_handle"), reason)
        dom = p.get("domaine") if kind == "brand" else None
        if dom and not is_webmail(dom):
            added += add_suppression("domain", dom, reason)
    return added

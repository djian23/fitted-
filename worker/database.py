import json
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


def upsert_brand(data: dict) -> tuple[dict | None, bool]:
    """Retourne (marque, créée ?)."""
    data = {k: v for k, v in data.items() if v not in (None, "", [])}
    if not data.get("nom"):
        return None, False
    existing = find_brand(data)
    if existing:
        patch = {}
        for k, v in data.items():
            if k in ("status", "score", "search_id", "source", "nom"):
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
    cols = list(data.keys())
    updates = [f"{c} = EXCLUDED.{c}" for c in cols if c in CREATOR_REFRESH]
    for c in ("email", "telephone", "niche", "source_tag", "search_id", "tiktok_handle", "youtube_url"):
        if c in cols:
            updates.append(f"{c} = COALESCE(creators.{c}, EXCLUDED.{c})")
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


def update_creator(creator_id, data: dict):
    _update("creators", creator_id, data)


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

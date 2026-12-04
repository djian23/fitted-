import os
import psycopg2
import psycopg2.extras
from contextlib import contextmanager
from config import DATABASE_URL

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

def fetchall(sql, params=None):
    with cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

def fetchone(sql, params=None):
    with cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

def execute(sql, params=None):
    with cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            row = cur.fetchone()
            return dict(row) if row else None
        return None

# ── Brands ────────────────────────────────────────────────────────────────────

def upsert_brand(data: dict) -> dict | None:
    domaine = data.get("domaine")
    siren   = data.get("siren")

    if domaine:
        existing = fetchone("SELECT id FROM brands WHERE domaine = %s", [domaine])
    elif siren:
        existing = fetchone("SELECT id FROM brands WHERE siren = %s", [siren])
    else:
        existing = None

    cols   = list(data.keys())
    vals   = list(data.values())
    placeholders = ", ".join(["%s"] * len(cols))
    col_names    = ", ".join(cols)

    if existing:
        sets = ", ".join(f"{c} = %s" for c in cols)
        return execute(
            f"UPDATE brands SET {sets} WHERE id = %s RETURNING *",
            vals + [existing["id"]],
        )
    else:
        return execute(
            f"INSERT INTO brands ({col_names}) VALUES ({placeholders}) "
            f"ON CONFLICT DO NOTHING RETURNING *",
            vals,
        )

def update_brand(brand_id: str, data: dict):
    sets   = ", ".join(f"{k} = %s" for k in data)
    params = list(data.values()) + [brand_id]
    execute(f"UPDATE brands SET {sets} WHERE id = %s", params)

def get_brands_for_enrichment(limit: int = 50) -> list:
    return fetchall(
        "SELECT id, domaine FROM brands WHERE enriched_at IS NULL AND domaine IS NOT NULL "
        "ORDER BY created_at LIMIT %s",
        [limit],
    )

def get_brands_unscored(limit: int = 100) -> list:
    return fetchall(
        "SELECT * FROM brands WHERE score = 0 AND status != 'signed' LIMIT %s",
        [limit],
    )

def get_brands_to_contact(limit: int = 20) -> list:
    return fetchall(
        "SELECT * FROM brands WHERE status = 'qualified' AND email_decideur IS NOT NULL "
        "AND score >= 2 ORDER BY score DESC LIMIT %s",
        [limit],
    )

# ── Creators ──────────────────────────────────────────────────────────────────

def upsert_creator(data: dict) -> dict | None:
    cols         = list(data.keys())
    vals         = list(data.values())
    col_names    = ", ".join(cols)
    placeholders = ", ".join(["%s"] * len(cols))
    updates      = ", ".join(
        f"{c} = EXCLUDED.{c}" for c in cols if c != "instagram_handle"
    )
    return execute(
        f"INSERT INTO creators ({col_names}) VALUES ({placeholders}) "
        f"ON CONFLICT (instagram_handle) DO UPDATE SET {updates} RETURNING *",
        vals,
    )

def update_creator(creator_id: str, data: dict):
    sets   = ", ".join(f"{k} = %s" for k in data)
    params = list(data.values()) + [creator_id]
    execute(f"UPDATE creators SET {sets} WHERE id = %s", params)

def get_creators_unscored(limit: int = 100) -> list:
    return fetchall("SELECT * FROM creators WHERE score = 0 LIMIT %s", [limit])

def get_creators_to_contact(limit: int = 20) -> list:
    return fetchall(
        "SELECT * FROM creators WHERE status = 'qualified' AND email IS NOT NULL "
        "AND score >= 3 ORDER BY score DESC LIMIT %s",
        [limit],
    )

# ── Messages ──────────────────────────────────────────────────────────────────

def save_message(data: dict) -> dict | None:
    cols         = list(data.keys())
    vals         = list(data.values())
    col_names    = ", ".join(cols)
    placeholders = ", ".join(["%s"] * len(cols))
    return execute(
        f"INSERT INTO messages ({col_names}) VALUES ({placeholders}) RETURNING *",
        vals,
    )

def get_message_by_external_id(external_id: str) -> dict | None:
    return fetchone("SELECT * FROM messages WHERE external_id = %s", [external_id])

# ── Sequences ─────────────────────────────────────────────────────────────────

def get_pending_sequences() -> list:
    return fetchall(
        """
        SELECT ps.*,
               row_to_json(seq) AS sequences,
               row_to_json(b)   AS brands,
               row_to_json(c)   AS creators
        FROM prospect_sequences ps
        LEFT JOIN sequences seq ON seq.id = ps.sequence_id
        LEFT JOIN brands    b   ON b.id   = ps.brand_id
        LEFT JOIN creators  c   ON c.id   = ps.creator_id
        WHERE ps.status = 'active' AND ps.next_send_at <= NOW()
        LIMIT 50
        """
    )

def update_prospect_sequence(seq_id: str, data: dict):
    sets   = ", ".join(f"{k} = %s" for k in data)
    params = list(data.values()) + [seq_id]
    execute(f"UPDATE prospect_sequences SET {sets} WHERE id = %s", params)

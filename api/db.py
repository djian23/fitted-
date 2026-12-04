import json
import os
from contextlib import contextmanager
from contextvars import ContextVar

import psycopg2
import psycopg2.extras

import vault

psycopg2.extras.register_uuid()

# Mode démo : la requête lit et écrit dans le schéma « demo » (données fictives) au lieu des vraies tables.
DEMO: ContextVar[bool] = ContextVar("demo", default=False)


def is_demo() -> bool:
    return DEMO.get()


@contextmanager
def cursor(schema: str | None = None):
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            schema = schema or ("demo" if DEMO.get() else None)
            if schema:
                cur.execute(f"SET search_path TO {schema}")
            yield cur
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetchall(sql: str, params=None) -> list:
    with cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def fetchone(sql: str, params=None) -> dict | None:
    with cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


def execute(sql: str, params=None) -> dict | None:
    with cursor() as cur:
        cur.execute(sql, params)
        if cur.description:
            row = cur.fetchone()
            return dict(row) if row else None
        return None


def count(sql: str, params=None) -> int:
    with cursor() as cur:
        cur.execute(sql, params)
        return next(iter(cur.fetchone().values()))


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

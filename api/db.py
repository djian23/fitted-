import os
import psycopg2
import psycopg2.extras
from contextlib import contextmanager

@contextmanager
def cursor():
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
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

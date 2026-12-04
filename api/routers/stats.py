from fastapi import APIRouter, Query

from crm import PROBA_SQL
from db import count, fetchall, fetchone
from routers.messages import TO_HANDLE

router = APIRouter()

REPLIED = "('positive', 'negative', 'neutral')"


def deals() -> dict:
    """Affaires avec les marques : montant en jeu, prévision pondérée par la probabilité, signé, commission."""
    row = fetchone(f"""
        SELECT COUNT(*) FILTER (WHERE montant_estime IS NOT NULL AND status NOT IN ('signed', 'lost')) AS open_count,
               COALESCE(SUM(montant_estime) FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS open_amount,
               COALESCE(SUM(montant_estime * {PROBA_SQL} / 100.0) FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS weighted,
               COALESCE(SUM(montant_estime) FILTER (WHERE status = 'signed'), 0) AS signed_amount,
               COALESCE(SUM(montant_estime * COALESCE(commission_pct, 0) / 100.0) FILTER (WHERE status = 'signed'), 0) AS commission,
               COALESCE(SUM(montant_estime * COALESCE(commission_pct, 0) / 100.0 * {PROBA_SQL} / 100.0)
                        FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS commission_weighted
        FROM brands WHERE montant_estime IS NOT NULL""")
    return {k: (round(float(v)) if v is not None else 0) for k, v in row.items()}


def email_stats(where: str, params: list) -> dict:
    """Retours par rapport aux emails envoyés. Un prospect compte une fois, avec sa dernière réponse."""
    row = fetchone(f"""
        WITH sent AS (
            SELECT COALESCE(brand_id, creator_id) AS pid, status FROM messages m
            WHERE direction = 'outbound' AND type = 'email' AND status IN ('sent', 'bounced') AND {where}
        ), replies AS (
            SELECT DISTINCT ON (COALESCE(brand_id, creator_id)) COALESCE(brand_id, creator_id) AS pid, sentiment
            FROM messages m
            WHERE direction = 'inbound' AND type = 'email' AND sentiment IN {REPLIED} AND {where}
            ORDER BY COALESCE(brand_id, creator_id), created_at DESC
        )
        SELECT (SELECT COUNT(*) FROM sent) AS sent,
               (SELECT COUNT(DISTINCT pid) FROM sent) AS contacted,
               (SELECT COUNT(*) FROM sent WHERE status = 'bounced') AS bounced,
               (SELECT COUNT(*) FROM replies) AS replied,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'positive') AS positive,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'negative') AS negative,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'neutral') AS neutral
        """, params * 2)
    contacted = row["contacted"] or 0
    pct = lambda n: round(n / contacted * 100, 1) if contacted else 0
    return {**row, "reply_rate": pct(row["replied"]), "positive_rate": pct(row["positive"]),
            "negative_rate": pct(row["negative"]), "bounce_rate": round(row["bounced"] / row["sent"] * 100, 1) if row["sent"] else 0}


@router.get("")
def get_stats(days: int = Query(30, ge=0, le=365)):
    period, params = ("COALESCE(m.sent_at, m.created_at) >= NOW() - make_interval(days => %s)", [days]) if days else ("TRUE", [])

    def funnel(table: str, contacted: str, replied: str, won: str) -> dict:
        return fetchone(f"""SELECT COUNT(*) AS total,
            COUNT(*) FILTER (WHERE status = 'qualified') AS qualified,
            COUNT(*) FILTER (WHERE status IN {contacted}) AS contacted,
            COUNT(*) FILTER (WHERE status IN {replied}) AS replied,
            COUNT(*) FILTER (WHERE status = '{won}') AS won,
            COUNT(*) FILTER (WHERE status = 'lost') AS lost FROM {table}""")

    brands = funnel("brands", "('contacted','replied','meeting','signed','lost')", "('replied','meeting','signed')", "signed")
    creators = funnel("creators", "('contacted','replied','registered','lost')", "('replied','registered')", "registered")

    activity = fetchall("""
        SELECT to_char(d, 'DD/MM') AS date,
               COUNT(m.id) FILTER (WHERE m.direction = 'outbound' AND m.status IN ('sent', 'bounced')) AS sent,
               COUNT(m.id) FILTER (WHERE m.direction = 'inbound' AND m.sentiment IN ('positive', 'negative', 'neutral')) AS replies
        FROM generate_series(CURRENT_DATE - 13, CURRENT_DATE, interval '1 day') AS d
        LEFT JOIN messages m ON COALESCE(m.sent_at, m.created_at)::date = d::date
        GROUP BY d ORDER BY d""")

    by_sequence = []
    for s in fetchall("SELECT id, nom, canal, target_type, active FROM sequences ORDER BY created_at DESC LIMIT 20"):
        st = email_stats(f"m.sequence_id = %s AND {period}", [str(s["id"])] + params)
        if st["sent"]:
            by_sequence.append({**s, **st})

    by_domain = fetchall("""
        SELECT domaine, SUM(brands)::int AS brands, SUM(creators)::int AS creators,
               SUM(contacted)::int AS contacted, SUM(replied)::int AS replied, SUM(won)::int AS won
        FROM (
            SELECT secteur AS domaine, COUNT(*) AS brands, 0 AS creators,
                   COUNT(*) FILTER (WHERE status IN ('contacted','replied','meeting','signed','lost')) AS contacted,
                   COUNT(*) FILTER (WHERE status IN ('replied','meeting','signed')) AS replied,
                   COUNT(*) FILTER (WHERE status = 'signed') AS won
            FROM brands WHERE secteur IS NOT NULL GROUP BY 1
            UNION ALL
            SELECT niche, 0, COUNT(*),
                   COUNT(*) FILTER (WHERE status IN ('contacted','replied','registered','lost')),
                   COUNT(*) FILTER (WHERE status IN ('replied','registered')),
                   COUNT(*) FILTER (WHERE status = 'registered')
            FROM creators WHERE niche IS NOT NULL GROUP BY 1
        ) x GROUP BY domaine ORDER BY SUM(brands) + SUM(creators) DESC LIMIT 20""")

    return {
        "days": days,
        "brands": brands, "creators": creators,
        "email": email_stats(period, params),
        "dms_sent": count(f"SELECT COUNT(*) FROM messages m WHERE direction = 'outbound' AND type = 'instagram_dm' AND {period}", params),
        "sent_today": count("SELECT COUNT(*) FROM messages WHERE direction = 'outbound' AND status = 'sent' AND sent_at::date = CURRENT_DATE"),
        "tasks_due": count("SELECT COUNT(*) FROM tasks WHERE done_at IS NULL AND due_date <= CURRENT_DATE"),
        "unread_positive": count(f"SELECT COUNT(*) FROM messages m WHERE {TO_HANDLE} AND m.sentiment = 'positive'"),
        "to_handle": count(f"SELECT COUNT(*) FROM messages m WHERE {TO_HANDLE}"),
        "deals": deals(),
        "matches": count("SELECT COUNT(*) FROM matches"),
        "activity": activity, "by_sequence": by_sequence, "by_domain": by_domain,
    }


TOOLS = {"instagram_createurs": "Instagram · créateurs", "instagram": "Instagram · marques",
         "google_maps": "Google Maps", "meta_ads": "Meta Ad Library", "registre": "Registre des sociétés",
         "manuel": "Ajout manuel"}
UNION = """
    SELECT created_at, COALESCE(source, 'manuel') AS tool, status,
           COALESCE(email_decideur, email_contact) IS NOT NULL AS has_email FROM brands
    UNION ALL
    SELECT created_at, 'instagram_createurs', status, email IS NOT NULL FROM creators
"""


@router.get("/sources")
def source_stats(days: int = Query(30, ge=7, le=90)):
    """Prospects trouvés par jour et par outil, plus la qualité de ce que chaque outil ramène."""
    rows = fetchall(f"""
        SELECT to_char(d, 'DD/MM') AS date, x.tool, COUNT(x.tool) AS n
        FROM generate_series(CURRENT_DATE - %s + 1, CURRENT_DATE, interval '1 day') AS d
        LEFT JOIN ({UNION}) x ON x.created_at::date = d::date
        GROUP BY d, x.tool ORDER BY d""", [days])
    daily: dict[str, dict] = {}
    for r in rows:
        day = daily.setdefault(r["date"], {"date": r["date"], "total": 0})
        if r["tool"]:
            day[r["tool"]] = r["n"]
            day["total"] += r["n"]
    tools = fetchall(f"""
        SELECT tool,
               COUNT(*) FILTER (WHERE created_at::date = CURRENT_DATE) AS today,
               COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE - 6) AS week,
               COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE - 29) AS month,
               COUNT(*) AS total,
               COUNT(*) FILTER (WHERE status <> 'discovered') AS qualified,
               COUNT(*) FILTER (WHERE has_email) AS with_email,
               COUNT(*) FILTER (WHERE status NOT IN ('discovered', 'qualified')) AS contacted,
               COUNT(*) FILTER (WHERE status IN ('replied', 'meeting', 'signed', 'registered')) AS replied
        FROM ({UNION}) x GROUP BY tool ORDER BY COUNT(*) DESC""")
    for t in tools:
        t["label"] = TOOLS.get(t["tool"], t["tool"])
    keys = ("today", "week", "month", "total", "qualified", "with_email", "contacted", "replied")
    return {"days": days, "daily": list(daily.values()), "tools": tools, "labels": TOOLS,
            "global": {k: sum(t[k] for t in tools) for k in keys}}

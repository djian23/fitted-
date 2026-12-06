from typing import Literal, Optional

from fastapi import APIRouter, Query

from crm import PROBA_SQL
from db import count, fetchall, fetchone
from routers.messages import TO_HANDLE
from routers.conversations import count_to_handle

router = APIRouter()

REPLIED = "('positive', 'negative', 'neutral')"

# ── Période calendaire : jour, semaine (lundi-dimanche), mois ou année, à l'heure de Paris ──
Period = Literal["day", "week", "month", "year"]
LOCAL = "AT TIME ZONE 'Europe/Paris'"
BUCKET = {"day": "hour", "week": "day", "month": "day", "year": "month"}
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def window(period: str, offset: int) -> dict:
    """Début et fin (heure locale, fin exclue) de la période, et de la précédente pour comparer."""
    return fetchone(f"""
        WITH b AS (SELECT date_trunc(%(p)s, NOW() {LOCAL}) - %(o)s * ('1 ' || %(p)s)::interval AS start)
        SELECT start, start + ('1 ' || %(p)s)::interval AS end, start - ('1 ' || %(p)s)::interval AS prev FROM b""",
        {"p": period, "o": offset})


def series_label(period: str, d) -> str:
    if period == "day":
        return f"{d.hour:02d} h"
    if period == "year":
        return MOIS[d.month - 1]
    return d.strftime("%d/%m")


# Date à laquelle une marque est devenue cliente : contrat signé, sinon passage au statut « Signé », sinon dernière mise à jour.
SIGNED_ON = """COALESCE(
    (SELECT MAX(c.signed_at) FROM contracts c WHERE c.brand_id = brands.id AND c.status = 'signed'),
    (SELECT MAX(a.created_at) FROM activities a WHERE a.brand_id = brands.id AND a.type = 'status' AND a.body LIKE '%%→ Signé%%'),
    brands.updated_at)"""


def deals(win: Optional[dict] = None) -> dict:
    """Affaires avec les marques : montant en jeu et prévision pondérée (aujourd'hui), signé et commission
    (sur la période si elle est donnée, sinon depuis le début)."""
    signed, params = "status = 'signed'", []
    if win:
        signed = f"status = 'signed' AND ({SIGNED_ON} {LOCAL}) >= %s AND ({SIGNED_ON} {LOCAL}) < %s"
        params = [win["start"], win["end"]]
    row = fetchone(f"""
        SELECT COUNT(*) FILTER (WHERE montant_estime IS NOT NULL AND status NOT IN ('signed', 'lost')) AS open_count,
               COALESCE(SUM(montant_estime) FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS open_amount,
               COALESCE(SUM(montant_estime * {PROBA_SQL} / 100.0) FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS weighted,
               COUNT(*) FILTER (WHERE {signed}) AS signed_count,
               COALESCE(SUM(montant_estime) FILTER (WHERE {signed}), 0) AS signed_amount,
               COALESCE(SUM(montant_estime * COALESCE(commission_pct, 0) / 100.0) FILTER (WHERE {signed}), 0) AS commission,
               COALESCE(SUM(montant_estime * COALESCE(commission_pct, 0) / 100.0 * {PROBA_SQL} / 100.0)
                        FILTER (WHERE status NOT IN ('signed', 'lost')), 0) AS commission_weighted
        FROM brands WHERE montant_estime IS NOT NULL""", params * 3)
    return {k: (round(float(v)) if v is not None else 0) for k, v in row.items()}


CHANNELS = ("email", "linkedin", "instagram_dm", "tiktok_dm", "whatsapp")


def email_stats(where: str, params: list, channel: str | None = "email") -> dict:
    """Retours par rapport aux messages envoyés sur un canal (l'email par défaut ; None = tous les canaux). Un prospect
    compte une fois, avec sa dernière réponse sur ce canal. TikTok n'a pas d'API de messages : la réponse se lit dans
    l'appli, et le CRM la connaît par le statut du créateur (« a répondu » ou « inscrit »)."""
    assert channel is None or channel in CHANNELS
    typ = f"type = '{channel}'" if channel else f"type IN {CHANNELS}"
    if channel == "tiktok_dm":
        replies = f"""SELECT DISTINCT s.pid, CASE WHEN c.status = 'registered' THEN 'positive' ELSE 'neutral' END AS sentiment
            FROM sent s JOIN creators c ON c.id = s.pid WHERE c.status IN ('replied', 'registered')"""
        args = params
    else:
        replies = f"""SELECT DISTINCT ON (COALESCE(brand_id, creator_id)) COALESCE(brand_id, creator_id) AS pid, sentiment
            FROM messages m
            WHERE direction = 'inbound' AND {typ} AND sentiment IN {REPLIED} AND {where}
            ORDER BY COALESCE(brand_id, creator_id), created_at DESC"""
        args = params * 2
    row = fetchone(f"""
        WITH sent AS (
            SELECT COALESCE(brand_id, creator_id) AS pid, status FROM messages m
            WHERE direction = 'outbound' AND {typ} AND status IN ('sent', 'bounced') AND {where}
        ), replies AS ({replies})
        SELECT (SELECT COUNT(*) FROM sent) AS sent,
               (SELECT COUNT(DISTINCT pid) FROM sent) AS contacted,
               (SELECT COUNT(*) FROM sent WHERE status = 'bounced') AS bounced,
               (SELECT COUNT(*) FROM replies) AS replied,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'positive') AS positive,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'negative') AS negative,
               (SELECT COUNT(*) FROM replies WHERE sentiment = 'neutral') AS neutral
        """, args)
    contacted = row["contacted"] or 0
    pct = lambda n: round(n / contacted * 100, 1) if contacted else 0
    return {**row, "reply_rate": pct(row["replied"]), "positive_rate": pct(row["positive"]),
            "negative_rate": pct(row["negative"]), "bounce_rate": round(row["bounced"] / row["sent"] * 100, 1) if row["sent"] else 0}


@router.get("")
def get_stats(days: int = Query(30, ge=0, le=365), period_kind: Optional[Period] = Query(None, alias="period"),
              offset: int = Query(0, ge=0, le=500)):
    """Statistiques sur les N derniers jours, ou sur une période calendaire (period + offset : 0 = en cours)."""
    win = window(period_kind, offset) if period_kind else None
    ts = f"(COALESCE(m.sent_at, m.created_at) {LOCAL})"
    if win:
        period, params = f"{ts} >= %s AND {ts} < %s", [win["start"], win["end"]]
    else:
        period, params = ("COALESCE(m.sent_at, m.created_at) >= NOW() - make_interval(days => %s)", [days]) if days else ("TRUE", [])

    # Entonnoirs et domaines : les prospects trouvés sur la période, et jusqu'où ils sont allés depuis.
    found, found_params = "TRUE", []
    if win:
        found, found_params = f"(created_at {LOCAL}) >= %s AND (created_at {LOCAL}) < %s", [win["start"], win["end"]]

    def funnel(table: str, contacted: str, replied: str, won: str) -> dict:
        return fetchone(f"""SELECT COUNT(*) AS total,
            COUNT(*) FILTER (WHERE status = 'qualified') AS qualified,
            COUNT(*) FILTER (WHERE status IN {contacted}) AS contacted,
            COUNT(*) FILTER (WHERE status IN {replied}) AS replied,
            COUNT(*) FILTER (WHERE status = '{won}') AS won,
            COUNT(*) FILTER (WHERE status IN ('meeting', 'signed')) AS meeting,
            COUNT(*) FILTER (WHERE status = 'lost') AS lost FROM {table} WHERE {found}""", found_params)

    brands = funnel("brands", "('contacted','replied','meeting','signed','lost')", "('replied','meeting','signed')", "signed")
    creators = funnel("creators", "('contacted','replied','registered','lost')", "('replied','registered')", "registered")

    if win:
        unit = BUCKET[period_kind]
        activity = fetchall(f"""
            SELECT d,
                   COUNT(m.id) FILTER (WHERE m.direction = 'outbound' AND m.status IN ('sent', 'bounced')) AS sent,
                   COUNT(m.id) FILTER (WHERE m.direction = 'inbound' AND m.sentiment IN ('positive', 'negative', 'neutral')) AS replies
            FROM generate_series(%s::timestamp, %s::timestamp - ('1 ' || %s)::interval, ('1 ' || %s)::interval) AS d
            LEFT JOIN messages m ON date_trunc(%s, {ts}) = d
            GROUP BY d ORDER BY d""", [win["start"], win["end"], unit, unit, unit])
        for a in activity:
            a["date"] = series_label(period_kind, a.pop("d"))
    else:
        activity = fetchall("""
            SELECT to_char(d, 'DD/MM') AS date,
                   COUNT(m.id) FILTER (WHERE m.direction = 'outbound' AND m.status IN ('sent', 'bounced')) AS sent,
                   COUNT(m.id) FILTER (WHERE m.direction = 'inbound' AND m.sentiment IN ('positive', 'negative', 'neutral')) AS replies
            FROM generate_series(CURRENT_DATE - 13, CURRENT_DATE, interval '1 day') AS d
            LEFT JOIN messages m ON COALESCE(m.sent_at, m.created_at)::date = d::date
            GROUP BY d ORDER BY d""")

    by_sequence = []
    for s in fetchall("SELECT id, nom, canal, target_type, active FROM sequences ORDER BY created_at DESC LIMIT 20"):
        st = email_stats(f"m.sequence_id = %s AND {period}", [str(s["id"])] + params, None)   # tous canaux : une séquence peut mêler LinkedIn et email
        if st["sent"]:
            by_sequence.append({**s, **st})

    by_domain = fetchall(f"""
        SELECT domaine, SUM(brands)::int AS brands, SUM(creators)::int AS creators,
               SUM(contacted)::int AS contacted, SUM(replied)::int AS replied, SUM(won)::int AS won
        FROM (
            SELECT secteur AS domaine, COUNT(*) AS brands, 0 AS creators,
                   COUNT(*) FILTER (WHERE status IN ('contacted','replied','meeting','signed','lost')) AS contacted,
                   COUNT(*) FILTER (WHERE status IN ('replied','meeting','signed')) AS replied,
                   COUNT(*) FILTER (WHERE status = 'signed') AS won
            FROM brands WHERE secteur IS NOT NULL AND {found} GROUP BY 1
            UNION ALL
            SELECT niche, 0, COUNT(*),
                   COUNT(*) FILTER (WHERE status IN ('contacted','replied','registered','lost')),
                   COUNT(*) FILTER (WHERE status IN ('replied','registered')),
                   COUNT(*) FILTER (WHERE status = 'registered')
            FROM creators WHERE niche IS NOT NULL AND {found} GROUP BY 1
        ) x GROUP BY domaine ORDER BY SUM(brands) + SUM(creators) DESC LIMIT 20""", found_params * 2)

    extra = {}
    if win:
        created = f"(created_at {LOCAL}) >= %s AND (created_at {LOCAL}) < %s"
        extra = {
            "period": {"kind": period_kind, "offset": offset, "start": win["start"].isoformat(), "end": win["end"].isoformat()},
            "previous_email": email_stats(f"{ts} >= %s AND {ts} < %s", [win["prev"], win["start"]]),
            "new_brands": count(f"SELECT COUNT(*) FROM brands WHERE {created}", [win["start"], win["end"]]),
            "new_creators": count(f"SELECT COUNT(*) FROM creators WHERE {created}", [win["start"], win["end"]]),
        }
    return {
        "days": days, **extra,
        "brands": brands, "creators": creators,
        "email": email_stats(period, params),
        # le même bilan pour chaque canal de prospection (envoyés, prospects joints, réponses)
        "channels": [{"channel": c, **email_stats(period, params, c)} for c in CHANNELS],
        # DMs : Instagram (robot) et TikTok (envoyés à la main depuis l'appli, puis notés dans le CRM)
        "dms_sent": count(f"SELECT COUNT(*) FROM messages m WHERE direction = 'outbound' AND type IN ('instagram_dm', 'tiktok_dm') "
                          f"AND {period}", params),
        "tiktok_sent": count(f"SELECT COUNT(*) FROM messages m WHERE direction = 'outbound' AND type = 'tiktok_dm' AND {period}", params),
        "whatsapp_sent": count(f"SELECT COUNT(*) FROM messages m WHERE direction = 'outbound' AND type = 'whatsapp' AND {period}", params),
        # quota d'envoi du robot : les messages WhatsApp et TikTok, envoyés à la main, n'en font pas partie
        "sent_today": count("SELECT COUNT(*) FROM messages WHERE direction = 'outbound' AND status = 'sent' "
                            "AND type NOT IN ('whatsapp', 'tiktok_dm') "
                            "AND sent_at::date = CURRENT_DATE"),
        "tasks_due": count("SELECT COUNT(*) FROM tasks WHERE done_at IS NULL AND due_date <= CURRENT_DATE"),
        "unread_positive": count(f"SELECT COUNT(*) FROM messages m WHERE {TO_HANDLE} AND m.sentiment = 'positive'"),
        "to_handle": count_to_handle(),     # conversations « À traiter » (badge Messages de la Sidebar)
        "deals": deals(win),
        "matches": count("SELECT COUNT(*) FROM matches"),
        "activity": activity, "by_sequence": by_sequence, "by_domain": by_domain,
    }


TOOLS = {"instagram_createurs": "Instagram · créateurs", "tiktok_createurs": "TikTok · créateurs", "instagram": "Instagram · marques",
         "linkedin": "LinkedIn · marques", "google_maps": "Google Maps", "meta_ads": "Meta Ad Library",
         "registre": "Registre des sociétés", "formulaire": "Formulaire", "manuel": "Ajout manuel"}
UNION = """
    SELECT created_at, COALESCE(source, 'manuel') AS tool, status,
           COALESCE(email_decideur, email_contact) IS NOT NULL AS has_email FROM brands
    UNION ALL
    SELECT created_at, CASE WHEN source = 'tiktok' THEN 'tiktok_createurs' ELSE 'instagram_createurs' END, status,
           email IS NOT NULL FROM creators
"""


@router.get("/sources")
def source_stats(days: int = Query(30, ge=7, le=90), period_kind: Optional[Period] = Query(None, alias="period"),
                 offset: int = Query(0, ge=0, le=500)):
    """Prospects trouvés par jour et par outil (ou sur une période calendaire), plus la qualité de chaque outil."""
    win = window(period_kind, offset) if period_kind else None
    if win:
        unit = BUCKET[period_kind]
        rows = fetchall(f"""
            SELECT d, x.tool, COUNT(x.tool) AS n
            FROM generate_series(%s::timestamp, %s::timestamp - ('1 ' || %s)::interval, ('1 ' || %s)::interval) AS d
            LEFT JOIN ({UNION}) x ON date_trunc(%s, x.created_at {LOCAL}) = d
            GROUP BY d, x.tool ORDER BY d""", [win["start"], win["end"], unit, unit, unit])
        for r in rows:
            r["date"] = series_label(period_kind, r.pop("d"))
    else:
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
    return {"days": days, "period": period_kind, "daily": list(daily.values()), "tools": tools, "labels": TOOLS,
            "global": {k: sum(t[k] for t in tools) for k in keys}}

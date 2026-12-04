from fastapi import APIRouter
from db import fetchall, count

router = APIRouter()

@router.get("")
def get_stats():
    brands_total     = count("SELECT COUNT(*) FROM brands")
    creators_total   = count("SELECT COUNT(*) FROM creators")
    brands_contacted = count("SELECT COUNT(*) FROM brands WHERE status IN ('contacted','replied','meeting','signed')")
    creators_contacted = count("SELECT COUNT(*) FROM creators WHERE status IN ('contacted','replied','registered')")
    brands_replied   = count("SELECT COUNT(*) FROM brands WHERE status IN ('replied','meeting','signed')")
    creators_replied = count("SELECT COUNT(*) FROM creators WHERE status IN ('replied','registered')")
    brands_qualified   = count("SELECT COUNT(*) FROM brands WHERE status = 'qualified'")
    creators_qualified = count("SELECT COUNT(*) FROM creators WHERE status = 'qualified'")
    sent_today       = count("SELECT COUNT(*) FROM messages WHERE direction='outbound' AND sent_at::date = CURRENT_DATE")

    activity = fetchall("""
        SELECT to_char(d, 'DD/MM') AS date, COUNT(m.id) AS sent
        FROM generate_series(CURRENT_DATE - 6, CURRENT_DATE, interval '1 day') AS d
        LEFT JOIN messages m ON m.direction = 'outbound' AND m.sent_at::date = d::date
        GROUP BY d ORDER BY d
    """)

    total_contacted  = brands_contacted + creators_contacted
    total_replied    = brands_replied + creators_replied
    reply_rate       = round(total_replied / total_contacted * 100, 1) if total_contacted > 0 else 0

    return {
        "brands":   {"total": brands_total,   "qualified": brands_qualified,
                     "contacted": brands_contacted,   "replied": brands_replied},
        "creators": {"total": creators_total, "qualified": creators_qualified,
                     "contacted": creators_contacted, "replied": creators_replied},
        "sent_today": sent_today,
        "reply_rate": reply_rate,
        "activity":   activity,
    }

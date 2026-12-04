from fastapi import APIRouter
from supabase import create_client
import os

router = APIRouter()

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

@router.get("")
def get_stats():
    db = get_db()

    brands_total = db.table("brands").select("id", count="exact").execute()
    creators_total = db.table("creators").select("id", count="exact").execute()

    brands_contacted = db.table("brands").select("id", count="exact").in_(
        "status", ["contacted", "replied", "meeting", "signed"]
    ).execute()
    creators_contacted = db.table("creators").select("id", count="exact").in_(
        "status", ["contacted", "replied", "registered"]
    ).execute()

    brands_replied = db.table("brands").select("id", count="exact").in_(
        "status", ["replied", "meeting", "signed"]
    ).execute()
    creators_replied = db.table("creators").select("id", count="exact").in_(
        "status", ["replied", "registered"]
    ).execute()

    from datetime import date
    today = date.today().isoformat()
    sent_today = db.table("messages").select("id", count="exact").eq(
        "direction", "outbound"
    ).gte("sent_at", today).execute()

    total_contacted = (brands_contacted.count or 0) + (creators_contacted.count or 0)
    total_replied = (brands_replied.count or 0) + (creators_replied.count or 0)
    reply_rate = round(total_replied / total_contacted * 100, 1) if total_contacted > 0 else 0

    return {
        "brands": {
            "total": brands_total.count or 0,
            "contacted": brands_contacted.count or 0,
            "replied": brands_replied.count or 0,
        },
        "creators": {
            "total": creators_total.count or 0,
            "contacted": creators_contacted.count or 0,
            "replied": creators_replied.count or 0,
        },
        "sent_today": sent_today.count or 0,
        "reply_rate": reply_rate,
    }

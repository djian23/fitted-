from supabase import create_client
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY

_client = None

def get_db():
    global _client
    if _client is None:
        _client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    return _client

def upsert_brand(data: dict) -> dict | None:
    db = get_db()
    # Clé d'upsert : domaine (si dispo) sinon siren
    if data.get("domaine"):
        existing = db.table("brands").select("id,score").eq("domaine", data["domaine"]).execute()
    elif data.get("siren"):
        existing = db.table("brands").select("id,score").eq("siren", data["siren"]).execute()
    else:
        existing = type("R", (), {"data": []})()

    if existing.data:
        row_id = existing.data[0]["id"]
        result = db.table("brands").update(data).eq("id", row_id).execute()
    else:
        result = db.table("brands").insert(data).execute()

    return result.data[0] if result.data else None

def upsert_creator(data: dict) -> dict | None:
    db = get_db()
    result = db.table("creators").upsert(
        data, on_conflict="instagram_handle"
    ).execute()
    return result.data[0] if result.data else None

def save_message(data: dict) -> dict | None:
    db = get_db()
    result = db.table("messages").insert(data).execute()
    return result.data[0] if result.data else None

def get_brands_to_contact(limit: int = 20) -> list:
    db = get_db()
    result = (
        db.table("brands")
        .select("*")
        .eq("status", "qualified")
        .not_.is_("email_decideur", "null")
        .gte("score", 2)
        .order("score", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []

def get_creators_to_contact(limit: int = 20) -> list:
    db = get_db()
    result = (
        db.table("creators")
        .select("*")
        .eq("status", "qualified")
        .not_.is_("email", "null")
        .gte("score", 3)
        .order("score", desc=True)
        .limit(limit)
        .execute()
    )
    return result.data or []

def get_pending_sequences() -> list:
    db = get_db()
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    result = (
        db.table("prospect_sequences")
        .select("*, sequences(*), brands(*), creators(*)")
        .eq("status", "active")
        .lte("next_send_at", now)
        .limit(50)
        .execute()
    )
    return result.data or []

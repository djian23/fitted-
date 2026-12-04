from fastapi import APIRouter, Query
from supabase import create_client
from typing import Optional
import os

router = APIRouter()

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

@router.get("")
def list_messages(
    direction: Optional[str] = Query(None),
    type: Optional[str] = Query(None),
    limit: int = Query(50),
    offset: int = Query(0),
):
    db = get_db()
    q = db.table("messages").select(
        "*, brands(nom, instagram_handle), creators(nom, instagram_handle)"
    ).order("created_at", desc=True)
    if direction:
        q = q.eq("direction", direction)
    if type:
        q = q.eq("type", type)
    result = q.range(offset, offset + limit - 1).execute()
    return {"data": result.data}

@router.get("/inbox")
def inbox():
    db = get_db()
    result = (
        db.table("messages")
        .select("*, brands(nom), creators(nom, instagram_handle)")
        .eq("direction", "inbound")
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )
    return {"data": result.data}

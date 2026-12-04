from fastapi import APIRouter, Query, HTTPException
from supabase import create_client
from pydantic import BaseModel
from typing import Optional
import os

router = APIRouter()

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

class CreatorStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None

@router.get("")
def list_creators(
    status: Optional[str] = Query(None),
    niche: Optional[str] = Query(None),
    followers_min: int = Query(10000),
    followers_max: int = Query(100000),
    score_min: int = Query(0),
    limit: int = Query(50),
    offset: int = Query(0),
):
    db = get_db()
    q = (
        db.table("creators")
        .select("*")
        .gte("followers", followers_min)
        .lte("followers", followers_max)
        .gte("score", score_min)
        .order("score", desc=True)
    )
    if status:
        q = q.eq("status", status)
    if niche:
        q = q.eq("niche", niche)
    result = q.range(offset, offset + limit - 1).execute()
    return {"data": result.data, "total": len(result.data)}

@router.get("/{creator_id}")
def get_creator(creator_id: str):
    db = get_db()
    result = db.table("creators").select("*").eq("id", creator_id).single().execute()
    if not result.data:
        raise HTTPException(404, "Creator not found")
    return result.data

@router.patch("/{creator_id}")
def update_creator(creator_id: str, body: CreatorStatusUpdate):
    db = get_db()
    result = db.table("creators").update({"status": body.status}).eq("id", creator_id).execute()
    return result.data[0] if result.data else {}

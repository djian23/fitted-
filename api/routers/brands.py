from fastapi import APIRouter, Query, HTTPException
from supabase import create_client
from pydantic import BaseModel
from typing import Optional
import os

router = APIRouter()

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

class BrandStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None

@router.get("")
def list_brands(
    status: Optional[str] = Query(None),
    secteur: Optional[str] = Query(None),
    score_min: int = Query(0),
    limit: int = Query(50),
    offset: int = Query(0),
):
    db = get_db()
    q = db.table("brands").select("*").gte("score", score_min).order("score", desc=True)
    if status:
        q = q.eq("status", status)
    if secteur:
        q = q.eq("secteur", secteur)
    result = q.range(offset, offset + limit - 1).execute()
    return {"data": result.data, "total": len(result.data)}

@router.get("/{brand_id}")
def get_brand(brand_id: str):
    db = get_db()
    result = db.table("brands").select("*").eq("id", brand_id).single().execute()
    if not result.data:
        raise HTTPException(404, "Brand not found")
    return result.data

@router.patch("/{brand_id}")
def update_brand(brand_id: str, body: BrandStatusUpdate):
    db = get_db()
    update = {"status": body.status}
    if body.notes:
        update["notes"] = body.notes
    result = db.table("brands").update(update).eq("id", brand_id).execute()
    return result.data[0] if result.data else {}

from fastapi import APIRouter
from supabase import create_client
import os

router = APIRouter()

BRAND_STAGES   = ["discovered", "qualified", "contacted", "replied", "meeting", "signed"]
CREATOR_STAGES = ["discovered", "qualified", "contacted", "replied", "registered"]

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

@router.get("/brands")
def brands_pipeline():
    db = get_db()
    result = []
    for stage in BRAND_STAGES:
        count = db.table("brands").select("id", count="exact").eq("status", stage).execute()
        result.append({"stage": stage, "count": count.count or 0})
    return result

@router.get("/creators")
def creators_pipeline():
    db = get_db()
    result = []
    for stage in CREATOR_STAGES:
        count = db.table("creators").select("id", count="exact").eq("status", stage).execute()
        result.append({"stage": stage, "count": count.count or 0})
    return result

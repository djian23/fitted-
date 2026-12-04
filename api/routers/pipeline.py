from fastapi import APIRouter
from db import fetchall

router = APIRouter()

BRAND_STAGES   = ["discovered", "qualified", "contacted", "replied", "meeting", "signed"]
CREATOR_STAGES = ["discovered", "qualified", "contacted", "replied", "registered"]

@router.get("/brands")
def brands_pipeline():
    rows = fetchall(
        "SELECT status, COUNT(*) AS count FROM brands GROUP BY status"
    )
    counts = {r["status"]: r["count"] for r in rows}
    return [{"stage": s, "count": counts.get(s, 0)} for s in BRAND_STAGES]

@router.get("/creators")
def creators_pipeline():
    rows = fetchall(
        "SELECT status, COUNT(*) AS count FROM creators GROUP BY status"
    )
    counts = {r["status"]: r["count"] for r in rows}
    return [{"stage": s, "count": counts.get(s, 0)} for s in CREATOR_STAGES]

from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import fetchall, fetchone, execute, count

router = APIRouter()

class BrandUpdate(BaseModel):
    status: Optional[str] = None
    notes:  Optional[str] = None

@router.get("")
def list_brands(
    status:    Optional[str] = Query(None),
    secteur:   Optional[str] = Query(None),
    search:    Optional[str] = Query(None),
    score_min: int           = Query(0),
    limit:     int           = Query(50, le=200),
    offset:    int           = Query(0),
):
    conditions = ["score >= %s"]
    params: list = [score_min]
    if status:
        conditions.append("status = %s")
        params.append(status)
    if secteur:
        conditions.append("secteur = %s")
        params.append(secteur)
    if search:
        conditions.append("(nom ILIKE %s OR domaine ILIKE %s)")
        params += [f"%{search}%"] * 2
    where = " AND ".join(conditions)
    total = count(f"SELECT COUNT(*) FROM brands WHERE {where}", params)
    rows = fetchall(
        f"SELECT * FROM brands WHERE {where} ORDER BY score DESC, created_at DESC LIMIT %s OFFSET %s",
        params + [limit, offset],
    )
    return {"data": rows, "total": total}

@router.get("/{brand_id}")
def get_brand(brand_id: str):
    row = fetchone("SELECT * FROM brands WHERE id = %s", [brand_id])
    if not row:
        raise HTTPException(404, "Brand not found")
    return row

@router.patch("/{brand_id}")
def update_brand(brand_id: str, body: BrandUpdate):
    sets, params = [], []
    if body.status:
        sets.append("status = %s"); params.append(body.status)
    if body.notes:
        sets.append("notes = %s"); params.append(body.notes)
    if not sets:
        raise HTTPException(400, "Nothing to update")
    params.append(brand_id)
    return execute(
        f"UPDATE brands SET {', '.join(sets)} WHERE id = %s RETURNING *", params
    )

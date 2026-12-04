from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import fetchall, fetchone, execute

router = APIRouter()

class BrandUpdate(BaseModel):
    status: Optional[str] = None
    notes:  Optional[str] = None

@router.get("")
def list_brands(
    status:    Optional[str] = Query(None),
    secteur:   Optional[str] = Query(None),
    score_min: int           = Query(0),
    limit:     int           = Query(50),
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
    where = " AND ".join(conditions)
    params += [limit, offset]
    rows = fetchall(
        f"SELECT * FROM brands WHERE {where} ORDER BY score DESC LIMIT %s OFFSET %s",
        params,
    )
    return {"data": rows, "total": len(rows)}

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

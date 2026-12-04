from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import fetchall, fetchone, execute

router = APIRouter()

class CreatorUpdate(BaseModel):
    status: Optional[str] = None
    notes:  Optional[str] = None

@router.get("")
def list_creators(
    status:        Optional[str] = Query(None),
    niche:         Optional[str] = Query(None),
    followers_min: int           = Query(10000),
    followers_max: int           = Query(100000),
    score_min:     int           = Query(0),
    limit:         int           = Query(50),
    offset:        int           = Query(0),
):
    conditions = ["followers BETWEEN %s AND %s", "score >= %s"]
    params: list = [followers_min, followers_max, score_min]
    if status:
        conditions.append("status = %s"); params.append(status)
    if niche:
        conditions.append("niche = %s"); params.append(niche)
    where = " AND ".join(conditions)
    params += [limit, offset]
    rows = fetchall(
        f"SELECT * FROM creators WHERE {where} ORDER BY score DESC LIMIT %s OFFSET %s",
        params,
    )
    return {"data": rows, "total": len(rows)}

@router.get("/{creator_id}")
def get_creator(creator_id: str):
    row = fetchone("SELECT * FROM creators WHERE id = %s", [creator_id])
    if not row:
        raise HTTPException(404, "Creator not found")
    return row

@router.patch("/{creator_id}")
def update_creator(creator_id: str, body: CreatorUpdate):
    sets, params = [], []
    if body.status:
        sets.append("status = %s"); params.append(body.status)
    if body.notes:
        sets.append("notes = %s"); params.append(body.notes)
    if not sets:
        raise HTTPException(400, "Nothing to update")
    params.append(creator_id)
    return execute(
        f"UPDATE creators SET {', '.join(sets)} WHERE id = %s RETURNING *", params
    )

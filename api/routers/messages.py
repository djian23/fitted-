from fastapi import APIRouter, Query
from typing import Optional
from db import fetchall, count

router = APIRouter()

BASE_SELECT = """
    SELECT m.*,
           b.nom             AS brand_nom,
           c.instagram_handle AS creator_handle
    FROM messages m
    LEFT JOIN brands   b ON b.id = m.brand_id
    LEFT JOIN creators c ON c.id = m.creator_id
"""

@router.get("")
def list_messages(
    direction: Optional[str] = Query(None),
    type:      Optional[str] = Query(None),
    limit:     int           = Query(50),
    offset:    int           = Query(0),
):
    conditions, params = [], []
    if direction:
        conditions.append("m.direction = %s"); params.append(direction)
    if type:
        conditions.append("m.type = %s"); params.append(type)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    total = count(f"SELECT COUNT(*) FROM messages m {where}", params)
    rows = fetchall(
        f"{BASE_SELECT} {where} ORDER BY m.created_at DESC LIMIT %s OFFSET %s",
        params + [limit, offset],
    )
    return {"data": rows, "total": total}

@router.get("/inbox")
def inbox():
    rows = fetchall(
        f"{BASE_SELECT} WHERE m.direction = 'inbound' ORDER BY m.created_at DESC LIMIT 100"
    )
    return {"data": rows}

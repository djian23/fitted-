from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from crm import set_status
from db import count, execute, fetchall, fetchone

router = APIRouter()

# Réponse à traiter : positive ou neutre, pas marquée traitée, et pas encore de message envoyé après elle.
TO_HANDLE = """(m.direction = 'inbound' AND m.sentiment IN ('positive', 'neutral') AND m.handled_at IS NULL
    AND NOT EXISTS (SELECT 1 FROM messages o WHERE o.direction = 'outbound'
                    AND o.created_at > m.created_at
                    AND (o.brand_id = m.brand_id OR o.creator_id = m.creator_id)))"""

SELECT = f"""
    SELECT m.id, m.type, m.direction, m.status, m.subject, m.body, m.sentiment, m.step, m.error, m.handled_at,
           {TO_HANDLE} AS to_handle,
           m.brand_id, m.creator_id, m.sequence_id, COALESCE(m.sent_at, m.created_at) AS at,
           b.nom AS brand_nom, COALESCE(c.instagram_handle, c.tiktok_handle || ' · TikTok') AS creator_handle, s.nom AS sequence_nom
    FROM messages m
    LEFT JOIN brands b ON b.id = m.brand_id
    LEFT JOIN creators c ON c.id = m.creator_id
    LEFT JOIN sequences s ON s.id = m.sequence_id
"""


class MessageUpdate(BaseModel):
    sentiment: Optional[Literal["positive", "negative", "neutral", "auto"]] = None
    handled: Optional[bool] = None


@router.get("")
def list_messages(
    direction: Optional[str] = Query(None), type: Optional[str] = Query(None),
    sentiment: Optional[str] = Query(None), to_handle: bool = Query(False),
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
):
    cond, params = ["TRUE"], []
    if direction:
        cond.append("m.direction = %s"); params.append(direction)
    if type:
        cond.append("m.type = %s"); params.append(type)
    if sentiment:
        cond.append("m.sentiment = %s"); params.append(sentiment)
    if to_handle:
        cond.append(TO_HANDLE)
    w = " AND ".join(cond)
    return {
        "data": fetchall(f"{SELECT} WHERE {w} ORDER BY COALESCE(m.sent_at, m.created_at) DESC LIMIT %s OFFSET %s",
                         params + [limit, offset]),
        "total": count(f"SELECT COUNT(*) FROM messages m WHERE {w}", params),
    }


@router.patch("/{message_id}")
def update_message(message_id: UUID, body: MessageUpdate):
    """Corrige à la main le classement d'une réponse, et aligne le statut du prospect."""
    m = fetchone("SELECT * FROM messages WHERE id = %s AND direction = 'inbound'", [str(message_id)])
    if not m:
        raise HTTPException(404, "Réponse introuvable")
    if body.handled is not None:
        execute("UPDATE messages SET handled_at = CASE WHEN %s THEN NOW() END WHERE id = %s", [body.handled, str(message_id)])
    if body.sentiment is None:
        return {"ok": True}
    execute("UPDATE messages SET sentiment = %s WHERE id = %s", [body.sentiment, str(message_id)])
    kind, pid = ("brand", m["brand_id"]) if m["brand_id"] else ("creator", m["creator_id"])
    if pid and body.sentiment != "auto":
        table = "brands" if kind == "brand" else "creators"
        current = fetchone(f"SELECT status FROM {table} WHERE id = %s", [pid])["status"]
        target = "lost" if body.sentiment == "negative" else "replied"
        if current in ("discovered", "qualified", "contacted", "replied", "lost") and current != target:
            set_status(kind, pid, current, target)
    return {"ok": True}

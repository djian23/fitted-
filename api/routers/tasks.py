from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import KINDS, get_prospect
from db import execute, fetchall

router = APIRouter()


class TaskCreate(BaseModel):
    kind: Literal["brand", "creator"]
    prospect_id: UUID
    title: str = Field(min_length=1, max_length=200)
    due_date: Optional[date] = None


class TaskUpdate(BaseModel):
    done: Optional[bool] = None
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    due_date: Optional[date] = None


@router.get("")
def list_tasks(done: bool = Query(False)):
    rows = fetchall(f"""
        SELECT t.*, b.nom AS brand_nom, COALESCE(c.instagram_handle, c.tiktok_handle || ' · TikTok') AS creator_handle
        FROM tasks t LEFT JOIN brands b ON b.id = t.brand_id LEFT JOIN creators c ON c.id = t.creator_id
        WHERE t.done_at IS {'NOT NULL' if done else 'NULL'}
        ORDER BY {'t.done_at DESC' if done else 't.due_date, t.created_at'} LIMIT 300""")
    return {"data": rows}


@router.post("", status_code=201)
def create_task(body: TaskCreate):
    get_prospect(body.kind, body.prospect_id)
    return execute(
        f"INSERT INTO tasks ({KINDS[body.kind]['col']}, title, due_date) VALUES (%s, %s, %s) RETURNING *",
        [str(body.prospect_id), body.title.strip(), body.due_date or date.today()])


@router.patch("/{task_id}")
def update_task(task_id: UUID, body: TaskUpdate):
    sets, params = [], []
    if body.done is not None:
        sets.append("done_at = " + ("NOW()" if body.done else "NULL"))
    if body.title:
        sets.append("title = %s"); params.append(body.title.strip())
    if body.due_date:
        sets.append("due_date = %s"); params.append(body.due_date)
    if not sets:
        raise HTTPException(400, "Rien à modifier")
    row = execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = %s RETURNING *", params + [str(task_id)])
    if not row:
        raise HTTPException(404, "Relance introuvable")
    return row


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: UUID):
    execute("DELETE FROM tasks WHERE id = %s", [str(task_id)])

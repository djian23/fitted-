from typing import Literal
from fastapi import APIRouter
from pydantic import BaseModel, Field
from psycopg2.extras import Json
from db import fetchall, execute

router = APIRouter()


class Step(BaseModel):
    body: str = Field(min_length=1)
    delay_days: int = Field(3, ge=0, le=60)


class SequenceCreate(BaseModel):
    nom: str = Field(min_length=1)
    canal: Literal["email", "instagram_dm"]
    target_type: Literal["brand", "creator"]
    steps: list[Step] = Field(min_length=1)


@router.get("")
def list_sequences():
    rows = fetchall("""
        SELECT s.*,
               COUNT(ps.id) FILTER (WHERE ps.status = 'active')    AS active_count,
               COUNT(ps.id) FILTER (WHERE ps.status = 'completed') AS completed_count,
               COUNT(ps.id) FILTER (WHERE ps.status = 'replied')   AS replied_count
        FROM sequences s
        LEFT JOIN prospect_sequences ps ON ps.sequence_id = s.id
        GROUP BY s.id
        ORDER BY s.created_at DESC
    """)
    return {"data": rows}


@router.post("", status_code=201)
def create_sequence(body: SequenceCreate):
    return execute(
        "INSERT INTO sequences (nom, target_type, canal, steps) VALUES (%s, %s, %s, %s) RETURNING *",
        [body.nom, body.target_type, body.canal, Json([s.model_dump() for s in body.steps])],
    )

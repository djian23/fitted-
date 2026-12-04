from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from psycopg2.extras import Json

from crm import CLOSED, KINDS, log
from db import execute, fetchall, fetchone

router = APIRouter()


class Step(BaseModel):
    subject: str = Field("", max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    delay_days: int = Field(3, ge=0, le=60)
    # whatsapp : tâche avec le lien wa.me prérempli (ou envoi Unipile si auto) ; linkedin : message ou invitation (Unipile)
    canal: Optional[Literal["whatsapp", "linkedin"]] = None
    auto: Optional[bool] = None                     # WhatsApp : envoyer automatiquement si un compte est connecté (marques)
    accept_days: Optional[int] = Field(None, ge=1, le=30)   # LinkedIn : attente maximale de l'acceptation de l'invitation


class SequenceCreate(BaseModel):
    nom: str = Field(min_length=1, max_length=120)
    canal: Literal["email", "instagram_dm", "linkedin"]
    target_type: Literal["brand", "creator"]
    steps: list[Step] = Field(min_length=1, max_length=8)
    auto_enroll: bool = False
    auto_domaine: Optional[str] = None
    auto_score_min: int = Field(50, ge=0, le=100)
    mail_account_id: Optional[UUID] = None         # boîte d'envoi (vide : la boîte par défaut)


class SequenceUpdate(BaseModel):
    nom: Optional[str] = Field(None, min_length=1, max_length=120)
    active: Optional[bool] = None
    steps: Optional[list[Step]] = Field(None, min_length=1, max_length=8)
    auto_enroll: Optional[bool] = None
    auto_domaine: Optional[str] = None
    auto_score_min: Optional[int] = Field(None, ge=0, le=100)
    mail_account_id: Optional[UUID] = None


def _check_account(account_id):
    if account_id and not fetchone("SELECT 1 FROM mail_accounts WHERE id = %s", [str(account_id)]):
        raise HTTPException(400, "Boîte d'envoi inconnue")


class Enroll(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=500)


def check(canal: str, target: str, steps: list[Step]):
    if canal == "instagram_dm" and target != "creator":
        raise HTTPException(400, "Les DMs Instagram ne sont possibles que vers les créateurs")
    first = next((s for s in steps if s.canal is None), None)
    if canal == "email" and first and not first.subject.strip():
        raise HTTPException(400, "Le premier email doit avoir un objet")
    for s in steps:
        if s.auto and s.canal != "whatsapp":
            s.auto = None
        if s.auto and target != "brand":
            raise HTTPException(400, "L'envoi WhatsApp automatique est réservé aux marques : avec les créateurs, "
                                     "l'étape WhatsApp reste manuelle")
        if s.canal != "linkedin" and canal != "linkedin":
            s.accept_days = None
        if s.auto is False:
            s.auto = None


@router.get("")
def list_sequences():
    rows = fetchall("""
        SELECT s.*,
               COALESCE(ps.enrolled, 0)  AS enrolled_count,
               COALESCE(ps.active, 0)    AS active_count,
               COALESCE(ps.completed, 0) AS completed_count,
               COALESCE(ps.failed, 0)    AS failed_count,
               COALESCE(m.sent, 0)       AS sent_count,
               COALESCE(m.contacted, 0)  AS contacted_count,
               COALESCE(m.replied, 0)    AS replied_count,
               COALESCE(m.positive, 0)   AS positive_count,
               COALESCE(m.negative, 0)   AS negative_count
        FROM sequences s
        LEFT JOIN (SELECT sequence_id, COUNT(*) AS enrolled,
                          COUNT(*) FILTER (WHERE status = 'active')    AS active,
                          COUNT(*) FILTER (WHERE status = 'completed') AS completed,
                          COUNT(*) FILTER (WHERE status = 'failed')    AS failed
                   FROM prospect_sequences GROUP BY 1) ps ON ps.sequence_id = s.id
        LEFT JOIN (SELECT sequence_id,
                          COUNT(*) FILTER (WHERE direction = 'outbound' AND status IN ('sent', 'bounced')) AS sent,
                          COUNT(DISTINCT COALESCE(brand_id, creator_id)) FILTER (
                              WHERE direction = 'outbound' AND status IN ('sent', 'bounced')) AS contacted,
                          COUNT(DISTINCT COALESCE(brand_id, creator_id)) FILTER (
                              WHERE direction = 'inbound' AND sentiment IN ('positive', 'negative', 'neutral')) AS replied,
                          COUNT(DISTINCT COALESCE(brand_id, creator_id)) FILTER (
                              WHERE direction = 'inbound' AND sentiment = 'positive') AS positive,
                          COUNT(DISTINCT COALESCE(brand_id, creator_id)) FILTER (
                              WHERE direction = 'inbound' AND sentiment = 'negative') AS negative
                   FROM messages WHERE sequence_id IS NOT NULL GROUP BY 1) m ON m.sequence_id = s.id
        ORDER BY s.created_at DESC""")
    return {"data": rows}


@router.post("", status_code=201)
def create_sequence(body: SequenceCreate):
    check(body.canal, body.target_type, body.steps)
    _check_account(body.mail_account_id)
    return execute(
        "INSERT INTO sequences (nom, target_type, canal, steps, auto_enroll, auto_domaine, auto_score_min, mail_account_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        [body.nom.strip(), body.target_type, body.canal, Json([s.model_dump(exclude_none=True) for s in body.steps]),
         body.auto_enroll, body.auto_domaine or None, body.auto_score_min,
         str(body.mail_account_id) if body.mail_account_id else None])


@router.patch("/{seq_id}")
def update_sequence(seq_id: UUID, body: SequenceUpdate):
    seq = fetchone("SELECT * FROM sequences WHERE id = %s", [str(seq_id)])
    if not seq:
        raise HTTPException(404, "Séquence introuvable")
    data = body.model_dump(exclude_unset=True)
    if "steps" in data:
        check(seq["canal"], seq["target_type"], body.steps)
        data["steps"] = Json([s.model_dump(exclude_none=True) for s in body.steps])
    if "auto_domaine" in data:
        data["auto_domaine"] = data["auto_domaine"] or None
    if "mail_account_id" in data:
        _check_account(data["mail_account_id"])
        data["mail_account_id"] = str(data["mail_account_id"]) if data["mail_account_id"] else None
    if not data:
        return seq
    sets = ", ".join(f"{k} = %s" for k in data)
    return execute(f"UPDATE sequences SET {sets} WHERE id = %s RETURNING *", list(data.values()) + [str(seq_id)])


@router.delete("/{seq_id}", status_code=204)
def delete_sequence(seq_id: UUID):
    if fetchone("SELECT 1 FROM messages WHERE sequence_id = %s LIMIT 1", [str(seq_id)]):
        raise HTTPException(409, "Cette séquence a déjà envoyé des messages : mets-la en pause plutôt que de la supprimer")
    execute("DELETE FROM prospect_sequences WHERE sequence_id = %s", [str(seq_id)])
    execute("DELETE FROM sequences WHERE id = %s", [str(seq_id)])


@router.post("/{seq_id}/enroll")
def enroll(seq_id: UUID, body: Enroll):
    seq = fetchone("SELECT * FROM sequences WHERE id = %s", [str(seq_id)])
    if not seq:
        raise HTTPException(404, "Séquence introuvable")
    kind = seq["target_type"]
    k = KINDS[kind]
    if seq["canal"] == "linkedin":                # profil LinkedIn de la fiche (marque) ou d'un de ses contacts
        own = "t.linkedin_url, " if kind == "brand" else ""
        channel = (f"COALESCE({own}(SELECT x.linkedin FROM contacts x WHERE x.{k['col']} = t.id AND x.linkedin IS NOT NULL "
                   "ORDER BY x.principal DESC LIMIT 1))")
    else:
        channel = k["email"] if seq["canal"] == "email" else "instagram_pk"
    rows = fetchall(
        f"SELECT id, status, {channel} AS contact, "
        f"EXISTS (SELECT 1 FROM prospect_sequences ps WHERE ps.{k['col']} = t.id AND ps.sequence_id = %s) AS enrolled "
        f"FROM {k['table']} t WHERE id = ANY(%s::uuid[])", [str(seq_id), [str(i) for i in body.ids]])
    result = {"added": 0, "deja_inscrits": 0, "sans_contact": 0, "fermes": 0}
    for r in rows:
        if r["enrolled"]:
            result["deja_inscrits"] += 1
        elif not r["contact"]:
            result["sans_contact"] += 1
        elif r["status"] in CLOSED:
            result["fermes"] += 1
        else:
            execute(f"INSERT INTO prospect_sequences (sequence_id, {k['col']}, next_send_at) VALUES (%s, %s, NOW()) "
                    "ON CONFLICT DO NOTHING", [str(seq_id), r["id"]])
            log(kind, r["id"], "sequence", f"Ajouté à la séquence « {seq['nom']} »")
            result["added"] += 1
    return result


@router.post("/enrollments/{ps_id}/stop")
def stop_enrollment(ps_id: UUID):
    row = execute("UPDATE prospect_sequences SET status = 'stopped' WHERE id = %s AND status = 'active' RETURNING id",
                  [str(ps_id)])
    if not row:
        raise HTTPException(404, "Inscription introuvable ou déjà terminée")
    return {"ok": True}

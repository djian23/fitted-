"""Contacts d'une marque ou d'un créateur : décideur, attaché de presse, agent…

Un seul contact principal par fiche. Pour une marque, le contact principal EST le décideur de la fiche
(prenom_decideur, nom_decideur, email_decideur, utilisés par les séquences et les contrats) : les deux restent alignés.
"""
import re
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import KINDS, get_prospect, log, mark_manual, phone_e164
from db import execute, fetchall, fetchone

router = APIRouter()

EMAIL_OK = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[a-z]{2,24}$", re.I)
FIELDS = ("nom", "role", "email", "telephone", "whatsapp", "linkedin", "source", "principal", "notes")


class ContactIn(BaseModel):
    kind: Literal["brand", "creator"]
    prospect_id: UUID
    nom: Optional[str] = Field(None, max_length=120)
    role: Optional[str] = Field(None, max_length=80)
    email: Optional[str] = Field(None, max_length=200)
    telephone: Optional[str] = Field(None, max_length=40)
    whatsapp: Optional[str] = Field(None, max_length=40)
    linkedin: Optional[str] = Field(None, max_length=300)
    source: Optional[str] = Field(None, max_length=60)
    principal: bool = False
    notes: Optional[str] = Field(None, max_length=2000)


class ContactUpdate(BaseModel):
    nom: Optional[str] = Field(None, max_length=120)
    role: Optional[str] = Field(None, max_length=80)
    email: Optional[str] = Field(None, max_length=200)
    telephone: Optional[str] = Field(None, max_length=40)
    whatsapp: Optional[str] = Field(None, max_length=40)
    linkedin: Optional[str] = Field(None, max_length=300)
    principal: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=2000)


def _clean(data: dict) -> dict:
    out = {}
    for k, v in data.items():
        out[k] = (v.strip() or None) if isinstance(v, str) else v
    if out.get("email"):
        out["email"] = out["email"].lower()
        if not EMAIL_OK.match(out["email"]):
            raise HTTPException(400, "Adresse email invalide")
    if out.get("whatsapp"):
        n = phone_e164(out["whatsapp"])
        if not n:
            raise HTTPException(400, "Numéro WhatsApp illisible : écris-le avec l'indicatif, par exemple +33 6 12 34 56 78")
        out["whatsapp"] = n
    if out.get("telephone") and not phone_e164(out["telephone"]):
        raise HTTPException(400, "Numéro de téléphone illisible")
    if out.get("linkedin") and not re.match(r"^(https?://)?([a-z]{2,3}\.)?linkedin\.com/", out["linkedin"], re.I):
        raise HTTPException(400, "Le lien LinkedIn doit commencer par linkedin.com/")
    return out


def ensure_principal(kind: str, pid) -> None:
    """Marque sans aucun contact mais avec un décideur connu : il devient son contact principal (comme la migration)."""
    if kind != "brand":
        return
    execute("""INSERT INTO contacts (brand_id, nom, role, email, source, principal)
               SELECT b.id, NULLIF(trim(concat_ws(' ', b.prenom_decideur, b.nom_decideur)), ''), 'Décideur',
                      b.email_decideur, 'fiche', TRUE
               FROM brands b
               WHERE b.id = %s AND (b.prenom_decideur IS NOT NULL OR b.nom_decideur IS NOT NULL OR b.email_decideur IS NOT NULL)
                 AND NOT EXISTS (SELECT 1 FROM contacts c WHERE c.brand_id = b.id)""", [str(pid)])


def list_for(kind: str, pid) -> list[dict]:
    ensure_principal(kind, pid)
    return fetchall(f"SELECT * FROM contacts WHERE {KINDS[kind]['col']} = %s ORDER BY principal DESC, created_at",
                    [str(pid)])


def sync_decideur(kind: str, pid) -> None:
    """Marque : le décideur de la fiche reprend le contact principal (vide s'il n'y en a plus)."""
    if kind != "brand":
        return
    c = fetchone("SELECT nom, email FROM contacts WHERE brand_id = %s AND principal", [str(pid)])
    words = ((c or {}).get("nom") or "").split()
    prenom, nom = (words[0], " ".join(words[1:]) or None) if words else (None, None)
    execute("UPDATE brands SET prenom_decideur = %s, nom_decideur = %s, email_decideur = %s WHERE id = %s",
            [prenom, nom, (c or {}).get("email"), str(pid)])
    mark_manual("brand", pid, ["prenom_decideur", "nom_decideur", "email_decideur"])


def _owner(c: dict) -> tuple[str, str]:
    return ("brand", str(c["brand_id"])) if c.get("brand_id") else ("creator", str(c["creator_id"]))


def _set_principal(kind: str, pid: str, contact_id: str) -> None:
    col = KINDS[kind]["col"]
    execute(f"UPDATE contacts SET principal = FALSE WHERE {col} = %s AND principal AND id <> %s", [pid, contact_id])
    execute("UPDATE contacts SET principal = TRUE WHERE id = %s", [contact_id])


@router.get("")
def list_contacts(kind: Literal["brand", "creator"] = Query(...), prospect_id: UUID = Query(...)):
    get_prospect(kind, prospect_id)
    return {"data": list_for(kind, prospect_id)}


@router.post("", status_code=201)
def create_contact(body: ContactIn):
    kind, pid = body.kind, str(body.prospect_id)
    get_prospect(kind, pid)
    data = _clean(body.model_dump(exclude={"kind", "prospect_id", "principal"}))
    if not any(data.get(k) for k in ("nom", "email", "telephone", "whatsapp", "linkedin")):
        raise HTTPException(400, "Indique au moins un nom, un email, un téléphone ou un lien LinkedIn")
    data["source"] = data.get("source") or "manuel"
    ensure_principal(kind, pid)
    first = not fetchone(f"SELECT 1 FROM contacts WHERE {KINDS[kind]['col']} = %s", [pid])
    cols = [KINDS[kind]["col"]] + list(data)
    row = execute(f"INSERT INTO contacts ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
                  [pid] + list(data.values()))
    if body.principal or first:                    # le premier contact d'une fiche est le contact principal
        _set_principal(kind, pid, str(row["id"]))
        sync_decideur(kind, pid)
    log(kind, pid, "system", f"Contact ajouté : {data.get('nom') or data.get('email') or data.get('telephone') or 'sans nom'}")
    return fetchone("SELECT * FROM contacts WHERE id = %s", [str(row["id"])])


@router.patch("/{contact_id}")
def update_contact(contact_id: UUID, body: ContactUpdate):
    c = fetchone("SELECT * FROM contacts WHERE id = %s", [str(contact_id)])
    if not c:
        raise HTTPException(404, "Contact introuvable")
    kind, pid = _owner(c)
    raw = body.model_dump(exclude_unset=True)
    principal = raw.pop("principal", None)
    data = _clean(raw)
    merged = {**{k: c.get(k) for k in ("nom", "email", "telephone", "whatsapp", "linkedin")}, **data}
    if not any(merged.get(k) for k in ("nom", "email", "telephone", "whatsapp", "linkedin")):
        raise HTTPException(400, "Un contact garde au moins un nom, un email, un téléphone ou un lien LinkedIn")
    if data:
        sets = ", ".join(f"{k} = %s" for k in data)
        execute(f"UPDATE contacts SET {sets} WHERE id = %s", list(data.values()) + [str(contact_id)])
    if principal is True:
        _set_principal(kind, pid, str(contact_id))
    elif principal is False:
        execute("UPDATE contacts SET principal = FALSE WHERE id = %s", [str(contact_id)])
    if principal is not None or c["principal"]:
        sync_decideur(kind, pid)
    return fetchone("SELECT * FROM contacts WHERE id = %s", [str(contact_id)])


@router.delete("/{contact_id}", status_code=204)
def delete_contact(contact_id: UUID):
    c = fetchone("DELETE FROM contacts WHERE id = %s RETURNING *", [str(contact_id)])
    if not c:
        raise HTTPException(404, "Contact introuvable")
    kind, pid = _owner(c)
    if c["principal"]:                              # le décideur de la fiche disparaît avec lui
        sync_decideur(kind, pid)
    log(kind, pid, "system", f"Contact supprimé : {c.get('nom') or c.get('email') or c.get('telephone') or 'sans nom'}")

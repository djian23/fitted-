"""Contrats : modèles, brouillons, envoi pour signature, relances, signature de Fitted, document final."""
import json
from datetime import timedelta
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import contract_lib as cl
import contract_templates as tpl
from crm import creator_label, get_prospect
from db import cursor, execute, fetchall, fetchone

router = APIRouter()

Role = Literal["fitted", "marque", "createur"]
Kind = Literal["marque", "tripartite", "createur"]


class TemplateIn(BaseModel):
    titre: str = Field(min_length=2, max_length=200)
    kind: Kind = "marque"
    description: Optional[str] = Field(None, max_length=500)
    body: str = Field(min_length=10, max_length=100_000)
    signers: Optional[list[Role]] = None


class TemplatePatch(BaseModel):
    titre: Optional[str] = Field(None, min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    body: Optional[str] = Field(None, min_length=10, max_length=100_000)
    signers: Optional[list[Role]] = None


class Identity(BaseModel):
    raison_sociale: str = Field("", max_length=300)
    forme: str = Field("", max_length=300)
    siren: str = Field("", max_length=300)
    adresse: str = Field("", max_length=300)
    representant: str = Field("", max_length=300)
    qualite: str = Field("", max_length=300)
    email: str = Field("", max_length=300)


class ContractCreate(BaseModel):
    template_id: UUID
    brand_id: Optional[UUID] = None
    creator_id: Optional[UUID] = None
    match_id: Optional[UUID] = None


class Party(BaseModel):
    role: Role
    nom: str = Field("", max_length=200)
    email: str = Field("", max_length=200)


class ContractPatch(BaseModel):
    titre: Optional[str] = Field(None, min_length=2, max_length=200)
    body: Optional[str] = Field(None, min_length=10, max_length=100_000)
    variables: Optional[dict] = None
    parties: Optional[list[Party]] = None


class Preview(BaseModel):
    body: Optional[str] = Field(None, max_length=100_000)
    variables: Optional[dict] = None


class Remind(BaseModel):
    send_email: bool = True


class Cancel(BaseModel):
    motif: Optional[str] = Field(None, max_length=500)


class FittedSign(BaseModel):
    nom: str = Field(max_length=200)
    signature: str = Field(max_length=cl.SIGNATURE_MAX + 100)
    consent: bool = False


def _signers_of(kind: str, signers: list | None) -> list[str]:
    roles = [r for r in (signers or cl.KIND_SIGNERS[kind]) if r in cl.ROLE_FR]
    roles = list(dict.fromkeys(roles))
    need = {"marque": "marque", "createur": "createur"}.get(kind)
    if kind == "tripartite":
        if not {"marque", "createur"} <= set(roles):
            raise HTTPException(400, "Un contrat tripartite doit être signé par la marque et par le créateur")
    elif need and need not in roles:
        raise HTTPException(400, f"Ce type de contrat doit être signé par {'la marque' if need == 'marque' else 'le créateur'}")
    return roles


# ── Modèles ───────────────────────────────────────────────────────────────────

def _template_out(t: dict) -> dict:
    return {**t, "variables": cl.variables_in(t["body"])}


@router.get("/templates")
def list_templates(archived: bool = Query(False)):
    cl.ensure_templates()
    rows = fetchall("SELECT * FROM contract_templates WHERE active = %s ORDER BY slug IS NULL, created_at", [not archived])
    return {"data": [_template_out(t) for t in rows], "catalog": cl.catalog(), "warning": tpl.WARNING,
            "consent": cl.CONSENT}


@router.post("/templates", status_code=201)
def create_template(body: TemplateIn):
    signers = _signers_of(body.kind, body.signers)
    return _template_out(execute(
        "INSERT INTO contract_templates (kind, titre, description, body, signers) VALUES (%s, %s, %s, %s, %s) RETURNING *",
        [body.kind, body.titre.strip(), body.description, body.body, signers]))


@router.patch("/templates/{tid}")
def update_template(tid: UUID, body: TemplatePatch):
    t = fetchone("SELECT * FROM contract_templates WHERE id = %s", [str(tid)])
    if not t:
        raise HTTPException(404, "Modèle introuvable")
    data = body.model_dump(exclude_unset=True)
    if "signers" in data:
        data["signers"] = _signers_of(t["kind"], data["signers"])
    data = {k: v for k, v in data.items() if v is not None}
    if not data:
        raise HTTPException(400, "Rien à modifier")
    sets = ", ".join(f"{k} = %s" for k in data)
    return _template_out(execute(f"UPDATE contract_templates SET {sets} WHERE id = %s RETURNING *",
                                 list(data.values()) + [str(tid)]))


@router.delete("/templates/{tid}", status_code=204)
def archive_template(tid: UUID):
    """Archive (les contrats déjà faits gardent leur texte ; un modèle fourni n'est pas recréé)."""
    execute("UPDATE contract_templates SET active = FALSE WHERE id = %s", [str(tid)])


@router.post("/templates/{tid}/restore")
def restore_template(tid: UUID):
    row = execute("UPDATE contract_templates SET active = TRUE WHERE id = %s RETURNING *", [str(tid)])
    if not row:
        raise HTTPException(404, "Modèle introuvable")
    return _template_out(row)


@router.get("/identity")
def get_identity():
    return cl.identity()


@router.put("/identity")
def put_identity(body: Identity):
    cl.save_identity(body.model_dump())
    return cl.identity()


# ── Contrats ──────────────────────────────────────────────────────────────────

@router.get("/summary")
def summary():
    cl.expire_overdue()
    rows = fetchall("SELECT status, COUNT(*) AS n FROM contracts GROUP BY status")
    by = {r["status"]: r["n"] for r in rows}
    return {"pending": by.get("sent", 0), "by_status": by}


LIST_SQL = """
SELECT c.id, c.titre, c.kind, c.status, c.brand_id, c.creator_id, c.match_id, c.created_at, c.updated_at,
       c.sent_at, c.signed_at, c.expires_at, b.nom AS brand_nom, COALESCE(cr.instagram_handle, cr.tiktok_handle || ' · TikTok') AS creator_handle,
       CASE WHEN c.status = 'draft' THEN jsonb_array_length(c.parties)
            ELSE (SELECT COUNT(*) FROM contract_signers s WHERE s.contract_id = c.id) END AS signers_total,
       (SELECT COUNT(*) FROM contract_signers s WHERE s.contract_id = c.id AND s.status = 'signed') AS signers_signed,
       EXISTS (SELECT 1 FROM contract_mails m WHERE m.contract_id = c.id AND m.status = 'failed'
               AND m.kind IN ('invite', 'reminder')
               AND NOT EXISTS (SELECT 1 FROM contract_mails m2 WHERE m2.signer_id = m.signer_id
                               AND m2.kind IN ('invite', 'reminder') AND m2.created_at > m.created_at)) AS mail_issue
FROM contracts c
LEFT JOIN brands b ON b.id = c.brand_id
LEFT JOIN creators cr ON cr.id = c.creator_id
"""


# Montant d'un contrat signé : la variable « montant » (ou le budget de campagne), sinon le montant estimé de la marque.
AMOUNT_SQL = """COALESCE(
    NULLIF(replace(regexp_replace(COALESCE(c.variables->>'montant', c.variables->>'campagne.budget', ''), '[^0-9,]', '', 'g'), ',', '.'), '')::numeric,
    b.montant_estime)"""
COMMISSION_SQL = """COALESCE(
    NULLIF(replace(regexp_replace(COALESCE(c.variables->>'commission', ''), '[^0-9,]', '', 'g'), ',', '.'), '')::numeric,
    b.commission_pct, 0)"""


@router.get("/realises")
def realised(year: Optional[int] = Query(None, ge=2000, le=2100)):
    """Contrats signés : liste, totaux (montant, commission Fitted, délai de signature) et répartition par mois."""
    cond, params = ["c.status = 'signed'"], []
    if year:
        cond.append("EXTRACT(YEAR FROM c.signed_at AT TIME ZONE 'Europe/Paris') = %s"); params.append(year)
    where = " AND ".join(cond)
    rows = fetchall(f"""
        SELECT c.id, c.titre, c.kind, c.signed_at, c.sent_at, c.brand_id, c.creator_id,
               b.nom AS brand_nom, b.domaine AS brand_domaine, COALESCE(cr.instagram_handle, cr.tiktok_handle || ' · TikTok') AS creator_handle,
               {AMOUNT_SQL} AS montant, {COMMISSION_SQL} AS commission_pct,
               ROUND(EXTRACT(EPOCH FROM (c.signed_at - c.sent_at)) / 86400.0, 1) AS jours_pour_signer
        FROM contracts c LEFT JOIN brands b ON b.id = c.brand_id LEFT JOIN creators cr ON cr.id = c.creator_id
        WHERE {where} ORDER BY c.signed_at DESC LIMIT 500""", params)
    for r in rows:
        m, pct = r["montant"], r["commission_pct"]
        r["montant"] = float(m) if m is not None else None
        r["commission_pct"] = float(pct) if pct is not None else None
        r["commission"] = round(float(m) * float(pct) / 100, 2) if m is not None and pct else None
        r["jours_pour_signer"] = float(r["jours_pour_signer"]) if r["jours_pour_signer"] is not None else None
    delays = [r["jours_pour_signer"] for r in rows if r["jours_pour_signer"] is not None]
    monthly = fetchall(f"""
        SELECT EXTRACT(YEAR FROM c.signed_at AT TIME ZONE 'Europe/Paris')::int AS annee,
               EXTRACT(MONTH FROM c.signed_at AT TIME ZONE 'Europe/Paris')::int AS mois,
               COUNT(*) AS n, COALESCE(SUM({AMOUNT_SQL}), 0) AS montant,
               COALESCE(SUM({AMOUNT_SQL} * {COMMISSION_SQL} / 100), 0) AS commission
        FROM contracts c LEFT JOIN brands b ON b.id = c.brand_id
        WHERE {where} GROUP BY 1, 2 ORDER BY 1, 2""", params)
    years = [r["y"] for r in fetchall("SELECT DISTINCT EXTRACT(YEAR FROM signed_at AT TIME ZONE 'Europe/Paris')::int AS y "
                                      "FROM contracts WHERE status = 'signed' AND signed_at IS NOT NULL ORDER BY 1 DESC")]
    return {
        "data": rows, "years": years,
        "monthly": [{**m, "montant": round(float(m["montant"])), "commission": round(float(m["commission"]))} for m in monthly],
        "totals": {"count": len(rows), "montant": round(sum(r["montant"] or 0 for r in rows)),
                   "commission": round(sum(r["commission"] or 0 for r in rows)),
                   "avg_days": round(sum(delays) / len(delays), 1) if delays else None,
                   "brands": len({r["brand_id"] for r in rows if r["brand_id"]}),
                   "creators": len({r["creator_id"] for r in rows if r["creator_id"]})},
    }


@router.get("")
def list_contracts(status: Optional[str] = Query(None), q: Optional[str] = Query(None, max_length=100),
                   brand_id: Optional[UUID] = Query(None), creator_id: Optional[UUID] = Query(None),
                   match_id: Optional[UUID] = Query(None), limit: int = Query(200, ge=1, le=500)):
    cl.expire_overdue()
    cond, params = ["TRUE"], []
    if status:
        statuses = [s for s in status.split(",") if s in cl.STATUS_FR]
        if statuses:
            cond.append("c.status = ANY(%s)"); params.append(statuses)
    if q:
        cond.append("(c.titre ILIKE %s OR b.nom ILIKE %s OR cr.instagram_handle ILIKE %s OR cr.tiktok_handle ILIKE %s OR cr.nom ILIKE %s)")
        params += [f"%{q.strip()}%"] * 5
    for col, v in (("brand_id", brand_id), ("creator_id", creator_id), ("match_id", match_id)):
        if v:
            cond.append(f"c.{col} = %s"); params.append(str(v))
    rows = fetchall(f"{LIST_SQL} WHERE {' AND '.join(cond)} ORDER BY c.updated_at DESC LIMIT %s", params + [limit])
    return {"data": rows, "total": len(rows)}


def detail(cid) -> dict:
    c = fetchone("SELECT * FROM contracts WHERE id = %s", [str(cid)])
    if not c:
        raise HTTPException(404, "Contrat introuvable")
    c["brand"] = fetchone("SELECT id, nom, status, secteur FROM brands WHERE id = %s", [str(c["brand_id"])]) if c["brand_id"] else None
    c["creator"] = (fetchone("SELECT id, nom, instagram_handle, tiktok_handle, status, niche FROM creators WHERE id = %s", [str(c["creator_id"])])
                    if c["creator_id"] else None)
    c["match"] = fetchone("SELECT id, status FROM matches WHERE id = %s", [str(c["match_id"])]) if c["match_id"] else None
    c["template"] = (fetchone("SELECT id, titre, kind, slug FROM contract_templates WHERE id = %s", [str(c["template_id"])])
                     if c["template_id"] else None)
    labels = {k: (label, hint) for k, (label, hint, _) in tpl.CATALOG.items()}
    if c["status"] == "draft":
        values = c["variables"] or {}
        c["vars"] = [{"key": k, "label": labels.get(k, (k, None))[0], "hint": labels.get(k, (None, None))[1],
                      "value": values.get(k, "")} for k in cl.variables_in(c["body"])]
        c["missing"] = cl.missing(c["body"], values)
    else:
        c["vars"], c["missing"] = [], []
    signers = fetchall(
        "SELECT id, role, ordre, nom, email, status, viewed_at, signed_at, ip, user_agent, nom_saisi, method, "
        "declined_at, decline_reason, otp_attempts, locked_at, otp_sent_count, signature_png "
        "FROM contract_signers WHERE contract_id = %s ORDER BY ordre", [str(cid)])
    mails = fetchall("SELECT id, signer_id, kind, to_email, status, error, created_at, sent_at FROM contract_mails "
                     "WHERE contract_id = %s ORDER BY created_at", [str(cid)])
    for s in signers:
        mine = [m for m in mails if m["signer_id"] == s["id"] and m["kind"] in ("invite", "reminder")]
        s["last_mail"] = mine[-1] if mine else None
        s["locked"] = bool(s.pop("locked_at"))
    c["signers"] = signers
    c["mails"] = mails
    c["events"] = fetchall("SELECT e.id, e.type, e.detail, e.ip, e.created_at, e.signer_id, s.nom AS signer_nom, s.role AS signer_role "
                           "FROM contract_events e LEFT JOIN contract_signers s ON s.id = e.signer_id "
                           "WHERE e.contract_id = %s ORDER BY e.created_at, e.id", [str(cid)])
    c["progress"] = {"signed": sum(s["status"] == "signed" for s in signers),
                     "total": len(signers) if signers else len(c["parties"] or [])}
    c["warning"] = tpl.WARNING
    return c


def _parties_for(roles: list[str], brand: dict | None, creator: dict | None, ident: dict) -> list[dict]:
    out = []
    for r in roles:
        if r == "fitted":
            out.append({"role": r, "nom": ident.get("representant", ""), "email": ident.get("email", "")})
        elif r == "marque":
            b = brand or {}
            rep = " ".join(x for x in [b.get("prenom_decideur"), b.get("nom_decideur")] if x)
            out.append({"role": r, "nom": rep, "email": b.get("email_decideur") or b.get("email_contact") or ""})
        else:
            c = creator or {}
            out.append({"role": r, "nom": c.get("nom") or "", "email": c.get("email") or ""})
    return out


@router.post("", status_code=201)
def create_contract(body: ContractCreate):
    cl.ensure_templates()
    t = fetchone("SELECT * FROM contract_templates WHERE id = %s AND active", [str(body.template_id)])
    if not t:
        raise HTTPException(404, "Modèle introuvable")
    brand_id, creator_id, match_id = body.brand_id, body.creator_id, body.match_id
    if match_id:
        m = fetchone("SELECT * FROM matches WHERE id = %s", [str(match_id)])
        if not m:
            raise HTTPException(404, "Match introuvable")
        brand_id, creator_id = m["brand_id"], m["creator_id"]
    if t["kind"] == "marque":
        creator_id = match_id = None
        if not brand_id:
            raise HTTPException(400, "Choisis la marque concernée par ce contrat")
    elif t["kind"] == "createur":
        brand_id = match_id = None
        if not creator_id:
            raise HTTPException(400, "Choisis le créateur concerné par cette charte")
    elif not (brand_id and creator_id):
        raise HTTPException(400, "Choisis un match, ou une marque et un créateur")
    brand = get_prospect("brand", brand_id) if brand_id else None
    creator = get_prospect("creator", creator_id) if creator_id else None
    if not match_id and brand and creator:
        m = fetchone("SELECT id FROM matches WHERE brand_id = %s AND creator_id = %s", [str(brand["id"]), str(creator["id"])])
        match_id = m["id"] if m else None
    ident = cl.identity()
    values = cl.proposed_values(cl.variables_in(t["body"]), brand, creator, ident)
    parties = _parties_for(list(t["signers"]), brand, creator, ident)
    who = " × ".join(x for x in [brand["nom"] if brand else None, creator_label(creator) if creator else None] if x)
    titre = f"{t['titre']} · {who}"[:200]
    with cursor() as cur:
        cur.execute("INSERT INTO contracts (template_id, kind, brand_id, creator_id, match_id, titre, body, variables, parties) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    [str(t["id"]), t["kind"], str(brand["id"]) if brand else None, str(creator["id"]) if creator else None,
                     str(match_id) if match_id else None, titre, t["body"], json.dumps(values), json.dumps(parties)])
        cid = cur.fetchone()["id"]
        cl.event(cur, cid, "created", f"Depuis le modèle « {t['titre']} »")
    return detail(cid)


@router.get("/{cid}")
def get_contract(cid: UUID):
    cl.expire_overdue()
    return detail(cid)


def _draft(cid) -> dict:
    c = fetchone("SELECT * FROM contracts WHERE id = %s", [str(cid)])
    if not c:
        raise HTTPException(404, "Contrat introuvable")
    if c["status"] != "draft":
        raise HTTPException(409, "Ce contrat a déjà été envoyé : son texte est figé et ne peut plus être modifié")
    return c


@router.patch("/{cid}")
def update_contract(cid: UUID, body: ContractPatch):
    c = _draft(cid)
    data = body.model_dump(exclude_unset=True)
    sets, params = [], []
    if data.get("titre"):
        sets.append("titre = %s"); params.append(data["titre"].strip())
    if data.get("body"):
        sets.append("body = %s"); params.append(data["body"])
    if data.get("variables") is not None:
        sets.append("variables = %s"); params.append(json.dumps({**(c["variables"] or {}), **cl.clean_values(data["variables"])}))
    if data.get("parties") is not None:
        current = {p["role"]: p for p in c["parties"] or []}
        incoming = {p["role"]: p for p in data["parties"]}
        merged = [{"role": r, "nom": (incoming.get(r) or p)["nom"].strip(), "email": (incoming.get(r) or p)["email"].strip().lower()}
                  for r, p in current.items()]
        sets.append("parties = %s"); params.append(json.dumps(merged))
    if not sets:
        raise HTTPException(400, "Rien à modifier")
    execute(f"UPDATE contracts SET {', '.join(sets)} WHERE id = %s", params + [str(cid)])
    return detail(cid)


@router.delete("/{cid}", status_code=204)
def delete_contract(cid: UUID):
    _draft(cid)
    execute("DELETE FROM contracts WHERE id = %s AND status = 'draft'", [str(cid)])


@router.post("/{cid}/preview")
def preview(cid: UUID, body: Preview):
    c = fetchone("SELECT * FROM contracts WHERE id = %s", [str(cid)])
    if not c:
        raise HTTPException(404, "Contrat introuvable")
    if c["status"] != "draft":
        return {"html": cl.render(c["body"]), "missing": []}
    text = body.body if body.body is not None else c["body"]
    values = {**(c["variables"] or {}), **cl.clean_values(body.variables or {})}
    return {"html": cl.render(text, values), "missing": cl.missing(text, values)}


@router.post("/{cid}/send")
def send(cid: UUID):
    """Fige le texte et son empreinte, crée les signataires et met en file un email par signataire."""
    with cursor() as cur:
        cur.execute("SELECT * FROM contracts WHERE id = %s FOR UPDATE", [str(cid)])
        c = cur.fetchone()
        if not c:
            raise HTTPException(404, "Contrat introuvable")
        if c["status"] != "draft":
            raise HTTPException(409, "Ce contrat a déjà été envoyé")
        values = c["variables"] or {}
        miss = cl.missing(c["body"], values)
        if miss:
            labels = [tpl.CATALOG.get(k, (k,))[0] for k in miss]
            raise HTTPException(400, f"Il manque {len(miss)} information{'s' if len(miss) > 1 else ''} : {', '.join(labels)}")
        parties = c["parties"] or []
        if not parties:
            raise HTTPException(400, "Ce contrat n'a aucun signataire")
        for p in parties:
            who = cl.ROLE_FR[p["role"]]
            if len((p.get("nom") or "").strip()) < 2:
                raise HTTPException(400, f"Indique le nom du signataire {who}")
            if not cl.EMAIL_RE.match((p.get("email") or "").strip()):
                raise HTTPException(400, f"Indique une adresse email valide pour le signataire {who}")
        final = cl.fill(c["body"], values)
        digest = cl.sha256(final)
        cur.execute("UPDATE contracts SET body = %s, sha256 = %s, status = 'sent', sent_at = NOW(), "
                    "expires_at = NOW() + %s WHERE id = %s RETURNING *", [final, digest, timedelta(days=cl.VALID_DAYS), str(cid)])
        c = cur.fetchone()
        links = []
        for i, p in enumerate(parties):
            token, h = cl.new_token()
            cur.execute("INSERT INTO contract_signers (contract_id, role, ordre, nom, email, token_hash) "
                        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING *",
                        [str(cid), p["role"], i, p["nom"].strip(), p["email"].strip().lower(), h])
            s = cur.fetchone()
            if p["role"] == "fitted":
                continue                          # Fitted signe depuis le CRM
            url = cl.sign_url(token)
            subject, text = cl.invite_mail(c, s, url)
            cl.queue_mail(cur, cid, s, "invite", subject, text, [token])
            links.append({"signer_id": s["id"], "role": s["role"], "nom": s["nom"], "email": s["email"], "url": url})
        cl.event(cur, cid, "sent", f"Texte figé · empreinte SHA-256 {digest}")
    cl.log_prospects(c, f"Contrat « {c['titre']} » envoyé pour signature")
    return {"contract": detail(cid), "links": links}


@router.post("/{cid}/signers/{sid}/remind")
def remind(cid: UUID, sid: UUID, body: Remind, request: Request):
    """Nouveau lien personnel (l'ancien ne marche plus), blocage levé ; email de relance si demandé."""
    with cursor() as cur:
        cur.execute("SELECT * FROM contracts WHERE id = %s FOR UPDATE", [str(cid)])
        c = cur.fetchone()
        if not c:
            raise HTTPException(404, "Contrat introuvable")
        if c["status"] != "sent":
            raise HTTPException(409, "Ce contrat n'est plus en attente de signature")
        cur.execute("SELECT * FROM contract_signers WHERE id = %s AND contract_id = %s FOR UPDATE", [str(sid), str(cid)])
        s = cur.fetchone()
        if not s:
            raise HTTPException(404, "Signataire introuvable")
        if s["status"] in ("signed", "declined"):
            raise HTTPException(409, "Ce signataire a déjà répondu")
        token, h = cl.new_token()
        cur.execute("UPDATE contract_signers SET token_hash = %s, locked_at = NULL, otp_attempts = 0, otp_hash = NULL, "
                    "otp_expires = NULL WHERE id = %s", [h, str(sid)])
        url = cl.sign_url(token)
        queued = bool(body.send_email and s["role"] != "fitted")
        if queued:
            subject, text = cl.invite_mail(c, s, url, reminder=True)
            cl.queue_mail(cur, cid, s, "reminder", subject, text, [token])
        detail_txt = (f"{cl.ROLE_FR[s['role']]} · nouveau lien" + (" envoyé par email" if queued else " à copier")
                      + (" · blocage levé" if s["locked_at"] else ""))
        cl.event(cur, cid, "reminded" if queued else "link", detail_txt, s["id"], cl.client_ip(request), cl.user_agent(request))
    return {"url": url, "queued": queued, "contract": detail(cid)}


@router.post("/{cid}/cancel")
def cancel(cid: UUID, body: Cancel, request: Request):
    with cursor() as cur:
        cur.execute("SELECT * FROM contracts WHERE id = %s FOR UPDATE", [str(cid)])
        c = cur.fetchone()
        if not c:
            raise HTTPException(404, "Contrat introuvable")
        if c["status"] not in ("draft", "sent"):
            raise HTTPException(409, "Ce contrat ne peut plus être annulé")
        motif = (body.motif or "").strip() or None
        cur.execute("UPDATE contracts SET status = 'cancelled', cancelled_at = NOW(), cancel_reason = %s WHERE id = %s",
                    [motif, str(cid)])
        cl.event(cur, cid, "cancelled", motif, None, cl.client_ip(request), cl.user_agent(request))
    if c["status"] == "sent":
        cl.log_prospects(c, f"Contrat « {c['titre']} » annulé" + (f" : {motif}" if motif else ""))
    return detail(cid)


@router.post("/{cid}/sign-fitted")
def sign_fitted(cid: UUID, body: FittedSign, request: Request):
    """Fitted signe depuis le CRM : l'administrateur est déjà authentifié, pas de code par email."""
    nom, signature = cl.check_signature_input(body.nom, body.signature, body.consent)
    with cursor() as cur:
        cur.execute("SELECT * FROM contracts WHERE id = %s FOR UPDATE", [str(cid)])
        c = cur.fetchone()
        if not c:
            raise HTTPException(404, "Contrat introuvable")
        if c["status"] != "sent":
            raise HTTPException(409, "Ce contrat n'est pas en attente de signature")
        cur.execute("SELECT * FROM contract_signers WHERE contract_id = %s AND role = 'fitted' FOR UPDATE", [str(cid)])
        s = cur.fetchone()
        if not s:
            raise HTTPException(400, "Fitted ne signe pas ce document")
        if s["status"] == "signed":
            raise HTTPException(409, "Fitted a déjà signé ce contrat")
        done = cl.record_signature(cur, c, s, nom, signature, cl.client_ip(request), cl.user_agent(request), "crm")
    if done:
        cl.after_completed(cid)
    return detail(cid)


@router.get("/{cid}/document", response_class=HTMLResponse)
def document(cid: UUID):
    return HTMLResponse(cl.document_html(cid))

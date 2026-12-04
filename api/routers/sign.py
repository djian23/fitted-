"""Page publique de signature : /api/sign/{token}, sans clé admin.
Le lien personnel identifie le signataire ; un code à usage unique envoyé par email confirme son adresse.
Toute erreur sur le lien reçoit la même réponse, qu'il n'ait jamais existé, ait été remplacé ou soit trop ancien."""
import re
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import contract_lib as cl
import demo
from db import cursor, is_demo

router = APIRouter(prefix="/api/sign", tags=["sign"])

LOCKED = ("Trop de codes incorrects : par sécurité, la signature est bloquée. "
          "Demandez à l'équipe Fitted de vous envoyer un nouveau lien.")


class Code(BaseModel):
    code: str = Field("", max_length=20)


class SignIn(BaseModel):
    code: str = Field("", max_length=20)
    nom: str = Field("", max_length=200)
    signature: str = Field("", max_length=cl.SIGNATURE_MAX + 100)
    consent: bool = False


class Decline(BaseModel):
    motif: str = Field("", max_length=1000)


def _prepare():
    if is_demo():
        demo.prepare()
    cl.expire_overdue()


def _load(cur, token: str, lock: bool = False) -> tuple[dict, dict, bool]:
    """(contrat, signataire, lien du document final ?) ; réponse générique si le lien ne mène à rien."""
    if not token or len(token) > 100 or not re.fullmatch(r"[A-Za-z0-9_-]+", token):
        raise HTTPException(404, cl.INVALID)
    h = cl.sha256(token)
    cur.execute("SELECT id, contract_id FROM contract_signers WHERE token_hash = %s OR doc_token_hash = %s", [h, h])
    found = cur.fetchone()
    if not found:
        raise HTTPException(404, cl.INVALID)
    cur.execute("SELECT * FROM contracts WHERE id = %s" + (" FOR UPDATE" if lock else ""), [found["contract_id"]])
    c = cur.fetchone()
    cur.execute("SELECT * FROM contract_signers WHERE id = %s" + (" FOR UPDATE" if lock else ""), [found["id"]])
    s = cur.fetchone()
    via_doc = s["doc_token_hash"] == h and s["token_hash"] != h
    old = cl.now() - timedelta(days=cl.READ_DAYS)
    if (not c or c["status"] == "draft" or (via_doc and c["status"] != "signed")
            or (c["status"] == "signed" and c["signed_at"] < old)
            or (c["status"] in ("cancelled", "declined", "expired") and c["updated_at"] < old)):
        raise HTTPException(404, cl.INVALID)
    return c, s, via_doc


def _state(c: dict, s: dict) -> str:
    if c["status"] == "signed":
        return "completed"
    if c["status"] in ("cancelled", "expired", "declined"):
        return c["status"]
    if s["status"] == "signed":
        return "waiting"
    if s["locked_at"]:
        return "locked"
    return "sign"


def _need_sign(c: dict, s: dict):
    state = _state(c, s)
    if state == "locked":
        raise HTTPException(423, LOCKED)
    if state != "sign":
        raise HTTPException(409, {"waiting": "Tu as déjà signé ce document.", "completed": "Ce document est déjà signé.",
                                  "cancelled": "Ce document a été annulé par Fitted.",
                                  "expired": "Le délai de signature est dépassé.",
                                  "declined": "Ce document a été refusé."}[state])


def _check_code(cur, c: dict, s: dict, code: str, ip: str, ua: str) -> tuple[int, str] | None:
    """Vérifie le code. Les essais ratés sont comptés (bloqué au 5e). Renvoie l'erreur à lever après validation
    de la transaction, pour que le compteur soit bien enregistré."""
    code = re.sub(r"\D", "", code or "")
    if not s["otp_hash"] or not s["otp_expires"] or s["otp_expires"] < cl.now():
        return 400, "Ce code a expiré. Demandez un nouveau code."
    if len(code) != 6 or not secrets.compare_digest(cl.otp_hash(s["id"], code), s["otp_hash"]):
        cur.execute("UPDATE contract_signers SET otp_attempts = otp_attempts + 1, "
                    "locked_at = CASE WHEN otp_attempts + 1 >= %s THEN clock_timestamp() ELSE locked_at END "
                    "WHERE id = %s RETURNING otp_attempts", [cl.OTP_MAX_FAILS, str(s["id"])])
        n = cur.fetchone()["otp_attempts"]
        if n >= cl.OTP_MAX_FAILS:
            cur.execute("UPDATE contract_signers SET otp_hash = NULL, otp_expires = NULL WHERE id = %s", [str(s["id"])])
            cl.event(cur, c["id"], "locked", f"{cl.ROLE_FR[s['role']]} · {n} codes incorrects", s["id"], ip, ua)
            return 423, LOCKED
        cl.event(cur, c["id"], "otp_failed", f"Essai {n} sur {cl.OTP_MAX_FAILS}", s["id"], ip, ua)
        left = cl.OTP_MAX_FAILS - n
        return 400, f"Code incorrect. Il vous reste {left} essai{'s' if left > 1 else ''}."
    if not s["otp_verified_at"]:
        cur.execute("UPDATE contract_signers SET otp_verified_at = clock_timestamp() WHERE id = %s", [str(s["id"])])
        cl.event(cur, c["id"], "otp_verified", f"{cl.ROLE_FR[s['role']]} · adresse {cl.mask_email(s['email'])} vérifiée",
                 s["id"], ip, ua)
    return None


@router.get("/{token}")
def read(token: str, request: Request):
    _prepare()
    ip, ua = cl.client_ip(request), cl.user_agent(request)
    with cursor() as cur:
        c, s, via_doc = _load(cur, token)
        state = _state(c, s)
        if state == "sign" and not via_doc:
            cur.execute("SELECT 1 FROM contract_events WHERE signer_id = %s AND type = 'viewed' "
                        "AND created_at > NOW() - interval '10 minutes'", [str(s["id"])])
            if not cur.fetchone():
                cl.event(cur, c["id"], "viewed", cl.ROLE_FR[s["role"]], s["id"], ip, ua)
            if s["status"] == "pending":
                cur.execute("UPDATE contract_signers SET status = 'viewed', viewed_at = clock_timestamp() WHERE id = %s",
                            [str(s["id"])])
        cur.execute("SELECT role, nom, status, signed_at FROM contract_signers WHERE contract_id = %s ORDER BY ordre",
                    [str(c["id"])])
        parties = [{"role": p["role"], "role_label": cl.ROLE_FR[p["role"]], "nom": p["nom"],
                    "signed": p["status"] == "signed", "signed_at": p["signed_at"]} for p in cur.fetchall()]
    readable = state in ("sign", "waiting", "completed", "locked")
    code_valid = bool(s["otp_hash"] and s["otp_expires"] and s["otp_expires"] > cl.now())
    window_open = s["otp_window_at"] and s["otp_window_at"] > cl.now() - timedelta(minutes=cl.OTP_WINDOW)
    return {
        "state": state,
        "demo": is_demo(),
        "contract": {"titre": c["titre"], "sha256": c["sha256"], "sent_at": c["sent_at"], "expires_at": c["expires_at"],
                     "signed_at": c["signed_at"], "html": cl.render(c["body"]) if readable else None},
        "signer": {"role": s["role"], "role_label": cl.ROLE_FR[s["role"]], "nom": s["nom"],
                   "email": cl.mask_email(s["email"]), "signed_at": s["signed_at"],
                   "code_pending": code_valid, "code_verified": bool(code_valid and s["otp_verified_at"]),
                   "sends_left": cl.OTP_MAX_SENDS - (s["otp_sent_count"] if window_open else 0),
                   "attempts_left": cl.OTP_MAX_FAILS - s["otp_attempts"]},
        "parties": parties,
        "consent": cl.CONSENT,
        "document": state == "completed",
    }


@router.post("/{token}/otp")
def send_code(token: str, request: Request):
    """Envoie un code à 6 chiffres valable 10 minutes : 3 envois au plus par tranche de 10 minutes."""
    _prepare()
    ip, ua = cl.client_ip(request), cl.user_agent(request)
    with cursor() as cur:
        c, s, via_doc = _load(cur, token, lock=True)
        if via_doc:
            raise HTTPException(404, cl.INVALID)
        _need_sign(c, s)
        window_at, sent = s["otp_window_at"], s["otp_sent_count"]
        if not window_at or window_at < cl.now() - timedelta(minutes=cl.OTP_WINDOW):
            window_at, sent = cl.now(), 0
        if sent >= cl.OTP_MAX_SENDS:
            wait = max(1, int((window_at + timedelta(minutes=cl.OTP_WINDOW) - cl.now()).total_seconds() // 60) + 1)
            raise HTTPException(429, f"Vous avez déjà demandé {cl.OTP_MAX_SENDS} codes. Réessayez dans {wait} minute{'s' if wait > 1 else ''}.")
        code = f"{secrets.randbelow(10**6):06d}"
        cur.execute("UPDATE contract_signers SET otp_hash = %s, otp_expires = NOW() + %s, otp_verified_at = NULL, "
                    "otp_sent_count = %s, otp_window_at = %s WHERE id = %s",
                    [cl.otp_hash(s["id"], code), timedelta(minutes=cl.OTP_TTL), sent + 1, window_at, str(s["id"])])
        subject, body = cl.otp_mail(c, s, code)
        cl.queue_mail(cur, c["id"], s, "otp", subject, body, [code])
        cl.event(cur, c["id"], "otp_sent", f"{cl.ROLE_FR[s['role']]} · à {cl.mask_email(s['email'])}", s["id"], ip, ua)
    out = {"ok": True, "email": cl.mask_email(s["email"]), "expires_minutes": cl.OTP_TTL,
           "sends_left": cl.OTP_MAX_SENDS - sent - 1}
    if is_demo():
        out["demo_code"] = code              # démo : aucun email ne part, le code est affiché sur la page
    return out


@router.post("/{token}/verify")
def verify_code(token: str, body: Code, request: Request):
    _prepare()
    ip, ua = cl.client_ip(request), cl.user_agent(request)
    with cursor() as cur:
        c, s, via_doc = _load(cur, token, lock=True)
        if via_doc:
            raise HTTPException(404, cl.INVALID)
        _need_sign(c, s)
        error = _check_code(cur, c, s, body.code, ip, ua)
    if error:
        raise HTTPException(*error)
    return {"ok": True}


@router.post("/{token}/sign")
def sign(token: str, body: SignIn, request: Request):
    _prepare()
    ip, ua = cl.client_ip(request), cl.user_agent(request)
    nom, signature = cl.check_signature_input(body.nom, body.signature, body.consent)
    done = False
    with cursor() as cur:
        c, s, via_doc = _load(cur, token, lock=True)
        if via_doc:
            raise HTTPException(404, cl.INVALID)
        _need_sign(c, s)
        error = _check_code(cur, c, s, body.code, ip, ua)
        if not error:
            done = cl.record_signature(cur, c, s, nom, signature, ip, ua, "email_otp")
    if error:
        raise HTTPException(*error)
    if done:
        cl.after_completed(c["id"])
    return {"ok": True, "state": "completed" if done else "waiting", "document": done}


@router.post("/{token}/decline")
def decline(token: str, body: Decline, request: Request):
    _prepare()
    ip, ua = cl.client_ip(request), cl.user_agent(request)
    motif = re.sub(r"\s+", " ", body.motif or "").strip()
    if len(motif) < 3:
        raise HTTPException(400, "Expliquez en quelques mots pourquoi vous refusez.")
    with cursor() as cur:
        c, s, via_doc = _load(cur, token, lock=True)
        if via_doc:
            raise HTTPException(404, cl.INVALID)
        state = _state(c, s)
        if state not in ("sign", "locked"):
            _need_sign(c, s)
        cur.execute("UPDATE contract_signers SET status = 'declined', declined_at = clock_timestamp(), decline_reason = %s, "
                    "ip = %s, user_agent = %s WHERE id = %s", [motif, ip, ua, str(s["id"])])
        cur.execute("UPDATE contracts SET status = 'declined', declined_at = NOW() WHERE id = %s", [str(c["id"])])
        cl.event(cur, c["id"], "declined", f"{cl.ROLE_FR[s['role']]} · {motif}", s["id"], ip, ua)
    cl.log_prospects(c, f"Contrat « {c['titre']} » refusé par {s['nom']} : {motif}")
    return {"ok": True, "state": "declined"}


@router.get("/{token}/document", response_class=HTMLResponse)
def document(token: str):
    _prepare()
    with cursor() as cur:
        c, s, _ = _load(cur, token)
    if c["status"] != "signed":
        raise HTTPException(409, "Le document signé sera disponible quand toutes les parties auront signé.")
    return HTMLResponse(cl.document_html(c["id"]))

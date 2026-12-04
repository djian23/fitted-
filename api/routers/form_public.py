"""Pages publiques des formulaires : /api/f/{jeton} (lien personnel) et /api/f/public/{slug} (leads entrants).
Sans clé admin : le lien personnel tient lieu d'accès. Toute erreur sur un lien reçoit la même réponse."""
import re
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import demo
import forms_lib as fl
from db import cursor, is_demo

router = APIRouter(prefix="/api/f", tags=["formulaires publics"])


class Submit(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    duration_s: Optional[int] = Field(None, ge=0, le=86400)
    ticket: Optional[str] = Field(None, max_length=100)
    website: Optional[str] = Field(None, max_length=500)       # champ piège (anti-spam)


def _prepare():
    if is_demo():
        demo.prepare()


def _check_token(token: str):
    if not token or len(token) > 100 or not re.fullmatch(r"[A-Za-z0-9_-]+", token):
        raise HTTPException(404, fl.INVALID)


def _load_link(cur, token: str, lock: bool = False) -> tuple[dict, dict]:
    _check_token(token)
    cur.execute("SELECT * FROM form_links WHERE token_hash = %s" + (" FOR UPDATE" if lock else ""), [fl.sha256(token)])
    link = cur.fetchone()
    if not link:
        raise HTTPException(404, fl.INVALID)
    cur.execute("SELECT * FROM forms WHERE id = %s", [str(link["form_id"])])
    form = cur.fetchone()
    if not form or not (link["brand_id"] or link["creator_id"]):
        raise HTTPException(404, fl.INVALID)
    return link, form


def _state(link: dict, form: dict) -> str:
    if link["status"] == "completed":
        return "done"
    if not form["active"] or (link["expires_at"] and link["expires_at"] < fl.now()):
        return "expired"
    return "form"


def _public_form(cur, slug: str) -> dict:
    if not re.fullmatch(r"[a-z0-9-]{1,60}", slug or ""):
        raise HTTPException(404, fl.INVALID)
    cur.execute("SELECT * FROM forms WHERE public_slug = %s AND active", [slug])
    form = cur.fetchone()
    if not form or not (form["settings"] or {}).get("public"):
        raise HTTPException(404, fl.INVALID)
    return form


# ── Lien public (leads entrants) ──────────────────────────────────────────────
# Déclaré avant /{token} : « public » n'est jamais un jeton (ils font 32 caractères).

@router.get("/public/{slug}")
def read_public(slug: str):
    _prepare()
    with cursor() as cur:
        form = _public_form(cur, slug)
    return {"state": "form", "mode": "public", "demo": is_demo(), "form": fl.form_public_view(form), "prefill": {},
            "ticket": fl.ticket(slug), "honeypot": fl.HONEYPOT, "min_seconds": fl.MIN_SECONDS}


@router.post("/public/{slug}")
def submit_public(slug: str, body: Submit, request: Request):
    _prepare()
    iph = fl.ip_hash(request)
    with cursor() as cur:
        form = _public_form(cur, slug)
        cur.execute("DELETE FROM form_hits WHERE created_at < NOW() - interval '1 day'")
        cur.execute("SELECT COUNT(*) AS n FROM form_hits WHERE ip_hash = %s AND created_at > NOW() - %s * interval '1 second'",
                    [iph, fl.RATE_WINDOW])
        if cur.fetchone()["n"] >= fl.RATE_MAX:
            raise HTTPException(429, "Trop d'envois depuis cette connexion. Réessayez dans une heure.")
        cur.execute("INSERT INTO form_hits (ip_hash) VALUES (%s)", [iph])
    # Champ piège rempli : c'est un robot. Réponse identique à un succès, rien n'est enregistré.
    if (body.website or "").strip():
        return {"ok": True, "state": "done"}
    age = fl.ticket_age(slug, body.ticket)
    if age is None or age > 86400:
        raise HTTPException(400, {"message": "La page a expiré : rechargez-la puis renvoyez vos réponses.", "question": None})
    if age < fl.MIN_SECONDS:
        raise HTTPException(400, {"message": "Envoi trop rapide : prenez le temps de vérifier vos réponses puis renvoyez.",
                                  "question": None})
    answers = fl.clean_answers(form["questions"], body.answers)
    ident = fl.identity(form, answers)
    kind = form["target"]
    with cursor() as cur:
        excluded = fl.suppressed(cur, emails=[ident.get("email")], domains=[ident.get("domain"), ident.get("email_domain")],
                                 handles=[ident.get("handle")])
        if excluded:
            # Contact dans la liste d'exclusion : la réponse est gardée et signalée, rien d'automatique
            cur.execute("INSERT INTO form_submissions (form_id, form_titre, target, source, answers, questions, score, "
                        "excluded, consent, ip_hash, duration_s) VALUES (%s, %s, %s, 'public', %s, %s, %s, %s, %s, %s, %s)",
                        [str(form["id"]), form["titre"], kind, fl.json.dumps(answers), fl.json.dumps(form["questions"]),
                         fl.score(form["questions"], answers), excluded, _consent(form, answers), iph, body.duration_s])
            return {"ok": True, "state": "done"}
        p = fl.find_prospect(cur, kind, ident)
        created = p is None
        if created:
            p = fl.create_prospect(cur, form, ident)
            fl._log(cur, kind, p["id"], "system", f"Lead entrant : fiche créée par le formulaire public « {form['titre']} »")
        fl.after_submit(cur, form, kind, p, answers, "public", created_new=created, consent=_consent(form, answers),
                        iph=iph, duration=body.duration_s)
    return {"ok": True, "state": "done"}


def _consent(form: dict, answers: dict):
    ids = [q["id"] for q in form["questions"] if q["type"] == "consent"]
    return bool(all(answers.get(i) for i in ids)) if ids else None


# ── Lien personnel ────────────────────────────────────────────────────────────

@router.get("/{token}")
def read(token: str):
    _prepare()
    with cursor() as cur:
        link, form = _load_link(cur, token, lock=True)
        state = _state(link, form)
        kind = "brand" if link["brand_id"] else "creator"
        cur.execute(f"SELECT * FROM {fl.TABLE[kind][0]} WHERE id = %s", [str(link["brand_id"] or link["creator_id"])])
        p = cur.fetchone()
        if state == "form" and not link["opened_at"]:
            cur.execute("UPDATE form_links SET opened_at = NOW(), status = CASE WHEN status = 'sent' THEN 'opened' ELSE status END "
                        "WHERE id = %s", [str(link["id"])])
    st = form["settings"] or {}
    out = {"state": state, "mode": "link", "demo": is_demo(), "form": fl.form_public_view(form),
           "public_url": fl.public_url(form["public_slug"]) if st.get("public") and form["active"] else None}
    if state == "form":
        out["prefill"] = fl.prefill(form, kind, p)
    return out


@router.post("/{token}/start")
def start(token: str):
    """Première réponse touchée : le lien passe à « commencé »."""
    _prepare()
    with cursor() as cur:
        link, form = _load_link(cur, token, lock=True)
        if _state(link, form) == "form" and not link["started_at"]:
            cur.execute("UPDATE form_links SET started_at = NOW(), opened_at = COALESCE(opened_at, NOW()), "
                        "status = CASE WHEN status IN ('sent', 'opened') THEN 'started' ELSE status END WHERE id = %s",
                        [str(link["id"])])
    return {"ok": True}


@router.post("/{token}")
def submit(token: str, body: Submit, request: Request):
    _prepare()
    iph = fl.ip_hash(request)
    with cursor() as cur:
        link, form = _load_link(cur, token, lock=True)
        state = _state(link, form)
        if state == "done":
            raise HTTPException(409, "Vous avez déjà répondu à ce formulaire. Merci !")
        if state == "expired":
            raise HTTPException(410, "Ce lien a expiré.")
        answers = fl.clean_answers(form["questions"], body.answers)
        kind = "brand" if link["brand_id"] else "creator"
        cur.execute(f"SELECT * FROM {fl.TABLE[kind][0]} WHERE id = %s FOR UPDATE", [str(link["brand_id"] or link["creator_id"])])
        p = cur.fetchone()
        excluded = fl.prospect_suppressed(cur, kind, p)
        cur.execute("UPDATE form_links SET status = 'completed', completed_at = NOW(), opened_at = COALESCE(opened_at, NOW()), "
                    "started_at = COALESCE(started_at, NOW()) WHERE id = %s", [str(link["id"])])
        fl.after_submit(cur, form, kind, p, answers, "lien", link_id=link["id"], excluded=excluded,
                        consent=_consent(form, answers), iph=iph, duration=body.duration_s)
    return {"ok": True, "state": "done"}

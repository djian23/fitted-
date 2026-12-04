"""Formulaires dans le CRM : modèles et éditeur, taux, réponses, envoi depuis une fiche, alertes « lead chaud »."""
import json
import re
from datetime import timedelta
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import forms_lib as fl
from crm import get_prospect, log
from db import cursor, execute, fetchall, fetchone

router = APIRouter()

Kind = Literal["brand", "creator"]


class FormIn(BaseModel):
    titre: str = Field(min_length=2, max_length=200)
    target: Kind = "brand"
    copy_from: Optional[UUID] = None


class FormPatch(BaseModel):
    titre: Optional[str] = Field(None, min_length=2, max_length=200)
    intro: Optional[str] = Field(None, max_length=600)
    questions: Optional[list] = None
    settings: Optional[dict] = None
    is_default: Optional[bool] = None
    public_slug: Optional[str] = Field(None, max_length=60)


class Target(BaseModel):
    kind: Kind
    prospect_id: UUID


class SendIn(Target):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)


def _form(fid) -> dict:
    f = fetchone("SELECT * FROM forms WHERE id = %s", [str(fid)])
    if not f:
        raise HTTPException(404, "Formulaire introuvable")
    return f


STATS_SQL = """
SELECT f.id,
       COUNT(l.id) AS sent,
       COUNT(l.opened_at) AS opened,
       COUNT(l.started_at) AS started,
       COUNT(l.completed_at) AS completed,
       (SELECT COUNT(*) FROM form_submissions s WHERE s.form_id = f.id) AS responses,
       (SELECT COUNT(*) FROM form_submissions s WHERE s.form_id = f.id AND s.source = 'public') AS inbound,
       (SELECT COUNT(*) FROM form_submissions s WHERE s.form_id = f.id AND s.hot) AS hot,
       (SELECT ROUND(AVG(s.score)) FROM form_submissions s WHERE s.form_id = f.id AND s.score IS NOT NULL) AS avg_score,
       (SELECT MAX(s.created_at) FROM form_submissions s WHERE s.form_id = f.id) AS last_at
FROM forms f LEFT JOIN form_links l ON l.form_id = f.id
"""


def _out(f: dict, stats: dict | None = None) -> dict:
    st = f["settings"] or {}
    s = stats or {}
    sent = s.get("sent") or 0
    pct = lambda n: round((n or 0) / sent * 100) if sent else None
    return {**f, "public_url": fl.public_url(f["public_slug"]) if st.get("public") else None,
            "count": len(f["questions"]),
            "stats": {k: (int(v) if v is not None and k != "last_at" else v) for k, v in s.items() if k != "id"},
            "rates": {"opened": pct(s.get("opened")), "started": pct(s.get("started")), "completed": pct(s.get("completed"))}}


@router.get("")
def list_forms(archived: bool = Query(False)):
    fl.ensure_forms()
    forms = fetchall("SELECT * FROM forms WHERE active = %s ORDER BY slug IS NULL, created_at", [not archived])
    stats = {r["id"]: r for r in fetchall(STATS_SQL + " GROUP BY f.id")}
    return {"data": [_out(f, stats.get(f["id"])) for f in forms]}


@router.get("/catalog")
def catalog():
    return {"types": [{"key": k, "label": v} for k, v in fl.TYPES.items()],
            "maps": {t: [{"key": k, "label": label, "types": list(types)} for k, (label, types) in m.items()]
                     for t, m in fl.MAPS.items()}}


@router.get("/alerts")
def alerts():
    """Leads chauds pas encore vus : badge du menu et ligne de la Vue d'ensemble."""
    rows = fetchall(_SUBS_SQL + " WHERE s.hot AND s.seen_at IS NULL AND s.excluded IS NULL ORDER BY s.created_at DESC LIMIT 20")
    return {"count": len(rows), "data": [_sub_out(r, full=False) for r in rows]}


_SUBS_SQL = """
SELECT s.id, s.form_id, s.form_titre, s.target, s.source, s.score, s.hot, s.excluded, s.created_new, s.seen_at, s.created_at,
       s.brand_id, s.creator_id, s.answers, s.questions, s.applied, s.duration_s, s.consent,
       b.nom AS brand_nom, COALESCE(c.instagram_handle, c.tiktok_handle || ' · TikTok') AS creator_handle
FROM form_submissions s LEFT JOIN brands b ON b.id = s.brand_id LEFT JOIN creators c ON c.id = s.creator_id
"""


def _sub_out(r: dict, full: bool = True) -> dict:
    out = {k: v for k, v in r.items() if k not in ("answers", "questions", "applied")}
    out["kind"] = "brand" if r["brand_id"] else "creator" if r["creator_id"] else r["target"]
    out["prospect_id"] = r["brand_id"] or r["creator_id"]
    out["name"] = r["brand_nom"] or (f"@{r['creator_handle']}" if r["creator_handle"] else None)
    items = fl.display(r["questions"] or [], r["answers"] or {})
    if not out["name"]:                      # réponse sans fiche (liste d'exclusion) : on montre qui c'est
        ident = fl.identity({"questions": r["questions"] or [], "target": r["target"]}, r["answers"] or {})
        out["name"] = ident["nom"] or (f"@{ident['handle']}" if ident["handle"] else None) or ident["email"] or "Réponse sans fiche"
    out["summary"] = [i["text"] for i in items if i["type"] in ("single", "range")][:3]
    if full:
        out["items"] = items
        out["applied"] = r["applied"] or []
    return out


@router.get("/submissions")
def submissions(form_id: Optional[UUID] = Query(None), hot: bool = Query(False), limit: int = Query(50, ge=1, le=200)):
    cond, params = ["TRUE"], []
    if form_id:
        cond.append("s.form_id = %s"); params.append(str(form_id))
    if hot:
        cond.append("s.hot")
    rows = fetchall(f"{_SUBS_SQL} WHERE {' AND '.join(cond)} ORDER BY s.created_at DESC LIMIT %s", params + [limit])
    return {"data": [_sub_out(r) for r in rows]}


@router.post("/submissions/{sid}/seen")
def seen(sid: UUID):
    row = execute("UPDATE form_submissions SET seen_at = COALESCE(seen_at, NOW()) WHERE id = %s RETURNING id", [str(sid)])
    if not row:
        raise HTTPException(404, "Réponse introuvable")
    return {"ok": True}


@router.post("/seen-all")
def seen_all():
    execute("UPDATE form_submissions SET seen_at = NOW() WHERE hot AND seen_at IS NULL")
    return {"ok": True}


# ── Fiche prospect : état des liens, réponses, brouillon d'email ──────────────

def _email_of(kind: str, p: dict) -> str | None:
    return (p.get("email_decideur") or p.get("email_contact")) if kind == "brand" else p.get("email")


def _draft(form: dict, kind: str, p: dict) -> dict:
    st = form["settings"] or {}
    subject, body = fl.DRAFTS[fl.draft_kind(form)]
    subject, body = st.get("email_sujet") or subject, st.get("email_corps") or body
    if kind == "brand":
        prenom, marque = p.get("prenom_decideur") or "", p.get("nom") or "votre marque"
    else:
        first = ((p.get("nom") or "").split() or [""])[0]
        prenom, marque = (first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""), ""
    fill = lambda t: re.sub(r"[ \t]+([,.])", r"\1", t.replace("{prenom}", prenom).replace("{marque}", marque))
    return {"subject": fill(subject), "body": fill(body)}


@router.get("/prospect/{kind}/{pid}")
def for_prospect(kind: Kind, pid: UUID, form_id: Optional[UUID] = Query(None)):
    fl.ensure_forms()
    p = get_prospect(kind, pid)
    col = fl.TABLE[kind][1]
    forms = fetchall("SELECT id, titre, slug, is_default, settings, public_slug, target, questions FROM forms "
                     "WHERE active AND target = %s ORDER BY is_default DESC, slug IS NULL, created_at", [kind])
    chosen = next((f for f in forms if form_id and str(f["id"]) == str(form_id)), None) or (forms[0] if forms else None)
    links = fetchall(f"SELECT l.id, l.form_id, f.titre AS form_titre, l.channel, l.status, l.sent_at, l.opened_at, l.started_at, "
                     f"l.completed_at, l.expires_at FROM form_links l JOIN forms f ON f.id = l.form_id "
                     f"WHERE l.{col} = %s ORDER BY l.created_at DESC LIMIT 20", [str(pid)])
    subs = fetchall(f"{_SUBS_SQL} WHERE s.{col} = %s ORDER BY s.created_at DESC LIMIT 20", [str(pid)])
    with cursor() as cur:
        excluded = fl.prospect_suppressed(cur, kind, p)
    contact_url = p.get("contact_url") or p.get("page_contact") or p.get("contact_page_url")
    return {
        "forms": [{"id": f["id"], "titre": f["titre"], "is_default": f["is_default"]} for f in forms],
        "form_id": chosen["id"] if chosen else None,
        "draft": _draft(chosen, kind, p) if chosen else None,
        "email": _email_of(kind, p), "excluded": excluded,
        "links": links, "submissions": [_sub_out(r) for r in subs],
        "contact_url": contact_url if kind == "brand" and contact_url and re.match(r"^https?://", contact_url) else None,
    }


def _new_link(cur, form: dict, kind: str, pid, channel: str) -> tuple[str, dict]:
    token, h = fl.new_token()
    cur.execute(f"INSERT INTO form_links (form_id, {fl.TABLE[kind][1]}, token_hash, channel, expires_at) "
                "VALUES (%s, %s, %s, %s, NOW() + %s) RETURNING *",
                [str(form["id"]), str(pid), h, channel, timedelta(days=fl.LINK_DAYS)])
    return fl.form_url(token), cur.fetchone()


def _ready(fid, kind: str, pid) -> tuple[dict, dict]:
    form = _form(fid)
    if not form["active"]:
        raise HTTPException(409, "Ce formulaire est archivé")
    if form["target"] != kind:
        raise HTTPException(400, "Ce formulaire est prévu pour " + ("les marques" if form["target"] == "brand" else "les créateurs"))
    return form, get_prospect(kind, pid)


@router.post("/{fid}/link", status_code=201)
def create_link(fid: UUID, body: Target, purpose: Literal["copie", "contact"] = Query("copie")):
    """Lien personnel à copier (ou à coller dans le formulaire de contact du site de la marque)."""
    form, p = _ready(fid, body.kind, body.prospect_id)
    with cursor() as cur:
        why = fl.prospect_suppressed(cur, body.kind, p)
        if why:
            raise HTTPException(409, f"Ce prospect est dans la liste d'exclusion ({why}) : ne le recontacte pas.")
        url, link = _new_link(cur, form, body.kind, p["id"], purpose)
    log(body.kind, p["id"], "form", f"Lien du formulaire « {form['titre']} » créé"
        + (" pour le formulaire de contact du site" if purpose == "contact" else " (copié)"))
    out = {"url": url, "link_id": link["id"], "expires_at": link["expires_at"]}
    if purpose == "contact":
        out["message"] = fl.CONTACT_MESSAGE.format(marque=p.get("nom") or "votre marque", lien=url)
    return out


@router.post("/{fid}/send", status_code=202)
def send(fid: UUID, body: SendIn):
    """Email au prospect avec son lien personnel, par la file d'envoi habituelle (comme « Écrire un email »)."""
    form, p = _ready(fid, body.kind, body.prospect_id)
    to = _email_of(body.kind, p)
    if not to:
        raise HTTPException(400, "Ce prospect n'a pas d'adresse email")
    text = body.body.strip()
    with cursor() as cur:
        why = fl.prospect_suppressed(cur, body.kind, p)
        if why:
            raise HTTPException(409, f"Ce prospect est dans la liste d'exclusion ({why}) : rien n'est envoyé.")
        url, link = _new_link(cur, form, body.kind, p["id"], "email")
        text = text.replace("{lien_formulaire}", url) if "{lien_formulaire}" in text else f"{text}\n\n{url}"
        col = fl.TABLE[body.kind][1]
        cur.execute(f"INSERT INTO messages (type, direction, status, {col}, subject, body, to_email) "
                    "VALUES ('email', 'outbound', 'queued', %s, %s, %s, %s) RETURNING id, status",
                    [str(p["id"]), body.subject.strip(), text, to])
        msg = cur.fetchone()
        fl._log(cur, body.kind, p["id"], "form", f"Formulaire « {form['titre']} » envoyé par email à {to}")
    return {"message_id": msg["id"], "status": msg["status"], "link_id": link["id"]}


# ── Éditeur ───────────────────────────────────────────────────────────────────

@router.get("/{fid}")
def get_form(fid: UUID):
    f = _form(fid)
    row = fetchone(STATS_SQL + " WHERE f.id = %s GROUP BY f.id", [str(fid)])
    return _out(f, row)


@router.post("", status_code=201)
def create_form(body: FormIn):
    if body.copy_from:
        src = _form(body.copy_from)
        target, questions, settings, intro = src["target"], src["questions"], {**(src["settings"] or {}), "public": False}, src["intro"]
    else:
        target, intro = body.target, None
        questions = [{"id": "email", "type": "email", "label": "Votre email" if target == "brand" else "Ton email",
                      "required": True, "map": "email_decideur" if target == "brand" else "email"}]
        settings = {"seuil": 60, "public": False, "alerte": "score", "tache": "Rappeler sous 24 h", "rendez_vous": "",
                    "fin": "Merci, c'est bien reçu." if target == "brand" else "Merci, c'est bien reçu !"}
    row = execute("INSERT INTO forms (target, titre, intro, questions, settings) VALUES (%s, %s, %s, %s, %s) RETURNING *",
                  [target, body.titre.strip(), intro, json.dumps(questions), json.dumps(settings)])
    return _out(row)


@router.patch("/{fid}")
def update_form(fid: UUID, body: FormPatch):
    f = _form(fid)
    data = body.model_dump(exclude_unset=True)
    sets, params = [], []
    if data.get("titre"):
        sets.append("titre = %s"); params.append(data["titre"].strip())
    if "intro" in data:
        sets.append("intro = %s"); params.append((data["intro"] or "").strip() or None)
    if data.get("questions") is not None:
        sets.append("questions = %s"); params.append(json.dumps(fl.clean_questions(data["questions"], f["target"])))
    if data.get("settings") is not None:
        sets.append("settings = %s"); params.append(json.dumps(fl.clean_settings(data["settings"], f["settings"])))
    if "public_slug" in data:
        slug = (data["public_slug"] or "").strip().lower() or None
        if slug and not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,58}", slug):
            raise HTTPException(400, "Adresse du lien public : lettres minuscules, chiffres et tirets")
        if slug and fetchone("SELECT 1 FROM forms WHERE public_slug = %s AND id <> %s", [slug, str(fid)]):
            raise HTTPException(409, "Cette adresse est déjà utilisée par un autre formulaire")
        sets.append("public_slug = %s"); params.append(slug)
    if not sets and data.get("is_default") is None:
        raise HTTPException(400, "Rien à modifier")
    with cursor() as cur:
        if data.get("is_default"):
            cur.execute("UPDATE forms SET is_default = FALSE WHERE target = %s AND id <> %s", [f["target"], str(fid)])
            sets.append("is_default = TRUE")
        elif data.get("is_default") is False:
            sets.append("is_default = FALSE")
        cur.execute(f"UPDATE forms SET {', '.join(sets)} WHERE id = %s", params + [str(fid)])
    return get_form(fid)


@router.delete("/{fid}", status_code=204)
def archive(fid: UUID):
    """Archive : les liens déjà envoyés affichent « lien expiré », les réponses restent."""
    _form(fid)
    execute("UPDATE forms SET active = FALSE, is_default = FALSE WHERE id = %s", [str(fid)])


@router.post("/{fid}/restore")
def restore(fid: UUID):
    _form(fid)
    execute("UPDATE forms SET active = TRUE WHERE id = %s", [str(fid)])
    return get_form(fid)

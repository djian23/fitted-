import csv
import io
import re
from datetime import date
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from crm import KINDS, get_prospect, log, mark_manual, phone_e164, set_status
from db import count, execute, fetchall, fetchone


class Bulk(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=500)
    status: str


class Note(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class Email(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)


class WhatsApp(BaseModel):
    action: Literal["opened", "sent"]
    number: Optional[str] = Field(None, max_length=40)
    text: Optional[str] = Field(None, max_length=4000)
    task_id: Optional[UUID] = None


class TikTok(BaseModel):
    action: Literal["opened", "copied", "sent"]
    text: Optional[str] = Field(None, max_length=4000)


HANDLE_RE = r"[a-z0-9_.]{2,30}"
# Filtre « Plateforme » de la liste des créateurs
PLATFORMS = {"instagram": "instagram_handle IS NOT NULL", "tiktok": "tiktok_handle IS NOT NULL",
             "both": "instagram_handle IS NOT NULL AND tiktok_handle IS NOT NULL",
             "tiktok_only": "instagram_handle IS NULL AND tiktok_handle IS NOT NULL"}


def clean_handle(value) -> str:
    v = str(value or "").strip().lower()
    v = re.sub(r"^https?://(www\.)?(instagram|tiktok)\.com/", "", v).split("?")[0].strip("/")
    return v.lstrip("@").strip(".")


def clean_domain(value: str) -> str:
    v = re.sub(r"^https?://", "", value.strip().lower())
    return re.sub(r"^www\.", "", v).split("/")[0]


def _decideur_to_contact(pid) -> None:
    """Décideur modifié depuis la fiche : le contact principal suit (créé s'il n'existe pas)."""
    b = fetchone("SELECT prenom_decideur, nom_decideur, email_decideur FROM brands WHERE id = %s", [str(pid)])
    nom = " ".join(x for x in (b["prenom_decideur"], b["nom_decideur"]) if x) or None
    if fetchone("SELECT 1 FROM contacts WHERE brand_id = %s AND principal", [str(pid)]):
        execute("UPDATE contacts SET nom = %s, email = %s WHERE brand_id = %s AND principal",
                [nom, b["email_decideur"], str(pid)])
        execute("DELETE FROM contacts WHERE brand_id = %s AND principal AND nom IS NULL AND email IS NULL "
                "AND telephone IS NULL AND whatsapp IS NULL AND linkedin IS NULL", [str(pid)])
    elif nom or b["email_decideur"]:
        execute("INSERT INTO contacts (brand_id, nom, role, email, source, principal) VALUES (%s, %s, 'Décideur', %s, 'manuel', TRUE)",
                [str(pid), nom, b["email_decideur"]])


def make_router(kind: str) -> APIRouter:
    k = KINDS[kind]
    table, col, dom = k["table"], k["col"], k["domain"]
    router = APIRouter()

    def where(status, domaine, q, score_min, search_id, has_email, ville, source, fmin, fmax, scope=None, plateforme=None):
        cond, params = ["TRUE"], []
        if scope == "clients":
            cond.append("status IN ('signed', 'registered')")
        elif scope == "prospects":
            cond.append("status NOT IN ('signed', 'registered')")
        if status:
            cond.append("status = %s"); params.append(status)
        if domaine:
            cond.append(f"{dom} = %s"); params.append(domaine)
        if q:
            cond.append("(" + " OR ".join(f"{c} ILIKE %s" for c in k["search"]) + ")")
            params += [f"%{q.strip()}%"] * len(k["search"])
        if score_min:
            cond.append("score >= %s"); params.append(score_min)
        if search_id:
            cond.append("search_id = %s"); params.append(str(search_id))
        if has_email:
            cond.append(f"{k['email']} IS NOT NULL")
        if ville:
            cond.append("ville ILIKE %s"); params.append(ville)
        if source and kind == "brand":
            cond.append("source = %s"); params.append(source)
        if kind == "creator":
            # abonnés : ceux du réseau le plus suivi (Instagram ou TikTok)
            if fmin is not None:
                cond.append("GREATEST(followers, tiktok_followers) >= %s"); params.append(fmin)
            if fmax is not None:
                cond.append("GREATEST(followers, tiktok_followers) <= %s"); params.append(fmax)
            if plateforme in PLATFORMS:
                cond.append(PLATFORMS[plateforme])
        return " AND ".join(cond), params

    filters = dict(
        status=Query(None), domaine=Query(None), search=Query(None), score_min=Query(0, ge=0, le=100),
        search_id=Query(None), has_email=Query(False), ville=Query(None), source=Query(None),
        followers_min=Query(None, ge=0), followers_max=Query(None, ge=0), plateforme=Query(None),
    )

    @router.get("")
    def list_prospects(
        status: Optional[str] = filters["status"], domaine: Optional[str] = filters["domaine"],
        search: Optional[str] = filters["search"], score_min: int = filters["score_min"],
        search_id: Optional[UUID] = filters["search_id"], has_email: bool = filters["has_email"],
        ville: Optional[str] = filters["ville"], source: Optional[str] = filters["source"],
        followers_min: Optional[int] = filters["followers_min"], followers_max: Optional[int] = filters["followers_max"],
        plateforme: Optional[str] = filters["plateforme"],
        scope: Optional[str] = Query(None), sort: str = Query("score"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    ):
        w, params = where(status, domaine, search, score_min, search_id, has_email, ville, source, followers_min, followers_max, scope,
                          plateforme)
        order = k["sorts"].get(sort, k["sorts"]["score"])
        rows = fetchall(
            f"SELECT t.*, EXISTS (SELECT 1 FROM prospect_sequences ps WHERE ps.{col} = t.id AND ps.status = 'active') AS in_sequence "
            f"FROM {table} t WHERE {w} ORDER BY {order}, id LIMIT %s OFFSET %s", params + [limit, offset])
        return {"data": rows, "total": count(f"SELECT COUNT(*) FROM {table} WHERE {w}", params)}

    @router.get("/facets")
    def facets(scope: Optional[str] = Query(None)):
        w = {"clients": "status IN ('signed', 'registered')",
             "prospects": "status NOT IN ('signed', 'registered')"}.get(scope, "TRUE")
        out = {
            "total": count(f"SELECT COUNT(*) FROM {table} WHERE {w}"),
            "domaines": fetchall(f"SELECT {dom} AS value, COUNT(*) AS count FROM {table} WHERE {dom} IS NOT NULL "
                                 f"AND {w} GROUP BY 1 ORDER BY 2 DESC"),
            "statuses": fetchall(f"SELECT status AS value, COUNT(*) AS count FROM {table} WHERE {w} GROUP BY 1"),
        }
        if kind == "creator":
            out["plateformes"] = fetchone(
                f"SELECT COUNT(*) FILTER (WHERE instagram_handle IS NOT NULL) AS instagram, "
                f"COUNT(*) FILTER (WHERE tiktok_handle IS NOT NULL) AS tiktok, "
                f"COUNT(*) FILTER (WHERE instagram_handle IS NOT NULL AND tiktok_handle IS NOT NULL) AS both "
                f"FROM {table} WHERE {w}")
        return out

    @router.get("/export")
    def export(
        status: Optional[str] = filters["status"], domaine: Optional[str] = filters["domaine"],
        search: Optional[str] = filters["search"], score_min: int = filters["score_min"],
        search_id: Optional[UUID] = filters["search_id"], has_email: bool = filters["has_email"],
        ville: Optional[str] = filters["ville"], source: Optional[str] = filters["source"],
        followers_min: Optional[int] = filters["followers_min"], followers_max: Optional[int] = filters["followers_max"],
        plateforme: Optional[str] = filters["plateforme"],
        scope: Optional[str] = Query(None),
    ):
        w, params = where(status, domaine, search, score_min, search_id, has_email, ville, source, followers_min, followers_max, scope,
                          plateforme)
        cols = k["export"]
        rows = fetchall(f"SELECT {', '.join(cols)} FROM {table} WHERE {w} ORDER BY score DESC, created_at DESC LIMIT 5000", params)
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(cols)
        for r in rows:
            # une cellule qui commence par = + - @ serait lue comme une formule par Excel
            values = (", ".join(map(str, v)) if isinstance(v, list) else v for v in (r[c] for c in cols))
            writer.writerow([("'" + v if isinstance(v, str) and v[:1] in "=+-@" else v) if v is not None else "" for v in values])
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{table}-{date.today()}.csv"'})

    @router.post("", status_code=201)
    def create(body: dict):
        data = {f: (str(body[f]).strip() or None) for f in k["editable"] if f != "status" and body.get(f) not in (None, "")}
        if kind == "brand":
            if not data.get("nom"):
                raise HTTPException(400, "Le nom de la marque est obligatoire")
            if data.get("domaine"):
                data["domaine"] = clean_domain(data["domaine"])
                if fetchone("SELECT 1 FROM brands WHERE lower(domaine) = %s", [data["domaine"]]):
                    raise HTTPException(409, "Une marque avec ce site existe déjà")
            if data.get("instagram_handle"):
                data["instagram_handle"] = data["instagram_handle"].lstrip("@").lower()
            data["source"] = "manuel"
        else:
            # un compte Instagram ou un compte TikTok (ou les deux) : il en faut au moins un
            handle, tiktok = clean_handle(body.get("instagram_handle")), clean_handle(body.get("tiktok_handle"))
            if not handle and not tiktok:
                raise HTTPException(400, "Indique un compte Instagram ou TikTok")
            if handle and not re.fullmatch(HANDLE_RE, handle):
                raise HTTPException(400, "Compte Instagram invalide")
            if tiktok and not re.fullmatch(HANDLE_RE, tiktok):
                raise HTTPException(400, "Compte TikTok invalide")
            if handle and fetchone("SELECT 1 FROM creators WHERE lower(instagram_handle) = %s", [handle]):
                raise HTTPException(409, "Ce créateur existe déjà")
            if tiktok and fetchone("SELECT 1 FROM creators WHERE lower(tiktok_handle) = %s", [tiktok]):
                raise HTTPException(409, "Ce compte TikTok est déjà sur une fiche")
            data.pop("tiktok_handle", None)
            if handle:
                data["instagram_handle"] = handle
            if tiktok:
                data["tiktok_handle"] = tiktok
                data["tiktok_url"] = f"https://www.tiktok.com/@{tiktok}"
            data["source"] = "instagram" if handle else "tiktok"
            for f in ("tiktok_followers", "tiktok_avg_views"):
                if data.get(f):
                    data[f] = int(data[f])
            if data.get("followers"):
                data["followers"] = int(data["followers"])
            data["pays"] = "FR"
        if data.get("whatsapp"):
            data["whatsapp"] = phone_e164(data["whatsapp"])
            if not data["whatsapp"]:
                raise HTTPException(400, "Numéro WhatsApp illisible")
            data["whatsapp_source"] = "manuel"
        data["champs_manuels"] = [f for f in data if f not in ("source", "pays", "whatsapp_source", "tiktok_url")]
        cols = list(data)
        row = execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
                      list(data.values()))
        log(kind, row["id"], "system", "Ajouté à la main")
        return row

    @router.post("/bulk")
    def bulk(body: Bulk):
        if body.status not in k["statuses"]:
            raise HTTPException(400, "Statut invalide")
        rows = fetchall(f"SELECT id, status FROM {table} WHERE id = ANY(%s::uuid[])", [[str(i) for i in body.ids]])
        for r in rows:
            set_status(kind, r["id"], r["status"], body.status)
        return {"updated": len(rows)}

    @router.get("/{pid}")
    def detail(pid: UUID):
        p = get_prospect(kind, pid)
        timeline = fetchall(
            f"""SELECT id, 'message' AS kind, type, direction, status, subject, body, sentiment, error,
                       COALESCE(sent_at, created_at) AS at FROM messages WHERE {col} = %s
                UNION ALL
                SELECT id, 'activity', type, NULL, NULL, NULL, body, NULL, NULL, created_at FROM activities WHERE {col} = %s
                ORDER BY at DESC LIMIT 200""", [str(pid), str(pid)])
        sequences = fetchall(
            f"""SELECT ps.id, ps.status, ps.current_step, ps.next_send_at, ps.last_error, s.nom, s.canal,
                       jsonb_array_length(s.steps) AS steps
                FROM prospect_sequences ps JOIN sequences s ON s.id = ps.sequence_id
                WHERE ps.{col} = %s ORDER BY ps.started_at DESC""", [str(pid)])
        tasks = fetchall(f"SELECT * FROM tasks WHERE {col} = %s AND done_at IS NULL ORDER BY due_date", [str(pid)])
        from routers.contacts import list_for
        from routers.suppressions import prospect_exclusion
        return {"prospect": p, "timeline": timeline, "sequences": sequences, "tasks": tasks,
                "contacts": list_for(kind, pid), "exclusion": prospect_exclusion(kind, p)}

    @router.patch("/{pid}")
    def update(pid: UUID, body: dict):
        p = get_prospect(kind, pid)
        data = {f: body[f] for f in k["editable"] if f in body and f != "status"}
        for f, v in list(data.items()):
            if isinstance(v, str):
                data[f] = v.strip() or None
        if data.get("domaine"):
            data["domaine"] = clean_domain(data["domaine"])
        if kind == "creator" and "tiktok_handle" in data:
            data["tiktok_handle"] = clean_handle(data["tiktok_handle"]) or None
            if data["tiktok_handle"] and not re.fullmatch(HANDLE_RE, data["tiktok_handle"]):
                raise HTTPException(400, "Compte TikTok invalide")
            if not data["tiktok_handle"] and not p.get("instagram_handle"):
                raise HTTPException(400, "Ce créateur n'a pas de compte Instagram : son compte TikTok est obligatoire")
            if data["tiktok_handle"] != p.get("tiktok_handle"):
                data["tiktok_url"] = f"https://www.tiktok.com/@{data['tiktok_handle']}" if data["tiktok_handle"] else None
        if data.get("whatsapp"):
            n = phone_e164(data["whatsapp"])
            if not n:
                raise HTTPException(400, "Numéro WhatsApp illisible : écris-le avec l'indicatif, par exemple +33 6 12 34 56 78")
            data["whatsapp"] = n
        if "whatsapp" in data and data["whatsapp"] != p.get("whatsapp"):
            data["whatsapp_source"] = "manuel" if data["whatsapp"] else None
        data = {f: v for f, v in data.items() if f == "whatsapp_source" or v != p.get(f)}   # seuls les vrais changements
        auto = ("whatsapp_source", "tiktok_url")
        if kind == "brand" and "nom" in data and not data["nom"]:
            raise HTTPException(400, "Le nom ne peut pas être vide")
        if data:
            sets = ", ".join(f"{f} = %s" for f in data)
            try:
                execute(f"UPDATE {table} SET {sets} WHERE id = %s", list(data.values()) + [str(pid)])
            except Exception as e:
                if "uq_brands" in str(e):
                    raise HTTPException(409, "Une autre marque utilise déjà cette valeur")
                if "uq_creators_tiktok" in str(e):
                    raise HTTPException(409, "Ce compte TikTok est déjà sur une autre fiche")
                raise
            mark_manual(kind, pid, [f for f in data if f not in auto])   # le robot n'y touchera plus
            if kind == "brand" and {"prenom_decideur", "nom_decideur", "email_decideur"} & set(data):
                _decideur_to_contact(pid)
        if body.get("status"):
            set_status(kind, pid, p["status"], body["status"])
        return get_prospect(kind, pid)

    @router.delete("/{pid}", status_code=204)
    def delete(pid: UUID, exclude: bool = Query(False)):
        """exclude=true : le contact ne sera plus jamais recontacté, même s'il est retrouvé par une recherche
        (adresses, compte Instagram et, pour une marque, son site vont dans la liste d'exclusion)."""
        p = get_prospect(kind, pid)
        if exclude:
            from routers.suppressions import suppress_prospect
            suppress_prospect(kind, p, "suppression")
        execute(f"DELETE FROM prospect_sequences WHERE {col} = %s", [str(pid)])
        execute(f"DELETE FROM messages WHERE {col} = %s", [str(pid)])
        execute(f"DELETE FROM {table} WHERE id = %s", [str(pid)])

    @router.post("/{pid}/notes", status_code=201)
    def add_note(pid: UUID, body: Note):
        get_prospect(kind, pid)
        log(kind, pid, "note", body.body.strip())
        return {"ok": True}

    @router.post("/{pid}/whatsapp")
    def whatsapp(pid: UUID, body: WhatsApp):
        """Rien n'est envoyé d'ici : « opened » note que le lien wa.me a été ouvert, « sent » enregistre le message
        que l'humain a envoyé depuis son téléphone (il compte alors comme un contact)."""
        p = get_prospect(kind, pid)
        from routers.suppressions import prospect_exclusion
        ex = prospect_exclusion(kind, p)
        if ex:
            raise HTTPException(409, f"Dans la liste d'exclusion ({ex['reason_label']} : {ex['value']}) : ne pas contacter.")
        number = phone_e164(body.number) if body.number else None
        shown = f" au {number}" if number else ""
        if body.action == "opened":
            log(kind, pid, "whatsapp", f"WhatsApp ouvert{shown}")
            return {"ok": True}
        msg = execute(
            f"INSERT INTO messages (type, direction, status, {col}, body, sent_at) "
            "VALUES ('whatsapp', 'outbound', 'sent', %s, %s, NOW()) RETURNING id, status",
            [str(pid), (body.text or "").strip() or f"Message WhatsApp envoyé{shown}"])
        if p["status"] in ("discovered", "qualified"):
            set_status(kind, pid, p["status"], "contacted")
        if body.task_id:
            execute(f"UPDATE tasks SET done_at = NOW() WHERE id = %s AND {col} = %s AND done_at IS NULL",
                    [str(body.task_id), str(pid)])
        return msg

    if kind == "creator":
        @router.post("/{pid}/tiktok")
        def tiktok(pid: UUID, body: TikTok):
            """TikTok n'a pas d'API de messages privés : rien n'est envoyé d'ici. « opened » et « copied » sont notés
            au journal ; « sent » enregistre le message que l'humain a envoyé depuis l'appli TikTok (type tiktok_dm),
            qui compte comme un contact (comme le bouton WhatsApp)."""
            p = get_prospect(kind, pid)
            if not p.get("tiktok_handle"):
                raise HTTPException(400, "Ce créateur n'a pas de compte TikTok")
            from routers.suppressions import prospect_exclusion
            ex = prospect_exclusion(kind, p)
            if ex:
                raise HTTPException(409, f"Dans la liste d'exclusion ({ex['reason_label']} : {ex['value']}) : ne pas contacter.")
            if body.action != "sent":
                log(kind, pid, "tiktok", "Profil TikTok ouvert" if body.action == "opened" else "Message TikTok copié")
                return {"ok": True}
            msg = execute(
                "INSERT INTO messages (type, direction, status, creator_id, body, sent_at) "
                "VALUES ('tiktok_dm', 'outbound', 'sent', %s, %s, NOW()) RETURNING id, status",
                [str(pid), (body.text or "").strip() or f"Message TikTok envoyé à @{p['tiktok_handle']}"])
            if p["status"] in ("discovered", "qualified"):
                set_status(kind, pid, p["status"], "contacted")
            return msg

    @router.post("/{pid}/email", status_code=202)
    def send_email(pid: UUID, body: Email):
        p = get_prospect(kind, pid)
        to = (p.get("email_decideur") or p.get("email_contact")) if kind == "brand" else p.get("email")
        if not to:
            raise HTTPException(400, "Ce prospect n'a pas d'adresse email")
        return execute(
            f"INSERT INTO messages (type, direction, status, {col}, subject, body, to_email) "
            "VALUES ('email', 'outbound', 'queued', %s, %s, %s, %s) RETURNING id, status",
            [str(pid), body.subject.strip(), body.body.strip(), to])

    return router

"""Boîte mail du CRM : tous les emails reçus (quel que soit leur type) par les boîtes connectées, et les envoyés.

Le robot enregistre chaque email reçu dans la table mailbox (worker/outreach/mailbox.py) et le classe : prospect,
nouveau, automatique, rejet, notification, autre. Un email reçu par deux de nos boîtes a une ligne par boîte : il est
regroupé ici par Message-ID, et chaque action (lu, archivé, catégorie, fiche) vaut pour tout le groupe.

Rien n'est jamais envoyé directement : une réponse passe par la file d'envoi (messages « queued »), comme dans les
conversations, avec In-Reply-To / References, depuis la boîte qui a reçu l'email, après vérification de la liste
d'exclusion. Aucune fiche n'est créée sans action de l'utilisateur."""
import re
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import KINDS, get_prospect, log
from db import count, execute, fetchall, fetchone

router = APIRouter()

CATEGORIES = ["prospect", "nouveau", "automatique", "rejet", "notification", "autre"]
FOLDERS = ["inbox", "sent", "archived"]
NOREPLY = re.compile(r"^(?:no[-_.]?reply|noreply|do[-_.]?not[-_.]?reply|donotreply|ne[-_.]?pas[-_.]?repondre|"
                     r"nepasrepondre|mailer-daemon|postmaster|bounces?)(?:[-_.+].*)?$")
GENERIC = re.compile(r"^(?:contact|info|infos|hello|bonjour|hey|hi|team|equipe|support|service|admin|commercial|"
                     r"sales|marketing|presse|press|partenariats?|partnerships?|collab|boutique|shop|store|office)\b")
SENTIMENT_OF = {"rejet": "bounce", "automatique": "auto", "notification": "auto"}
ZERO = "00000000-0000-0000-0000-000000000000"


def _webmail(domain: str) -> bool:
    from routers.suppressions import WEBMAIL
    d = domain.lower()
    return d in WEBMAIL or d == "mail.example"          # mail.example : la messagerie grand public fictive de la démo


def _preview(body: str, limit: int = 160) -> str:
    t = re.sub(r"\s+", " ", body or "").strip()
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


PROSPECT = """b.nom AS brand_nom, COALESCE('@' || c.instagram_handle, c.nom) AS creator_nom"""


def _prospect(r: dict) -> dict | None:
    if r.get("brand_id"):
        return {"kind": "brand", "id": r["brand_id"], "name": r.get("brand_nom") or "Marque"}
    if r.get("creator_id"):
        return {"kind": "creator", "id": r["creator_id"], "name": r.get("creator_nom") or "Créateur"}
    return None


# ── Liste ─────────────────────────────────────────────────────────────────────

def _filters(folder: str, category, unread: bool, q: str, account) -> tuple[str, list]:
    cond, params = ["TRUE"], []
    cond.append("mb.archived_at IS NOT NULL" if folder == "archived" else "mb.archived_at IS NULL")
    if account:
        cond.append("mb.account_id = %s"); params.append(str(account))
    if category:
        cond.append("mb.category = %s"); params.append(category)
    if unread:
        cond.append("mb.read_at IS NULL")
    for w in (q or "").split()[:8]:
        cond.append("(mb.from_email ILIKE %s OR mb.from_name ILIKE %s OR mb.subject ILIKE %s OR mb.body ILIKE %s)")
        params += [f"%{w}%"] * 4
    return " AND ".join(cond), params


def _received(folder, category, unread, q, account, limit, offset) -> tuple[list, int]:
    w, params = _filters(folder, category, unread, q, account)
    rows = fetchall(
        f"""WITH f AS (SELECT mb.* FROM mailbox mb WHERE {w}),
                 g AS (SELECT DISTINCT ON (external_id) * FROM f ORDER BY external_id, received_at DESC, created_at)
            SELECT g.id, g.external_id, g.from_email, g.from_name, g.subject, left(g.body, 400) AS body, g.received_at,
                   g.category, g.read_at, g.archived_at, g.brand_id, g.creator_id, g.message_id,
                   jsonb_array_length(g.attachments) AS n_files, {PROSPECT},
                   (SELECT array_agg(DISTINCT a.email) FROM mailbox x JOIN mail_accounts a ON a.id = x.account_id
                    WHERE x.external_id = g.external_id) AS boxes
            FROM g LEFT JOIN brands b ON b.id = g.brand_id LEFT JOIN creators c ON c.id = g.creator_id
            ORDER BY g.received_at DESC, g.id LIMIT %s OFFSET %s""", params + [limit, offset])
    total = count(f"SELECT COUNT(DISTINCT external_id) FROM mailbox mb WHERE {w}", params)
    return [{
        "type": "received", "id": r["id"], "from_email": r["from_email"], "from_name": r["from_name"],
        "subject": r["subject"], "preview": _preview(r["body"]), "at": r["received_at"], "category": r["category"],
        "read": r["read_at"] is not None, "archived": r["archived_at"] is not None, "attachments": r["n_files"] or 0,
        "boxes": sorted(r["boxes"] or []), "prospect": _prospect(r), "linked": r["message_id"] is not None,
    } for r in rows], total


def _sent_where(q: str, account) -> tuple[str, list]:
    cond, params = ["m.direction = 'outbound'", "m.type = 'email'"], []
    if account:
        acc = fetchone("SELECT email, is_default FROM mail_accounts WHERE id = %s", [str(account)])
        if not acc:
            return "FALSE", []
        cond.append("(m.mail_account_id = %s OR (m.mail_account_id IS NULL AND (lower(m.from_email) = %s "
                    "OR (m.from_email IS NULL AND %s))))")
        params += [str(account), acc["email"].lower(), acc["is_default"]]
    for w in (q or "").split()[:8]:
        cond.append("(m.to_email ILIKE %s OR m.subject ILIKE %s OR m.body ILIKE %s)")
        params += [f"%{w}%"] * 3
    return " AND ".join(cond), params


def _sent(q, account, limit, offset) -> tuple[list, int]:
    w, params = _sent_where(q, account)
    rows = fetchall(
        f"""SELECT m.id, m.to_email, m.from_email, m.subject, left(m.body, 400) AS body, m.status, m.error,
                   COALESCE(m.sent_at, m.created_at) AS at, m.brand_id, m.creator_id, a.email AS box, {PROSPECT}
            FROM messages m LEFT JOIN mail_accounts a ON a.id = m.mail_account_id
            LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id
            WHERE {w} ORDER BY COALESCE(m.sent_at, m.created_at) DESC, m.id LIMIT %s OFFSET %s""", params + [limit, offset])
    total = count(f"SELECT COUNT(*) FROM messages m WHERE {w}", params)
    return [{
        "type": "sent", "id": r["id"], "to_email": r["to_email"], "subject": r["subject"], "preview": _preview(r["body"]),
        "at": r["at"], "status": r["status"], "error": r["error"], "read": True,
        "boxes": [b for b in [r["box"] or r["from_email"]] if b], "prospect": _prospect(r),
    } for r in rows], total


def counters(account=None, q: str = "") -> dict:
    w, params = _filters("inbox", None, False, q, account)
    by_cat = {r["category"]: r for r in fetchall(
        f"""SELECT category, COUNT(DISTINCT external_id) AS n,
                   COUNT(DISTINCT external_id) FILTER (WHERE read_at IS NULL) AS unread
            FROM mailbox mb WHERE {w} GROUP BY category""", params)}
    wa, pa = _filters("archived", None, False, q, account)
    ws, ps = _sent_where(q, account)
    return {
        "categories": {c: {"total": by_cat.get(c, {}).get("n", 0), "unread": by_cat.get(c, {}).get("unread", 0)}
                       for c in CATEGORIES},
        "inbox": sum(r["n"] for r in by_cat.values()), "unread": sum(r["unread"] for r in by_cat.values()),
        "archived": count(f"SELECT COUNT(DISTINCT external_id) FROM mailbox mb WHERE {wa}", pa),
        "sent": count(f"SELECT COUNT(*) FROM messages m WHERE {ws}", ps),
    }


def accounts() -> list[dict]:
    return [{"id": r["id"], "email": r["email"], "label": r["label"], "is_default": r["is_default"],
             "connected": r["active"] and r["disconnected_at"] is None}
            for r in fetchall("SELECT * FROM mail_accounts ORDER BY is_default DESC, created_at")]


@router.get("")
def list_mailbox(
    folder: str = Query("inbox"), category: Optional[str] = Query(None), unread: bool = Query(False),
    q: Optional[str] = Query(None, max_length=200), account: Optional[UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
):
    folder = folder if folder in FOLDERS else "inbox"
    category = category if category in CATEGORIES else None
    q = (q or "").strip()
    if folder == "sent":
        data, total = _sent(q, account, limit, offset)
    else:
        data, total = _received(folder, category, unread, q, account, limit, offset)
    return {"data": data, "total": total, "counts": counters(account, q), "accounts": accounts()}


@router.get("/summary")
def summary():
    """Badge du menu : emails non lus, dont ceux d'expéditeurs inconnus qui écrivent vraiment (« nouveau »), et les
    boîtes connectées (filtre « Boîte » des deux vues de l'inbox)."""
    row = fetchone("""SELECT COUNT(DISTINCT external_id) FILTER (WHERE category = 'nouveau') AS nouveau,
                             COUNT(DISTINCT external_id) AS unread
                      FROM mailbox WHERE read_at IS NULL AND archived_at IS NULL""")
    return {"unread_nouveau": row["nouveau"], "unread": row["unread"], "accounts": accounts()}


@router.get("/fiches")
def search_fiches(q: str = Query("", max_length=100)):
    """Fiches à proposer pour « Rattacher » : nom, domaine, adresse ou compte Instagram."""
    q = q.strip().lstrip("@")
    if len(q) < 2:
        return {"data": []}
    like = f"%{q}%"
    brands = fetchall("""SELECT 'brand' AS kind, id, nom AS name, COALESCE(email_decideur, email_contact, domaine) AS detail
                         FROM brands WHERE nom ILIKE %s OR domaine ILIKE %s OR email_contact ILIKE %s OR email_decideur ILIKE %s
                         ORDER BY (lower(nom) = lower(%s)) DESC, lower(nom) LIMIT 8""", [like] * 4 + [q])
    creators = fetchall("""SELECT 'creator' AS kind, id, COALESCE('@' || instagram_handle, nom) AS name,
                                  COALESCE(email, nom) AS detail
                           FROM creators WHERE instagram_handle ILIKE %s OR nom ILIKE %s OR email ILIKE %s
                           ORDER BY lower(COALESCE(instagram_handle, nom)) LIMIT 8""", [like] * 3)
    return {"data": (brands + creators)[:12]}


# ── Lecture ───────────────────────────────────────────────────────────────────

def _row(mid) -> dict:
    r = fetchone("SELECT * FROM mailbox WHERE id = %s", [str(mid)])
    if not r:
        raise HTTPException(404, "Email introuvable")
    return r


def reply_subject(subject: str | None) -> str:
    s = re.sub(r"^\s*((re|tr|fwd?)\s*:\s*)+", "", subject or "", flags=re.I).strip()
    return f"Re: {s}" if s else "Re:"


def _exclusion(r: dict) -> dict | None:
    """Entrée de la liste d'exclusion qui vise l'expéditeur (adresse, domaine) ou la fiche rattachée."""
    from routers.suppressions import normalize, prospect_exclusion
    e = normalize("email", r["from_email"])
    if e:
        pairs = [("email", e)] + ([("domain", e.split("@")[1])] if not _webmail(e.split("@")[1]) else [])
        row = fetchone("SELECT * FROM suppressions WHERE (kind, value) IN (" + ", ".join(["(%s, %s)"] * len(pairs)) + ") "
                       "ORDER BY created_at LIMIT 1", [x for p in pairs for x in p])
        if row:
            from routers.suppressions import REASON_LABELS
            return {**row, "reason_label": REASON_LABELS.get(row["reason"], row["reason"])}
    kind = "brand" if r["brand_id"] else "creator" if r["creator_id"] else None
    if kind:
        p = fetchone(f"SELECT * FROM {KINDS[kind]['table']} WHERE id = %s", [str(r[KINDS[kind]['col']])])
        if p:
            return prospect_exclusion(kind, p)
    return None


def _can_reply(r: dict) -> str | None:
    """Pourquoi on ne peut pas répondre d'ici, ou None."""
    sender = (r["from_email"] or "").lower()
    if not sender or "@" not in sender:
        return "Expéditeur inconnu : impossible de répondre."
    if NOREPLY.match(sender.split("@")[0]) or r["category"] == "rejet":
        return "Cette adresse n'accepte pas de réponse (envoi automatique)."
    return None


@router.get("/sent/{message_id}")
def sent_detail(message_id: UUID):
    r = fetchone(f"""SELECT m.*, a.email AS box, {PROSPECT} FROM messages m
                     LEFT JOIN mail_accounts a ON a.id = m.mail_account_id
                     LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id
                     WHERE m.id = %s AND m.direction = 'outbound' AND m.type = 'email'""", [str(message_id)])
    if not r:
        raise HTTPException(404, "Email introuvable")
    return {"type": "sent", "id": r["id"], "to_email": r["to_email"], "from_email": r["box"] or r["from_email"],
            "subject": r["subject"], "body": r["body"], "at": r["sent_at"] or r["created_at"], "status": r["status"],
            "error": r["error"], "prospect": _prospect(r)}


@router.get("/{mid}")
def detail(mid: UUID):
    r = _row(mid)
    group = fetchall("SELECT mb.id, a.email FROM mailbox mb LEFT JOIN mail_accounts a ON a.id = mb.account_id "
                     "WHERE mb.external_id = %s ORDER BY mb.created_at", [r["external_id"]])
    p = fetchone(f"SELECT {PROSPECT} FROM (SELECT %s::uuid AS brand_id, %s::uuid AS creator_id) x "
                 "LEFT JOIN brands b ON b.id = x.brand_id LEFT JOIN creators c ON c.id = x.creator_id",
                 [r["brand_id"], r["creator_id"]])
    ex = _exclusion(r)
    box = next((g["email"] for g in group if g["id"] == r["id"]), None)
    sender_domain = (r["from_email"] or "").split("@")[-1]
    suggestion = None
    if not (r["brand_id"] or r["creator_id"]) and r["from_email"]:
        suggestion = _suggest(r)
    return {
        "type": "received", "id": r["id"], "external_id": r["external_id"], "from_email": r["from_email"],
        "from_name": r["from_name"], "to": r["to_emails"], "cc": r["cc_emails"], "subject": r["subject"],
        "body": r["body"], "at": r["received_at"], "category": r["category"], "category_manual": r["category_manual"],
        "read": r["read_at"] is not None, "archived": r["archived_at"] is not None, "attachments": r["attachments"],
        "boxes": [g["email"] for g in group if g["email"]], "box": box,
        "prospect": _prospect({**r, **(p or {})}), "linked": r["message_id"] is not None,
        "exclusion": ex and {"value": ex["value"], "reason": ex.get("reason_label") or ex.get("reason")},
        "reply": {"to": r["from_email"], "subject": reply_subject(r["subject"]), "from": box,
                  "reason": _can_reply(r) or (f"Dans la liste d'exclusion ({ex.get('reason_label') or ex.get('reason')} : "
                                              f"{ex['value']})" if ex else None)},
        "webmail": _webmail(sender_domain) if sender_domain else True, "suggestion": suggestion,
    }


# ── Actions sur un email (et ses copies reçues par nos autres boîtes) ─────────

class Flag(BaseModel):
    value: bool = True


@router.post("/{mid}/read")
def mark_read(mid: UUID, body: Flag):
    r = _row(mid)
    execute("UPDATE mailbox SET read_at = CASE WHEN %s THEN COALESCE(read_at, NOW()) END WHERE external_id = %s",
            [body.value, r["external_id"]])
    return {"ok": True, "read": body.value}


@router.post("/{mid}/archive")
def archive(mid: UUID, body: Flag):
    r = _row(mid)
    execute("UPDATE mailbox SET archived_at = CASE WHEN %s THEN COALESCE(archived_at, NOW()) END, "
            "read_at = CASE WHEN %s THEN COALESCE(read_at, NOW()) ELSE read_at END WHERE external_id = %s",
            [body.value, body.value, r["external_id"]])
    return {"ok": True, "archived": body.value}


class Category(BaseModel):
    category: Literal["prospect", "nouveau", "automatique", "rejet", "notification", "autre"]


@router.post("/{mid}/category")
def set_category(mid: UUID, body: Category):
    r = _row(mid)
    execute("UPDATE mailbox SET category = %s, category_manual = TRUE WHERE external_id = %s", [body.category, r["external_id"]])
    return {"ok": True, "category": body.category}


def _inbound_message(r: dict, handled: bool) -> dict:
    """La ligne « messages » de cet email (créée au besoin) : c'est elle qui apparaît dans la conversation et à laquelle
    une réponse se rattache (In-Reply-To, fil Gmail)."""
    if r["message_id"]:
        m = fetchone("SELECT * FROM messages WHERE id = %s", [str(r["message_id"])])
        if m:
            return m
    m = fetchone("SELECT * FROM messages WHERE direction = 'inbound' AND type = 'email' AND external_id = %s "
                 "ORDER BY created_at LIMIT 1", [r["external_id"]])
    if not m:
        box = fetchone("SELECT email FROM mail_accounts WHERE id = %s", [str(r["account_id"])]) if r["account_id"] else None
        m = execute(
            """INSERT INTO messages (type, direction, status, brand_id, creator_id, subject, body, external_id, thread_ref,
                                     from_email, to_email, sentiment, sent_at, created_at, handled_at, mail_account_id)
               VALUES ('email', 'inbound', 'received', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
            [r["brand_id"], r["creator_id"], r["subject"], r["body"] or "(message vide)", r["external_id"], r["thread_ref"],
             r["from_email"], (box or {}).get("email"), SENTIMENT_OF.get(r["category"], "neutral"),
             r["received_at"], r["received_at"], datetime.now(timezone.utc) if handled else None, r["account_id"]])
    execute("UPDATE mailbox SET message_id = %s WHERE external_id = %s", [m["id"], r["external_id"]])
    return m


class Reply(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    subject: Optional[str] = Field(None, max_length=200)


@router.post("/{mid}/reply", status_code=202)
def reply(mid: UUID, body: Reply):
    """Réponse dans le fil, depuis la boîte qui a reçu l'email, mise dans la file d'envoi (part dans la minute)."""
    r = _row(mid)
    why = _can_reply(r)
    if why:
        raise HTTPException(400, why)
    ex = _exclusion(r)
    if ex:
        raise HTTPException(409, f"Dans la liste d'exclusion ({ex.get('reason_label') or ex.get('reason')} : {ex['value']}) : "
                                 "cette adresse ne doit plus être contactée.")
    target = _inbound_message(r, handled=True)
    subject = (body.subject or "").strip() or reply_subject(r["subject"])
    row = execute(
        """INSERT INTO messages (type, direction, status, brand_id, creator_id, subject, body, to_email, reply_to, mail_account_id)
           VALUES ('email', 'outbound', 'queued', %s, %s, %s, %s, %s, %s, %s) RETURNING id, status, subject, reply_to""",
        [target["brand_id"], target["creator_id"], subject, body.body.strip(), r["from_email"], target["id"],
         r["account_id"] or target.get("mail_account_id")])
    execute("UPDATE mailbox SET read_at = COALESCE(read_at, NOW()) WHERE external_id = %s", [r["external_id"]])
    kind = "brand" if target["brand_id"] else "creator" if target["creator_id"] else None
    if kind:
        col, pid = KINDS[kind]["col"], str(target[KINDS[kind]["col"]])
        execute(f"UPDATE conversation_state SET snoozed_until = NULL, updated_at = NOW() WHERE {col} = %s", [pid])
        execute(f"UPDATE tasks SET done_at = NOW() WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Répondre %%'", [pid])
    return row


# ── Fiches : rattacher, créer ─────────────────────────────────────────────────

def _attach(r: dict, kind: str, pid) -> dict:
    """Rattache l'email (et ses copies) à la fiche : il apparaît dans la conversation, et les prochains emails de cette
    adresse seront reconnus (adresse ajoutée à la fiche ou à ses contacts)."""
    k = KINDS[kind]
    col, other = k["col"], "creator_id" if kind == "brand" else "brand_id"
    p = get_prospect(kind, pid)
    execute(f"""UPDATE mailbox SET {col} = %s, {other} = NULL,
                       category = CASE WHEN category_manual OR category NOT IN ('nouveau', 'autre') THEN category
                                       ELSE 'prospect' END
                WHERE external_id = %s""", [str(pid), r["external_id"]])
    r = _row(r["id"])
    m = _inbound_message(r, handled=False)
    execute(f"UPDATE messages SET {col} = %s, {other} = NULL WHERE id = %s", [str(pid), m["id"]])
    # nos réponses déjà écrites à cette adresse depuis la boîte mail, quand elle n'avait pas de fiche
    execute(f"""UPDATE messages SET {col} = %s WHERE direction = 'outbound' AND type = 'email'
                AND brand_id IS NULL AND creator_id IS NULL AND (reply_to = %s OR lower(to_email) = %s)""",
            [str(pid), m["id"], (r["from_email"] or "").lower()])
    sender = (r["from_email"] or "").lower()
    if sender:
        field = "email" if kind == "creator" else "email_contact"
        known = [x for x in ([p.get("email")] if kind == "creator" else [p.get("email_contact"), p.get("email_decideur")]) if x]
        if not known:
            execute(f"UPDATE {k['table']} SET {field} = %s WHERE id = %s", [sender, str(pid)])
        elif sender not in [x.lower() for x in known] and not fetchone(
                f"SELECT 1 FROM contacts WHERE {col} = %s AND lower(email) = %s", [str(pid), sender]):
            execute(f"INSERT INTO contacts ({col}, nom, email, source) VALUES (%s, %s, %s, 'boite_mail')",
                    [str(pid), r["from_name"] or None, sender])
    log(kind, pid, "system", f"Email rattaché depuis la boîte mail : {r['subject'] or '(sans objet)'}"[:300])
    name = p.get("nom") if kind == "brand" else (f"@{p['instagram_handle']}" if p.get("instagram_handle") else p.get("nom"))
    return {"kind": kind, "id": p["id"], "name": name or "Fiche"}


class Attach(BaseModel):
    kind: Literal["brand", "creator"]
    id: UUID


@router.post("/{mid}/attach")
def attach(mid: UUID, body: Attach):
    return {"ok": True, "prospect": _attach(_row(mid), body.kind, body.id)}


def _find_existing(sender: str, domain: str, kind: str, handle: str | None) -> tuple[str, dict] | None:
    """Fiche existante pour cet expéditeur : son adresse (fiche ou contact), le domaine (marque), le compte Instagram."""
    b = fetchone("SELECT * FROM brands WHERE lower(email_contact) = %s OR lower(email_decideur) = %s "
                 "OR id IN (SELECT brand_id FROM contacts WHERE lower(email) = %s AND brand_id IS NOT NULL) LIMIT 1",
                 [sender] * 3)
    if b:
        return "brand", b
    c = fetchone("SELECT * FROM creators WHERE lower(email) = %s "
                 "OR id IN (SELECT creator_id FROM contacts WHERE lower(email) = %s AND creator_id IS NOT NULL) LIMIT 1",
                 [sender] * 2)
    if c:
        return "creator", c
    if kind == "brand" and domain and not _webmail(domain):
        b = fetchone("SELECT * FROM brands WHERE lower(domaine) = %s OR lower(domaine) = %s LIMIT 1", [domain, f"www.{domain}"])
        if b:
            return "brand", b
    if kind == "creator" and handle:
        c = fetchone("SELECT * FROM creators WHERE lower(instagram_handle) = %s", [handle])
        if c:
            return "creator", c
    return None


def _brand_name(domain: str) -> str:
    label = domain.split(".")[0] if domain else ""
    return " ".join(w.capitalize() for w in re.split(r"[-_]+", label) if w) or "Nouvelle marque"


def _suggest(r: dict) -> dict:
    sender = (r["from_email"] or "").lower()
    domain = sender.split("@")[-1]
    web = _webmail(domain)
    kind = "creator" if web else "brand"
    found = _find_existing(sender, domain, kind, None)
    local = sender.split("@")[0]
    return {"kind": kind, "nom": (r["from_name"] or "").strip() if web else _brand_name(domain),
            "existing": {"kind": found[0], "id": found[1]["id"],
                         "name": found[1].get("nom") if found[0] == "brand" else
                         (f"@{found[1]['instagram_handle']}" if found[1].get("instagram_handle") else found[1].get("nom"))}
            if found else None,
            "instagram_handle": re.sub(r"[^a-z0-9_.]", "", local)[:30] if web else None}


class NewFiche(BaseModel):
    kind: Optional[Literal["brand", "creator"]] = None     # absent : marque si le domaine n'est pas un webmail
    nom: Optional[str] = Field(None, max_length=120)
    instagram_handle: Optional[str] = Field(None, max_length=60)


@router.post("/{mid}/create-prospect", status_code=201)
def create_prospect(mid: UUID, body: NewFiche):
    """Crée la fiche de l'expéditeur (ou retrouve celle qui existe déjà) et y rattache l'email."""
    r = _row(mid)
    sender = (r["from_email"] or "").lower()
    if "@" not in sender:
        raise HTTPException(400, "Expéditeur inconnu : impossible de créer une fiche.")
    domain = sender.split("@")[1]
    kind = body.kind or ("creator" if _webmail(domain) else "brand")
    handle = (body.instagram_handle or "").strip().lstrip("@").lower() or None
    found = _find_existing(sender, domain, kind, handle)
    if found:
        return {"ok": True, "created": False, "prospect": _attach(r, found[0], found[1]["id"])}
    name = (body.nom or "").strip()
    if kind == "brand":
        data = {"nom": name or _brand_name(domain), "source": "manuel", "status": "discovered"}
        if not _webmail(domain):
            data["domaine"] = domain
        local = sender.split("@")[0]
        person = (r["from_name"] or "").strip()
        if GENERIC.match(local) or not person or person.lower() == data["nom"].lower():
            data["email_contact"] = sender
        else:
            parts = person.split()
            data.update(email_decideur=sender, prenom_decideur=parts[0][:60],
                        **({"nom_decideur": " ".join(parts[1:])[:80]} if len(parts) > 1 else {}))
    else:
        if not handle or not re.fullmatch(r"[a-z0-9_.]{2,30}", handle):
            raise HTTPException(400, "Indique le compte Instagram du créateur (ex. : lea.style) pour créer sa fiche.")
        data = {"instagram_handle": handle, "nom": name or (r["from_name"] or "").strip() or None, "email": sender,
                "pays": "FR", "status": "discovered"}
    data = {k: v for k, v in data.items() if v is not None}
    data["champs_manuels"] = [f for f in data if f not in ("source", "pays", "status")]
    table = KINDS[kind]["table"]
    row = execute(f"INSERT INTO {table} ({', '.join(data)}) VALUES ({', '.join(['%s'] * len(data))}) RETURNING id",
                  list(data.values()))
    log(kind, row["id"], "system", "Fiche créée depuis la boîte mail")
    if kind == "brand" and data.get("email_decideur"):
        execute("INSERT INTO contacts (brand_id, nom, role, email, source, principal) VALUES (%s, %s, 'Décideur', %s, 'boite_mail', TRUE) "
                "ON CONFLICT DO NOTHING", [row["id"], r["from_name"], sender])
    return {"ok": True, "created": True, "prospect": _attach(r, kind, row["id"])}


class Exclude(BaseModel):
    scope: Literal["email", "domain"] = "email"


@router.post("/{mid}/exclude")
def exclude_sender(mid: UUID, body: Exclude):
    """Ajoute l'expéditeur (ou son domaine) à la liste d'exclusion : plus jamais contacté, relances arrêtées."""
    from routers.suppressions import _stop_sequences, add, normalize
    r = _row(mid)
    e = normalize("email", r["from_email"])
    if not e:
        raise HTTPException(400, "Adresse de l'expéditeur illisible")
    value = e if body.scope == "email" else e.split("@")[1]
    if body.scope == "domain" and _webmail(value):
        raise HTTPException(400, f"{value} est une messagerie grand public : exclus plutôt l'adresse complète.")
    added = add(body.scope, value, "manuel")
    stopped = _stop_sequences(body.scope, value)
    return {"ok": True, "added": added, "value": value, "stopped": stopped}

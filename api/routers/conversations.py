"""Boîte de réception en conversations : une conversation = un prospect (marque ou créateur).

Elle regroupe, dans l'ordre chronologique, ses emails envoyés et reçus, ses DM Instagram et messages WhatsApp,
les notes et activités de sa fiche, ses réponses aux formulaires et les événements de ses contrats.
Les sources facultatives (formulaires, contrats, activités) sont repérées à chaque requête : absentes, elles sont ignorées.

États (un seul par conversation, dans cet ordre de priorité) :
- done       « Terminée » : perdu ou désinscrit ; client (signé, inscrit) sans message en attente ;
- snoozed    « Reportée jusqu'au… » (conversation_state.snoozed_until) ;
- to_handle  « À traiter » : un message reçu (positif, neutre ou non classé) ou un formulaire, arrivé après notre
             dernier envoi et pas marqué « Traité ». Un lead entrant (jamais contacté) est donc à traiter ;
- scheduled  « Relance prévue le… » : prochaine étape d'une séquence active ou tâche ouverte ;
- waiting    « En attente » : on a écrit, pas de réponse, rien de prévu.
"""
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import KINDS, creator_label, get_prospect, log, set_status
from db import execute, fetchall, fetchone, get_setting, is_demo

router = APIRouter()

Kind = Literal["brand", "creator"]
STATES = ["to_handle", "waiting", "scheduled", "snoozed", "done"]
CHANNELS = ["email", "linkedin", "instagram_dm", "tiktok_dm", "whatsapp", "form"]   # tiktok_dm : envoyé à la main
CHAT_CHANNELS = {"linkedin": "LinkedIn", "instagram_dm": "Instagram", "whatsapp": "WhatsApp"}   # par Unipile
SENTIMENTS = ["positive", "neutral", "negative", "auto", "bounce", "none"]
LLM_KEYS = ("groq_api_key", "gemini_api_key", "cloudflare_api_token", "sambanova_api_key", "nvidia_api_key",
            "zai_api_key", "openrouter_api_key")
NOTE_TYPES = {"note": "note", "call": "call", "appel": "call", "whatsapp": "whatsapp"}
CONTRACT_EVENTS = {"sent": "Contrat envoyé pour signature", "signed": "Contrat signé", "declined": "Contrat refusé",
                   "cancelled": "Contrat annulé", "completed": "Contrat signé par toutes les parties",
                   "expired": "Contrat expiré", "viewed": "Contrat consulté"}

# Pied ajouté par le robot aux emails de séquence (copie de worker/outreach/sequences.py, FOOTER_LINES) :
# replié dans le fil, comme une citation.
FOOTER_LINES = (
    "Votre adresse professionnelle a été trouvée ou déduite à partir de sources publiques (site, réseaux sociaux, registre des entreprises).",
    "Si vous ne souhaitez plus recevoir de messages de Fitted, répondez simplement STOP.",
    "Tes coordonnées proviennent de ton profil public ou de ton site.",
    "Si tu ne veux plus recevoir de messages de Fitted, réponds simplement STOP.",
)
QUOTE_LINE = re.compile(
    r"^(?:le\b.{4,250}\ba [ée]crit\s*:?|on\b.{4,250}\bwrote\s*:?|"
    r"-{2,}\s*(?:original message|message d'origine|message original|forwarded message|message transf[ée]r[ée]).*|_{8,})$", re.I)
HEADER_FROM = re.compile(r"^\*?(?:de|from)\s*:\*?\s*\S", re.I)
HEADER_NEXT = re.compile(r"^\*?(?:envoy[ée]|sent|date|objet|subject|[àa]|to|cc)\s*:\*?", re.I)


# ── Outils ────────────────────────────────────────────────────────────────────

def _exists(table: str) -> bool:
    return bool(fetchone("SELECT to_regclass(%s) IS NOT NULL AS ok", [table])["ok"])


def _fold(text) -> str:
    t = unicodedata.normalize("NFD", str(text or "").lower().replace("’", "'"))
    return re.sub("[̀-ͯ]", "", t)


def split_body(body: str) -> dict:
    """Texte écrit / message cité / pied de message, pour replier la citation et les mentions dans le fil."""
    lines = (body or "").replace("\r", "").split("\n")
    cut = len(lines)
    for i, line in enumerate(lines):
        s = line.strip()
        two = f"{s} {lines[i + 1].strip()}" if i + 1 < len(lines) else s
        quoted_rest = s.startswith(">") and all(not l.strip() or l.strip().startswith(">") for l in lines[i:])
        header = HEADER_FROM.match(s) and any(HEADER_NEXT.match(n.strip()) for n in lines[i + 1:i + 6])
        if QUOTE_LINE.match(s) or (s.lower().startswith(("le ", "on ")) and QUOTE_LINE.match(two)) or quoted_rest or header:
            cut = i
            break
    main, quoted = lines[:cut], "\n".join(lines[cut:]).strip()
    foot = next((i for i, l in enumerate(main) if l.strip() in FOOTER_LINES), None)
    footer = ""
    if foot is not None:
        footer, main = "\n".join(main[foot:]).strip(), main[:foot]
    return {"body": "\n".join(main).strip(), "quoted": quoted or None, "footer": footer or None}


def preview(body: str, limit: int = 140) -> str:
    t = re.sub(r"\s+", " ", split_body(body)["body"] or body or "").strip()
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


def step_label(step) -> str | None:
    if not step:
        return None
    return "Premier message" if step == 1 else f"Relance {step - 1}"


def intent(text: str, kind: str, sentiment: str | None = None) -> str | None:
    """Réponse rapide à mettre en avant selon le dernier message reçu."""
    t = _fold(text)
    if not t.strip():
        return None
    if re.search(r"recontact|plus tard|pas (?:pour le moment|pour l'instant|maintenant|tout de suite)|"
                 r"pas le (?:bon )?moment", t) or (sentiment != "positive" and re.search(
                 r"rentree|l'annee prochaine|apres les fetes|dans (?:quelques|\d+|deux|trois|six) (?:mois|semaines)|"
                 r"\b(?:en|debut|fin|mi-?|courant|des) (?:janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)\b", t)):
        return "plus_tard"
    if re.search(r"tarif|\bprix\b|combien|\bcout|budget|devis|grille|remuner|paye", t):
        return "tarifs"
    if re.search(r"comment (?:ca|cela) (?:marche|fonctionne|se passe)|fonctionne|en savoir plus|plus d'info|dites[- ]m'en|"
                 r"c'est quoi|qu'est-ce que|expliqu|quel(?:le)?s? (?:sont|est) (?:les|la|le) (?:condition|etape|modalit)", t):
        return "fonctionnement"
    if kind == "creator" and re.search(r"lien|inscri|partant|carrement|interess|avec plaisir|\boui\b|grave", t):
        return "inscription"
    if re.search(r"\b(?:rdv|rendez[- ]vous|visio|call|appel|appeler|creneau|disponib|echanger)\b|interess|avec plaisir|"
                 r"volontiers|\boui\b|profils?|selection", t):
        return "profils" if re.search(r"profils?|selection|exemples?", t) else "creneau"
    if "?" in t:
        return "fonctionnement"
    if sentiment == "positive":
        return "inscription" if kind == "creator" else "creneau"
    return None


def _set_state(kind: str, pid, **fields):
    col = KINDS[kind]["col"]
    cols = list(fields)
    execute(
        f"INSERT INTO conversation_state ({col}, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))}) "
        f"ON CONFLICT ({col}) WHERE {col} IS NOT NULL DO UPDATE SET "
        + ", ".join(f"{c} = EXCLUDED.{c}" for c in cols) + ", updated_at = NOW()",
        [str(pid), *fields.values()])


def ai_status() -> dict:
    """L'IA gratuite est-elle utilisable pour « Suggérer une réponse » ? (clés vues par le robot)"""
    if is_demo():
        return {"available": True, "reason": None, "demo": True}
    worker, _ = get_setting("worker_status")
    published = (worker.get("llm") or {}).get("order")
    if published is not None:
        available = bool(published)
    else:
        _, keys = get_setting("integrations")
        available = any(keys.get(k) for k in LLM_KEYS)
    if not available:
        return {"available": False, "reason": "Aucune clé d'IA gratuite n'est configurée : ajoute-en une dans Réglages, "
                                              "rubrique IA, pour activer les suggestions de réponse."}
    seen = worker.get("seen_at")
    online = bool(seen) and (datetime.now(timezone.utc) - datetime.fromisoformat(seen)).total_seconds() < 180
    return {"available": True, "reason": None if online else
            "Le robot ne répond pas en ce moment : la suggestion sera rédigée dès son retour."}


# ── Liste ─────────────────────────────────────────────────────────────────────

def _rows(kind: str, pid=None) -> list[dict]:
    k = KINDS[kind]
    table, col = k["table"], k["col"]
    forms = _exists("form_submissions")
    one = "AND m.{c} = %(pid)s" if pid else ""
    items = (f"SELECT m.{col} AS pid, m.id, 'message' AS src, m.type AS channel, m.direction, m.status, m.sentiment, "
             f"COALESCE(m.sent_at, m.created_at) AS at, m.created_at AS created, m.subject, left(m.body, 600) AS body, "
             f"m.handled_at FROM messages m WHERE m.{col} IS NOT NULL {one.format(c=col)}")
    if forms:
        items += (f" UNION ALL SELECT f.{col}, f.id, 'form', 'form', 'inbound', 'received', NULL, f.created_at, f.created_at, "
                  f"f.form_titre, 'Formulaire rempli' || COALESCE(' : ' || f.form_titre, ''), NULL "
                  f"FROM form_submissions f WHERE f.{col} IS NOT NULL {one.replace('m.', 'f.').format(c=col)}")
    if kind == "brand":
        name, sub, email = "p.nom", "COALESCE(p.prenom_decideur || ' ' || p.nom_decideur, p.prenom_decideur, p.ville)", \
            "COALESCE(p.email_decideur, p.email_contact)"
        unsub = ("EXISTS (SELECT 1 FROM suppressions z WHERE z.reason IN ('stop', 'refus') AND ("
                 "(z.kind = 'email' AND z.value IN (lower(p.email_contact), lower(p.email_decideur))) "
                 "OR (z.kind = 'domain' AND z.value = lower(p.domaine)) OR (z.kind = 'instagram' AND z.value = lower(p.instagram_handle))))")
    else:
        name, sub, email = "COALESCE('@' || p.instagram_handle, '@' || p.tiktok_handle || ' · TikTok')", "p.nom", "p.email"
        unsub = ("EXISTS (SELECT 1 FROM suppressions z WHERE z.reason IN ('stop', 'refus') AND ("
                 "(z.kind = 'email' AND z.value = lower(p.email)) OR (z.kind = 'instagram' AND z.value = lower(p.instagram_handle)) "
                 "OR (z.kind = 'tiktok' AND z.value = lower(p.tiktok_handle))))")
    sql = f"""
        WITH items AS ({items}),
        agg AS (SELECT pid, MAX(at) AS last_at,
                       MAX(created) FILTER (WHERE direction = 'outbound' AND status NOT IN ('failed', 'bounced')) AS last_out,
                       array_agg(DISTINCT channel) AS channels, COUNT(*) AS n,
                       COUNT(*) FILTER (WHERE direction = 'outbound') AS n_out
                FROM items GROUP BY pid),
        lastm AS (SELECT DISTINCT ON (pid) pid, src, channel, direction, status, subject, body
                  FROM items ORDER BY pid, at DESC, created DESC),
        lastin AS (SELECT DISTINCT ON (pid) pid, sentiment, body AS in_body FROM items
                   WHERE direction = 'inbound' AND src = 'message' AND COALESCE(sentiment, '') <> 'bounce'
                   ORDER BY pid, at DESC),
        pending AS (SELECT i.pid, COUNT(*) AS n, MAX(i.at) AS since
                    FROM items i JOIN agg a ON a.pid = i.pid LEFT JOIN conversation_state cs ON cs.{col} = i.pid
                    WHERE i.direction = 'inbound' AND COALESCE(i.sentiment, 'neutral') IN ('positive', 'neutral')
                      AND i.handled_at IS NULL AND i.created > COALESCE(a.last_out, '-infinity')
                      AND i.created > COALESCE(cs.handled_at, '-infinity')
                    GROUP BY i.pid)
        SELECT '{kind}' AS kind, p.id, {name} AS name, {sub} AS subtitle, p.status AS pstatus, {email} AS email,
               a.last_at, a.channels, a.n, a.n_out,
               lm.src AS last_src, lm.channel AS last_channel, lm.direction AS last_direction, lm.status AS last_status,
               lm.subject AS last_subject, lm.body AS last_body, li.sentiment, li.in_body,
               COALESCE(pe.n, 0) AS pending, pe.since AS pending_since, cs.snoozed_until,
               sq.next_send_at, sq.seq_nom, sq.current_step, sq.seq_steps, tk.due_date AS task_due, tk.title AS task_title,
               {unsub} AS unsubscribed
        FROM agg a JOIN {table} p ON p.id = a.pid JOIN lastm lm ON lm.pid = a.pid
        LEFT JOIN lastin li ON li.pid = a.pid LEFT JOIN pending pe ON pe.pid = a.pid
        LEFT JOIN conversation_state cs ON cs.{col} = a.pid
        LEFT JOIN LATERAL (SELECT ps.next_send_at, s.nom AS seq_nom, ps.current_step, jsonb_array_length(s.steps) AS seq_steps
                           FROM prospect_sequences ps JOIN sequences s ON s.id = ps.sequence_id AND s.active
                           WHERE ps.{col} = a.pid AND ps.status = 'active'
                           ORDER BY ps.next_send_at NULLS LAST LIMIT 1) sq ON TRUE
        LEFT JOIN LATERAL (SELECT t.due_date, t.title FROM tasks t WHERE t.{col} = a.pid AND t.done_at IS NULL
                           ORDER BY t.due_date, t.created_at LIMIT 1) tk ON TRUE"""
    return [_shape(r) for r in fetchall(sql, {"pid": str(pid)} if pid else None)]


def _shape(r: dict) -> dict:
    now = datetime.now(timezone.utc)
    nxt = None
    if r["next_send_at"]:
        step = (r["current_step"] or 0) + 1
        nxt = {"at": r["next_send_at"], "kind": "sequence", "label": step_label(step) or "Relance", "title": r["seq_nom"]}
    if r["task_due"]:
        due = datetime.combine(r["task_due"], time(8), tzinfo=timezone.utc)
        if not nxt or due < nxt["at"]:
            nxt = {"at": due, "kind": "task", "label": "Tâche", "title": r["task_title"], "date_only": True}
    snoozed = r["snoozed_until"] if r["snoozed_until"] and r["snoozed_until"] > now else None
    if r["pstatus"] == "lost" or r["unsubscribed"]:
        state = "done"
    elif snoozed:
        state = "snoozed"
    elif r["pending"]:
        state = "to_handle"
    elif r["pstatus"] in ("signed", "registered"):
        state = "done"
    elif nxt:
        state = "scheduled"
    else:
        state = "waiting"
    sequence = ({"nom": r["seq_nom"], "step": (r["current_step"] or 0) + 1, "steps": r["seq_steps"],
                 "next_send_at": r["next_send_at"], "label": step_label((r["current_step"] or 0) + 1)}
                if r["seq_nom"] else None)
    return {
        "kind": r["kind"], "id": r["id"], "name": r["name"] or "Sans nom", "subtitle": r["subtitle"],
        "status": r["pstatus"], "state": state, "snoozed_until": snoozed, "next": nxt, "sequence": sequence,
        "has_email": bool(r["email"]), "channels": sorted(c for c in r["channels"] if c),
        "sentiment": r["sentiment"], "pending": r["pending"], "pending_since": r["pending_since"], "count": r["n"],
        "last": {"at": r["last_at"], "direction": r["last_direction"], "channel": r["last_channel"], "src": r["last_src"],
                 "status": r["last_status"], "subject": r["last_subject"], "preview": preview(r["last_body"] or "")},
        "unsubscribed": r["unsubscribed"], "_in_body": r["in_body"] or "", "_email": r["email"] or "",
    }


def _public(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def all_conversations() -> list[dict]:
    return _rows("brand") + _rows("creator")


def count_to_handle() -> int:
    """Conversations « À traiter » : badge Messages de la Sidebar et tuile de la Vue d'ensemble (/api/stats)."""
    return sum(1 for r in all_conversations() if r["state"] == "to_handle")


def _matches(r: dict, f: dict, skip: str | None = None) -> bool:
    if f["state"] and skip != "state" and r["state"] != f["state"]:
        return False
    if f["channel"] and skip != "channel" and f["channel"] not in r["channels"]:
        return False
    if f["kind"] and skip != "kind" and r["kind"] != f["kind"]:
        return False
    if f["sentiment"] and skip != "sentiment" and (r["sentiment"] or "none") != f["sentiment"]:
        return False
    if f["q"]:
        hay = _fold(" ".join(str(x or "") for x in (r["name"], r["subtitle"], r["_email"], r["last"]["subject"],
                                                       r["last"]["preview"])))
        if not all(w in hay for w in _fold(f["q"]).split()):
            return False
    return True


@router.get("")
def list_conversations(
    state: Optional[str] = Query(None), channel: Optional[str] = Query(None), kind: Optional[Kind] = Query(None),
    sentiment: Optional[str] = Query(None), q: Optional[str] = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    account: Optional[UUID] = Query(None),                 # boîte mail : conversations passées par cette adresse
):
    f = {"state": state if state in STATES else None, "channel": channel if channel in CHANNELS else None,
         "kind": kind, "sentiment": sentiment if sentiment in SENTIMENTS else None, "q": (q or "").strip()}
    rows = all_conversations()
    if account:
        from mail_accounts_lib import conversation_keys
        keep = conversation_keys(account)
        rows = [r for r in rows if (r["kind"], str(r["id"])) in keep]
    found = [r for r in rows if _matches(r, f)]
    found.sort(key=lambda r: r["last"]["at"].timestamp(), reverse=True)
    found.sort(key=lambda r: r["state"] != "to_handle")
    counts = {
        "state": {"all": 0, **{s: 0 for s in STATES}},
        "channel": {c: 0 for c in CHANNELS}, "kind": {"brand": 0, "creator": 0}, "sentiment": {s: 0 for s in SENTIMENTS},
    }
    for r in rows:
        if _matches(r, f, "state"):
            counts["state"]["all"] += 1
            counts["state"][r["state"]] += 1
        if _matches(r, f, "channel"):
            for c in r["channels"]:
                counts["channel"][c] = counts["channel"].get(c, 0) + 1
        if _matches(r, f, "kind"):
            counts["kind"][r["kind"]] += 1
        if _matches(r, f, "sentiment"):
            counts["sentiment"][r["sentiment"] or "none"] += 1
    return {"data": [_public(r) for r in found[offset:offset + limit]], "total": len(found), "counts": counts}


# ── Fil ───────────────────────────────────────────────────────────────────────

def _form_answers(row: dict) -> list[dict]:
    answers, questions = row.get("answers") or {}, row.get("questions") or []
    try:
        from forms_lib import display                     # formatage du module Formulaires, s'il est là
        return [{"label": a["label"], "text": a["text"]} for a in display(questions, answers) if a["type"] != "consent"][:8]
    except Exception:
        out = []
        for q in questions:
            v = answers.get(q.get("id")) if isinstance(q, dict) else None
            if v in (None, "", []) or q.get("type") == "consent":
                continue
            opts = {o.get("value"): o.get("label") for o in q.get("options") or [] if isinstance(o, dict)}
            text = ", ".join(str(opts.get(x, x)) for x in v) if isinstance(v, list) else str(opts.get(v, v))
            out.append({"label": q.get("label") or q.get("id"), "text": text})
        return out[:8]


def thread(kind: str, pid) -> list[dict]:
    col = KINDS[kind]["col"]
    out = []
    for m in fetchall(
            f"""SELECT m.id, m.type, m.direction, m.status, m.subject, m.body, m.sentiment, m.step, m.error, m.handled_at,
                       m.reply_to, m.from_email, m.to_email, m.variant, s.nom AS sequence_nom, m.mail_account_id,
                       COALESCE(m.sent_at, m.created_at) AS at, m.created_at
                FROM messages m LEFT JOIN sequences s ON s.id = m.sequence_id WHERE m.{col} = %s""", [str(pid)]):
        parts = split_body(m["body"])
        out.append({"type": "message", "id": m["id"], "channel": m["type"], "direction": m["direction"],
                    "status": m["status"], "subject": m["subject"], **parts, "sentiment": m["sentiment"],
                    "step": m["step"], "step_label": step_label(m["step"]) if m["sequence_nom"] else None,
                    "sequence": m["sequence_nom"], "error": m["error"], "handled_at": m["handled_at"],
                    "reply_to": m["reply_to"], "variant": m.get("variant"), "at": m["at"], "_order": m["created_at"],
                    "mailbox": _mailbox_of(m)})
    if _exists("activities"):
        for a in fetchall(f"SELECT id, type, body, created_at AS at FROM activities WHERE {col} = %s", [str(pid)]):
            t = NOTE_TYPES.get((a["type"] or "").lower())
            out.append({"type": t or "event", "id": a["id"], "activity": a["type"], "body": a["body"], "at": a["at"],
                        "_order": a["at"]})
    if _exists("form_submissions"):
        for f in fetchall(f"SELECT * FROM form_submissions WHERE {col} = %s", [str(pid)]):
            out.append({"type": "form", "id": f["id"], "title": f.get("form_titre") or "Formulaire", "score": f.get("score"),
                        "hot": f.get("hot"), "source": f.get("source"), "answers": _form_answers(f), "at": f["created_at"],
                        "_order": f["created_at"]})
    if _exists("contract_events") and _exists("contracts"):
        for e in fetchall(
                f"""SELECT e.id, e.type, e.detail, e.created_at AS at, c.titre FROM contract_events e
                    JOIN contracts c ON c.id = e.contract_id WHERE c.{col} = %s AND e.type = ANY(%s)""",
                [str(pid), list(CONTRACT_EVENTS)]):
            out.append({"type": "contract", "id": e["id"], "event": e["type"],
                        "body": f"{CONTRACT_EVENTS[e['type']]} : {e['titre']}", "at": e["at"], "_order": e["at"]})
    out.sort(key=lambda x: (x["at"], x["_order"]))
    for x in out:
        x.pop("_order", None)
    return out


def _reply_target(kind: str, pid) -> dict | None:
    """Message auquel on répond : le dernier email reçu, sinon le dernier email envoyé (même fil)."""
    col = KINDS[kind]["col"]
    return fetchone(
        f"""SELECT id, subject, external_id FROM messages WHERE {col} = %s AND type = 'email'
            AND (direction = 'inbound' OR status IN ('sent', 'queued'))
            ORDER BY (direction = 'inbound') DESC, COALESCE(sent_at, created_at) DESC LIMIT 1""", [str(pid)])


def chat_options(kind: str, pid) -> list[dict]:
    """Fils Unipile (LinkedIn, Instagram, WhatsApp) de ce prospect dont le compte d'envoi est en état OK : on peut y
    répondre directement. Le plus récent d'abord."""
    if not _exists("unipile_accounts"):
        return []
    col = KINDS[kind]["col"]
    rows = fetchall(
        f"""SELECT DISTINCT ON (m.type) m.type, m.chat_id, m.account_id, a.name AS account_name,
                   (a.paused_until IS NOT NULL AND a.paused_until > NOW()) AS paused, COALESCE(m.sent_at, m.created_at) AS at
            FROM messages m JOIN unipile_accounts a ON a.account_id = m.account_id AND a.status = 'OK'
            WHERE m.{col} = %s AND m.chat_id IS NOT NULL AND m.type = ANY(%s)
            ORDER BY m.type, COALESCE(m.sent_at, m.created_at) DESC""", [str(pid), list(CHAT_CHANNELS)])
    rows.sort(key=lambda r: r["at"], reverse=True)
    return [{"channel": r["type"], "label": CHAT_CHANNELS[r["type"]], "chat_id": r["chat_id"], "account_id": r["account_id"],
             "account": r["account_name"], "paused": r["paused"]} for r in rows]


def reply_subject(subject: str | None) -> str:
    s = re.sub(r"^\s*((re|tr|fwd?)\s*:\s*)+", "", subject or "", flags=re.I).strip()
    return f"Re: {s}" if s else "Fitted : suite à notre échange"


def _prospect_email(kind: str, p: dict) -> str | None:
    return (p.get("email_decideur") or p.get("email_contact")) if kind == "brand" else p.get("email")


def _suggestion(kind: str, pid) -> dict:
    col = KINDS[kind]["col"]
    s = fetchone(f"SELECT suggestion, suggestion_status, suggestion_error, suggestion_at FROM conversation_state "
                 f"WHERE {col} = %s", [str(pid)]) or {}
    return {"status": s.get("suggestion_status"), "text": s.get("suggestion"), "error": s.get("suggestion_error"),
            "at": s.get("suggestion_at"), "demo": is_demo()}


@router.get("/{kind}/{pid}")
def conversation(kind: Kind, pid: UUID):
    p = get_prospect(kind, pid)
    rows = _rows(kind, pid)
    col = KINDS[kind]["col"]
    if rows:
        conv = rows[0]
    else:                                                  # fiche sans aucun échange : conversation vide
        conv = {"kind": kind, "id": p["id"], "name": p.get("nom") if kind == "brand" else creator_label(p),
                "subtitle": None, "status": p["status"], "state": "waiting", "snoozed_until": None, "next": None,
                "sequence": None, "has_email": bool(_prospect_email(kind, p)), "channels": [], "sentiment": None,
                "pending": 0, "pending_since": None, "count": 0, "last": None, "unsubscribed": False, "_in_body": ""}
    target = _reply_target(kind, pid)
    to = _prospect_email(kind, p)
    sequences = fetchall(
        f"""SELECT ps.id, ps.status, ps.current_step, ps.next_send_at, ps.last_error, s.nom, s.canal, s.active,
                   jsonb_array_length(s.steps) AS steps
            FROM prospect_sequences ps JOIN sequences s ON s.id = ps.sequence_id
            WHERE ps.{col} = %s ORDER BY (ps.status = 'active') DESC, ps.updated_at DESC""", [str(pid)])
    return {
        "conversation": _public(conv),
        "prospect": p,
        "items": thread(kind, pid),
        "sequences": sequences,
        "tasks": fetchall(f"SELECT id, title, due_date, link FROM tasks WHERE {col} = %s AND done_at IS NULL "
                          "ORDER BY due_date, created_at", [str(pid)]),
        "reply": _reply_block(kind, pid, to, target),
        "suggested_reply": intent(conv["_in_body"], kind, conv["sentiment"]) if conv["state"] != "done" else None,
        "suggestion": _suggestion(kind, pid),
        "ai": ai_status(),
    }


def _mailbox_of(m: dict) -> str | None:
    """Notre adresse concernée par cet email (boîte qui l'a envoyé ou reçu)."""
    if m["type"] != "email":
        return None
    from mail_accounts_lib import account_email
    return account_email(m.get("mail_account_id")) or (m["from_email"] if m["direction"] == "outbound" else m["to_email"])


def _reply_block(kind: str, pid, to: str | None, target: dict | None) -> dict:
    """Canal de réponse : le fil Unipile du dernier message reçu (LinkedIn, Instagram, WhatsApp) si son compte est
    en état OK, sinon l'email. Les autres canaux possibles sont proposés dans « options »."""
    chats = chat_options(kind, pid)
    col = KINDS[kind]["col"]
    last_in = fetchone(f"SELECT type FROM messages WHERE {col} = %s AND direction = 'inbound' "
                       "ORDER BY COALESCE(sent_at, created_at) DESC LIMIT 1", [str(pid)])
    options = chats + ([{"channel": "email", "label": "Email", "to": to}] if to else [])
    preferred = next((o for o in chats if last_in and o["channel"] == last_in["type"]), None)
    channel = preferred["channel"] if preferred else ("email" if to else (chats[0]["channel"] if chats else None))
    from mail_accounts_lib import account_email, reply_account
    return {"channel": channel, "to": to, "reply_to": target["id"] if target else None,
            "from": account_email(reply_account(KINDS[kind]["col"], pid, target["id"] if target else None)),
            "subject": reply_subject(target["subject"] if target else None), "options": options,
            "reason": None if channel else "Pas d'adresse email sur cette fiche : ajoute-la pour pouvoir répondre d'ici."}


# ── Actions ───────────────────────────────────────────────────────────────────

class Reply(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    subject: Optional[str] = Field(None, max_length=200)
    reply_to: Optional[UUID] = None
    channel: Optional[Literal["email", "linkedin", "instagram_dm", "whatsapp"]] = None    # absent : email


@router.post("/{kind}/{pid}/reply", status_code=202)
def reply(kind: Kind, pid: UUID, body: Reply):
    """Réponse dans le même fil (email, ou LinkedIn / Instagram / WhatsApp par Unipile), mise dans la file d'envoi
    (partie dans la minute)."""
    p = get_prospect(kind, pid)
    col = KINDS[kind]["col"]
    channel = body.channel or "email"
    to = _prospect_email(kind, p)
    chat = None
    if channel != "email":
        chat = next((o for o in chat_options(kind, pid) if o["channel"] == channel), None)
        if not chat:
            raise HTTPException(400, f"Pas de fil {CHAT_CHANNELS[channel]} utilisable : le compte d'envoi n'est pas "
                                     "connecté (Réglages → Messageries) ou aucun échange n'a encore eu lieu.")
    elif not to:
        raise HTTPException(400, "Pas d'adresse email sur cette fiche : ajoute-la pour pouvoir répondre.")
    try:
        from routers.suppressions import prospect_exclusion
        ex = prospect_exclusion(kind, p)
    except ImportError:
        ex = None
    if ex:
        raise HTTPException(409, f"Dans la liste d'exclusion ({ex.get('reason_label') or ex.get('reason')} : {ex['value']}) : "
                                 "ce prospect ne doit plus être contacté.")
    if chat:
        row = execute(
            f"INSERT INTO messages (type, direction, status, {col}, body, chat_id, account_id, variant) "
            "VALUES (%s, 'outbound', 'queued', %s, %s, %s, %s, 'message') RETURNING id, status, type",
            [channel, str(pid), body.body.strip(), chat["chat_id"], chat["account_id"]])
        execute(f"UPDATE conversation_state SET snoozed_until = NULL, updated_at = NOW() WHERE {col} = %s", [str(pid)])
        execute(f"UPDATE tasks SET done_at = NOW() WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Répondre %%'", [str(pid)])
        return row
    target = None
    if body.reply_to:
        target = fetchone(f"SELECT id, subject FROM messages WHERE id = %s AND {col} = %s AND type = 'email'",
                          [str(body.reply_to), str(pid)])
        if not target:
            raise HTTPException(404, "Message introuvable dans cette conversation")
    target = target or _reply_target(kind, pid)
    subject = (body.subject or "").strip() or reply_subject(target["subject"] if target else None)
    from mail_accounts_lib import reply_account                 # part de la boîte qui a reçu ou envoyé le fil
    row = execute(
        f"INSERT INTO messages (type, direction, status, {col}, subject, body, to_email, reply_to, mail_account_id) "
        "VALUES ('email', 'outbound', 'queued', %s, %s, %s, %s, %s, %s) RETURNING id, status, subject, reply_to, mail_account_id",
        [str(pid), subject, body.body.strip(), to, target["id"] if target else None,
         reply_account(col, pid, target["id"] if target else None)])
    execute(f"UPDATE conversation_state SET snoozed_until = NULL, updated_at = NOW() WHERE {col} = %s", [str(pid)])
    # la tâche « Répondre à … » / « Répondre aujourd'hui à … » est faite
    execute(f"UPDATE tasks SET done_at = NOW() WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Répondre %%'", [str(pid)])
    return row


class Handled(BaseModel):
    handled: bool = True


@router.post("/{kind}/{pid}/handled")
def mark_handled(kind: Kind, pid: UUID, body: Handled):
    """« Traité » : retire la conversation de « À traiter » sans répondre. handled=false la remet à traiter."""
    get_prospect(kind, pid)
    col = KINDS[kind]["col"]
    if body.handled:
        execute(f"UPDATE messages SET handled_at = NOW() WHERE {col} = %s AND direction = 'inbound' AND handled_at IS NULL",
                [str(pid)])
        rows = _rows(kind, pid)              # un élément daté un peu dans le futur (horloge d'un formulaire) reste traité
        stamps = [datetime.now(timezone.utc)] + ([t for t in (rows[0]["last"]["at"], rows[0]["pending_since"]) if t] if rows else [])
        _set_state(kind, pid, handled_at=max(stamps) + timedelta(seconds=1))
    else:
        execute(f"""UPDATE messages SET handled_at = NULL WHERE id = (
                        SELECT id FROM messages WHERE {col} = %s AND direction = 'inbound'
                        AND COALESCE(sentiment, 'neutral') IN ('positive', 'neutral')
                        ORDER BY created_at DESC LIMIT 1)""", [str(pid)])
        _set_state(kind, pid, handled_at=None, snoozed_until=None)
    return {"ok": True}


class Snooze(BaseModel):
    until: Optional[date] = None           # None : la conversation revient tout de suite


@router.post("/{kind}/{pid}/snooze")
def snooze(kind: Kind, pid: UUID, body: Snooze):
    """Reporter : la conversation disparaît des listes actives jusqu'à cette date (9 h, heure de Paris)."""
    get_prospect(kind, pid)
    if body.until is None:
        _set_state(kind, pid, snoozed_until=None)
        log(kind, pid, "system", "Conversation sortie du report")
        return {"snoozed_until": None}
    today = fetchone("SELECT (NOW() AT TIME ZONE 'Europe/Paris')::date AS d")["d"]
    if body.until <= today:
        raise HTTPException(400, "Choisis une date à partir de demain")
    if body.until > today + timedelta(days=550):
        raise HTTPException(400, "Choisis une date dans les 18 prochains mois")
    until = fetchone("SELECT (%s::date + time '09:00') AT TIME ZONE 'Europe/Paris' AS t", [body.until])["t"]
    _set_state(kind, pid, snoozed_until=until)
    log(kind, pid, "system", f"Conversation reportée jusqu'au {body.until:%d/%m/%Y}")
    return {"snoozed_until": until}


@router.post("/{kind}/{pid}/stop-sequence")
def stop_sequence(kind: Kind, pid: UUID):
    get_prospect(kind, pid)
    col = KINDS[kind]["col"]
    rows = fetchall(f"UPDATE prospect_sequences SET status = 'stopped', last_error = 'Arrêtée depuis la boîte de réception' "
                    f"WHERE {col} = %s AND status = 'active' RETURNING id", [str(pid)])
    if rows:
        log(kind, pid, "sequence", "Relances arrêtées depuis la boîte de réception")
    return {"stopped": len(rows)}


class Lost(BaseModel):
    motif: str = Field(min_length=1, max_length=300)


@router.post("/{kind}/{pid}/lost")
def mark_lost(kind: Kind, pid: UUID, body: Lost):
    """Perdu avec motif : statut, motif de perte, relances arrêtées, conversation terminée."""
    p = get_prospect(kind, pid)
    k = KINDS[kind]
    set_status(kind, pid, p["status"], "lost")
    execute(f"UPDATE {k['table']} SET motif_perte = %s WHERE id = %s", [body.motif.strip(), str(pid)])
    execute(f"UPDATE prospect_sequences SET status = 'stopped' WHERE {k['col']} = %s AND status = 'active'", [str(pid)])
    execute(f"UPDATE messages SET handled_at = NOW() WHERE {k['col']} = %s AND direction = 'inbound' AND handled_at IS NULL",
            [str(pid)])
    log(kind, pid, "status", f"Marqué perdu : {body.motif.strip()}")
    return {"ok": True}


# ── Suggestion de réponse (IA gratuite, via le robot) ─────────────────────────

DEMO_SUGGESTIONS = {
    ("brand", "tarifs"): "Bonjour {prenom},\n\nMerci pour votre question. Le budget dépend surtout du nombre de créateurs et des contenus attendus : nous établissons un devis clair, sans engagement, après un court échange sur vos objectifs pour {marque}.\n\nSeriez-vous disponible mardi ou jeudi pour en parler 15 minutes ?",
    ("brand", "plus_tard"): "Bonjour {prenom},\n\nMerci pour votre retour, c'est bien noté. Je reviendrai vers vous au moment indiqué, avec quelques profils adaptés à {marque}.\n\nD'ici là, n'hésitez pas à me répondre directement si le sujet revient plus tôt.",
    ("brand", "fonctionnement"): "Bonjour {prenom},\n\nBien sûr. Vous nous décrivez votre besoin, nous vous proposons trois à cinq créateurs vérifiés dont l'audience ressemble à vos clients, vous choisissez, et nous encadrons chaque collaboration par un contrat écrit jusqu'à la publication.\n\nVoulez-vous que je vous envoie une première sélection pour {marque} ?",
    ("brand", "profils"): "Bonjour {prenom},\n\nAvec plaisir. Je vous prépare une sélection de trois profils qui correspondent à l'univers de {marque} et vous l'envoie d'ici demain.\n\nY a-t-il un produit ou une période que vous souhaitez mettre en avant en priorité ?",
    ("brand", "creneau"): "Bonjour {prenom},\n\nMerci pour votre retour, ravi que le sujet vous intéresse. Je vous propose un échange de 15 minutes pour comprendre vos besoins et vous montrer quelques profils adaptés à {marque}.\n\nMardi à 11 h ou jeudi à 14 h, cela vous conviendrait ?",
    ("creator", "tarifs"): "Salut {prenom},\n\nBonne question ! La rémunération dépend de la marque et des contenus demandés : elle est toujours fixée dans le contrat avant de commencer, et tu restes libre d'accepter ou non.\n\nJe t'envoie le lien pour créer ton profil ?",
    ("creator", "plus_tard"): "Salut {prenom},\n\nAucun souci, c'est noté ! Je reviendrai vers toi plus tard. Si tu veux t'inscrire avant, réponds simplement à ce message.",
    ("creator", "fonctionnement"): "Salut {prenom},\n\nC'est simple : tu crées ton profil gratuitement, on te propose des collaborations avec des marques qui collent à ton contenu, et tu choisis celles que tu acceptes. Chaque collab est encadrée par un contrat écrit.\n\nJe t'envoie le lien ?",
    ("creator", "inscription"): "Salut {prenom},\n\nSuper, ravi que ça te plaise ! Je t'envoie le lien pour créer ton profil, ça prend quelques minutes. Dis-moi si tu as la moindre question.",
}


def demo_suggestion(kind: str, p: dict, key: str | None) -> str:
    key = key or ("inscription" if kind == "creator" else "creneau")
    text = DEMO_SUGGESTIONS.get((kind, key)) or DEMO_SUGGESTIONS[(kind, "inscription" if kind == "creator" else "creneau")]
    if kind == "brand":
        prenom, marque = p.get("prenom_decideur") or "", p.get("nom") or "votre marque"
    else:
        first = ((p.get("nom") or "").split() or [""])[0]
        prenom, marque = (first if first.isalpha() else ""), ""
    return text.replace(" {prenom},", f" {prenom}," if prenom else ",").replace("{marque}", marque)


@router.post("/{kind}/{pid}/suggest", status_code=202)
def suggest(kind: Kind, pid: UUID):
    """Demande un brouillon de réponse à l'IA gratuite. Le robot le rédige dans les secondes qui suivent
    (job « suggest_replies ») ; GET …/suggestion pour le récupérer. En démo : suggestion fictive immédiate."""
    p = get_prospect(kind, pid)
    if is_demo():
        rows = _rows(kind, pid)
        conv = rows[0] if rows else {"_in_body": "", "sentiment": None}
        text = demo_suggestion(kind, p, intent(conv["_in_body"], kind, conv["sentiment"]))
        _set_state(kind, pid, suggestion=text, suggestion_status="done", suggestion_error=None,
                   suggestion_at=datetime.now(timezone.utc))
        return _suggestion(kind, pid)
    ai = ai_status()
    if not ai["available"]:
        raise HTTPException(409, ai["reason"])
    _set_state(kind, pid, suggestion=None, suggestion_status="pending", suggestion_error=None)
    if not fetchone("SELECT 1 FROM job_requests WHERE job = 'suggest_replies' AND status = 'pending'"):
        execute("INSERT INTO job_requests (job) VALUES ('suggest_replies')")
    return _suggestion(kind, pid)


@router.get("/{kind}/{pid}/suggestion")
def get_suggestion(kind: Kind, pid: UUID):
    get_prospect(kind, pid)
    return _suggestion(kind, pid)

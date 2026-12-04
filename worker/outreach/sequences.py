"""Séquences : inscription automatique des prospects qualifiés, envois et relances."""
import logging
import random
import time
from datetime import datetime, timedelta, timezone

from config import DEFAULT_DAILY_EMAILS, MAX_DMS_PER_DAY
from database import execute, fetchall, fetchone, log_activity, save_message
from domains import DOMAINS
from outreach.mailer import MailError, compose, get_mailer, load_config
from textutils import render

logger = logging.getLogger(__name__)

CLOSED = ("replied", "meeting", "signed", "registered", "lost")
OPT_OUT = "Si vous ne souhaitez plus recevoir nos messages, répondez simplement STOP."


def prospect_email(kind: str, p: dict) -> str | None:
    return (p.get("email_decideur") or p.get("email_contact")) if kind == "brand" else p.get("email")


def accroche(kind: str, p: dict, label: str) -> str:
    """Phrase d'ouverture propre à chaque prospect, tirée de sa fiche (sans point final)."""
    if kind == "brand":
        nom = p.get("nom") or "votre marque"
        if p.get("a_pub_meta"):
            return f"J'ai vu que {nom} fait déjà de la publicité sur Instagram et Facebook"
        if p.get("est_ecommerce") and p.get("domaine"):
            return f"J'ai découvert votre boutique en ligne {p['domaine']}"
        if p.get("instagram_handle"):
            return f"Je suis tombé sur votre compte Instagram @{p['instagram_handle']}"
        return f"J'ai découvert {nom}" + (f" à {p['ville']}" if p.get("ville") else "")
    partners = p.get("marques_partenaires") or []
    if partners:
        return f"J'ai vu ta collaboration avec @{partners[0]}"
    if float(p.get("engagement_rate") or 0) >= 3:
        return "J'ai remarqué que ta communauté est vraiment engagée"
    return f"J'ai découvert ton contenu {label.lower()} sur Instagram".replace("  ", " ")


def variables(kind: str, p: dict) -> dict:
    domaine = p.get("secteur") if kind == "brand" else p.get("niche")
    label = (DOMAINS.get(domaine) or {}).get("label", domaine or "")
    hook = p.get("accroche_ia") or accroche(kind, p, label)
    if kind == "brand":
        return {"prenom": p.get("prenom_decideur"), "nom": p.get("nom_decideur"), "marque": p.get("nom"),
                "domaine": label.lower(), "ville": p.get("ville"), "site": p.get("domaine"), "accroche": hook,
                "handle": f"@{p['instagram_handle']}" if p.get("instagram_handle") else ""}
    first = ((p.get("nom") or "").split() or [""])[0]
    prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    return {"prenom": prenom, "nom": p.get("nom"), "marque": "", "domaine": label.lower(), "accroche": hook,
            "ville": p.get("ville"), "site": p.get("website"), "handle": f"@{p['instagram_handle']}",
            "abonnes": f"{p['followers']:,}".replace(",", " ") if p.get("followers") else ""}


def with_footer(body: str, cfg: dict, opt_out: bool) -> str:
    parts = [body.strip()]
    if cfg.get("signature"):
        parts.append(cfg["signature"].strip())
    if opt_out:
        parts.append(OPT_OUT)
    return "\n\n".join(parts)


def sent_today(type_: str) -> int:
    return fetchone(
        "SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND type = %s AND status = 'sent' "
        "AND sent_at >= date_trunc('day', NOW() AT TIME ZONE 'Europe/Paris') AT TIME ZONE 'Europe/Paris'",
        [type_])["n"]


# ── Inscription automatique ───────────────────────────────────────────────────

def auto_enroll() -> int:
    total = 0
    for seq in fetchall("SELECT * FROM sequences WHERE active AND auto_enroll"):
        brand = seq["target_type"] == "brand"
        table, col, dom = ("brands", "brand_id", "secteur") if brand else ("creators", "creator_id", "niche")
        if seq["canal"] == "email":
            channel = "COALESCE(p.email_decideur, p.email_contact) IS NOT NULL" if brand else "p.email IS NOT NULL"
        else:
            channel = "p.instagram_pk IS NOT NULL"
        cond, params = "", [seq["id"], seq["auto_score_min"]]
        if seq.get("auto_domaine"):
            cond, params = f"AND p.{dom} = %s", params + [seq["auto_domaine"]]
        with_new = execute(
            f"WITH added AS (INSERT INTO prospect_sequences (sequence_id, {col}, next_send_at) "
            f"SELECT %s, p.id, NOW() FROM {table} p WHERE p.status = 'qualified' AND p.score >= %s AND {channel} {cond} "
            f"AND NOT EXISTS (SELECT 1 FROM prospect_sequences x WHERE x.{col} = p.id) "
            f"ORDER BY p.score DESC LIMIT 200 ON CONFLICT DO NOTHING RETURNING 1) SELECT COUNT(*) AS n FROM added",
            params)
        total += with_new["n"]
    if total:
        logger.info(f"Inscription automatique : {total} prospect(s)")
    return total


# ── Envois ────────────────────────────────────────────────────────────────────

def _fail(ps: dict, error: str, final: bool = False):
    attempts = ps["attempts"] + 1
    if final or attempts >= 3:
        execute("UPDATE prospect_sequences SET status = 'failed', attempts = %s, last_error = %s WHERE id = %s",
                [attempts, error[:300], ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET attempts = %s, last_error = %s, next_send_at = NOW() + interval '1 day' "
                "WHERE id = %s", [attempts, error[:300], ps["id"]])


def _advance(ps: dict, steps: list, idx: int):
    nxt = idx + 1
    if nxt < len(steps):
        delay = max(1, int(steps[nxt].get("delay_days") or 3))
        execute("UPDATE prospect_sequences SET current_step = %s, attempts = 0, last_error = NULL, next_send_at = %s "
                "WHERE id = %s", [nxt, datetime.now(timezone.utc) + timedelta(days=delay), ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET status = 'completed', current_step = %s WHERE id = %s", [nxt, ps["id"]])


def _mark_contacted(kind: str, p: dict):
    table = "brands" if kind == "brand" else "creators"
    execute(f"UPDATE {table} SET status = 'contacted' WHERE id = %s AND status IN ('discovered', 'qualified')", [p["id"]])


def send_step_email(mailer, cfg: dict, ps: dict, kind: str, p: dict, step: dict, idx: int) -> None:
    to = prospect_email(kind, p)
    if not to:
        raise MailError("Pas d'adresse email")
    col = "brand_id" if kind == "brand" else "creator_id"
    v = variables(kind, p)
    previous = fetchone(
        f"SELECT external_id, thread_ref, subject FROM messages WHERE {col} = %s AND sequence_id = %s "
        "AND direction = 'outbound' AND status = 'sent' ORDER BY created_at DESC LIMIT 1", [p["id"], ps["sequence_id"]])
    subject = render(step.get("subject") or "", v)
    if not subject:
        base = (previous or {}).get("subject") or "Fitted"
        subject = base if base.lower().startswith("re:") else f"Re: {base}"
    body = with_footer(render(step.get("body", ""), v), cfg, opt_out=True)
    to_name = " ".join(x for x in (v.get("prenom"), v.get("nom") if kind == "brand" else None) if x) or p.get("nom") or ""
    msg = compose(cfg, to, to_name, subject, body, reply_to_id=(previous or {}).get("external_id"))
    result = mailer.send(msg, thread_ref=(previous or {}).get("thread_ref") if cfg["mode"] == "google" else None)
    save_message({"type": "email", "direction": "outbound", "status": "sent", col: p["id"],
                  "sequence_id": ps["sequence_id"], "step": idx + 1, "subject": subject, "body": body,
                  "to_email": to, "from_email": cfg["email"], "external_id": result["external_id"],
                  "thread_ref": (previous or {}).get("thread_ref") or result["thread_ref"],
                  "sent_at": datetime.now(timezone.utc)})


def pending(canal: str, limit: int) -> list[dict]:
    return fetchall(
        """SELECT ps.*, row_to_json(s) AS seq, row_to_json(b) AS brand, row_to_json(c) AS creator
           FROM prospect_sequences ps
           JOIN sequences s ON s.id = ps.sequence_id AND s.active AND s.canal = %s
           LEFT JOIN brands b ON b.id = ps.brand_id LEFT JOIN creators c ON c.id = ps.creator_id
           WHERE ps.status = 'active' AND ps.next_send_at <= NOW()
           ORDER BY ps.next_send_at LIMIT %s""", [canal, limit])


def process_sequences(max_emails: int = 6, max_dms: int = 2, pause=(20, 45), mailer=None, cfg=None, dm_sender=None) -> dict:
    sent = {"email": 0, "instagram_dm": 0}
    cfg = cfg or load_config()

    # Emails
    if cfg:
        room = min(max_emails, int(cfg.get("daily_limit") or DEFAULT_DAILY_EMAILS) - sent_today("email"))
        rows = pending("email", room) if room > 0 else []
        for i, ps in enumerate(rows):
            kind, p = ("brand", ps["brand"]) if ps["brand"] else ("creator", ps["creator"])
            steps, idx = ps["seq"]["steps"], ps["current_step"]
            if p["status"] in CLOSED or idx >= len(steps):
                execute("UPDATE prospect_sequences SET status = %s WHERE id = %s",
                        ["completed" if idx >= len(steps) else "stopped", ps["id"]])
                continue
            try:
                mailer = mailer or get_mailer(cfg)
                send_step_email(mailer, cfg, ps, kind, p, steps[idx], idx)
            except MailError as e:
                if "Pas d'adresse" in str(e):
                    _fail(ps, str(e), final=True)
                elif "destinataire" in str(e):
                    _fail(ps, str(e))
                else:                           # panne côté boîte mail : le prospect n'y est pour rien
                    execute("UPDATE prospect_sequences SET last_error = %s WHERE id = %s", [str(e)[:300], ps["id"]])
                    logger.error(f"Envoi interrompu : {e}")
                    break
                continue
            sent["email"] += 1
            _advance(ps, steps, idx)
            _mark_contacted(kind, p)
            if i < len(rows) - 1:
                time.sleep(random.uniform(*pause))

    # DMs Instagram (créateurs uniquement)
    room = min(max_dms, MAX_DMS_PER_DAY - sent_today("instagram_dm"))
    for ps in (pending("instagram_dm", room) if room > 0 else []):
        p = ps["creator"]
        steps, idx = ps["seq"]["steps"], ps["current_step"]
        if not p or p["status"] in CLOSED or idx >= len(steps):
            execute("UPDATE prospect_sequences SET status = 'stopped' WHERE id = %s", [ps["id"]])
            continue
        if not p.get("instagram_pk"):
            _fail(ps, "Identifiant Instagram inconnu", final=True)
            continue
        text = render(steps[idx].get("body", ""), variables("creator", p))
        try:
            if dm_sender is None:
                from outreach.instagram_dm import send_dm
                dm_sender = send_dm
            thread_id = dm_sender(p["instagram_pk"], text)
        except Exception as e:
            _fail(ps, f"Instagram : {e}")
            logger.error(f"DM @{p['instagram_handle']} : {e}")
            break
        save_message({"type": "instagram_dm", "direction": "outbound", "status": "sent", "creator_id": p["id"],
                      "sequence_id": ps["sequence_id"], "step": idx + 1, "body": text,
                      "external_id": thread_id, "sent_at": datetime.now(timezone.utc)})
        sent["instagram_dm"] += 1
        _advance(ps, steps, idx)
        _mark_contacted("creator", p)
    if sent["email"] or sent["instagram_dm"]:
        logger.info(f"Séquences : {sent['email']} email(s), {sent['instagram_dm']} DM")
    return sent


# ── Emails écrits à la main depuis une fiche ──────────────────────────────────

def send_queued(mailer=None, cfg=None) -> int:
    rows = fetchall("SELECT * FROM messages WHERE status = 'queued' AND direction = 'outbound' AND type = 'email' "
                    "ORDER BY created_at LIMIT 10")
    if not rows:
        return 0
    cfg = cfg or load_config()
    done = 0
    for m in rows:
        kind, col = ("brand", "brand_id") if m.get("brand_id") else ("creator", "creator_id")
        try:
            if not cfg:
                raise MailError("Aucune boîte mail connectée (Réglages → Email)")
            mailer = mailer or get_mailer(cfg)
            last = fetchone(
                f"SELECT external_id, thread_ref FROM messages WHERE {col} = %s AND id <> %s AND external_id IS NOT NULL "
                "AND type = 'email' AND status IN ('sent', 'received') ORDER BY created_at DESC LIMIT 1", [m[col], m["id"]])
            msg = compose(cfg, m["to_email"], "", m["subject"] or "Fitted", with_footer(m["body"], cfg, opt_out=False),
                          reply_to_id=(last or {}).get("external_id"))
            result = mailer.send(msg, thread_ref=(last or {}).get("thread_ref") if cfg["mode"] == "google" else None)
            execute("UPDATE messages SET status = 'sent', external_id = %s, thread_ref = %s, from_email = %s, "
                    "sent_at = NOW(), error = NULL WHERE id = %s",
                    [result["external_id"], (last or {}).get("thread_ref") or result["thread_ref"], cfg["email"], m["id"]])
            _mark_contacted(kind, {"id": m[col]})
            done += 1
        except MailError as e:
            execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s", [str(e)[:300], m["id"]])
            log_activity(kind, m[col], "system", f"Email non envoyé : {e}")
    return done

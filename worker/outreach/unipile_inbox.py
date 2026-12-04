"""Réception Unipile : messages LinkedIn / Instagram / WhatsApp, invitations acceptées, état des comptes.

Le webhook (api/routers/unipile.py) enregistre chaque événement tel quel dans unipile_events (clé unique : un même
message reçu deux fois n'est traité qu'une fois) et répond tout de suite. Ce module les traite toutes les 15 s,
avec le même traitement qu'une réponse email : sentiment, arrêt de la séquence, relances adaptées, « À traiter ».

Un message n'est rattaché qu'à un prospect connu (fil déjà ouvert, profil LinkedIn, pseudo Instagram, numéro
WhatsApp) ; sinon il est ignoré : aucun prospect n'est créé. Les messages envoyés par le compte lui-même sont ignorés.

Repli si le webhook ne passe pas : interrogation régulière de GET /messages (dédoublonnée par la même clé), état des
comptes, et première page des relations LinkedIn quelques fois par jour à des heures tirées au hasard.
"""
import json
import logging
import random
import re
from datetime import datetime, timedelta, timezone

import database as db
import unipile as up
from database import creator_label, execute, fetchall, fetchone, get_setting, log_activity, save_message, set_setting
from outreach import unipile_send as us

logger = logging.getLogger(__name__)
import errorlog  # noqa: E402
from errorlog import ctx  # noqa: E402  (contexte du journal d'erreurs)
LABEL = {"linkedin": "LinkedIn", "instagram_dm": "DM Instagram", "whatsapp": "WhatsApp"}
POLL_MARGIN = timedelta(minutes=15)       # on relit un peu avant le dernier passage : rien ne passe entre deux
RELATIONS_EVERY = (3 * 3600, 7 * 3600)    # relations LinkedIn : 3 à 7 h entre deux lectures (heures au hasard)


# ── File d'événements ─────────────────────────────────────────────────────────

def store_event(ev: dict | None, payload: dict | None = None) -> bool:
    """Enregistre un événement normalisé (unipile.parse_webhook / parse_message). False s'il est déjà connu."""
    if not ev or not ev.get("key"):
        return False
    row = execute("INSERT INTO unipile_events (event_key, kind, payload) VALUES (%s, %s, %s) "
                  "ON CONFLICT (event_key) DO NOTHING RETURNING id",
                  [ev["key"][:300], ev["kind"], json.dumps({**ev, "raw": payload} if payload else ev, default=str)])
    return bool(row)


def process_events(limit: int = 50) -> int:
    """Traite les événements en attente (webhook ou interrogation). Renvoie le nombre de messages rattachés."""
    done = 0
    for row in fetchall("SELECT id FROM unipile_events WHERE status = 'pending' ORDER BY created_at LIMIT %s", [limit]):
        ev = execute("UPDATE unipile_events SET status = 'working' WHERE id = %s AND status = 'pending' RETURNING *",
                     [row["id"]])
        if not ev:
            continue                                   # pris par un autre passage
        payload = ev["payload"] if isinstance(ev["payload"], dict) else json.loads(ev["payload"])
        try:
            with errorlog.scope(unipile_event=ev["id"], event_kind=ev.get("kind")):
                status, why = handle(payload)
        except Exception as e:
            logger.exception(f"Événement Unipile {ev['event_key']} non traité",
                             extra=ctx(unipile_event=ev["id"], event_kind=ev.get("kind")))
            execute("UPDATE unipile_events SET status = 'failed', error = %s, processed_at = NOW() WHERE id = %s",
                    [str(e)[:300], ev["id"]])
            continue
        execute("UPDATE unipile_events SET status = %s, error = %s, processed_at = NOW() WHERE id = %s",
                [status, why, ev["id"]])
        done += status == "done" and ev["kind"] == "message"
    # un événement resté « en cours » (worker arrêté au milieu) repart au passage suivant
    execute("UPDATE unipile_events SET status = 'pending' WHERE status = 'working' AND created_at < NOW() - interval '10 minutes'")
    return done


def handle(ev: dict) -> tuple[str, str | None]:
    kind = ev.get("kind")
    if kind == "message":
        return handle_message(ev)
    if kind == "relation":
        return handle_relation(ev)
    if kind == "account_status":
        return handle_account_status(ev)
    return "ignored", "Événement inconnu"


# ── Rattachement à un prospect ────────────────────────────────────────────────

def _by_chat(chat_id: str | None) -> tuple[str, dict] | None:
    if not chat_id:
        return None
    m = fetchone("SELECT brand_id, creator_id FROM messages WHERE chat_id = %s AND (brand_id IS NOT NULL OR creator_id IS NOT NULL) "
                 "ORDER BY created_at DESC LIMIT 1", [chat_id])
    return _load(m) if m else None


def _load(row: dict) -> tuple[str, dict] | None:
    if row.get("brand_id"):
        p = fetchone("SELECT * FROM brands WHERE id = %s", [row["brand_id"]])
        return ("brand", p) if p else None
    if row.get("creator_id"):
        p = fetchone("SELECT * FROM creators WHERE id = %s", [row["creator_id"]])
        return ("creator", p) if p else None
    return None


def _by_linkedin(provider_id: str | None, url: str | None) -> tuple[str, dict] | None:
    ident = up.public_identifier(url)
    if provider_id:
        for sql in ("SELECT brand_id, creator_id FROM contacts WHERE linkedin_id = %s LIMIT 1",
                    "SELECT brand_id, creator_id FROM linkedin_invites WHERE provider_id = %s ORDER BY invited_at DESC LIMIT 1"):
            row = fetchone(sql, [provider_id])
            if row:
                return _load(row)
    if ident:
        row = fetchone("SELECT brand_id, creator_id FROM linkedin_invites WHERE lower(public_identifier) = %s "
                       "ORDER BY invited_at DESC LIMIT 1", [ident])
        if row:
            return _load(row)
        like = f"%linkedin.com/in/{ident}%"
        row = fetchone("SELECT brand_id, creator_id FROM contacts WHERE lower(linkedin) LIKE %s LIMIT 1", [like])
        if row:
            return _load(row)
        row = fetchone("SELECT id AS brand_id, NULL AS creator_id FROM brands WHERE lower(linkedin_url) LIKE %s LIMIT 1", [like])
        if row:
            return _load(row)
    return None


def _by_instagram(provider_id: str | None, url: str | None, name: str | None) -> tuple[str, dict] | None:
    if provider_id:
        c = fetchone("SELECT * FROM creators WHERE instagram_msg_id = %s OR instagram_pk = %s LIMIT 1", [provider_id, provider_id])
        if c:
            return "creator", c
    for handle in (up.instagram_handle(url), (name or "").strip().lstrip("@").lower() or None):
        if handle and re.fullmatch(r"[a-z0-9_.]{1,30}", handle):
            c = fetchone("SELECT * FROM creators WHERE lower(instagram_handle) = %s LIMIT 1", [handle])
            if c:
                if provider_id and not c.get("instagram_msg_id"):
                    execute("UPDATE creators SET instagram_msg_id = %s WHERE id = %s", [provider_id, c["id"]])
                return "creator", c
            b = fetchone("SELECT * FROM brands WHERE lower(instagram_handle) = %s LIMIT 1", [handle])
            if b:
                return "brand", b
    return None


def _phone_forms(e164: str) -> list[str]:
    digits = re.sub(r"\D", "", e164)
    forms = [digits]
    if digits.startswith("33") and len(digits) == 11:
        forms.append("0" + digits[2:])               # 06 12 34 56 78
    return forms


def _by_whatsapp(provider_id: str | None) -> tuple[str, dict] | None:
    number = up.wa_number(provider_id)
    if not number:
        return None
    forms = _phone_forms(number)
    norm = "regexp_replace(COALESCE({c}, ''), '\\D', '', 'g') = ANY(%s)"
    cond = f"({norm.format(c='whatsapp')} OR {norm.format(c='telephone')})"
    row = fetchone(f"SELECT brand_id, creator_id FROM contacts WHERE {cond} ORDER BY principal DESC LIMIT 1", [forms, forms])
    if row:
        return _load(row)
    for table, kind in (("brands", "brand"), ("creators", "creator")):
        p = fetchone(f"SELECT * FROM {table} WHERE {cond} LIMIT 1", [forms, forms])
        if p:
            return kind, p
    return None


def find_prospect(ev: dict, provider: str) -> tuple[str, dict] | None:
    found = _by_chat(ev.get("chat_id"))
    if found:
        return found
    if provider == "LINKEDIN":
        return _by_linkedin(ev.get("sender_id"), ev.get("sender_url"))
    if provider == "INSTAGRAM":
        return _by_instagram(ev.get("sender_id"), ev.get("sender_url"), ev.get("sender_name"))
    if provider == "WHATSAPP":
        return _by_whatsapp(ev.get("sender_id"))
    return None


# ── Messages ──────────────────────────────────────────────────────────────────

def _account(ev: dict) -> dict | None:
    if ev.get("account_id"):
        acc = fetchone("SELECT * FROM unipile_accounts WHERE account_id = %s", [ev["account_id"]])
        if acc:
            return acc
    return None


def _own_message(ev: dict, acc: dict, channel: str) -> tuple[str, str | None]:
    """Message envoyé par le compte lui-même. Jamais traité comme une réponse. Deux cas utiles :
    - LinkedIn, nouveau fil dont le texte est la note d'une invitation : l'invitation a été acceptée ;
    - message écrit depuis l'application, dans un fil connu : ajouté à la conversation (sortant)."""
    text = (ev.get("text") or "").strip()
    if channel == "linkedin" and ev.get("chat_id") and text:
        inv = fetchone("SELECT * FROM linkedin_invites WHERE account_id = %s AND status IN ('pending', 'accepted') "
                       "AND note IS NOT NULL AND btrim(note) = %s ORDER BY invited_at DESC LIMIT 1", [acc["account_id"], text])
        if inv:
            _accepted(inv)
            execute("UPDATE messages SET chat_id = %s WHERE variant = 'invitation' AND account_id = %s AND chat_id IS NULL "
                    "AND (brand_id = %s OR creator_id = %s)", [ev["chat_id"], acc["account_id"], inv["brand_id"], inv["creator_id"]])
            return "done", "Invitation acceptée (note retrouvée dans un nouveau fil)"
    if fetchone("SELECT 1 FROM messages WHERE external_id = %s", [ev.get("message_id")]):
        return "ignored", "Envoyé par le CRM"
    found = _by_chat(ev.get("chat_id"))
    if found and text:
        kind, p = found
        col = "brand_id" if kind == "brand" else "creator_id"
        save_message({"type": channel, "direction": "outbound", "status": "sent", col: p["id"], "body": text,
                      "external_id": ev.get("message_id"), "chat_id": ev.get("chat_id"), "account_id": acc["account_id"],
                      "variant": "message", "sent_at": datetime.now(timezone.utc)})
        return "done", "Message envoyé depuis l'application, ajouté à la conversation"
    return "ignored", "Message envoyé par le compte lui-même"


def handle_message(ev: dict) -> tuple[str, str | None]:
    from outreach.replies import analyse, apply_reply
    acc = _account(ev)
    if not acc:
        return "ignored", "Compte inconnu"
    channel = up.CHANNEL_OF.get(acc["provider"])
    if not channel:
        return "ignored", "Réseau non pris en charge"
    own = ev.get("is_sender") or (acc.get("own_id") and ev.get("sender_id") and str(acc["own_id"]) == str(ev["sender_id"]))
    if own:
        return _own_message(ev, acc, channel)
    if fetchone("SELECT 1 FROM messages WHERE direction = 'inbound' AND external_id = %s", [ev.get("message_id")]):
        return "ignored", "Déjà enregistré"
    found = find_prospect(ev, acc["provider"])
    if not found:
        return "ignored", "Expéditeur inconnu : aucun prospect créé"
    kind, p = found
    col = "brand_id" if kind == "brand" else "creator_id"
    text = (ev.get("text") or "").strip()
    info = analyse(text) if text else {"sentiment": "neutral", "optout": False}
    sentiment = info["sentiment"]
    original = fetchone(f"SELECT * FROM messages WHERE {col} = %s AND direction = 'outbound' AND status = 'sent' "
                        "ORDER BY (type = %s) DESC, created_at DESC LIMIT 1", [p["id"], channel])
    save_message({"type": channel, "direction": "inbound", "status": "received", col: p["id"],
                  "sequence_id": (original or {}).get("sequence_id"), "body": text or "(pièce jointe ou message vide)",
                  "external_id": ev.get("message_id"), "chat_id": ev.get("chat_id"), "account_id": acc["account_id"],
                  "variant": "message", "sentiment": sentiment, "sent_at": datetime.now(timezone.utc)})
    if channel == "linkedin":                          # il nous écrit : la relation existe
        inv = fetchone(f"SELECT * FROM linkedin_invites WHERE {col} = %s AND status = 'pending' ORDER BY invited_at DESC LIMIT 1",
                       [p["id"]])
        if inv:
            _accepted(inv, quiet=True)
        if ev.get("sender_id"):
            execute(f"UPDATE contacts SET linkedin_id = %s WHERE {col} = %s AND principal AND linkedin_id IS NULL "
                    "AND linkedin IS NOT NULL", [ev["sender_id"], p["id"]])
    name = ev.get("sender_name") or (p.get("nom") if kind == "brand" else creator_label(p))
    label = f"{name} ({LABEL[channel]})"
    if not original:
        log_activity(kind, p["id"], "system", f"Premier message reçu par {LABEL[channel]} sans prise de contact de notre part")
    if sentiment != "auto" or original:
        apply_reply(original or {col: p["id"], "to_email": None}, sentiment, label, info=info)
    if info.get("optout"):                             # STOP : le profil ou le numéro rejoint la liste d'exclusion
        db.suppress_prospect(kind, p, info.get("reason") or "stop", whole=False,
                             linkedin=[ev.get("sender_url") or _sender_ident(ev, p, kind)] if channel == "linkedin" else (),
                             whatsapp=[up.wa_number(ev.get("sender_id"))] if channel == "whatsapp" else ())
    return "done", None


def _sender_ident(ev: dict, p: dict, kind: str) -> str | None:
    col = "brand_id" if kind == "brand" else "creator_id"
    row = fetchone(f"SELECT public_identifier FROM linkedin_invites WHERE {col} = %s AND public_identifier IS NOT NULL "
                   "ORDER BY invited_at DESC LIMIT 1", [p["id"]])
    if row:
        return row["public_identifier"]
    c = fetchone(f"SELECT linkedin FROM contacts WHERE {col} = %s AND linkedin IS NOT NULL ORDER BY principal DESC LIMIT 1", [p["id"]])
    return c["linkedin"] if c else None


# ── Invitations LinkedIn ──────────────────────────────────────────────────────

def _accepted(inv: dict, quiet: bool = False):
    if inv["status"] == "accepted":
        return
    execute("UPDATE linkedin_invites SET status = 'accepted', accepted_at = NOW() WHERE id = %s", [inv["id"]])
    kind, col = ("brand", "brand_id") if inv.get("brand_id") else ("creator", "creator_id")
    pid = inv[col]
    if not quiet:
        log_activity(kind, pid, "sequence", "Invitation LinkedIn acceptée : le message LinkedIn suivant peut partir")
    # l'étape qui attendait l'acceptation repart bientôt (dans les heures ouvrées), sans attendre la prochaine vérification
    execute(f"UPDATE prospect_sequences SET next_send_at = NOW() + %s * interval '1 minute' "
            f"WHERE {col} = %s AND status = 'active' AND last_error LIKE 'En attente de l''acceptation%%'",
            [random.randint(5, 45), pid])


def handle_relation(ev: dict) -> tuple[str, str | None]:
    inv = None
    if ev.get("provider_id"):
        inv = fetchone("SELECT * FROM linkedin_invites WHERE provider_id = %s AND status = 'pending' "
                       "AND (%s::text IS NULL OR account_id = %s) ORDER BY invited_at DESC LIMIT 1",
                       [ev["provider_id"], ev.get("account_id"), ev.get("account_id")])
    if not inv and ev.get("public_identifier"):
        inv = fetchone("SELECT * FROM linkedin_invites WHERE lower(public_identifier) = lower(%s) AND status = 'pending' "
                       "ORDER BY invited_at DESC LIMIT 1", [ev["public_identifier"]])
    if not inv:
        return "ignored", "Nouvelle relation sans invitation du CRM"
    _accepted(inv)
    return "done", None


# ── État des comptes ──────────────────────────────────────────────────────────

def refresh_account(cl, account_id: str) -> dict | None:
    try:
        info = up.account_info(cl.get_account(account_id))
    except up.UnipileError as e:
        logger.warning(f"Compte Unipile {account_id} : {e}", extra=ctx(unipile_account=account_id))
        return None
    row = us.upsert_account(info)
    if row:
        us.set_status(account_id, info["status"])
    return row


def handle_account_status(ev: dict) -> tuple[str, str | None]:
    account_id, status = ev.get("account_id"), (ev.get("status") or "").upper()
    if not account_id:
        return "ignored", "Compte absent"
    known = fetchone("SELECT * FROM unipile_accounts WHERE account_id = %s", [account_id])
    if status in ("CREATION_SUCCESS", "RECONNECTED") or not known:
        cl = us.client()
        if cl is not None:
            try:
                row = refresh_account(cl, account_id)
            finally:
                cl.close()
            if row:
                if status == "CREATION_SUCCESS":
                    logger.info(f"Compte {up.PROVIDER_LABEL.get(row['provider'], '')} connecté par Unipile")
                return "done", None
        if not known:
            return "ignored", "Compte inconnu (Unipile non configuré ou injoignable)"
    if status == "DELETED":
        execute("UPDATE unipile_accounts SET status = 'DELETED', updated_at = NOW() WHERE account_id = %s", [account_id])
        return "done", None
    us.set_status(account_id, status)
    return "done", None


# ── Interrogation de secours ──────────────────────────────────────────────────

def sync_accounts(cl) -> int:
    """GET /accounts → table unipile_accounts (état, pause si un compte est à reconnecter)."""
    seen = set()
    for a in cl.list_accounts():
        info = up.account_info(a)
        if info["provider"] not in up.PROVIDERS:
            continue
        if us.upsert_account(info):
            us.set_status(info["account_id"], info["status"])
            seen.add(info["account_id"])
    if seen:
        execute("UPDATE unipile_accounts SET status = 'DELETED', updated_at = NOW() WHERE NOT (account_id = ANY(%s)) "
                "AND status <> 'DELETED'", [list(seen)])
    return len(seen)


def poll(cl=None, now: datetime | None = None) -> dict:
    """Repli du webhook : comptes, messages récents, relations LinkedIn (de temps en temps). Dédoublonné."""
    stats = {"accounts": 0, "messages": 0, "relations": 0}
    if not us.configured():
        return stats
    own = cl is None
    cl = cl or us.client()
    if cl is None:
        return stats
    now = now or datetime.now(timezone.utc)
    state, _ = get_setting("unipile_poll")
    try:
        stats["accounts"] = sync_accounts(cl)
        after = now - timedelta(days=1)
        if state.get("after"):
            after = max(after, datetime.fromisoformat(state["after"]) - POLL_MARGIN)
        for item in cl.list_messages(after=after):
            stats["messages"] += store_event(up.parse_message(item))
        state["after"] = now.isoformat()
        nxt = state.get("relations_next")
        if not nxt or datetime.fromisoformat(nxt) <= now:
            for acc in fetchall("SELECT * FROM unipile_accounts WHERE provider = 'LINKEDIN' AND status = 'OK'"):
                if not fetchone("SELECT 1 FROM linkedin_invites WHERE account_id = %s AND status = 'pending'", [acc["account_id"]]):
                    continue
                for rel in cl.relations(acc["account_id"]):
                    ev = {"kind": "relation", "account_id": acc["account_id"],
                          "provider_id": rel.get("member_id") or rel.get("provider_id"),
                          "public_identifier": rel.get("public_identifier") or up.public_identifier(rel.get("public_profile_url"))}
                    stats["relations"] += handle_relation(ev)[0] == "done"
            state["relations_next"] = (now + timedelta(seconds=random.randint(*RELATIONS_EVERY))).isoformat()
    except up.AccountError as e:
        logger.warning(f"Interrogation Unipile : {e}")
    except (up.TransientError, up.QuotaError) as e:
        logger.warning(f"Interrogation Unipile reportée : {e}")
    finally:
        set_setting("unipile_poll", state, {})
        if own:
            cl.close()
    process_events()
    return stats

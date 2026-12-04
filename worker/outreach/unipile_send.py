"""Envois par Unipile dans les séquences : LinkedIn (message ou invitation), DM Instagram, WhatsApp automatique,
puis les réponses écrites depuis la boîte de réception.

Prudence avant tout (les réseaux peuvent restreindre un compte automatisé) :
- jours ouvrés, 9 h - 18 h à Paris seulement (calendar_fr), quelques envois par passage, espacés au hasard
  (20 à 90 s entre deux envois, puis 4 à 15 min avant le prochain passage du même compte) ;
- quotas par compte et par jour (unipile.QUOTAS), moitié pendant les 7 jours qui suivent la connexion ;
- liste d'exclusion vérifiée avant chaque envoi ; premier message direct avec une sortie polie ;
- erreurs triées : compte (pause du canal de ce compte), quota (report), destinataire (étape passée, sans réessai).

LinkedIn : profil consulté peu avant l'envoi. Déjà en relation → message ; sinon invitation avec la note (300
caractères, 200 sans abonnement payant) et l'étape LinkedIn suivante attend l'acceptation (accept_days jours au plus).
"""
import logging
import random
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import database as db
import unipile as up
from calendar_fr import at_paris, is_office_time, next_business_day, next_office_slot, paris_today
from database import execute, fetchall, fetchone, get_key, log_activity, save_message

logger = logging.getLogger(__name__)
import errorlog  # noqa: E402
from errorlog import ctx  # noqa: E402  (contexte du journal d'erreurs)

_lock = threading.Lock()
GAP = (20, 90)                   # secondes entre deux envois d'un même passage
NEXT_GAP = (240, 900)            # avant le prochain passage du même compte
DEFAULT_ACCEPT_DAYS = 14
WAIT_RECHECK_HOURS = 4           # invitation en attente : on regarde de nouveau dans 4 h (ou dès l'acceptation)
WA_WARMUP_HOURS = 24             # WhatsApp : pas de prospection dans les 24 h qui suivent la connexion
EXIT = {"brand": "Si ce n'est pas le bon moment, dites-le-moi simplement.",
        "creator": "Si ce n'est pas le bon moment, dis-le-moi simplement."}
EXIT_HINT = re.compile(r"pas le bon moment|non merci|dites[- ]le[- ]moi|dis[- ]le[- ]moi|\bstop\b|pas pour (?:vous|toi)|"
                       r"pas (?:le|un) sujet", re.I)
ACCOUNT_PAUSE_HOURS = {"account_restricted": 72, "action_required": 24 * 30, "password_reset_required": 24 * 30,
                       "disconnected_account": 24 * 30}
RECONNECT = "Compte à reconnecter"


def client() -> "up.Unipile | None":
    try:
        return up.Unipile.from_keys(get_key)
    except up.ConfigError:
        return None


def configured() -> bool:
    return bool(get_key("unipile_dsn") and get_key("unipile_api_key"))


def usable(provider: str) -> dict | None:
    return up.usable_account(db, provider)


def connected(provider: str) -> dict | None:
    """Compte du réseau en état OK, même en pause passagère (quota) : l'envoi attend la fin de la pause."""
    if not configured():
        return None
    return fetchone("SELECT * FROM unipile_accounts WHERE provider = %s AND status = 'OK' ORDER BY connected_at LIMIT 1",
                    [provider])


# ── Comptes : état et pause ───────────────────────────────────────────────────

def upsert_account(info: dict, status: str | None = None) -> dict | None:
    if not info.get("account_id") or info.get("provider") not in up.PROVIDERS:
        return None
    return execute(
        "INSERT INTO unipile_accounts (account_id, provider, name, username, own_id, status, premium, connected_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, NOW())) ON CONFLICT (account_id) DO UPDATE SET provider = EXCLUDED.provider, "
        "name = COALESCE(EXCLUDED.name, unipile_accounts.name), username = COALESCE(EXCLUDED.username, unipile_accounts.username), "
        "own_id = COALESCE(EXCLUDED.own_id, unipile_accounts.own_id), status = EXCLUDED.status, premium = EXCLUDED.premium, "
        "updated_at = NOW() RETURNING *",
        [info["account_id"], info["provider"], info.get("name"), info.get("username"), info.get("own_id"),
         status or info.get("status") or "CONNECTING", info.get("premium") or [], info.get("created_at")])


def set_status(account_id: str, status: str):
    """État reçu (webhook, interrogation) : un compte à reconnecter met son canal en pause ; OK lève cette pause."""
    status = (status or "").upper()
    if status in ("RECONNECTED", "SYNC_SUCCESS", "OK"):
        execute("UPDATE unipile_accounts SET status = 'OK', updated_at = NOW(), "
                "paused_until = CASE WHEN pause_reason LIKE %s THEN NULL ELSE paused_until END, "
                "pause_reason = CASE WHEN pause_reason LIKE %s THEN NULL ELSE pause_reason END WHERE account_id = %s",
                [f"{RECONNECT}%", f"{RECONNECT}%", account_id])
    elif status in up.BAD_STATUSES:
        row = execute("UPDATE unipile_accounts SET status = %s, updated_at = NOW() WHERE account_id = %s RETURNING *",
                      [status, account_id])
        if row and status != "DELETED":
            pause_account(row, f"{RECONNECT} ({status}) : reconnecte-le dans Réglages → Messageries.", hours=24 * 30)
    elif status in ("CONNECTING", "CREATION_SUCCESS"):
        execute("UPDATE unipile_accounts SET status = 'CONNECTING', updated_at = NOW() WHERE account_id = %s "
                "AND status <> 'OK'", [account_id])


def pause_account(acc: dict, message: str, hours: float = 6):
    execute("UPDATE unipile_accounts SET paused_until = NOW() + %s * interval '1 hour', pause_reason = %s, updated_at = NOW() "
            "WHERE account_id = %s", [hours, message[:300], acc["account_id"]])
    from errorlog import ctx
    logger.error(f"Unipile : compte {up.PROVIDER_LABEL.get(acc.get('provider'), '')} {acc.get('name') or ''} "
                 f"en pause {hours:g} h : {message}",
                 extra=ctx(unipile_account=acc.get("account_id"), provider=acc.get("provider"), account_name=acc.get("name")))


def account_failed(acc: dict, e: up.AccountError):
    if e.type == "disconnected_account" or (e.status == 401 and e.type not in ACCOUNT_PAUSE_HOURS):
        execute("UPDATE unipile_accounts SET status = 'CREDENTIALS' WHERE account_id = %s", [acc["account_id"]])
        pause_account(acc, f"{RECONNECT} : {e}", hours=24 * 30)
        return
    hours = ACCOUNT_PAUSE_HOURS.get(e.type, 6)
    label = {"account_restricted": "Compte restreint par le réseau", "action_required": f"{RECONNECT} : action demandée",
             "password_reset_required": f"{RECONNECT} : mot de passe à changer"}.get(e.type, "Compte en difficulté")
    pause_account(acc, f"{label} ({e})", hours=hours)


def blocked_until(acc: dict, action: str) -> datetime | None:
    until = (acc.get("blocked") or {}).get(action)
    if not until:
        return None
    try:
        t = datetime.fromisoformat(until)
    except ValueError:
        return None
    return t if t > datetime.now(timezone.utc) else None


def block_action(acc: dict, action: str, until: datetime):
    execute("UPDATE unipile_accounts SET blocked = blocked || jsonb_build_object(%s::text, %s::text) WHERE account_id = %s",
            [action, until.isoformat(), acc["account_id"]])


def room(acc: dict, action: str, now: datetime | None = None) -> int:
    """Envois encore permis aujourd'hui pour ce compte (0 si la limite du réseau a été atteinte)."""
    if blocked_until(acc, action):
        return 0
    if action in up.LIMITS:
        return up.LIMITS[action] - up.used(db, acc["account_id"], action)
    left = up.quota(acc, action, now) - up.used(db, acc["account_id"], action)
    if action == "instagram_dm":
        hour = fetchone("SELECT COUNT(*) AS n FROM messages WHERE account_id = %s AND type = 'instagram_dm' "
                        "AND direction = 'outbound' AND status = 'sent' AND sent_at > NOW() - interval '1 hour'",
                        [acc["account_id"]])["n"]
        left = min(left, up.quota(acc, "instagram_dm_hour", now) - hour)
    return left


# ── Outils communs ────────────────────────────────────────────────────────────

class Later(Exception):
    """L'étape attend (quota du jour, invitation non acceptée, limite du réseau) : la fiche est reportée."""

    def __init__(self, message: str, when: datetime):
        super().__init__(message)
        self.when = when


def tomorrow_slot() -> datetime:
    """Prochain jour ouvré, entre 9 h et 11 h à Paris (au hasard)."""
    return at_paris(next_business_day(paris_today(), include_today=False)) + timedelta(minutes=random.randint(0, 120))


def _pending(channel: str, limit: int) -> list[dict]:
    extra = ""
    if channel == "whatsapp":
        extra = "AND (s.steps -> ps.current_step ->> 'auto')::boolean IS TRUE AND ps.brand_id IS NOT NULL"
    if channel == "instagram_dm":
        extra = "AND ps.creator_id IS NOT NULL"
    return fetchall(
        f"""SELECT ps.*, row_to_json(s) AS seq, row_to_json(b) AS brand, row_to_json(c) AS creator
            FROM prospect_sequences ps
            JOIN sequences s ON s.id = ps.sequence_id AND s.active
            LEFT JOIN brands b ON b.id = ps.brand_id LEFT JOIN creators c ON c.id = ps.creator_id
            WHERE ps.status = 'active' AND ps.next_send_at <= NOW()
              AND COALESCE(s.steps -> ps.current_step ->> 'canal', s.canal) = %s {extra}
            ORDER BY ps.next_send_at LIMIT %s""", [channel, limit])


def _postpone_to(ps: dict, when: datetime, note: str | None = None):
    execute("UPDATE prospect_sequences SET next_send_at = %s, last_error = %s WHERE id = %s",
            [next_office_slot(when), (note or "")[:300] or None, ps["id"]])


def first_direct(kind: str, pid, channel: str) -> bool:
    col = "brand_id" if kind == "brand" else "creator_id"
    return not fetchone(f"SELECT 1 FROM messages WHERE {col} = %s AND type = %s AND direction = 'outbound' "
                        "AND status = 'sent' AND COALESCE(variant, 'message') = 'message'", [pid, channel])


def with_exit(kind: str, text: str) -> str:
    """Premier message direct : une sortie polie, si le texte n'en a pas déjà une."""
    t = (text or "").strip()
    return t if EXIT_HINT.search(t) else f"{t}\n\n{EXIT[kind]}"


def _last_chat(kind: str, pid, channel: str, account_id: str) -> str | None:
    col = "brand_id" if kind == "brand" else "creator_id"
    row = fetchone(f"SELECT chat_id FROM messages WHERE {col} = %s AND type = %s AND account_id = %s AND chat_id IS NOT NULL "
                   "ORDER BY created_at DESC LIMIT 1", [pid, channel, account_id])
    return row["chat_id"] if row else None


def _record(kind: str, p: dict, ps: dict, channel: str, idx: int, body: str, acc: dict, res: dict, variant: str = "message"):
    from outreach.sequences import redact_form_links
    col = "brand_id" if kind == "brand" else "creator_id"
    save_message({"type": channel, "direction": "outbound", "status": "sent", col: p["id"], "sequence_id": ps["sequence_id"],
                  "step": idx + 1, "body": redact_form_links(body), "external_id": res.get("message_id") or res.get("invitation_id"),
                  "chat_id": res.get("chat_id"), "account_id": acc["account_id"], "variant": variant,
                  "sent_at": datetime.now(timezone.utc)})


# ── LinkedIn ──────────────────────────────────────────────────────────────────

def linkedin_person(kind: str, p: dict) -> dict | None:
    """Profil LinkedIn à contacter : contact principal d'abord, puis les autres contacts, puis la fiche (profil /in/)."""
    col = "brand_id" if kind == "brand" else "creator_id"
    for c in fetchall(f"SELECT id, nom, linkedin, linkedin_id FROM contacts WHERE {col} = %s "
                      "AND (linkedin IS NOT NULL OR linkedin_id IS NOT NULL) ORDER BY principal DESC, created_at", [p["id"]]):
        ident = up.public_identifier(c["linkedin"])
        if ident or c["linkedin_id"]:
            return {"contact_id": c["id"], "public_identifier": ident, "provider_id": c["linkedin_id"], "url": c["linkedin"],
                    "name": c["nom"]}
    ident = up.public_identifier(p.get("linkedin_url"))
    if ident:
        return {"contact_id": None, "public_identifier": ident, "provider_id": None, "url": p.get("linkedin_url"),
                "name": None}
    return None


def _invite_row(kind: str, pid, account_id: str) -> dict | None:
    col = "brand_id" if kind == "brand" else "creator_id"
    return fetchone(f"SELECT * FROM linkedin_invites WHERE {col} = %s AND account_id = %s AND status IN ('pending', 'accepted') "
                    "ORDER BY invited_at DESC LIMIT 1", [pid, account_id])


def _first_degree(profile: dict) -> bool:
    return str(profile.get("network_distance") or "").upper() in ("FIRST_DEGREE", "DISTANCE_1") or \
        profile.get("is_relationship") is True


def linkedin_step(cl, acc: dict, ps: dict, kind: str, p: dict, person: dict, step: dict, idx: int) -> str:
    """Une étape LinkedIn. Renvoie « sent », « invited » ou « skipped » ; lève Later si elle doit attendre."""
    from outreach.sequences import _advance, _mark_contacted, variables
    from textutils import render
    col = "brand_id" if kind == "brand" else "creator_id"
    text = render(step.get("body", ""), variables(kind, p))
    account_id = acc["account_id"]

    def send_message(provider_id: str | None) -> str:
        if room(acc, "linkedin_message") <= 0:
            raise Later("Quota du jour de messages LinkedIn atteint", tomorrow_slot())
        body = with_exit(kind, text) if first_direct(kind, p["id"], "linkedin") else text
        chat = _last_chat(kind, p["id"], "linkedin", account_id)
        try:
            res = cl.send_in_chat(chat, body, account_id) if chat else cl.start_chat(account_id, provider_id, body)
        except up.QuotaError as e:
            e.action = "linkedin_message"
            raise
        up.bump(db, account_id, "linkedin_message")
        _record(kind, p, ps, "linkedin", idx, body, acc, res)
        _advance(ps, ps["seq"]["steps"], idx)
        _mark_contacted(kind, p)
        return "sent"

    if _last_chat(kind, p["id"], "linkedin", account_id):          # fil déjà ouvert : relance dans le même fil
        return send_message(None)

    invite = _invite_row(kind, p["id"], account_id)
    if invite and invite["status"] == "accepted" and invite["provider_id"]:
        return send_message(invite["provider_id"])
    if invite and invite["status"] == "pending":
        days = int(step.get("accept_days") or DEFAULT_ACCEPT_DAYS)
        if invite["invited_at"] + timedelta(days=days) <= datetime.now(timezone.utc):
            execute("UPDATE linkedin_invites SET status = 'expired' WHERE id = %s", [invite["id"]])
            log_activity(kind, p["id"], "sequence",
                         f"Étape LinkedIn passée : invitation non acceptée après {days} jours")
            _advance(ps, ps["seq"]["steps"], idx)
            return "skipped"
        raise Later("En attente de l'acceptation de l'invitation LinkedIn",
                    datetime.now(timezone.utc) + timedelta(hours=WAIT_RECHECK_HOURS))

    # Profil consulté peu avant l'envoi (≈ 80 par jour au plus)
    if room(acc, "linkedin_profile") <= 0:
        raise Later("Plafond du jour de profils LinkedIn consultés atteint", tomorrow_slot())
    profile = cl.get_user(person["public_identifier"] or person["provider_id"], account_id)
    up.bump(db, account_id, "linkedin_profile")
    provider_id = profile.get("provider_id") or person["provider_id"]
    if not provider_id:
        raise up.RecipientError("Profil LinkedIn sans identifiant utilisable", 404, "resource_not_found")
    if person["contact_id"]:
        execute("UPDATE contacts SET linkedin_id = %s WHERE id = %s", [provider_id, person["contact_id"]])
    if _first_degree(profile):
        return send_message(provider_id)
    inv = profile.get("invitation") or {}
    if str(inv.get("type") or "").upper() == "SENT" and str(inv.get("status") or "").upper() == "PENDING":
        execute(f"INSERT INTO linkedin_invites (account_id, {col}, provider_id, public_identifier, note) "
                "VALUES (%s, %s, %s, %s, NULL)", [account_id, p["id"], provider_id, person["public_identifier"]])
        raise Later("Invitation LinkedIn déjà en attente", datetime.now(timezone.utc) + timedelta(hours=WAIT_RECHECK_HOURS))

    # Invitation avec une note
    if room(acc, "linkedin_invite") <= 0:
        raise Later("Quota du jour d'invitations LinkedIn atteint", tomorrow_slot())
    note = up.truncate(text, up.note_limit(acc.get("premium")))
    try:
        res = cl.invite(account_id, provider_id, note or None)
    except up.RecipientError as e:
        if e.type == "already_connected":                          # déjà en relation : un message à la place
            return send_message(provider_id)
        raise
    except up.QuotaError as e:
        e.action = "linkedin_invite"
        raise
    up.bump(db, account_id, "linkedin_invite")
    execute(f"INSERT INTO linkedin_invites (account_id, {col}, provider_id, public_identifier, invitation_id, note) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [account_id, p["id"], provider_id, person["public_identifier"] or profile.get("public_identifier"),
             res.get("invitation_id"), note])
    _record(kind, p, ps, "linkedin", idx, note, acc, res, variant="invitation")
    log_activity(kind, p["id"], "sequence", f"Invitation LinkedIn envoyée{' à ' + person['name'] if person.get('name') else ''}"
                                           " : l'étape LinkedIn suivante attend son acceptation")
    _advance(ps, ps["seq"]["steps"], idx)
    _mark_contacted(kind, p)
    return "invited"


# ── Instagram ─────────────────────────────────────────────────────────────────

def instagram_step(cl, acc: dict, ps: dict, p: dict, step: dict, idx: int) -> str:
    from outreach.sequences import _advance, _mark_contacted, variables
    from textutils import render
    if room(acc, "instagram_dm") <= 0:
        raise Later("Quota de DM Instagram atteint (jour ou heure)", datetime.now(timezone.utc) + timedelta(minutes=random.randint(65, 120)))
    account_id = acc["account_id"]
    text = render(step.get("body", ""), variables("creator", p))
    body = with_exit("creator", text) if first_direct("creator", p["id"], "instagram_dm") else text
    chat = _last_chat("creator", p["id"], "instagram_dm", account_id)
    try:
        if chat:
            res = cl.send_in_chat(chat, body, account_id)
        else:
            msg_id = p.get("instagram_msg_id")
            if not msg_id:
                profile = cl.get_user(p["instagram_handle"], account_id)
                up.bump(db, account_id, "instagram_profile")
                msg_id = profile.get("provider_messaging_id")
                if not msg_id:
                    raise up.RecipientError("Compte Instagram sans messagerie joignable", 404, "user_unreachable")
                execute("UPDATE creators SET instagram_msg_id = %s WHERE id = %s", [msg_id, p["id"]])
            res = cl.start_chat(account_id, msg_id, body)
    except up.QuotaError as e:
        e.action = "instagram_dm"
        raise
    up.bump(db, account_id, "instagram_dm")
    _record("creator", p, ps, "instagram_dm", idx, body, acc, res)
    _advance(ps, ps["seq"]["steps"], idx)
    _mark_contacted("creator", p)
    return "sent"


# ── WhatsApp (marques avec un numéro publié, option de l'étape) ───────────────

def wa_auto(ps: dict, step: dict, kind: str, p: dict) -> bool:
    """Cette étape WhatsApp part-elle automatiquement ? Option cochée, marque (B2B) avec un numéro PUBLIÉ comme
    WhatsApp, compte WhatsApp connecté et sans pause. Sinon : tâche manuelle (outreach/whatsapp.py)."""
    if not step.get("auto") or kind != "brand" or not p:
        return False
    from outreach.whatsapp import target_number
    number, published = target_number(kind, p)
    return bool(number and published and connected("WHATSAPP"))


def whatsapp_step(cl, acc: dict, ps: dict, p: dict, step: dict, idx: int) -> str:
    from outreach.sequences import _advance, _mark_contacted, variables
    from outreach.whatsapp import target_number
    from textutils import render
    account_id = acc["account_id"]
    number, published = target_number("brand", p)
    text = render(step.get("body", ""), variables("brand", p))
    chat = _last_chat("brand", p["id"], "whatsapp", account_id)
    if not chat and room(acc, "whatsapp_chat") <= 0:
        raise Later("Quota du jour de nouvelles conversations WhatsApp atteint", tomorrow_slot())
    body = with_exit("brand", text) if first_direct("brand", p["id"], "whatsapp") else text
    try:
        res = cl.send_in_chat(chat, body, account_id) if chat else cl.start_chat(account_id, up.wa_attendee(number), body)
    except up.QuotaError as e:
        e.action = "whatsapp_chat"
        raise
    if not chat:
        up.bump(db, account_id, "whatsapp_chat")
    _record("brand", p, ps, "whatsapp", idx, body, acc, res)
    _advance(ps, ps["seq"]["steps"], idx)
    _mark_contacted("brand", p)
    return "sent"


# ── Passage d'envoi ───────────────────────────────────────────────────────────

def _run_channel(cl, acc: dict, channel: str, sleep, budget: int) -> int:
    from outreach.sequences import CLOSED, _advance, _claim, _fail, _postpone, _release, _stop, excluded, prospect_email
    sent = 0
    for ps in _pending(channel, budget + 15):
        if sent >= budget:
            break
        kind, p = ("brand", ps["brand"]) if ps["brand"] else ("creator", ps["creator"])
        steps, idx = ps["seq"]["steps"], ps["current_step"]
        if not p or p["status"] in CLOSED or idx >= len(steps):
            execute("UPDATE prospect_sequences SET status = %s WHERE id = %s",
                    ["completed" if p and idx >= len(steps) else "stopped", ps["id"]])
            continue
        step = steps[idx]
        person, number = None, None
        if channel == "linkedin":
            person = linkedin_person(kind, p)
            if not person:
                log_activity(kind, p["id"], "sequence", "Étape LinkedIn passée : aucun profil LinkedIn connu")
                _advance(ps, steps, idx)
                continue
        elif channel == "instagram_dm" and not p.get("instagram_handle"):
            _fail(ps, "Compte Instagram inconnu", final=True)
            continue
        elif channel == "whatsapp":
            if not wa_auto(ps, step, kind, p):
                continue                                  # tâche manuelle : outreach/whatsapp.py
            from outreach.whatsapp import target_number
            number = target_number(kind, p)[0]
        why = excluded(kind, p, prospect_email(kind, p), linkedin=[person["url"] or person["public_identifier"]] if person else (),
                       whatsapp=[number] if number else ())
        if why:
            _stop(kind, ps, p, why)
            continue
        if not _claim(ps):
            continue
        try:
            if channel == "linkedin":
                outcome = linkedin_step(cl, acc, ps, kind, p, person, step, idx)
            elif channel == "instagram_dm":
                outcome = instagram_step(cl, acc, ps, p, step, idx)
            else:
                outcome = whatsapp_step(cl, acc, ps, p, step, idx)
        except Later as e:
            _postpone_to(ps, e.when, str(e))
            if "Quota" in str(e) or "Plafond" in str(e):
                break                                     # plus rien à envoyer pour ce compte aujourd'hui
            continue
        except up.AccountError as e:
            _release(ps)
            account_failed(acc, e)
            break
        except up.QuotaError as e:
            action = getattr(e, "action", None)
            if e.type in up.WEEKLY_TYPES and action:      # limite hebdomadaire du réseau : une semaine sans cette action
                until = datetime.now(timezone.utc) + timedelta(days=7)
                block_action(acc, action, until)
                _postpone_to(ps, until, f"Limite du réseau atteinte ({e.type}) : reprise dans une semaine")
            else:
                wait = timedelta(seconds=e.retry_after) if e.retry_after else timedelta(hours=1)
                execute("UPDATE unipile_accounts SET next_send_at = NOW() + %s WHERE account_id = %s",
                        [wait, acc["account_id"]])
                _postpone_to(ps, datetime.now(timezone.utc) + wait, f"Trop de demandes : {e}")
            break
        except up.RecipientError as e:
            label = {"linkedin": "LinkedIn", "instagram_dm": "Instagram", "whatsapp": "WhatsApp"}[channel]
            log_activity(kind, p["id"], "sequence", f"Étape {label} passée, destinataire injoignable : {e}")
            execute("UPDATE prospect_sequences SET last_error = %s WHERE id = %s", [str(e)[:300], ps["id"]])
            _advance(ps, steps, idx)
            continue
        except up.TransientError as e:
            _postpone(ps, str(e), 30)
            logger.warning(f"Unipile injoignable : {e}", extra=ctx(unipile_account=acc.get("account_id"), channel=channel))
            break
        except up.UnipileError as e:
            _fail(ps, f"Unipile : {e}")
            logger.error(f"Envoi Unipile {ps['id']} : {e}",
                         extra=ctx(prospect_sequence_id=ps["id"], sequence_id=ps.get("sequence_id"), prospect_kind=kind,
                                prospect_id=p.get("id"), unipile_account=acc.get("account_id"), channel=channel))
            continue
        except Exception as e:                            # bug de notre côté : la fiche ne bloque pas la file
            logger.exception(f"Envoi Unipile {ps['id']} en échec",
                             extra=ctx(prospect_sequence_id=ps["id"], sequence_id=ps.get("sequence_id"), prospect_kind=kind,
                                    prospect_id=p.get("id"), unipile_account=acc.get("account_id"), channel=channel))
            _fail(ps, f"Erreur inattendue : {e}")
            continue
        if outcome in ("sent", "invited"):
            sent += 1
            if sent < budget:
                sleep(random.uniform(*GAP))
    if sent:
        execute("UPDATE unipile_accounts SET next_send_at = NOW() + %s * interval '1 second' WHERE account_id = %s",
                [random.uniform(*NEXT_GAP), acc["account_id"]])
    return sent


def process(cl=None, sleep=time.sleep, now: datetime | None = None, budget: int = 2) -> dict:
    """Un passage : quelques envois par compte, seulement un jour ouvré entre 9 h et 18 h (Paris)."""
    sent = {"linkedin": 0, "instagram_dm": 0, "whatsapp": 0}
    now = now or datetime.now(timezone.utc)
    if not is_office_time(now) or not _lock.acquire(blocking=False):
        return sent
    own = cl is None
    try:
        cl = cl or client()
        if cl is None:
            return sent
        for channel in ("linkedin", "instagram_dm", "whatsapp"):
            acc = usable(up.PROVIDER_OF[channel])
            if not acc or (acc.get("next_send_at") and acc["next_send_at"] > now):
                continue
            if channel == "whatsapp" and acc.get("connected_at") and \
                    acc["connected_at"] > now - timedelta(hours=WA_WARMUP_HOURS):
                continue                                  # compte tout juste connecté : on attend 24 h
            with errorlog.scope(unipile_account=acc.get("account_id"), account_name=acc.get("name"), channel=channel):
                sent[channel] = _run_channel(cl, acc, channel, sleep, budget)
    finally:
        if own and cl is not None:
            cl.close()
        _lock.release()
    if any(sent.values()):
        logger.info(f"Unipile : {sent['linkedin']} LinkedIn, {sent['instagram_dm']} Instagram, {sent['whatsapp']} WhatsApp")
    return sent


# ── Réponses écrites depuis la boîte de réception ─────────────────────────────

def send_queued(cl=None) -> int:
    """Réponses en file (LinkedIn, Instagram, WhatsApp) : envoyées dans le fil Unipile du prospect, à toute heure
    (répondre à un message reçu ne pose pas de problème), sauf pause du compte ou liste d'exclusion."""
    from outreach.sequences import _mark_contacted, excluded, prospect_email
    rows = fetchall("SELECT * FROM messages WHERE status = 'queued' AND direction = 'outbound' "
                    "AND type IN ('linkedin', 'instagram_dm', 'whatsapp') AND chat_id IS NOT NULL ORDER BY created_at LIMIT 10")
    if not rows:
        return 0
    own = cl is None
    cl = cl or client()
    done = 0
    try:
        for m in rows:
            kind, col = ("brand", "brand_id") if m.get("brand_id") else ("creator", "creator_id")
            if cl is None:
                execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s",
                        ["Unipile n'est plus configuré (Réglages → Messageries)", m["id"]])
                continue
            acc = fetchone("SELECT * FROM unipile_accounts WHERE account_id = %s", [m["account_id"]])
            if not acc or acc["status"] != "OK" or (acc["paused_until"] and acc["paused_until"] > datetime.now(timezone.utc)):
                execute("UPDATE messages SET error = %s WHERE id = %s",
                        ["En attente : le compte d'envoi est en pause ou à reconnecter", m["id"]])
                continue
            p = fetchone(f"SELECT * FROM {'brands' if kind == 'brand' else 'creators'} WHERE id = %s", [m[col]]) or {}
            why = excluded(kind, p, prospect_email(kind, p)) if p else None
            if why:
                execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s", [f"Pas envoyé : {why}"[:300], m["id"]])
                continue
            try:
                res = cl.send_in_chat(m["chat_id"], m["body"], m["account_id"])
            except up.AccountError as e:
                account_failed(acc, e)
                execute("UPDATE messages SET error = %s WHERE id = %s", [f"En attente : {e}"[:300], m["id"]])
                break
            except (up.QuotaError, up.TransientError) as e:
                execute("UPDATE messages SET error = %s WHERE id = %s", [f"En attente : {e}"[:300], m["id"]])
                break
            except up.UnipileError as e:
                execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s", [str(e)[:300], m["id"]])
                log_activity(kind, m[col], "system", f"Message non envoyé : {e}")
                continue
            execute("UPDATE messages SET status = 'sent', external_id = %s, sent_at = NOW(), error = NULL WHERE id = %s",
                    [res.get("message_id"), m["id"]])
            if m["type"] == "linkedin":
                up.bump(db, m["account_id"], "linkedin_message")
            _mark_contacted(kind, {"id": m[col]})
            done += 1
    finally:
        if own and cl is not None:
            cl.close()
    return done

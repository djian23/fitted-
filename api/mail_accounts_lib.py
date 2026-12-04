"""Boîtes mail connectées (table mail_accounts), côté API : lecture, enregistrement, boîte par défaut, et quelle boîte
utiliser pour répondre dans un fil. Le robot a son équivalent (worker/outreach/accounts.py).

Le réglage « mail » reste le reflet de la boîte par défaut : l'ancien code et l'ancien écran le lisent encore."""
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from psycopg2.extras import Json

import vault
from db import execute, fetchall, fetchone, get_setting, is_demo, set_setting

PREFS = ("from_name", "signature", "daily_limit")
CONFIG_KEYS = ("smtp_host", "smtp_port", "imap_host", "imap_port", "smtp_user", "imap_user", "unsubscribe_email",
               "unsubscribe_url", "html_alternative")


def rows() -> list[dict]:
    return fetchall("SELECT * FROM mail_accounts ORDER BY is_default DESC, created_at")


def get(account_id) -> dict | None:
    return fetchone("SELECT * FROM mail_accounts WHERE id = %s", [str(account_id)]) if account_id else None


def usable(r: dict | None) -> bool:
    if not r or not r["active"] or r["disconnected_at"]:
        return False
    if is_demo():                                   # boîtes fictives : aucun identifiant
        return True
    secret = vault.unseal(r["secret"])
    return bool(secret.get("password") or secret.get("refresh_token"))


def default_row() -> dict | None:
    ok = [r for r in rows() if usable(r)]
    return next((r for r in ok if r["is_default"]), ok[0] if ok else None)


_cache: dict = {}


def account_email(account_id) -> str | None:
    """Adresse d'une boîte (mise en cache 30 s : appelée pour chaque email d'un fil)."""
    if not account_id:
        return None
    key = (is_demo(), str(account_id))
    hit = _cache.get(key)
    if hit and time.time() - hit[1] < 30:
        return hit[0]
    row = fetchone("SELECT email FROM mail_accounts WHERE id = %s", [str(account_id)])
    _cache[key] = ((row or {}).get("email"), time.time())
    return _cache[key][0]


def public(r: dict) -> dict:
    """Ce que l'écran Réglages peut voir d'une boîte (jamais le secret)."""
    now = datetime.now(timezone.utc).isoformat()
    h = r.get("health") or {}
    paused = (h.get("paused_until") or "") > now
    sent = fetchone("SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND type = 'email' "
                    "AND status IN ('sent', 'bounced') AND lower(from_email) = %s "
                    "AND sent_at >= date_trunc('day', NOW() AT TIME ZONE 'Europe/Paris') AT TIME ZONE 'Europe/Paris'",
                    [r["email"].lower()])["n"]
    cfg = r.get("config") or {}
    return {
        "id": r["id"], "email": r["email"], "label": r["label"], "mode": r["mode"],
        **{k: cfg.get(k) for k in ("smtp_host", "smtp_port", "imap_host", "imap_port")},
        "from_name": r["from_name"], "signature": r["signature"], "daily_limit": r["daily_limit"],
        "active": r["active"], "is_default": r["is_default"], "connected": usable(r),
        "connected_at": r["connected_at"], "disconnected_at": r["disconnected_at"], "last_poll_at": r["last_poll_at"],
        "last_poll_error": r["last_poll_error"], "backfilled_at": r["backfilled_at"], "sent_today": sent,
        "pause": {"state": h.get("state"), "message": h.get("message"), "at": h.get("at"), "until": h["paused_until"],
                  "email": r["email"]} if paused else None,
    }


def ensure_default():
    """Toujours une boîte par défaut parmi les boîtes utilisables (s'il y en a une)."""
    all_rows = rows()
    current = next((r for r in all_rows if r["is_default"]), None)
    if current and usable(current):
        return
    nxt = next((r for r in all_rows if usable(r)), None)
    if nxt:
        execute("UPDATE mail_accounts SET is_default = FALSE WHERE is_default")
        execute("UPDATE mail_accounts SET is_default = TRUE WHERE id = %s", [str(nxt["id"])])


def mirror():
    """Recopie la boîte par défaut dans le réglage « mail » (format d'avant), ou ses seules préférences si aucune
    boîte n'est utilisable : l'ancien code ne doit jamais envoyer depuis une boîte déconnectée."""
    d = default_row()
    current, _ = get_setting("mail")
    if not d:
        set_setting("mail", {k: current[k] for k in PREFS if k in current}, {})
        return
    data = {**{k: v for k, v in (d["config"] or {}).items() if k in CONFIG_KEYS}, "mode": d["mode"], "email": d["email"],
            "from_name": d["from_name"], "signature": d["signature"], "daily_limit": d["daily_limit"],
            "connected_at": d["connected_at"].isoformat() if d["connected_at"] else None}
    set_setting("mail", data, vault.unseal(d["secret"]))


def save(email: str, mode: str, config: dict, secret: dict, account_id=None, replace_default: bool = False,
         label: str | None = None) -> dict:
    """Connecte (ou reconnecte) une boîte.
    account_id      : reconnecter cette boîte précise (l'adresse doit être la même) ;
    replace_default : ancien parcours « une seule boîte » : la boîte par défaut change d'adresse ;
    sinon           : ajoute la boîte, ou met à jour celle qui a déjà cette adresse."""
    email = email.strip().lower()
    existing = fetchone("SELECT * FROM mail_accounts WHERE lower(email) = %s", [email])
    target = None
    if account_id:
        target = get(account_id)
        if not target:
            raise HTTPException(404, "Boîte introuvable")
        if target["email"].lower() != email:
            raise HTTPException(409, f"Tu t'es connecté avec {email}, pas avec {target['email']} : "
                                     "reconnecte-toi avec la bonne adresse, ou ajoute-la comme nouvelle boîte.")
    elif existing:
        target = existing
    elif replace_default:
        target = fetchone("SELECT * FROM mail_accounts WHERE is_default")
    sealed = vault.seal(secret)
    if target:
        row = execute(
            """UPDATE mail_accounts SET email = %s, mode = %s, config = %s, secret = %s, active = TRUE,
                      disconnected_at = NULL, connected_at = NOW(), health = '{}', label = COALESCE(%s, label),
                      backfilled_at = CASE WHEN lower(email) = %s THEN backfilled_at END
               WHERE id = %s RETURNING *""",
            [email, mode, Json(config), sealed, label, email, str(target["id"])])
    else:
        prefs, _ = get_setting("mail")
        first = not fetchone("SELECT 1 FROM mail_accounts WHERE is_default")
        row = execute(
            """INSERT INTO mail_accounts (email, label, mode, config, secret, from_name, signature, daily_limit, is_default,
                                          connected_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW()) RETURNING *""",
            [email, label, mode, Json(config), sealed,
             (prefs.get("from_name") if first else None) or "Fitted", (prefs.get("signature") if first else None) or "",
             int((prefs.get("daily_limit") if first else None) or 40), first])
    ensure_default()
    mirror()
    return row


def disconnect(account_id):
    """Déconnecte une boîte : identifiants effacés, plus d'envoi ni de relevé ; ses emails restent dans l'inbox."""
    execute("UPDATE mail_accounts SET secret = NULL, active = FALSE, is_default = FALSE, disconnected_at = NOW() "
            "WHERE id = %s", [str(account_id)])
    ensure_default()
    mirror()


# ── Fils : de quelle boîte répondre, quelles conversations sont passées par une boîte ─────────────────────

def reply_account(col: str, pid, target_id=None) -> str | None:
    """Boîte qui a reçu ou envoyé le fil : celle du message auquel on répond, sinon la dernière boîte utilisée avec
    ce prospect (par son id, ou par notre adresse d'envoi). None : la boîte par défaut."""
    if target_id:
        row = fetchone("SELECT m.mail_account_id, m.direction, m.from_email FROM messages m WHERE m.id = %s", [str(target_id)])
        if row and row["mail_account_id"]:
            return str(row["mail_account_id"])
    row = fetchone(
        f"""SELECT COALESCE(m.mail_account_id, a.id) AS acc FROM messages m
            LEFT JOIN mail_accounts a ON m.direction = 'outbound' AND lower(a.email) = lower(m.from_email)
            WHERE m.{col} = %s AND m.type = 'email' AND COALESCE(m.mail_account_id, a.id) IS NOT NULL
            ORDER BY COALESCE(m.sent_at, m.created_at) DESC LIMIT 1""", [str(pid)])
    return str(row["acc"]) if row else None


def conversation_keys(account_id) -> set[tuple[str, str]]:
    """(kind, id) des fiches dont un email est passé par cette boîte (filtre « Boîte » des conversations)."""
    acc = get(account_id)
    if not acc:
        return set()
    out = set()
    for r in fetchall(
            """SELECT DISTINCT brand_id, creator_id FROM messages m
               WHERE m.type = 'email' AND (m.brand_id IS NOT NULL OR m.creator_id IS NOT NULL)
                 AND (m.mail_account_id = %(id)s
                      OR (m.mail_account_id IS NULL AND (lower(COALESCE(m.from_email, '')) = %(e)s
                                                         OR lower(COALESCE(m.to_email, '')) = %(e)s OR %(d)s)))
               UNION
               SELECT DISTINCT brand_id, creator_id FROM mailbox
               WHERE account_id = %(id)s AND (brand_id IS NOT NULL OR creator_id IS NOT NULL)""",
            {"id": str(acc["id"]), "e": acc["email"].lower(), "d": bool(acc["is_default"])}):
        out.add(("brand", str(r["brand_id"])) if r["brand_id"] else ("creator", str(r["creator_id"])))
    return out

"""Boîtes mail connectées (table mail_accounts) : plusieurs adresses, souvent du même domaine, dans la même inbox.

Chaque boîte a ses identifiants (chiffrés, même format que les réglages), son nom d'expéditeur, sa signature, sa limite
d'envoi par jour et sa propre pause. La boîte par défaut envoie les séquences qui n'en choisissent pas et les emails
écrits depuis une fiche. Sans aucune boîte dans la table, l'ancien réglage unique « mail » (ou les variables Railway)
reste utilisé tel quel."""
import logging
import os

import psycopg2

import vault
from database import execute, fetchall, fetchone, get_setting

logger = logging.getLogger(__name__)


def _rows(where: str = "", params=None) -> list[dict]:
    try:
        return fetchall(f"SELECT * FROM mail_accounts {where} ORDER BY is_default DESC, created_at", params)
    except psycopg2.errors.UndefinedTable:            # schéma pas encore appliqué par l'API
        return []


def get(account_id) -> dict | None:
    if not account_id:
        return None
    rows = _rows("WHERE id = %s", [str(account_id)])
    return rows[0] if rows else None


def config(row: dict | None) -> dict | None:
    """Configuration d'envoi et de lecture d'une boîte (format de load_config), ou None si elle est inutilisable
    (désactivée, déconnectée, identifiants illisibles)."""
    if not row or not row.get("active") or row.get("disconnected_at"):
        return None
    secret = vault.unseal(row.get("secret"))
    if not (secret.get("password") or secret.get("refresh_token")):
        return None
    cfg = {**(row.get("config") or {}), **secret, "mode": row["mode"], "email": row["email"].lower(),
           "from_name": row.get("from_name") or "Fitted", "signature": row.get("signature") or "",
           "daily_limit": row.get("daily_limit") or 40, "account_id": str(row["id"]), "label": row.get("label"),
           "is_default": bool(row.get("is_default"))}
    if cfg["mode"] == "google":
        opub, osec = get_setting("google_oauth")
        cfg["client_id"] = opub.get("client_id") or os.environ.get("GMAIL_CLIENT_ID", "")
        cfg["client_secret"] = osec.get("client_secret") or os.environ.get("GMAIL_CLIENT_SECRET", "")
    return cfg


def active_configs() -> list[dict]:
    """Boîtes utilisables, la boîte par défaut d'abord."""
    return [c for c in (config(r) for r in _rows()) if c]


def default_config() -> dict | None:
    """La boîte par défaut si elle est utilisable, sinon la première boîte utilisable."""
    configs = active_configs()
    return next((c for c in configs if c["is_default"]), configs[0] if configs else None)


def own_addresses() -> set[str]:
    """Toutes nos adresses (boîtes connectées ou non) : un email de l'une à l'autre n'est pas une réponse de prospect."""
    return {r["email"].lower() for r in _rows()}


def mark_polled(account_id, error: str | None = None):
    if account_id:
        execute("UPDATE mail_accounts SET last_poll_at = NOW(), last_poll_error = %s WHERE id = %s",
                [error[:300] if error else None, str(account_id)])


def sent_today(email: str) -> int:
    """Emails partis aujourd'hui (heure de Paris) depuis cette adresse : séquences, réponses et emails d'une fiche."""
    return fetchone(
        "SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND type = 'email' AND status IN ('sent', 'bounced') "
        "AND lower(from_email) = %s "
        "AND sent_at >= date_trunc('day', NOW() AT TIME ZONE 'Europe/Paris') AT TIME ZONE 'Europe/Paris'",
        [email.lower()])["n"]

"""Emails de contrat (invitation à signer, code à usage unique, document signé).

Emails transactionnels : ils partent de la boîte connectée, hors séquences, sans pied de désinscription,
et n'apparaissent pas dans la boîte Messages du CRM (table contract_mails, pas messages).
Une fois l'email traité, le code et le lien personnel sont effacés du corps enregistré."""
import logging

from database import execute, fetchall
from outreach.mailer import MailError, compose, get_mailer, load_config

logger = logging.getLogger(__name__)

NO_MAILBOX = "Aucune boîte mail connectée (Réglages → Email)"


def _redact(body: str, secrets: list | None) -> str:
    for s in secrets or []:
        if s:
            body = body.replace(s, "[masqué]")
    return body


def _close(m: dict, status: str, error: str | None = None):
    execute("UPDATE contract_mails SET status = %s, error = %s, body = %s, redact = NULL, "
            "sent_at = CASE WHEN %s = 'sent' THEN NOW() ELSE sent_at END WHERE id = %s",
            [status, (error or None) and error[:300], _redact(m["body"], m["redact"]), status, m["id"]])


def send_contract_mails(mailer=None, cfg=None) -> int:
    rows = fetchall(
        "SELECT m.*, c.status AS contract_status, m.created_at < NOW() - interval '10 minutes' AS stale "
        "FROM contract_mails m JOIN contracts c ON c.id = m.contract_id "
        "WHERE m.status = 'queued' ORDER BY m.created_at LIMIT 20")
    if not rows:
        return 0
    cfg = cfg or load_config()
    done = 0
    for m in rows:
        if m["kind"] in ("invite", "reminder", "otp") and m["contract_status"] != "sent":
            _close(m, "failed", "Contrat plus en attente de signature")
            continue
        if m["kind"] == "otp" and m["stale"]:
            _close(m, "failed", "Code expiré avant l'envoi")
            continue
        try:
            if not cfg:
                raise MailError(NO_MAILBOX)
            mailer = mailer or get_mailer(cfg)
            msg = compose(cfg, m["to_email"], m["to_name"] or "", m["subject"], m["body"], unsubscribe=False)
            mailer.send(msg)
            _close(m, "sent")
            done += 1
        except MailError as e:
            from errorlog import ctx
            logger.warning(f"Email de contrat non envoyé ({m['kind']}) : {e}",
                           extra=ctx(contract_mail_id=m.get("id"), contract_id=m.get("contract_id")))
            _close(m, "failed", str(e))
    return done

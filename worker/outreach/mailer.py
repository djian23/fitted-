"""Envoi et lecture des emails. Deux modes, choisis dans Réglages → Email :
  google : API Gmail en HTTPS (fonctionne sur toutes les offres Railway)
  smtp   : SMTP + IMAP classiques (Railway bloque le SMTP sortant hors offre Pro)

Les erreurs d'envoi sont triées, pour qu'une seule adresse refusée ne bloque jamais la file :
  RecipientError  le destinataire est en cause (adresse invalide, 550…) → échec de CE prospect seulement
  QuotaError      limite d'envoi atteinte → on arrête le passage, on reprend plus tard
  AuthError       boîte déconnectée, jeton révoqué → on arrête tout et on le signale
  BlockedError    message refusé pour spam / politique (5.7.x) → pause des envois et alerte
  TransientError  réseau, serveur indisponible, refus temporaire (4xx) → réessai avec délai
"""
import base64
import email
import email.policy
import html as htmllib
import imaplib
import logging
import os
import re
import smtplib
import socket
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, formatdate, getaddresses, make_msgid, parseaddr, parsedate_to_datetime

import httpx

from database import get_setting, set_setting

logger = logging.getLogger(__name__)

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ID_RE = re.compile(r"<[^<>\s]+@[^<>\s]+>")
AUTO_SUBJECT = ("réponse automatique", "reponse automatique", "automatic reply", "auto reply", "auto-reply",
                "out of office", "absence", "absent", "auto:", "autoreply", "message automatique",
                "abwesenheit", "fuera de la oficina", "risposta automatica")
BOUNCE_SUBJECT = ("undeliver", "delivery status notification", "non remis", "échec de la remise",
                  "mail delivery failed", "returned mail", "delivery failure", "address not found",
                  "message non distribué", "delivery has failed", "rejected:", "unzustellbar")
STATUS_RE = re.compile(r"\b([245]\.\d{1,3}\.\d{1,3})\b")
RATE_REASONS = ("ratelimitexceeded", "userratelimitexceeded", "dailylimitexceeded", "quotaexceeded",
                "sendinglimitexceeded", "concurrentlimitexceeded")


class MailError(RuntimeError):
    pass


class RecipientError(MailError):
    """Le destinataire est en cause. permanent=True : l'adresse n'existe pas (5.1.x), à ne plus jamais utiliser."""

    def __init__(self, message: str, permanent: bool = False, status: str | None = None, thread: bool = False):
        super().__init__(message)
        self.permanent, self.status, self.thread = permanent, status, thread


class QuotaError(MailError):
    def __init__(self, message: str, minutes: int = 60):
        super().__init__(message)
        self.minutes = minutes


class AuthError(MailError):
    pass


class BlockedError(MailError):
    pass


class TransientError(MailError):
    """Panne passagère. per_recipient=True : seul ce destinataire est concerné (refus temporaire 4xx)."""

    def __init__(self, message: str, minutes: int = 30, per_recipient: bool = False):
        super().__init__(message)
        self.minutes, self.per_recipient = minutes, per_recipient


def load_config(account_id=None) -> dict | None:
    """Configuration d'envoi : la boîte demandée (account_id), sinon la boîte par défaut (table mail_accounts),
    sinon l'ancien réglage unique « mail », sinon les variables Railway. Une boîte venue de mail_accounts porte
    « account_id » : sa pause, sa limite, son nom d'expéditeur et sa signature lui sont propres."""
    from outreach import accounts
    if account_id:
        return accounts.config(accounts.get(account_id))
    default = accounts.default_config()
    if default:
        return default
    public, secret = get_setting("mail")
    if public.get("mode") and public.get("email"):
        cfg = {**public, **secret}
        if cfg["mode"] == "google":
            opub, osec = get_setting("google_oauth")
            cfg["client_id"] = opub.get("client_id") or os.environ.get("GMAIL_CLIENT_ID", "")
            cfg["client_secret"] = osec.get("client_secret") or os.environ.get("GMAIL_CLIENT_SECRET", "")
        return cfg
    if os.environ.get("SMTP_EMAIL") and os.environ.get("SMTP_PASSWORD"):
        host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
        return {"mode": "smtp", "email": os.environ["SMTP_EMAIL"], "password": os.environ["SMTP_PASSWORD"],
                "smtp_host": host, "smtp_port": int(os.environ.get("SMTP_PORT", "587")),
                "imap_host": host.replace("smtp.", "imap.", 1), "imap_port": 993, "from_name": "Fitted"}
    return None


# ── État de la boîte d'envoi (pause après un blocage, alerte si déconnectée) ──
# Réglage « mail_health » : {state: ok|quota|auth|blocked|network, message, at, paused_until}
# Plusieurs boîtes : pendant qu'on travaille avec l'une d'elles (using_account), son état est dans mail_accounts.health.

CURRENT_ACCOUNT: ContextVar[str | None] = ContextVar("mail_account", default=None)


@contextmanager
def using_account(cfg: dict | None):
    """Les pauses posées ou lues dans ce bloc concernent la boîte de cfg (si elle vient de mail_accounts)."""
    import errorlog
    token = CURRENT_ACCOUNT.set((cfg or {}).get("account_id"))
    try:
        with errorlog.scope(mail_account=(cfg or {}).get("email") or None):     # journal d'erreurs : boîte concernée
            yield
    finally:
        CURRENT_ACCOUNT.reset(token)


def mail_health() -> dict:
    aid = CURRENT_ACCOUNT.get()
    if aid:
        from database import fetchone
        row = fetchone("SELECT health FROM mail_accounts WHERE id = %s", [aid])
        return dict((row or {}).get("health") or {})
    return get_setting("mail_health")[0]


def set_mail_health(state: str, message: str = "", minutes: int | None = None):
    now = datetime.now(timezone.utc)
    current = mail_health()
    if state == "ok" and current.get("state") in (None, "ok"):
        return                                   # rien à écrire : évite un accès base à chaque envoi
    data = {"state": state, "message": message[:300], "at": now.isoformat()}
    if minutes:
        data["paused_until"] = (now + timedelta(minutes=minutes)).isoformat()
    aid = CURRENT_ACCOUNT.get()
    if aid:
        import json
        from database import execute
        execute("UPDATE mail_accounts SET health = %s::jsonb WHERE id = %s", [json.dumps(data), aid])
    else:
        set_setting("mail_health", data, {})
    if state != "ok":
        from errorlog import ctx
        logger.error(f"Envois d'emails suspendus ({state}){f' [{aid}]' if aid else ''} : {message}",
                     extra=ctx(mail_account_id=aid, state=state, paused_minutes=minutes))


def mail_paused() -> str | None:
    """Raison de la pause en cours, ou None si on peut envoyer."""
    h = mail_health()
    until = h.get("paused_until")
    if until and datetime.fromisoformat(until) > datetime.now(timezone.utc):
        return h.get("message") or h.get("state")
    return None


# ── Composition ───────────────────────────────────────────────────────────────

def clean_text(body: str) -> str:
    """Texte brut propre : fins de ligne normalisées, pas d'espaces en fin de ligne, au plus une ligne vide."""
    lines = [line.rstrip() for line in (body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def compose(cfg: dict, to_email: str, to_name: str, subject: str, body: str,
            reply_to_id: str | None = None, unsubscribe: bool = False) -> EmailMessage:
    """Email en texte brut (ressemble à un message écrit par une personne, meilleur pour la délivrabilité).
    unsubscribe=True (prospection) : en-têtes List-Unsubscribe pour que Gmail propose « Se désabonner »
    plutôt que « Signaler comme spam »."""
    sender = cfg["email"]
    msg = EmailMessage()
    msg["From"] = formataddr((cfg.get("from_name") or "Fitted", sender))
    msg["To"] = formataddr((to_name or "", to_email))
    msg["Subject"] = re.sub(r"\s+", " ", subject or "").strip()
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1])
    if reply_to_id:
        msg["In-Reply-To"] = reply_to_id
        msg["References"] = reply_to_id
    if unsubscribe:
        target = cfg.get("unsubscribe_email") or sender
        links = [f"<mailto:{target}?subject=STOP>"]
        url = (cfg.get("unsubscribe_url") or "").strip()
        if url.startswith("https://"):            # le désabonnement en un clic (RFC 8058) exige une adresse https
            links.append(f"<{url}>")
            msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        msg["List-Unsubscribe"] = ", ".join(links)
    text = clean_text(body)
    msg.set_content(text, charset="utf-8", cte="quoted-printable")
    if cfg.get("html_alternative"):               # désactivé par défaut : le HTML généré ressemble à du marketing
        html = "".join(f"<p style='margin:0 0 12px'>{_esc(p).replace(chr(10), '<br>')}</p>"
                       for p in text.split("\n\n") if p.strip())
        msg.add_alternative(f"<div style='font-family:Arial,sans-serif;font-size:14px;line-height:1.5;color:#111'>{html}</div>",
                            subtype="html")
    return msg


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── Lecture d'un email brut ───────────────────────────────────────────────────

# Début de la citation dans les réponses HTML (Gmail, Outlook, Apple Mail, Thunderbird, Yahoo)
HTML_QUOTE = re.compile(
    r"<div[^>]+class=[\"'][^\"']*(?:gmail_quote|gmail_attr|moz-cite-prefix|yahoo_quoted|protonmail_quote)"
    r"|<div[^>]+id=[\"'](?:appendonsend|divRplyFwdMsg|mail-editor-reference-message-container)"
    r"|<hr[^>]+id=[\"']stopSpelling|<blockquote", re.I)


def html_to_text(html: str) -> str:
    m = HTML_QUOTE.search(html)
    if m:
        html = html[:m.start()]
    html = re.sub(r"<(script|style|head)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    html = re.sub(r"<(br|/p|/div|/li|/tr|/h\d)[^>]*>", "\n", html, flags=re.I)
    text = htmllib.unescape(re.sub(r"<[^>]+>", "", html))
    return re.sub(r"[ \t\xa0]+", " ", text)


def _dsn(msg) -> tuple[str | None, str | None]:
    """(Status, Final-Recipient) d'un rapport de non-remise."""
    status = recipient = None
    for part in msg.walk():
        if part.get_content_type() == "message/delivery-status":
            payload = part.get_payload()
            blocks = payload if isinstance(payload, list) else []
            for block in blocks:
                status = status or (str(block.get("Status", "")).strip() or None)
                rcpt = str(block.get("Final-Recipient", "") or block.get("Original-Recipient", ""))
                if rcpt and not recipient:
                    recipient = rcpt.split(";")[-1].strip().lower() or None
    return status, recipient


def parse_raw(raw: bytes, thread_ref: str | None = None) -> dict:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    name, addr = parseaddr(str(msg.get("From", "")))
    subject = str(msg.get("Subject", "") or "")
    text = ""
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            text = part.get_content()
            if part.get_content_type() == "text/html":
                text = html_to_text(text)
    except Exception:
        text = ""
    low_subject, local = subject.lower(), addr.lower().split("@")[0]
    bounce = (local in ("mailer-daemon", "postmaster", "mail-daemon") or msg.get_content_type() == "multipart/report"
              or any(k in low_subject for k in BOUNCE_SUBJECT))
    auto_header = str(msg.get("Auto-Submitted", "no")).lower() not in ("no", "")
    auto = (auto_header or msg.get("X-Autoreply") is not None or msg.get("X-Autorespond") is not None
            or str(msg.get("Precedence", "")).lower() in ("auto_reply", "bulk", "junk")
            or any(low_subject.startswith(k) for k in AUTO_SUBJECT))
    refs = ID_RE.findall(f"{msg.get('In-Reply-To', '')} {msg.get('References', '')}")
    extra = _mailbox_fields(msg, text)
    status = recipient = None
    if bounce:
        status, recipient = _dsn(msg)
        if not status:                            # rapport sans partie structurée : on cherche « 5.1.1 » dans le texte
            m = STATUS_RE.search(text or "")
            status = m.group(1) if m else None
    return {
        "message_id": (ID_RE.findall(str(msg.get("Message-ID", ""))) or [None])[0],
        "refs": list(dict.fromkeys(refs)),
        "all_ids": list(dict.fromkeys(ID_RE.findall(raw.decode("utf-8", "replace"))))[:60] if bounce else [],
        "from_email": addr.lower(), "from_name": name, "subject": subject[:300],
        "text": (text or "").strip()[:6000], "auto": auto and not bounce, "bounce": bounce,
        "bounce_status": status, "bounce_recipient": recipient,
        "thread_ref": thread_ref, **extra,
    }


def _header(msg, name: str) -> str:
    try:
        return str(msg.get(name, "") or "")
    except Exception:                             # en-tête mal formé : on l'ignore plutôt que de perdre l'email
        return ""


def _mailbox_fields(msg, text: str) -> dict:
    """Ce dont la boîte mail du CRM a besoin en plus : date, destinataires, en-têtes de liste, pièces jointes."""
    received = None
    try:
        received = parsedate_to_datetime(_header(msg, "Date"))
        if received and received.tzinfo is None:
            received = received.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        received = None
    files = []
    try:
        for part in msg.iter_attachments():
            if len(files) >= 20:
                break
            payload = part.get_payload(decode=True) or b""
            files.append({"name": (part.get_filename() or "sans nom")[:200], "size": len(payload),
                          "type": part.get_content_type()})
    except Exception:
        pass
    addrs = lambda h: [a.lower() for _, a in getaddresses([_header(msg, h)]) if a][:30]
    return {
        "date": received, "to": addrs("To"), "cc": addrs("Cc"),
        "in_reply_to": (ID_RE.findall(_header(msg, "In-Reply-To")) or [None])[0],
        "list_unsubscribe": bool(_header(msg, "List-Unsubscribe")), "list_id": _header(msg, "List-Id")[:200] or None,
        "precedence": _header(msg, "Precedence").strip().lower() or None,
        "auto_submitted": _header(msg, "Auto-Submitted").strip().lower() or None,
        "full_text": (text or "").strip()[:20000], "attachments": files,
    }


# ── SMTP / IMAP ───────────────────────────────────────────────────────────────

def _smtp_status(code: int, text) -> str:
    text = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text or "")
    m = STATUS_RE.search(text)
    return m.group(1) if m else f"{str(code)[0]}.0.0"


def smtp_error(e: Exception) -> MailError:
    """Traduit une erreur smtplib en erreur triée."""
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return AuthError("Identifiants refusés par le serveur mail (mot de passe d'application ?)")
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        code, text = next(iter(e.recipients.values()), (550, b""))
        status = _smtp_status(code, text)
        detail = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
        if status.startswith("4") or 400 <= code < 500:
            if status.startswith("4.5.3") or code == 452:
                return QuotaError(f"Trop de destinataires pour le serveur : {detail[:120]}", minutes=60)
            return TransientError(f"Adresse refusée temporairement ({code}) : {detail[:120]}", minutes=24 * 60,
                                  per_recipient=True)
        return RecipientError(f"Adresse du destinataire refusée ({code} {status})", permanent=status.startswith("5.1"),
                              status=status)
    if isinstance(e, smtplib.SMTPSenderRefused):
        return AuthError(f"Adresse d'envoi refusée par le serveur ({e.smtp_code})")
    if isinstance(e, smtplib.SMTPResponseException):
        code, status = e.smtp_code, _smtp_status(e.smtp_code, e.smtp_error)
        detail = e.smtp_error.decode("utf-8", "replace") if isinstance(e.smtp_error, bytes) else str(e.smtp_error)
        low = detail.lower()
        if status.startswith("5.4.5") or "quota" in low or "limit exceeded" in low:
            return QuotaError(f"Limite d'envoi atteinte : {detail[:120]}", minutes=6 * 60)
        if status.startswith("5.7"):
            return BlockedError(f"Message refusé par le serveur ({status}) : {detail[:120]}")
        if 400 <= code < 500 or status.startswith("4"):
            return TransientError(f"Serveur mail indisponible ({code}) : {detail[:120]}", minutes=30)
        return RecipientError(f"Envoi refusé ({code} {status}) : {detail[:120]}", status=status)
    if isinstance(e, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, OSError, socket.timeout)):
        return TransientError(f"Connexion SMTP impossible : {e}. Railway bloque le SMTP sortant hors offre Pro.")
    return TransientError(f"Envoi interrompu : {e}")


class SmtpMailer:
    def __init__(self, cfg: dict):
        self.cfg = cfg

    def _smtp(self):
        host, port = self.cfg.get("smtp_host") or "smtp.gmail.com", int(self.cfg.get("smtp_port") or 587)
        try:
            if port == 465:
                s = smtplib.SMTP_SSL(host, port, timeout=20)
            else:
                s = smtplib.SMTP(host, port, timeout=20)
                s.starttls()
            s.login(self.cfg.get("smtp_user") or self.cfg["email"], self.cfg["password"])
            return s
        except smtplib.SMTPAuthenticationError as e:
            raise smtp_error(e) from e
        except (OSError, smtplib.SMTPException) as e:
            raise TransientError(f"Connexion SMTP impossible ({host}:{port}) : {e}. "
                                 "Railway bloque le SMTP sortant hors offre Pro.") from e

    def send(self, msg: EmailMessage, thread_ref: str | None = None) -> dict:
        s = self._smtp()
        try:
            s.send_message(msg)
        except (smtplib.SMTPException, OSError) as e:
            raise smtp_error(e) from e
        finally:
            try:
                s.quit()
            except Exception:
                pass
        mid = msg["Message-ID"]
        return {"external_id": mid, "thread_ref": thread_ref or mid}

    def fetch_inbound(self, days: int = 3, seen: set | None = None) -> list[dict]:
        host = self.cfg.get("imap_host")
        if not host:
            return []
        since = datetime.now(timezone.utc) - timedelta(days=days)
        criteria = f"(SINCE {since.day:02d}-{MONTHS[since.month - 1]}-{since.year})"
        out = []
        try:
            box = imaplib.IMAP4_SSL(host, int(self.cfg.get("imap_port") or 993), timeout=30)
            box.login(self.cfg.get("imap_user") or self.cfg["email"], self.cfg["password"])
            box.select("INBOX", readonly=True)
            _, data = box.uid("search", None, criteria)
            for uid in (data[0] or b"").split()[-200:]:
                key = f"imap:{uid.decode()}"
                if seen is not None and key in seen:
                    continue
                _, parts = box.uid("fetch", uid, "(BODY.PEEK[])")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                if raw:
                    out.append({**parse_raw(raw), "key": key})
                if seen is not None:
                    seen.add(key)
            box.logout()
        except imaplib.IMAP4.error as e:
            if out:                              # coupure en cours de lecture : on rend ce qui est déjà marqué « vu »
                logger.warning(f"Lecture IMAP interrompue après {len(out)} message(s) : {e}")
                return out
            raise AuthError(f"Lecture de la boîte refusée (IMAP {host}) : {e}") from e
        except OSError as e:
            if out:
                logger.warning(f"Lecture IMAP interrompue après {len(out)} message(s) : {e}")
                return out
            raise TransientError(f"Lecture de la boîte impossible (IMAP {host}) : {e}") from e
        return out


# ── Gmail API ─────────────────────────────────────────────────────────────────

def gmail_error(r: httpx.Response) -> MailError:
    """Traduit une réponse d'erreur de l'API Gmail en erreur triée (code HTTP + error.errors[0].reason)."""
    code = r.status_code
    try:
        err = r.json().get("error", {})
        detail = err.get("message") or f"code {code}"
        reason = str((err.get("errors") or [{}])[0].get("reason", "") or err.get("status", "")).lower()
    except Exception:
        detail, reason = f"code {code}", ""
    low = detail.lower()
    if code == 401:
        return AuthError("Gmail a refusé l'accès : reconnecte le compte dans Réglages → Email")
    if code == 429 or reason in RATE_REASONS or "limit exceeded" in low or "quota" in low:
        daily = "daily" in reason or "daily" in low or "sending limit" in low
        return QuotaError(f"Gmail : limite d'envoi atteinte ({detail})", minutes=6 * 60 if daily else 60)
    if code == 403:
        return AuthError(f"Gmail : accès refusé ({detail}). Reconnecte le compte dans Réglages → Email")
    if code in (400, 404) and "thread" in low:
        return RecipientError(f"Gmail : fil de discussion introuvable ({detail})", thread=True)
    if code == 400 and ("precondition" in reason or "precondition" in low or "not enabled" in low):
        return AuthError(f"Gmail : la boîte ne peut pas envoyer ({detail})")
    if code == 400:                              # Invalid To header, adresse mal formée…
        return RecipientError(f"Gmail : adresse refusée ({detail})")
    if code >= 500 or code == 408:
        return TransientError(f"Gmail indisponible ({detail})", minutes=15)
    return MailError(f"Gmail : {detail}")


class GoogleMailer:
    def __init__(self, cfg: dict, http: httpx.Client | None = None):
        self.cfg = cfg
        self.http = http or httpx.Client(timeout=30)
        self._token = None

    def close(self):
        self.http.close()

    def _headers(self) -> dict:
        if not self._token:
            if not (self.cfg.get("refresh_token") and self.cfg.get("client_id") and self.cfg.get("client_secret")):
                raise AuthError("Compte Google non connecté (Réglages → Email)")
            try:
                r = self.http.post(TOKEN_URL, data={
                    "client_id": self.cfg["client_id"], "client_secret": self.cfg["client_secret"],
                    "refresh_token": self.cfg["refresh_token"], "grant_type": "refresh_token"})
            except httpx.HTTPError as e:
                raise TransientError(f"Google injoignable : {e}") from e
            if r.status_code >= 500:
                raise TransientError(f"Google indisponible (code {r.status_code})", minutes=15)
            if r.status_code != 200:
                raise AuthError("Connexion Google expirée ou révoquée : reconnecte le compte dans Réglages → Email")
            self._token = r.json()["access_token"]
        return {"Authorization": f"Bearer {self._token}"}

    def _call(self, method: str, path: str, **kw):
        for attempt in (1, 2):
            try:
                r = self.http.request(method, f"{GMAIL}{path}", headers=self._headers(), **kw)
            except httpx.HTTPError as e:
                raise TransientError(f"Gmail injoignable : {e}") from e
            if r.status_code == 401 and attempt == 1:
                self._token = None               # jeton d'accès expiré en cours de route : on en redemande un
                continue
            if r.status_code >= 400:
                raise gmail_error(r)
            return r.json()

    def send(self, msg: EmailMessage, thread_ref: str | None = None) -> dict:
        body = {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}
        if thread_ref:
            body["threadId"] = thread_ref
        try:
            sent = self._call("POST", "/messages/send", json=body)
        except RecipientError as e:
            if not (e.thread and thread_ref):
                raise
            body.pop("threadId")                 # fil supprimé côté Gmail : on envoie hors fil plutôt qu'échouer
            sent = self._call("POST", "/messages/send", json=body)
        external_id = msg["Message-ID"]
        try:                                   # Gmail peut réécrire le Message-ID : on relit le vrai
            meta = self._call("GET", f"/messages/{sent['id']}",
                              params={"format": "metadata", "metadataHeaders": "Message-ID"})
            for h in meta.get("payload", {}).get("headers", []):
                if h["name"].lower() == "message-id":
                    external_id = h["value"]
        except MailError:
            pass
        return {"external_id": external_id, "thread_ref": sent.get("threadId")}

    def fetch_inbound(self, days: int = 3, seen: set | None = None, max_messages: int = 500,
                      max_raw: int = 80) -> list[dict]:
        """Messages reçus ces derniers jours, y compris archivés ou rangés par un filtre (pas seulement
        la boîte de réception), avec pagination. Chaque message porte une clé « key » : l'appelant la retire
        de `seen` s'il n'a pas pu le traiter, pour le relire au passage suivant.

        Une lecture complète coûte 60 unités de quota Gmail : au plus `max_raw` par passage (le reste sera lu
        au passage suivant). Si Gmail coupe en cours de route (quota, panne), on rend ce qui a déjà été lu au
        lieu de tout perdre : ces messages sont déjà dans `seen` et ne seraient sinon jamais traités."""
        out, token, listed, fetched = [], None, 0, 0
        try:
            while listed < max_messages and fetched < max_raw:
                params = {"q": f"newer_than:{days}d -from:me -in:chats -in:drafts", "maxResults": 100}
                if token:
                    params["pageToken"] = token
                listing = self._call("GET", "/messages", params=params)
                for m in listing.get("messages", []):
                    listed += 1
                    key = f"gmail:{m['id']}"
                    if seen is not None and key in seen:
                        continue
                    if fetched >= max_raw:
                        break
                    fetched += 1
                    try:
                        full = self._call("GET", f"/messages/{m['id']}", params={"format": "raw"})
                    except TransientError as e:
                        logger.warning(f"Message {m['id']} illisible pour l'instant : {e}")
                        continue
                    except (QuotaError, AuthError):
                        raise
                    except MailError as e:           # supprimé entre-temps (404)… : on ne bute pas dessus à chaque passage
                        logger.warning(f"Message {m['id']} ignoré : {e}")
                        if seen is not None:
                            seen.add(key)
                        continue
                    mail = parse_raw(base64.urlsafe_b64decode(full["raw"] + "=="), thread_ref=full.get("threadId"))
                    if str(full.get("internalDate") or "").isdigit():      # date de réception chez Gmail
                        mail["date"] = datetime.fromtimestamp(int(full["internalDate"]) / 1000, tz=timezone.utc)
                    out.append({**mail, "key": key})
                    if seen is not None:
                        seen.add(key)
                token = listing.get("nextPageToken")
                if not token:
                    break
        except MailError as e:
            if not out:
                raise
            logger.warning(f"Lecture de la boîte interrompue, {len(out)} message(s) déjà lu(s) traités : {e}")
        return out


def get_mailer(cfg: dict | None = None):
    cfg = cfg or load_config()
    if not cfg:
        raise AuthError("Aucune boîte mail connectée (Réglages → Email)")
    return GoogleMailer(cfg) if cfg["mode"] == "google" else SmtpMailer(cfg)

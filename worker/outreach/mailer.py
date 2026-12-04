"""Envoi et lecture des emails. Deux modes, choisis dans Réglages → Email :
  google : API Gmail en HTTPS (fonctionne sur toutes les offres Railway)
  smtp   : SMTP + IMAP classiques (Railway bloque le SMTP sortant hors offre Pro)
"""
import base64
import email
import email.policy
import imaplib
import logging
import os
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr

import httpx

from database import get_setting

logger = logging.getLogger(__name__)

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ID_RE = re.compile(r"<[^<>\s]+@[^<>\s]+>")
AUTO_SUBJECT = ("réponse automatique", "reponse automatique", "automatic reply", "out of office",
                "absence", "absent", "auto:", "autoreply")
BOUNCE_SUBJECT = ("undeliver", "delivery status notification", "non remis", "échec de la remise",
                  "mail delivery failed", "returned mail", "delivery failure", "address not found")


class MailError(RuntimeError):
    pass


def load_config() -> dict | None:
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


def compose(cfg: dict, to_email: str, to_name: str, subject: str, body: str,
            reply_to_id: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((cfg.get("from_name") or "Fitted", cfg["email"]))
    msg["To"] = formataddr((to_name or "", to_email))
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=cfg["email"].split("@")[-1])
    if reply_to_id:
        msg["In-Reply-To"] = reply_to_id
        msg["References"] = reply_to_id
    msg.set_content(body)
    html = "".join(f"<p style='margin:0 0 12px'>{_esc(p).replace(chr(10), '<br>')}</p>"
                   for p in body.split("\n\n") if p.strip())
    msg.add_alternative(f"<div style='font-family:Arial,sans-serif;font-size:14px;line-height:1.5;color:#111'>{html}</div>",
                        subtype="html")
    return msg


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── Lecture d'un email brut ───────────────────────────────────────────────────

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
                text = re.sub(r"<(br|/p|/div)[^>]*>", "\n", text, flags=re.I)
                text = re.sub(r"<[^>]+>", "", text)
    except Exception:
        text = ""
    low_subject, local = subject.lower(), addr.lower().split("@")[0]
    bounce = (local in ("mailer-daemon", "postmaster") or msg.get_content_type() == "multipart/report"
              or any(k in low_subject for k in BOUNCE_SUBJECT))
    auto_header = str(msg.get("Auto-Submitted", "no")).lower() not in ("no", "")
    auto = (auto_header or msg.get("X-Autoreply") is not None or msg.get("X-Autorespond") is not None
            or str(msg.get("Precedence", "")).lower() in ("auto_reply", "bulk", "junk")
            or any(low_subject.startswith(k) for k in AUTO_SUBJECT))
    refs = ID_RE.findall(f"{msg.get('In-Reply-To', '')} {msg.get('References', '')}")
    return {
        "message_id": (ID_RE.findall(str(msg.get("Message-ID", ""))) or [None])[0],
        "refs": list(dict.fromkeys(refs)),
        "all_ids": list(dict.fromkeys(ID_RE.findall(raw.decode("utf-8", "replace"))))[:60] if bounce else [],
        "from_email": addr.lower(), "from_name": name, "subject": subject[:300],
        "text": (text or "").strip()[:6000], "auto": auto and not bounce, "bounce": bounce,
        "thread_ref": thread_ref,
    }


# ── SMTP / IMAP ───────────────────────────────────────────────────────────────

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
            raise MailError("Identifiants refusés par le serveur mail (mot de passe d'application ?)") from e
        except (OSError, smtplib.SMTPException) as e:
            raise MailError(f"Connexion SMTP impossible ({host}:{port}) : {e}. "
                            "Railway bloque le SMTP sortant hors offre Pro.") from e

    def send(self, msg: EmailMessage, thread_ref: str | None = None) -> dict:
        s = self._smtp()
        try:
            s.send_message(msg)
        except smtplib.SMTPRecipientsRefused as e:
            raise MailError("Adresse du destinataire refusée") from e
        except smtplib.SMTPException as e:
            raise MailError(f"Envoi refusé : {e}") from e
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
                    out.append(parse_raw(raw))
                if seen is not None:
                    seen.add(key)
            box.logout()
        except (imaplib.IMAP4.error, OSError) as e:
            raise MailError(f"Lecture de la boîte impossible (IMAP {host}) : {e}") from e
        return out


# ── Gmail API ─────────────────────────────────────────────────────────────────

class GoogleMailer:
    def __init__(self, cfg: dict, http: httpx.Client | None = None):
        self.cfg = cfg
        self.http = http or httpx.Client(timeout=30)
        self._token = None

    def _headers(self) -> dict:
        if not self._token:
            if not (self.cfg.get("refresh_token") and self.cfg.get("client_id") and self.cfg.get("client_secret")):
                raise MailError("Compte Google non connecté (Réglages → Email)")
            r = self.http.post(TOKEN_URL, data={
                "client_id": self.cfg["client_id"], "client_secret": self.cfg["client_secret"],
                "refresh_token": self.cfg["refresh_token"], "grant_type": "refresh_token"})
            if r.status_code != 200:
                raise MailError("Connexion Google expirée ou révoquée : reconnecte le compte dans Réglages → Email")
            self._token = r.json()["access_token"]
        return {"Authorization": f"Bearer {self._token}"}

    def _call(self, method: str, path: str, **kw):
        r = self.http.request(method, f"{GMAIL}{path}", headers=self._headers(), **kw)
        if r.status_code >= 400:
            try:
                detail = r.json()["error"]["message"]
            except Exception:
                detail = f"code {r.status_code}"
            raise MailError(f"Gmail : {detail}")
        return r.json()

    def send(self, msg: EmailMessage, thread_ref: str | None = None) -> dict:
        body = {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}
        if thread_ref:
            body["threadId"] = thread_ref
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

    def fetch_inbound(self, days: int = 3, seen: set | None = None) -> list[dict]:
        listing = self._call("GET", "/messages", params={"q": f"in:inbox newer_than:{days}d", "maxResults": 100})
        out = []
        for m in listing.get("messages", []):
            key = f"gmail:{m['id']}"
            if seen is not None and key in seen:
                continue
            full = self._call("GET", f"/messages/{m['id']}", params={"format": "raw"})
            out.append(parse_raw(base64.urlsafe_b64decode(full["raw"] + "=="), thread_ref=full.get("threadId")))
            if seen is not None:
                seen.add(key)
        return out


def get_mailer(cfg: dict | None = None):
    cfg = cfg or load_config()
    if not cfg:
        raise MailError("Aucune boîte mail connectée (Réglages → Email)")
    return GoogleMailer(cfg) if cfg["mode"] == "google" else SmtpMailer(cfg)

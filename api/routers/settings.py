"""Réglages : boîte mail (Google ou SMTP/IMAP) et clés des services externes.
Les secrets sont chiffrés en base et ne ressortent jamais de l'API."""
import hashlib
import hmac
import imaplib
import os
import smtplib
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import vault
import demo
from db import execute, get_setting, is_demo, set_setting

router = APIRouter()
public_router = APIRouter()          # retour OAuth Google : appelé par le navigateur, sans clé admin

INTEGRATION_KEYS = ["hiker_api_key", "outscraper_api_key", "meta_access_token", "instagram_username", "instagram_password",
                    "openrouter_api_key", "groq_api_key", "gemini_api_key", "cloudflare_api_token", "cloudflare_account_id",
                    "sambanova_api_key", "nvidia_api_key", "zai_api_key"]

# Fournisseurs d'IA gratuite : copie légère de PROVIDERS (worker/llm.py), pour l'affichage quand le robot
# n'a encore rien publié. Le robot reste la référence (budget et modèles publiés par son heartbeat).
LLM_PROVIDERS = {
    "groq":       {"keys": ["groq_api_key"], "budget": 240, "trains": False},
    "gemini":     {"keys": ["gemini_api_key"], "budget": 250, "trains": False},
    "cloudflare": {"keys": ["cloudflare_api_token", "cloudflare_account_id"], "budget": 150, "trains": False},
    "ovhcloud":   {"keys": [], "budget": 200, "trains": False},          # accès anonyme, à activer
    "sambanova":  {"keys": ["sambanova_api_key"], "budget": 40, "trains": False},
    "nvidia":     {"keys": ["nvidia_api_key"], "budget": 300, "trains": True},
    "zai":        {"keys": ["zai_api_key"], "budget": 200, "trains": True},
    "openrouter": {"keys": ["openrouter_api_key"], "budget": 45, "trains": True},
}
LLM_DEFAULT_ORDER = ["groq", "gemini", "cloudflare", "ovhcloud", "sambanova", "nvidia", "zai", "openrouter"]
SCOPES = "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly"
SMTP_BLOCKED = ("Connexion au serveur d'envoi impossible. Railway bloque le SMTP sortant hors offre Pro : "
                "utilise la connexion Google, ou passe le projet en Pro.")


class SmtpSettings(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    password: Optional[str] = Field(None, max_length=300)
    smtp_host: str = Field(min_length=3, max_length=200)
    smtp_port: int = Field(587, ge=1, le=65535)
    imap_host: str = Field("", max_length=200)
    imap_port: int = Field(993, ge=1, le=65535)


class MailPrefs(BaseModel):
    from_name: str = Field("Fitted", max_length=80)
    signature: str = Field("", max_length=1000)
    daily_limit: int = Field(40, ge=1, le=300)


class LlmPrefs(BaseModel):
    order: Optional[list[str]] = Field(None, max_length=20)
    exclude_training: Optional[bool] = None
    keyless: Optional[list[str]] = Field(None, max_length=20)
    budgets: Optional[dict[str, int]] = None


class GoogleApp(BaseModel):
    client_id: str = Field(min_length=10, max_length=300)
    client_secret: Optional[str] = Field(None, max_length=300)


def need_vault():
    if not vault.available():
        raise HTTPException(503, "SECRETS_KEY n'est pas configurée sur l'API : impossible d'enregistrer un secret")


def api_url(request: Request) -> str:
    if os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
        return f"https://{os.environ['RAILWAY_PUBLIC_DOMAIN']}"
    return str(request.base_url).rstrip("/")


def dashboard_url() -> str:
    if os.environ.get("DASHBOARD_URL"):
        return os.environ["DASHBOARD_URL"].rstrip("/")
    if os.environ.get("RAILWAY_SERVICE_DASHBOARD_URL"):
        return f"https://{os.environ['RAILWAY_SERVICE_DASHBOARD_URL']}"
    return "http://localhost:5173"


def sign_state() -> str:
    ts = str(int(time.time()))
    sig = hmac.new(os.environ.get("API_SECRET_KEY", "").encode(), ts.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{ts}.{sig}"


def check_state(state: str) -> bool:
    try:
        ts, sig = state.split(".")
        expected = hmac.new(os.environ.get("API_SECRET_KEY", "").encode(), ts.encode(), hashlib.sha256).hexdigest()[:32]
        return hmac.compare_digest(sig, expected) and time.time() - int(ts) < 900
    except ValueError:
        return False


def test_smtp(email: str, password: str, host: str, port: int) -> str | None:
    try:
        if port == 465:
            s = smtplib.SMTP_SSL(host, port, timeout=12)
        else:
            s = smtplib.SMTP(host, port, timeout=12)
            s.starttls()
        s.login(email, password)
        s.quit()
        return None
    except smtplib.SMTPAuthenticationError:
        return "Identifiants refusés par le serveur d'envoi. Avec Gmail, il faut un « mot de passe d'application »."
    except (OSError, smtplib.SMTPException):
        return SMTP_BLOCKED


def test_imap(email: str, password: str, host: str, port: int) -> str | None:
    try:
        box = imaplib.IMAP4_SSL(host, port, timeout=12)
        box.login(email, password)
        box.logout()
        return None
    except imaplib.IMAP4.error:
        return "Identifiants refusés par le serveur de réception (IMAP)."
    except OSError as e:
        return f"Serveur de réception injoignable ({host}) : {e}"


def unipile_flags() -> dict:
    """Messageries Unipile : configurées ? compte LinkedIn prêt (source « LinkedIn » du prospecteur) ?"""
    from routers.unipile import get_key, linkedin_ready
    return {"unipile": bool(get_key("unipile_dsn") and get_key("unipile_api_key")), "unipile_linkedin": linkedin_ready()}


def unipile_alerts() -> list:
    from routers.unipile import alerts
    return alerts()


@router.get("")
def get_settings(request: Request):
    if is_demo():
        return demo.settings()
    mail, mail_secret = get_setting("mail")
    google, google_secret = get_setting("google_oauth")
    _, keys = get_setting("integrations")
    worker, _ = get_setting("worker_status")
    seen = worker.get("seen_at")
    online = False
    if seen:
        online = (datetime.now(timezone.utc) - datetime.fromisoformat(seen)).total_seconds() < 180
    worker_keys = worker.get("keys") or {}
    now = datetime.now(timezone.utc).isoformat()

    def pause(key):
        """Pause en cours d'un canal d'envoi (posée par le worker après un blocage), sinon None."""
        h, _ = get_setting(key)
        if (h.get("paused_until") or "") > now:
            return {"state": h.get("state"), "message": h.get("message"), "at": h.get("at"), "until": h["paused_until"]}
        return None

    return {
        "secrets_ready": vault.available(),
        "mail": {
            **{k: mail.get(k) for k in ("mode", "email", "smtp_host", "smtp_port", "imap_host", "imap_port", "connected_at")},
            "from_name": mail.get("from_name", "Fitted"), "signature": mail.get("signature", ""),
            "daily_limit": mail.get("daily_limit", 40),
            "connected": bool(mail.get("mode") and (mail_secret.get("password") or mail_secret.get("refresh_token"))),
        },
        "google": {"client_id": google.get("client_id") or os.environ.get("GMAIL_CLIENT_ID", ""),
                   "has_secret": bool(google_secret.get("client_secret") or os.environ.get("GMAIL_CLIENT_SECRET")),
                   "redirect_uri": f"{api_url(request)}/oauth/google/callback"},
        "integrations": {**{k: bool(keys.get(k) or worker_keys.get(k)) for k in INTEGRATION_KEYS}, **unipile_flags()},
        "pauses": {"mail": pause("mail_health"), "dm": pause("dm_health"), "unipile": unipile_alerts()},
        "worker": {"online": online, "seen_at": seen, "mail": worker.get("mail", False)},
        "llm": llm_block(keys, worker_keys, worker, now),
    }


def llm_prefs() -> dict:
    p, _ = get_setting("llm_prefs")
    return {"order": [i for i in (p.get("order") or []) if i in LLM_PROVIDERS],
            "exclude_training": bool(p.get("exclude_training")),
            "keyless": [i for i in (p.get("keyless") or []) if i in LLM_PROVIDERS],
            "budgets": {k: int(v) for k, v in (p.get("budgets") or {}).items() if k in LLM_PROVIDERS}}


def llm_block(keys: dict, worker_keys: dict, worker: dict, now: str) -> dict:
    """État de l'IA gratuite, fournisseur par fournisseur, dans l'ordre où le robot les essaie."""
    state, _ = get_setting("llm_state")
    prefs = llm_prefs()
    published = (worker.get("llm") or {}).get("providers") or {}
    today = state.get("day") == now[:10]
    # Ancien format (OpenRouter seul, tout à la racine) : repris comme l'état d'OpenRouter.
    pstates = state.get("providers") if "providers" in state else ({"openrouter": state} if state else {})
    ids = prefs["order"] + [i for i in LLM_DEFAULT_ORDER if i not in prefs["order"]]
    ids = sorted(ids, key=lambda i: LLM_PROVIDERS[i]["trains"])
    providers = []
    for pid in ids:
        meta, pub, ps = LLM_PROVIDERS[pid], published.get(pid) or {}, pstates.get(pid) or {}
        have = [bool(keys.get(k) or worker_keys.get(k)) for k in meta["keys"]]
        configured = pid in prefs["keyless"] if not meta["keys"] else all(have)
        budget = prefs["budgets"][pid] if pid in prefs["budgets"] else pub.get("budget") or (
            int(os.environ.get("LLM_DAILY_REQUESTS", "45")) if pid == "openrouter" else meta["budget"])
        providers.append({
            "id": pid, "configured": configured, "partial": any(have) and not all(have), "keyless": not meta["keys"],
            "trains": meta["trains"], "excluded": prefs["exclude_training"] and meta["trains"],
            "budget": budget, "models": ps.get("model_list") or pub.get("models") or [],
            "models_count": ps.get("models") or len(pub.get("models") or []),
            "requests_today": ps.get("requests", 0) if today else 0, "calls_today": ps.get("calls", 0) if today else 0,
            "cooling": sorted(m for m, until in (ps.get("cooldown") or {}).items() if until > now),
            "paused_until": ps.get("paused_until") if (ps.get("paused_until") or "") > now else None,
            "last_model": ps.get("last_model"), "last_ok_at": ps.get("last_ok_at"), "last_error": ps.get("last_error"),
        })
    active = [p for p in providers if p["configured"] and not p["excluded"]]
    return {
        "providers": providers, "order": ids, "exclude_training": prefs["exclude_training"], "keyless": prefs["keyless"],
        "active": len(active), "budget": sum(p["budget"] for p in active),
        "models": sum(p["models_count"] for p in active),
        "requests_today": sum(p["requests_today"] for p in providers),
        "calls_today": sum(p["calls_today"] for p in providers),
        "cooling": [f"{p['id']}:{m}" for p in active for m in p["cooling"]],
        "paused_until": state.get("paused_until") if (state.get("paused_until") or "") > now else None,
        "last_model": state.get("last_model"), "last_provider": state.get("last_provider"),
        "last_ok_at": state.get("last_ok_at"), "last_error": state.get("last_error"),
    }


@router.put("/llm")
def save_llm_prefs(body: LlmPrefs):
    """Ordre des fournisseurs, exclusion de ceux qui entraînent sur les données, accès anonymes, budgets."""
    current, _ = get_setting("llm_prefs")
    data = body.model_dump(exclude_none=True)
    for k in ("order", "keyless"):
        if k in data:
            unknown = [i for i in data[k] if i not in LLM_PROVIDERS]
            if unknown:
                raise HTTPException(400, f"Fournisseur inconnu : {', '.join(unknown)}")
            data[k] = list(dict.fromkeys(data[k]))
    if "keyless" in data and any(LLM_PROVIDERS[i]["keys"] for i in data["keyless"]):
        raise HTTPException(400, "Ce fournisseur demande une clé")
    if "budgets" in data:
        bad = [k for k, v in data["budgets"].items() if k not in LLM_PROVIDERS or not 0 <= v <= 100000]
        if bad:
            raise HTTPException(400, f"Budget invalide : {', '.join(bad)}")
        data["budgets"] = {**(current.get("budgets") or {}), **data["budgets"]}
    set_setting("llm_prefs", {**current, **data}, {})
    return {"ok": True, **llm_prefs()}


@router.put("/mail/smtp")
def save_smtp(body: SmtpSettings):
    need_vault()
    mail, secret = get_setting("mail")
    password = body.password or (secret.get("password") if mail.get("mode") == "smtp" else None)
    if not password:
        raise HTTPException(400, "Le mot de passe est obligatoire")
    error = test_smtp(body.email, password, body.smtp_host, body.smtp_port)
    if not error and body.imap_host:
        error = test_imap(body.email, password, body.imap_host, body.imap_port)
    if error:
        raise HTTPException(400, error)
    public = {**mail, "mode": "smtp", "email": body.email.strip().lower(), "smtp_host": body.smtp_host.strip(),
              "smtp_port": body.smtp_port, "imap_host": body.imap_host.strip(), "imap_port": body.imap_port,
              "connected_at": datetime.now(timezone.utc).isoformat()}
    set_setting("mail", public, {"password": password})
    set_setting("mail_health", {"state": "ok"}, {})        # boîte reconnectée : on lève la pause éventuelle
    return {"ok": True, "warning": None if body.imap_host else "Sans serveur IMAP, les réponses ne seront pas détectées."}


@router.put("/mail/prefs")
def save_prefs(body: MailPrefs):
    mail, _ = get_setting("mail")
    set_setting("mail", {**mail, **body.model_dump()})
    return {"ok": True}


@router.delete("/mail", status_code=204)
def disconnect_mail():
    mail, _ = get_setting("mail")
    keep = {k: mail[k] for k in ("from_name", "signature", "daily_limit") if k in mail}
    set_setting("mail", keep, {})


@router.put("/google")
def save_google_app(body: GoogleApp):
    need_vault()
    _, secret = get_setting("google_oauth")
    client_secret = body.client_secret or secret.get("client_secret")
    if not client_secret and not os.environ.get("GMAIL_CLIENT_SECRET"):
        raise HTTPException(400, "Le code secret du client est obligatoire")
    set_setting("google_oauth", {"client_id": body.client_id.strip()}, {"client_secret": client_secret} if client_secret else {})
    return {"ok": True}


def google_app() -> tuple[str, str]:
    public, secret = get_setting("google_oauth")
    return (public.get("client_id") or os.environ.get("GMAIL_CLIENT_ID", ""),
            secret.get("client_secret") or os.environ.get("GMAIL_CLIENT_SECRET", ""))


@router.get("/google/url")
def google_url(request: Request):
    need_vault()
    client_id, client_secret = google_app()
    if not client_id or not client_secret:
        raise HTTPException(400, "Renseigne d'abord l'identifiant et le code secret du client Google")
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client_id, "redirect_uri": f"{api_url(request)}/oauth/google/callback",
        "response_type": "code", "scope": SCOPES, "access_type": "offline", "prompt": "consent",
        "state": sign_state()})}


@public_router.get("/oauth/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    back = f"{dashboard_url()}/settings"
    if error or not code:
        return RedirectResponse(f"{back}?mail=refuse")
    if not check_state(state):
        return RedirectResponse(f"{back}?mail=expire")
    client_id, client_secret = google_app()
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=20, data={
        "code": code, "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": f"{api_url(request)}/oauth/google/callback", "grant_type": "authorization_code"})
    tokens = r.json() if r.status_code == 200 else {}
    if not tokens.get("refresh_token"):
        return RedirectResponse(f"{back}?mail=erreur")
    profile = httpx.get("https://gmail.googleapis.com/gmail/v1/users/me/profile", timeout=20,
                        headers={"Authorization": f"Bearer {tokens['access_token']}"})
    email = profile.json().get("emailAddress") if profile.status_code == 200 else None
    if not email:
        return RedirectResponse(f"{back}?mail=erreur")
    mail, _ = get_setting("mail")
    keep = {k: mail[k] for k in ("from_name", "signature", "daily_limit") if k in mail}
    set_setting("mail", {**keep, "mode": "google", "email": email.lower(),
                         "connected_at": datetime.now(timezone.utc).isoformat()},
                {"refresh_token": tokens["refresh_token"]})
    set_setting("mail_health", {"state": "ok"}, {})
    return RedirectResponse(f"{back}?mail=ok")


@router.put("/integrations")
def save_integrations(body: dict):
    need_vault()
    _, secret = get_setting("integrations")
    for k in INTEGRATION_KEYS:
        if k in body:
            v = str(body[k] or "").strip()[:500]
            if v:
                secret[k] = v
            else:
                secret.pop(k, None)
    set_setting("integrations", {}, secret)
    if "instagram_username" in body or "instagram_password" in body:
        execute("DELETE FROM settings WHERE key = 'instagram_session'")
    return {"ok": True}

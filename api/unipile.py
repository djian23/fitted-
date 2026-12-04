"""Client Unipile (API v1) : LinkedIn, Instagram et WhatsApp, pour l'API et le robot.

Fichier identique dans api/ et worker/ (comme vault.py) : un test vérifie que les deux copies sont les mêmes.
Aucune dépendance à la base, sauf les fonctions qui reçoivent explicitement le module `db` (fetchone, fetchall,
execute : worker/database.py ou api/db.py, mêmes signatures).

Référence : https://developer.unipile.com (v1, en-tête X-API-KEY, DSN « apiXX.unipile.com:PORT »).
Les points non documentés sont traités de façon défensive (les deux formes acceptées, normalisation de notre côté) :
préfixe « errors/ » des types d'erreur, clé « url » du lien hébergé, présence d'is_sender, format des numéros WhatsApp.
"""
import math
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import httpx

TIMEOUT = httpx.Timeout(25.0, connect=10.0)
PROVIDERS = ("LINKEDIN", "INSTAGRAM", "WHATSAPP")
CHANNEL_OF = {"LINKEDIN": "linkedin", "INSTAGRAM": "instagram_dm", "WHATSAPP": "whatsapp"}
PROVIDER_OF = {v: k for k, v in CHANNEL_OF.items()}
PROVIDER_LABEL = {"LINKEDIN": "LinkedIn", "INSTAGRAM": "Instagram", "WHATSAPP": "WhatsApp"}
BAD_STATUSES = ("CREDENTIALS", "ERROR", "STOPPED", "PERMISSIONS", "DELETED")

# ── Quotas prudents, par compte et par jour (heure de Paris) ──────────────────
# Modifiables dans Réglages → Messageries, jamais au-delà du plafond. Moitié pendant les 7 jours qui suivent la connexion.
QUOTAS = {
    "linkedin_invite":   {"provider": "LINKEDIN", "default": 20, "max": 80, "label": "Invitations LinkedIn par jour"},
    "linkedin_message":  {"provider": "LINKEDIN", "default": 40, "max": 100, "label": "Messages LinkedIn par jour"},
    "instagram_dm":      {"provider": "INSTAGRAM", "default": 20, "max": 80, "label": "DM Instagram par jour"},
    "instagram_dm_hour": {"provider": "INSTAGRAM", "default": 8, "max": 10, "label": "DM Instagram par heure", "hourly": True},
    "whatsapp_chat":     {"provider": "WHATSAPP", "default": 10, "max": 30, "label": "Nouvelles conversations WhatsApp par jour"},
}
RAMP_DAYS = 7
# Plafonds fixes (consultations et recherches LinkedIn), par compte et par jour
LIMITS = {"linkedin_profile": 80, "linkedin_company": 80, "search_rows_classic": 1000, "search_rows_sales_navigator": 2500}
NOTE_MAX, NOTE_MAX_FREE = 300, 200
WA_SUFFIX = "@s.whatsapp.net"


# ── Erreurs ───────────────────────────────────────────────────────────────────

class UnipileError(RuntimeError):
    """Erreur Unipile ; `type` sans le préfixe « errors/ »."""

    def __init__(self, message: str, status: int | None = None, type_: str | None = None, retry_after: int | None = None):
        super().__init__(message)
        self.status, self.type, self.retry_after = status, type_, retry_after


class ConfigError(UnipileError):
    """DSN ou clé absents, ou refusés par Unipile."""


class AccountError(UnipileError):
    """Le compte d'envoi est en cause (déconnecté, restreint, action demandée) : pause du canal de ce compte."""


class QuotaError(UnipileError):
    """Limite du réseau atteinte : on reporte, personne n'est pénalisé."""


class RecipientError(UnipileError):
    """Le destinataire est en cause : l'étape est passée pour ce prospect, sans nouvel essai."""


class TransientError(UnipileError):
    """Panne réseau ou côté Unipile : nouvel essai plus tard."""


ACCOUNT_TYPES = {"disconnected_account", "account_restricted", "action_required", "password_reset_required",
                 "invalid_account", "disconnected_feature", "expired_credentials", "checkpoint_error",
                 "multiple_sessions", "invalid_checkpoint_solution", "wrong_account", "session_mismatch",
                 "account_mismatch", "unknown_authentication_context", "invalid_proxy_credentials"}
QUOTA_TYPES = {"cannot_resend_yet", "limit_exceeded", "cannot_resend_within_24hrs", "connection_limit_reached",
               "too_many_requests", "insufficient_credits"}
# Limites hebdomadaires du réseau (invitations) : reportées d'une semaine
WEEKLY_TYPES = {"cannot_resend_yet", "limit_exceeded", "connection_limit_reached"}
RECIPIENT_TYPES = {"invalid_recipient", "blocked_recipient", "user_unreachable", "cannot_invite_attendee",
                   "already_invited_recently", "no_connection_with_recipient", "not_allowed_inmail", "cant_send_message",
                   "resource_not_found", "invalid_resource_identifier", "action_already_performed", "already_connected"}


def error_type(body) -> str:
    t = str((body or {}).get("type") or "") if isinstance(body, dict) else ""
    return t.split("/")[-1].strip().lower()


def classify(status: int, body=None, context: str = "") -> UnipileError:
    """Trie une réponse en erreur : compte, quota, destinataire, passagère ou autre."""
    t = error_type(body)
    detail = ""
    if isinstance(body, dict):
        detail = str(body.get("detail") or body.get("title") or body.get("message") or "")[:200]
    retry = None
    if isinstance(body, dict):
        try:
            retry = int(body.get("retry_after")) if body.get("retry_after") is not None else None
        except (TypeError, ValueError):
            retry = None
    label = f"{context} : " if context else ""
    msg = f"{label}{t or 'erreur'} ({status}){f' : {detail}' if detail else ''}"
    if t in ACCOUNT_TYPES:
        return AccountError(msg, status, t, retry)
    if t in QUOTA_TYPES or status == 429:
        return QuotaError(msg, status, t or "too_many_requests", retry)
    if t in RECIPIENT_TYPES or status == 404:
        return RecipientError(msg, status, t or "resource_not_found", retry)
    if status in (401, 403):
        if t in ("feature_not_subscribed", "subscription_required", "insufficient_permissions", "resource_access_restricted"):
            return RecipientError(msg, status, t, retry)              # action non permise par l'abonnement : pas le compte
        return AccountError(msg, status, t, retry)
    if status >= 500 or status in (408, 425):
        return TransientError(msg, status, t, retry)
    return UnipileError(msg, status, t, retry)


def account_state(acc: dict) -> str:
    """État d'un compte lu dans sources[].status (pas de champ d'état à la racine). Le pire l'emporte."""
    statuses = [str(s.get("status") or "").upper() for s in (acc.get("sources") or []) if isinstance(s, dict)]
    if not statuses and acc.get("status"):
        statuses = [str(acc["status"]).upper()]
    for bad in ("CREDENTIALS", "PERMISSIONS", "ERROR", "STOPPED", "DELETED", "CONNECTING"):
        if bad in statuses:
            return bad
    return "OK" if "OK" in statuses else (statuses[0] if statuses else "CONNECTING")


def account_info(acc: dict) -> dict:
    """Ce que le CRM garde d'un compte (GET /accounts)."""
    im = ((acc.get("connection_params") or {}).get("im") or {})
    provider = str(acc.get("type") or "").upper()
    username = im.get("publicIdentifier") or im.get("username") or im.get("phone_number") or None
    premium = [str(x).lower() for x in (im.get("premiumFeatures") or []) if x]
    return {"account_id": acc.get("id"), "provider": provider, "name": acc.get("name") or username,
            "username": username, "own_id": im.get("id") or None, "status": account_state(acc), "premium": premium,
            "created_at": acc.get("created_at")}


# ── Petits outils ─────────────────────────────────────────────────────────────

def normalize_dsn(dsn: str | None) -> str | None:
    """« https://api8.unipile.com:13851/api/v1 » → « api8.unipile.com:13851 »."""
    v = re.sub(r"^[a-z]+://", "", (dsn or "").strip().lower()).split("/")[0].strip()
    return v if re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}(:\d{2,5})?", v) else None


def public_identifier(url: str | None) -> str | None:
    """« https://www.linkedin.com/in/camille-exemple/ » → « camille-exemple ». Accepte aussi l'identifiant seul."""
    v = (url or "").strip()
    if not v:
        return None
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", v, re.I)
    if m:
        v = m.group(1)
    elif "/" in v or "linkedin.com" in v.lower():
        return None                                   # page entreprise, école… : pas un profil
    v = unquote(v).strip().strip("@").lower()
    return v if re.fullmatch(r"[\w\-.%]{2,100}", v) else None


def company_identifier(url: str | None) -> str | None:
    m = re.search(r"linkedin\.com/company/([^/?#\s]+)", url or "", re.I)
    return m.group(1).lower() if m else None


def profile_url(identifier: str | None) -> str | None:
    return f"https://www.linkedin.com/in/{identifier}/" if identifier else None


def wa_attendee(e164: str | None) -> str | None:
    """« +33 6 00 00 00 12 » → « 33600000012@s.whatsapp.net » (chiffres seuls, indicatif compris)."""
    digits = re.sub(r"\D", "", e164 or "")
    return f"{digits}{WA_SUFFIX}" if 8 <= len(digits) <= 15 else None


def wa_number(provider_id: str | None) -> str | None:
    """« 33600000012@s.whatsapp.net » → « +33600000012 » ; None pour un identifiant « @lid » (sans numéro)."""
    v = (provider_id or "").strip().lower()
    if v.endswith("@lid"):
        return None
    digits = re.sub(r"\D", "", v.split("@")[0])
    return f"+{digits}" if 8 <= len(digits) <= 15 else None


def instagram_handle(url: str | None) -> str | None:
    m = re.search(r"instagram\.com/([a-z0-9_.]{1,30})", url or "", re.I)
    return m.group(1).lower() if m else None


def truncate(text: str, limit: int) -> str:
    """Coupe proprement (fin de phrase ou de mot) sous la limite de caractères."""
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in (". ", "? ", "! ", "\n"):
        i = cut.rfind(sep)
        if i >= limit * 0.6:
            return cut[:i + 1].strip()
    i = cut.rfind(" ")
    return (cut[:i] if i > limit * 0.5 else cut[:limit - 1]).rstrip(" ,;:") + "…"


def note_limit(premium) -> int:
    """Note d'invitation : 300 caractères, 200 pour un compte sans abonnement payant."""
    return NOTE_MAX if any(p in ("premium", "sales_navigator", "recruiter") for p in (premium or [])) else NOTE_MAX_FREE


def quota(account: dict, action: str, now: datetime | None = None) -> int:
    """Quota effectif : réglage du compte (plafonné) ou défaut, divisé par deux pendant la montée en charge."""
    q = QUOTAS[action]
    custom = (account.get("quotas") or {}).get(action)
    try:
        value = int(custom) if custom is not None else q["default"]
    except (TypeError, ValueError):
        value = q["default"]
    value = max(0, min(value, q["max"]))
    if ramping(account, now):
        value = max(1, math.floor(value / 2)) if value else 0
    return value


def ramping(account: dict, now: datetime | None = None) -> bool:
    at = account.get("connected_at")
    if isinstance(at, str):
        try:
            at = datetime.fromisoformat(at.replace("Z", "+00:00"))
        except ValueError:
            at = None
    now = now or datetime.now(timezone.utc)
    return bool(at) and now - at < timedelta(days=RAMP_DAYS)


# ── Événements reçus (webhook ou interrogation), mis à plat ──────────────────

def _s(v) -> str | None:
    return str(v).strip() if v not in (None, "") else None


def parse_webhook(payload: dict) -> dict | None:
    """Corps d'un webhook Unipile → événement normalisé {kind, key, …} ; None si inconnu."""
    if not isinstance(payload, dict):
        return None
    st = payload.get("AccountStatus") or payload.get("account_status")
    if isinstance(st, dict):
        status = str(st.get("message") or st.get("status") or "").upper()
        bucket = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
        return {"kind": "account_status", "key": f"acc:{st.get('account_id')}:{status}:{bucket}",
                "account_id": _s(st.get("account_id")), "account_type": _s(st.get("account_type")), "status": status}
    event = str(payload.get("event") or "").lower()
    if event == "new_relation":
        ident = payload.get("user_provider_id") or payload.get("user_public_identifier")
        return {"kind": "relation", "key": f"rel:{payload.get('account_id')}:{ident}",
                "account_id": _s(payload.get("account_id")), "provider_id": _s(payload.get("user_provider_id")),
                "public_identifier": _s(payload.get("user_public_identifier")) or public_identifier(payload.get("user_profile_url")),
                "name": _s(payload.get("user_full_name"))}
    if event in ("message_received", "") and (payload.get("message_id") or payload.get("chat_id")):
        sender = payload.get("sender") or {}
        own = (payload.get("account_info") or {}).get("user_id")
        sender_id = _s(sender.get("attendee_provider_id"))
        is_sender = payload.get("is_sender")
        if is_sender is None:
            is_sender = bool(own and sender_id and str(own) == str(sender_id))
        mid = _s(payload.get("message_id")) or f"{payload.get('chat_id')}:{payload.get('timestamp')}"
        return {"kind": "message", "key": f"msg:{mid}", "message_id": mid,
                "account_id": _s(payload.get("account_id")),
                "account_type": _s(payload.get("account_type") or (payload.get("account_info") or {}).get("type")),
                "chat_id": _s(payload.get("chat_id")), "text": payload.get("message") if payload.get("message") is not None
                else payload.get("text"),
                "sender_id": sender_id, "sender_name": _s(sender.get("attendee_name")),
                "sender_url": _s(sender.get("attendee_profile_url")), "own_id": _s(own), "is_sender": bool(is_sender),
                "message_type": _s(payload.get("message_type")), "timestamp": _s(payload.get("timestamp")),
                "attendees": [{"provider_id": _s(a.get("attendee_provider_id")), "name": _s(a.get("attendee_name")),
                               "url": _s(a.get("attendee_profile_url"))} for a in (payload.get("attendees") or [])
                              if isinstance(a, dict)]}
    return None


def parse_message(item: dict) -> dict | None:
    """Message de GET /messages (interrogation) → même forme qu'un webhook « message_received »."""
    if not isinstance(item, dict) or not item.get("id"):
        return None
    return {"kind": "message", "key": f"msg:{item['id']}", "message_id": str(item["id"]),
            "account_id": _s(item.get("account_id")), "account_type": _s(item.get("account_type")),
            "chat_id": _s(item.get("chat_id")), "text": item.get("text"),
            "sender_id": _s(item.get("sender_id")), "sender_name": None, "sender_url": None, "own_id": None,
            "is_sender": bool(item.get("is_sender")), "message_type": _s(item.get("message_type")),
            "timestamp": _s(item.get("timestamp")), "attendees": []}


# ── Client HTTP ───────────────────────────────────────────────────────────────

class Unipile:
    def __init__(self, dsn: str, api_key: str, transport: httpx.BaseTransport | None = None):
        host = normalize_dsn(dsn)
        if not host or not (api_key or "").strip():
            raise ConfigError("Unipile n'est pas configuré : DSN et clé d'accès dans Réglages → Messageries")
        self.dsn = host
        self.base = f"https://{host}/api/v1"
        self.http = httpx.Client(timeout=TIMEOUT, transport=transport,
                                 headers={"X-API-KEY": api_key.strip(), "accept": "application/json"})

    @classmethod
    def from_keys(cls, get_key, transport=None) -> "Unipile | None":
        """Client à partir des clés enregistrées (get_key : worker/database.get_key ou équivalent) ; None sans clés."""
        dsn, key = get_key("unipile_dsn"), get_key("unipile_api_key")
        if not dsn or not key:
            return None
        return cls(dsn, key, transport=transport)

    def close(self):
        self.http.close()

    def api_url(self) -> str:
        return f"https://{self.dsn}"

    def request(self, method: str, path: str, context: str = "", **kw) -> dict:
        try:
            r = self.http.request(method, f"{self.base}{path}", **kw)
        except httpx.TimeoutException as e:
            raise TransientError(f"{context or 'Unipile'} : délai dépassé") from e
        except httpx.HTTPError as e:
            raise TransientError(f"{context or 'Unipile'} : injoignable ({type(e).__name__})") from e
        try:
            body = r.json() if r.content else {}
        except ValueError:
            body = {}
        if r.status_code >= 400:
            if not isinstance(body, dict):
                body = {}
            if r.status_code == 429 and body.get("retry_after") is None and r.headers.get("retry-after", "").isdigit():
                body["retry_after"] = int(r.headers["retry-after"])
            raise classify(r.status_code, body, context)
        return body if isinstance(body, dict) else {"items": body}

    # Comptes
    def list_accounts(self, max_pages: int = 5) -> list[dict]:
        items, cursor = [], None
        for _ in range(max_pages):
            params = {"limit": 100, **({"cursor": cursor} if cursor else {})}
            body = self.request("GET", "/accounts", "Comptes", params=params)
            items += body.get("items") or []
            cursor = body.get("cursor")
            if not cursor:
                break
        return items

    def get_account(self, account_id: str) -> dict:
        return self.request("GET", f"/accounts/{account_id}", "Compte")

    def hosted_link(self, *, type_: str, providers: list[str], expires_on: datetime, notify_url: str | None = None,
                    success_url: str | None = None, failure_url: str | None = None, name: str = "fitted-crm",
                    reconnect_account: str | None = None) -> str:
        body = {"type": type_, "providers": providers, "api_url": self.api_url(),
                "expiresOn": expires_on.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "name": name}
        if notify_url:
            body["notify_url"] = notify_url
        if success_url:
            body["success_redirect_url"] = success_url
        if failure_url:
            body["failure_redirect_url"] = failure_url
        if type_ == "reconnect":
            body["reconnect_account"] = reconnect_account
        if "LINKEDIN" in providers:
            body["disabled_features"] = ["linkedin_recruiter"]      # évite les alertes « plusieurs sessions » de LinkedIn
        res = self.request("POST", "/hosted/accounts/link", "Lien de connexion", json=body)
        url = res.get("url") or res.get("link")
        if not url:
            raise UnipileError("Unipile n'a pas renvoyé de lien de connexion")
        return url

    # Webhooks
    def list_webhooks(self) -> list[dict]:
        body = self.request("GET", "/webhooks", "Webhooks", params={"limit": 100})
        return body.get("items") or body.get("webhooks") or []

    def create_webhook(self, source: str, request_url: str, name: str, events: list[str], headers: list[dict]) -> str | None:
        body = self.request("POST", "/webhooks", "Webhook", json={
            "request_url": request_url, "source": source, "name": name, "format": "json", "events": events,
            "headers": headers})
        return body.get("webhook_id") or body.get("id")

    def delete_webhook(self, webhook_id: str):
        self.request("DELETE", f"/webhooks/{webhook_id}", "Webhook")

    # Profils
    def get_user(self, identifier: str, account_id: str, linkedin_api: str | None = None) -> dict:
        params = {"account_id": account_id}
        if linkedin_api:
            params["linkedin_api"] = linkedin_api
        return self.request("GET", f"/users/{identifier}", "Profil", params=params)

    def relations(self, account_id: str, limit: int = 100) -> list[dict]:
        """Première page seulement (Unipile conseille de ne pas aller plus loin, à intervalles aléatoires)."""
        body = self.request("GET", "/users/relations", "Relations", params={"account_id": account_id, "limit": limit})
        return body.get("items") or []

    # Envois (multipart/form-data, champs LinkedIn entre crochets)
    def start_chat(self, account_id: str, attendee: str, text: str, linkedin: dict | None = None) -> dict:
        fields = [("account_id", (None, account_id)), ("attendees_ids", (None, attendee)), ("text", (None, text))]
        for k, v in (linkedin or {}).items():
            fields.append((f"linkedin[{k}]", (None, str(v).lower() if isinstance(v, bool) else str(v))))
        body = self.request("POST", "/chats", "Nouveau message", files=fields)
        return {"chat_id": body.get("chat_id") or body.get("id"), "message_id": body.get("message_id")}

    def send_in_chat(self, chat_id: str, text: str, account_id: str | None = None) -> dict:
        fields = [("text", (None, text))]
        if account_id:
            fields.append(("account_id", (None, account_id)))
        body = self.request("POST", f"/chats/{chat_id}/messages", "Message", files=fields)
        return {"chat_id": chat_id, "message_id": body.get("message_id") or body.get("id")}

    def invite(self, account_id: str, provider_id: str, message: str | None = None) -> dict:
        body = {"account_id": account_id, "provider_id": provider_id}
        if message:
            body["message"] = message
        res = self.request("POST", "/users/invite", "Invitation", json=body)
        return {"invitation_id": res.get("invitation_id"), "usage": res.get("usage")}

    # Lecture des messages (interrogation de secours)
    def list_messages(self, after: datetime | None = None, account_id: str | None = None, max_pages: int = 4) -> list[dict]:
        items, cursor = [], None
        for _ in range(max_pages):
            params = {"limit": 100}
            if after:
                params["after"] = after.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            if account_id:
                params["account_id"] = account_id
            if cursor:
                params["cursor"] = cursor
            body = self.request("GET", "/messages", "Messages", params=params)
            items += body.get("items") or []
            cursor = body.get("cursor")
            if not cursor:
                break
        return items

    # LinkedIn : recherche et pages entreprise
    def linkedin_search(self, account_id: str, body: dict, limit: int = 10, cursor: str | None = None) -> dict:
        params = {"account_id": account_id, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        return self.request("POST", "/linkedin/search", "Recherche LinkedIn", params=params, json=body)

    def search_parameters(self, account_id: str, type_: str, keywords: str, service: str | None = None,
                          limit: int = 5) -> list[dict]:
        params = {"account_id": account_id, "type": type_, "keywords": keywords, "limit": limit}
        if service:
            params["service"] = service
        return self.request("GET", "/linkedin/search/parameters", "Paramètres de recherche", params=params).get("items") or []

    def company(self, identifier: str, account_id: str) -> dict:
        return self.request("GET", f"/linkedin/company/{identifier}", "Page entreprise", params={"account_id": account_id})


# ── Compteurs du jour (table unipile_usage) ───────────────────────────────────
# db : module avec fetchone / execute (worker/database.py ou api/db.py).

PARIS_DAY = "(NOW() AT TIME ZONE 'Europe/Paris')::date"


def used(db, account_id: str, action: str) -> int:
    row = db.fetchone(f"SELECT n FROM unipile_usage WHERE day = {PARIS_DAY} AND account_id = %s AND action = %s",
                      [account_id, action])
    return int(row["n"]) if row else 0


def bump(db, account_id: str, action: str, n: int = 1) -> int:
    row = db.execute(f"INSERT INTO unipile_usage (day, account_id, action, n) VALUES ({PARIS_DAY}, %s, %s, %s) "
                     "ON CONFLICT (day, account_id, action) DO UPDATE SET n = unipile_usage.n + EXCLUDED.n RETURNING n",
                     [account_id, action, n])
    return int(row["n"]) if row else n


def usable_account(db, provider: str) -> dict | None:
    """Compte du réseau en état OK et sans pause en cours (le plus ancien d'abord)."""
    return db.fetchone("SELECT * FROM unipile_accounts WHERE provider = %s AND status = 'OK' "
                       "AND (paused_until IS NULL OR paused_until <= NOW()) ORDER BY connected_at LIMIT 1", [provider])


# ── Prospecteur LinkedIn : décideurs d'une marque ─────────────────────────────

ROLE_TITLES = ["founder", "co-founder", "fondateur", "fondatrice", "cofondateur", "cofondatrice", "CEO", "gérant",
               "gérante", "président", "présidente", "directeur marketing", "directrice marketing", "CMO",
               "head of marketing", "responsable marketing", "communication", "partenariats", "partnerships",
               "influence", "brand manager"]
SN_ROLES = ["Founder", "Co-Founder", "Chief Executive Officer", "Chief Marketing Officer", "Head of Marketing",
            "Marketing Director", "Communications Director", "Head of Partnerships", "Influencer Marketing Manager",
            "Brand Manager"]
SN_SENIORITY = ["owner/partner", "cxo", "vice_president", "director"]
ROLE_RANK = [
    (r"\b(co-?)?(founder|fondat(eur|rice))\b|\bcofondat|\bceo\b|\bg[ée]rant|\bpr[ée]sident|\bdirigeant|chief executive|owner", 100),
    (r"influen", 90),
    (r"\bcmo\b|chief marketing|marketing", 85),
    (r"partenariat|partnership", 80),
    (r"communication|\bcomms?\b|\bpr\b|relations presse|brand", 70),
]


def role_score(title: str | None) -> int:
    t = (title or "").lower()
    for pattern, score in ROLE_RANK:
        if re.search(pattern, t):
            return score
    return 0


def people_query(api: str, company_id: str | None, company_name: str) -> dict:
    """Recherche « people » des décideurs d'une entreprise (Sales Navigator : rôle + séniorité ; classique : titre)."""
    if api == "sales_navigator":
        return {"api": "sales_navigator", "category": "people",
                "company": {"include": [str(company_id) if company_id and str(company_id).isdigit() else company_name]},
                "role": {"include": SN_ROLES}, "seniority": {"include": SN_SENIORITY}}
    body = {"api": "classic", "category": "people", "advanced_keywords": {"title": " OR ".join(
        f'"{t}"' if " " in t else t for t in ROLE_TITLES)}}
    if company_id and str(company_id).isdigit():
        body["company"] = [str(company_id)]
    else:
        body["advanced_keywords"]["company"] = company_name
    return body


def person_from_item(item: dict) -> dict | None:
    """Résultat de recherche « people » → contact (nom, poste, URL LinkedIn, identifiant)."""
    if not isinstance(item, dict):
        return None
    name = item.get("name") or " ".join(x for x in (item.get("first_name"), item.get("last_name")) if x)
    positions = item.get("current_positions") or []
    title = (positions[0].get("role") if positions and isinstance(positions[0], dict) else None) or item.get("headline")
    ident = item.get("public_identifier") or public_identifier(item.get("public_profile_url") or item.get("profile_url"))
    url = item.get("public_profile_url") or (profile_url(ident) if ident else None) or item.get("profile_url")
    if not name or not (url or item.get("id")):
        return None
    return {"nom": name.strip()[:120], "role": (title or "").strip()[:80] or None, "linkedin": url,
            "linkedin_id": item.get("id"), "public_identifier": ident, "score": role_score(title)}


def save_decision_makers(db, brand: dict, people: list[dict], limit: int = 3) -> list[dict]:
    """Contacts de la marque (sans doublon, liste d'exclusion respectée) ; le plus pertinent devient principal s'il
    n'y en a pas. Les champs saisis à la main ne sont jamais remplacés."""
    people = sorted((p for p in people if p and p["score"] > 0), key=lambda p: -p["score"])
    existing = db.fetchall("SELECT id, linkedin, linkedin_id, principal FROM contacts WHERE brand_id = %s", [brand["id"]])
    known = {public_identifier(c["linkedin"]) for c in existing if c.get("linkedin")} | {c["linkedin_id"] for c in existing}
    has_principal = any(c["principal"] for c in existing)
    added = []
    for p in people:
        if len(added) >= limit:
            break
        if (p["public_identifier"] and p["public_identifier"] in known) or (p["linkedin_id"] and p["linkedin_id"] in known):
            continue
        if p["public_identifier"] and db.fetchone("SELECT 1 FROM suppressions WHERE kind = 'linkedin' AND value = %s",
                                                  [p["public_identifier"]]):
            continue
        principal = not has_principal and not added
        row = db.execute("INSERT INTO contacts (brand_id, nom, role, linkedin, linkedin_id, source, principal) "
                         "VALUES (%s, %s, %s, %s, %s, 'linkedin', %s) RETURNING *",
                         [brand["id"], p["nom"], p["role"], p["linkedin"], p["linkedin_id"], principal])
        added.append(row)
        known |= {p["public_identifier"], p["linkedin_id"]}
        if principal:                       # le décideur de la fiche suit le contact principal, s'il est vide
            words = p["nom"].split()
            db.execute("UPDATE brands SET prenom_decideur = %s, nom_decideur = %s WHERE id = %s "
                       "AND prenom_decideur IS NULL AND nom_decideur IS NULL "
                       "AND NOT ('prenom_decideur' = ANY(champs_manuels))",
                       [words[0], " ".join(words[1:]) or None, brand["id"]])
    if added:
        db.execute("INSERT INTO activities (brand_id, type, body) VALUES (%s, 'system', %s)",
                   [brand["id"], f"Décideurs LinkedIn ajoutés : {', '.join(c['nom'] for c in added)}"])
    return added


def find_decision_makers(client: Unipile, db, brand: dict, account: dict) -> list[dict]:
    """Cherche les décideurs d'une marque sur LinkedIn et les enregistre comme contacts. Respecte le plafond du jour
    de lignes de recherche. Lève QuotaError si le plafond est atteint."""
    api = "sales_navigator" if "sales_navigator" in (account.get("premium") or []) else "classic"
    cap = LIMITS[f"search_rows_{api}"]
    if used(db, account["account_id"], "search_rows") >= cap:
        raise QuotaError(f"Plafond du jour atteint : {cap} résultats de recherche LinkedIn", 429, "daily_cap")
    company_id = brand.get("linkedin_id") or None
    body = people_query(api, company_id, brand.get("nom") or "")
    res = client.linkedin_search(account["account_id"], body, limit=25 if api == "sales_navigator" else 10)
    items = res.get("items") or []
    bump(db, account["account_id"], "search_rows", max(1, len(items)))
    return save_decision_makers(db, brand, [person_from_item(i) for i in items])

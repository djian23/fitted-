"""Messageries par Unipile : LinkedIn, Instagram et WhatsApp (Réglages → Messageries, docs/equipe/unipile.md).

- Clés : DSN (« apiXX.unipile.com:PORT ») et clé d'accès, chiffrées avec les autres intégrations. À l'enregistrement,
  la clé est vérifiée (GET /accounts) et les trois webhooks (messages, relations, état des comptes) sont créés ou
  retrouvés, sans doublon, avec un en-tête secret généré ici.
- Connexion d'un compte : lien hébergé Unipile (type create ou reconnect), un réseau à la fois, retour vers le dashboard.
- Réception : POST /api/unipile/webhook (public, en-tête secret vérifié) enregistre l'événement et répond tout de suite ;
  le robot le traite (worker/outreach/unipile_inbox.py). /api/unipile/notify reçoit la fin de connexion d'un compte.
- Décideurs LinkedIn d'une marque : recherche immédiate (plafonds du jour respectés).
"""
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import db
import unipile as up
from db import execute, fetchall, fetchone, get_setting, is_demo, set_setting

router = APIRouter()
public_router = APIRouter()          # webhook et retour de connexion : appelés par Unipile, sans clé admin

HEADER = "Unipile-Auth"
TRANSPORT = None                     # tests : transport httpx simulé (aucun appel réseau)
HOOKS = [
    ("messaging", "fitted-messages", ["message_received"]),
    ("users", "fitted-relations", ["new_relation"]),
    ("account_status", "fitted-comptes", ["creation_success", "creation_fail", "deleted", "reconnected", "sync_success",
                                          "stopped", "ok", "error", "credentials", "permissions"]),
]
ACTIONS = {"LINKEDIN": ["linkedin_invite", "linkedin_message"], "INSTAGRAM": ["instagram_dm", "instagram_dm_hour"],
           "WHATSAPP": ["whatsapp_chat"]}
DEMO_ACCOUNTS = [
    {"account_id": "demo-linkedin", "provider": "LINKEDIN", "name": "Équipe Fitted", "username": "equipe-fitted-demo",
     "own_id": "ACoDEMO0001", "premium": ["premium"], "days": 21},
    {"account_id": "demo-instagram", "provider": "INSTAGRAM", "name": "fitted.demo", "username": "fitted.demo",
     "own_id": "IGDEMO0001", "premium": [], "days": 40},
    {"account_id": "demo-whatsapp", "provider": "WHATSAPP", "name": "+33 6 00 00 00 00", "username": "+33600000000",
     "own_id": "33600000000@s.whatsapp.net", "premium": [], "days": 3},
]


# ── Clés et client ────────────────────────────────────────────────────────────

def get_key(name: str) -> str:
    _, secret = get_setting("integrations")
    return (secret.get(name.lower()) or os.environ.get(name.upper(), "") or "").strip()


def client() -> up.Unipile:
    try:
        cl = up.Unipile.from_keys(get_key, transport=TRANSPORT)
    except up.ConfigError as e:
        raise HTTPException(400, str(e))
    if cl is None:
        raise HTTPException(400, "Unipile n'est pas configuré : renseigne le DSN et la clé dans Réglages → Messageries")
    return cl


def _fail(e: up.UnipileError, what: str):
    if isinstance(e, up.TransientError):
        raise HTTPException(502, f"{what} : Unipile ne répond pas, réessaie dans un instant ({e})")
    if e.status in (401, 403) and isinstance(e, up.AccountError) and e.type in ("", None, "unauthorized"):
        raise HTTPException(400, f"{what} : clé refusée par Unipile. Vérifie la clé d'accès et le DSN.")
    raise HTTPException(400, f"{what} : {e}")


def webhook_url(request: Request) -> str:
    from routers.settings import api_url
    return f"{api_url(request)}/api/unipile/webhook"


def _local(url: str) -> bool:
    return any(h in url for h in ("://localhost", "://127.", "://0.0.0.0", "://[::1]"))


# ── Comptes (copie de worker/outreach/unipile_send.upsert_account) ────────────

def upsert_account(info: dict):
    if not info.get("account_id") or info.get("provider") not in up.PROVIDERS:
        return None
    return execute(
        "INSERT INTO unipile_accounts (account_id, provider, name, username, own_id, status, premium, connected_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, NOW())) ON CONFLICT (account_id) DO UPDATE SET "
        "provider = EXCLUDED.provider, name = COALESCE(EXCLUDED.name, unipile_accounts.name), "
        "username = COALESCE(EXCLUDED.username, unipile_accounts.username), "
        "own_id = COALESCE(EXCLUDED.own_id, unipile_accounts.own_id), status = EXCLUDED.status, "
        "premium = EXCLUDED.premium, updated_at = NOW() RETURNING *",
        [info["account_id"], info["provider"], info.get("name"), info.get("username"), info.get("own_id"),
         info.get("status") or "CONNECTING", info.get("premium") or [], info.get("created_at")])


def sync_accounts(cl: up.Unipile) -> int:
    n = 0
    for a in cl.list_accounts():
        info = up.account_info(a)
        if info["provider"] in up.PROVIDERS and upsert_account(info):
            n += 1
    return n


def _usage(account_id: str) -> dict:
    return {r["action"]: r["n"] for r in fetchall(
        f"SELECT action, n FROM unipile_usage WHERE day = {up.PARIS_DAY} AND account_id = %s", [account_id])}


def account_view(a: dict) -> dict:
    now = datetime.now(timezone.utc)
    used = _usage(a["account_id"])
    if a["provider"] == "INSTAGRAM":
        used["instagram_dm_hour"] = fetchone(
            "SELECT COUNT(*) AS n FROM messages WHERE account_id = %s AND type = 'instagram_dm' AND direction = 'outbound' "
            "AND status = 'sent' AND sent_at > NOW() - interval '1 hour'", [a["account_id"]])["n"]
    custom = a.get("quotas") or {}
    quotas = [{"action": k, "label": up.QUOTAS[k]["label"], "default": up.QUOTAS[k]["default"], "max": up.QUOTAS[k]["max"],
               "value": custom.get(k), "effective": up.quota(a, k, now), "used": used.get(k, 0),
               "hourly": bool(up.QUOTAS[k].get("hourly"))} for k in ACTIONS.get(a["provider"], [])]
    limits = []
    if a["provider"] == "LINKEDIN":
        api = "sales_navigator" if "sales_navigator" in (a.get("premium") or []) else "classic"
        limits = [{"label": "Profils consultés", "used": used.get("linkedin_profile", 0), "max": up.LIMITS["linkedin_profile"]},
                  {"label": "Pages entreprise", "used": used.get("linkedin_company", 0), "max": up.LIMITS["linkedin_company"]},
                  {"label": "Lignes de recherche", "used": used.get("search_rows", 0), "max": up.LIMITS[f"search_rows_{api}"]}]
    paused = a.get("paused_until") and a["paused_until"] > now
    connected = a.get("connected_at")
    return {"account_id": a["account_id"], "provider": a["provider"], "label": up.PROVIDER_LABEL.get(a["provider"]),
            "name": a.get("name"), "username": a.get("username"), "status": a["status"], "premium": a.get("premium") or [],
            "connected_at": connected, "ramping": up.ramping(a, now),
            "ramp_until": (connected + timedelta(days=up.RAMP_DAYS)) if connected else None,
            "paused_until": a["paused_until"] if paused else None, "pause_reason": a.get("pause_reason") if paused else None,
            "needs_reconnect": a["status"] in ("CREDENTIALS", "ERROR", "STOPPED", "PERMISSIONS"),
            "quotas": quotas, "limits": limits}


def accounts() -> list[dict]:
    return [account_view(a) for a in fetchall(
        "SELECT * FROM unipile_accounts WHERE status <> 'DELETED' ORDER BY array_position(ARRAY['LINKEDIN','INSTAGRAM','WHATSAPP'], provider), connected_at")]


def alerts() -> list[dict]:
    """Comptes à reconnecter ou en pause : affichés dans la vue d'ensemble des Réglages."""
    out = []
    if not db.fetchone("SELECT to_regclass('unipile_accounts') IS NOT NULL AS ok")["ok"]:
        return out
    for a in accounts():
        if a["needs_reconnect"]:
            out.append({"provider": a["provider"], "name": a["name"], "state": "reconnect",
                        "message": f"Compte {a['label']} à reconnecter : ses envois sont en pause."})
        elif a["paused_until"]:
            out.append({"provider": a["provider"], "name": a["name"], "state": "paused", "until": a["paused_until"],
                        "message": a["pause_reason"] or f"Compte {a['label']} en pause"})
    return out


def linkedin_ready() -> bool:
    """Source « LinkedIn » du prospecteur : Unipile configuré et un compte LinkedIn en état OK."""
    if not (get_key("unipile_dsn") and get_key("unipile_api_key")):
        return False
    return bool(fetchone("SELECT 1 FROM unipile_accounts WHERE provider = 'LINKEDIN' AND status = 'OK'"))


# ── Réglages ──────────────────────────────────────────────────────────────────

@router.get("")
def state(request: Request):
    hooks, _ = get_setting("unipile_webhooks")
    url = webhook_url(request)
    if is_demo():
        return {"configured": True, "dsn": "api0.unipile.demo:13000", "has_key": True, "demo": True,
                "webhooks": {"ok": True, "url": "https://api.fitted.example/api/unipile/webhook", "at": None, "warning": None},
                "accounts": accounts(), "providers": list(up.PROVIDERS)}
    dsn = get_key("unipile_dsn")
    return {"configured": bool(dsn and get_key("unipile_api_key")), "dsn": dsn or None, "has_key": bool(get_key("unipile_api_key")),
            "demo": False,
            "webhooks": {"ok": bool(hooks.get("ids")) and hooks.get("url") == url, "url": url, "at": hooks.get("at"),
                         "warning": ("L'adresse de l'API n'est pas publique : Unipile ne pourra pas prévenir le CRM. "
                                     "Le robot interroge Unipile toutes les 10 minutes en secours.") if _local(url) else
                         hooks.get("error")},
            "accounts": accounts(), "providers": list(up.PROVIDERS)}


class Keys(BaseModel):
    dsn: str = Field(min_length=5, max_length=200)
    api_key: Optional[str] = Field(None, max_length=500)


def ensure_webhooks(cl: up.Unipile, url: str, secret: str) -> dict:
    """Crée les trois webhooks s'ils n'existent pas déjà pour cette adresse (pas de doublon), avec l'en-tête secret."""
    existing = cl.list_webhooks()
    ids, created = {}, 0
    headers = [{"key": "Content-Type", "value": "application/json"}, {"key": HEADER, "value": secret}]
    for source, name, events in HOOKS:
        same = [w for w in existing if (w.get("request_url") or w.get("url")) == url and w.get("source") == source]
        if same:
            ids[source] = same[0].get("id") or same[0].get("webhook_id")
            continue
        ids[source] = cl.create_webhook(source, url, name, events, headers)
        created += 1
    return {"ids": ids, "created": created}


@router.put("/keys")
def save_keys(body: Keys, request: Request):
    if is_demo():
        raise HTTPException(403, "Indisponible en mode démo : rien n'est enregistré ni envoyé.")
    from routers.settings import need_vault
    need_vault()
    dsn = up.normalize_dsn(body.dsn)
    if not dsn:
        raise HTTPException(400, "DSN invalide : il ressemble à « api12.unipile.com:14205 » (Unipile → tableau de bord)")
    _, secret = get_setting("integrations")
    key = (body.api_key or "").strip() or secret.get("unipile_api_key")
    if not key:
        raise HTTPException(400, "Renseigne la clé d'accès Unipile")
    cl = up.Unipile(dsn, key, transport=TRANSPORT)
    try:
        try:
            cl.list_accounts(max_pages=1)
        except up.UnipileError as e:
            _fail(e, "Vérification de la clé")
        secret.update(unipile_dsn=dsn, unipile_api_key=key)
        secret.setdefault("unipile_webhook_secret", secrets.token_urlsafe(32))
        set_setting("integrations", {}, secret)
        url = webhook_url(request)
        info = {"url": url, "at": datetime.now(timezone.utc).isoformat()}
        try:
            info.update(ensure_webhooks(cl, url, secret["unipile_webhook_secret"]))
        except up.UnipileError as e:
            info["error"] = f"Webhooks non créés ({e}) : le robot interroge Unipile toutes les 10 minutes en secours."
        set_setting("unipile_webhooks", info, {})
        try:
            sync_accounts(cl)
        except up.UnipileError:
            pass
    finally:
        cl.close()
    return state(request)


@router.delete("/keys", status_code=204)
def delete_keys():
    if is_demo():
        raise HTTPException(403, "Indisponible en mode démo : rien n'est enregistré ni envoyé.")
    _, secret = get_setting("integrations")
    for k in ("unipile_dsn", "unipile_api_key"):
        secret.pop(k, None)
    set_setting("integrations", {}, secret)
    execute("DELETE FROM settings WHERE key = 'unipile_webhooks'")


class Connect(BaseModel):
    provider: Literal["LINKEDIN", "INSTAGRAM", "WHATSAPP"]


def _link(request: Request, type_: str, provider: str, reconnect: str | None = None) -> str:
    from routers.settings import api_url, dashboard_url
    _, secret = get_setting("integrations")
    token = secret.get("unipile_webhook_secret")
    if not token:
        secret["unipile_webhook_secret"] = token = secrets.token_urlsafe(32)
        set_setting("integrations", {}, secret)
    back = f"{dashboard_url()}/settings"
    cl = client()
    try:
        return cl.hosted_link(type_=type_, providers=[provider], expires_on=datetime.now(timezone.utc) + timedelta(hours=1),
                              notify_url=f"{api_url(request)}/api/unipile/notify?secret={token}",
                              success_url=f"{back}?connexion=ok#messageries", failure_url=f"{back}?connexion=echec#messageries",
                              name="fitted-crm", reconnect_account=reconnect)
    except up.UnipileError as e:
        _fail(e, "Lien de connexion")
    finally:
        cl.close()


@router.post("/connect")
def connect(body: Connect, request: Request):
    """Lien de connexion Unipile (hébergé) pour UN réseau : le navigateur y est redirigé."""
    if is_demo():
        return {"url": None, "demo": True, "message": "Mode démo : aucun compte n'est connecté pour de vrai."}
    return {"url": _link(request, "create", body.provider)}


@router.post("/accounts/{account_id}/reconnect")
def reconnect(account_id: str, request: Request):
    a = fetchone("SELECT * FROM unipile_accounts WHERE account_id = %s", [account_id])
    if not a:
        raise HTTPException(404, "Compte introuvable")
    if is_demo():
        return {"url": None, "demo": True, "message": "Mode démo : aucun compte n'est reconnecté pour de vrai."}
    return {"url": _link(request, "reconnect", a["provider"], reconnect=account_id)}


@router.post("/sync")
def sync(request: Request):
    if is_demo():
        return state(request)
    cl = client()
    try:
        sync_accounts(cl)
    except up.UnipileError as e:
        _fail(e, "Lecture des comptes")
    finally:
        cl.close()
    return state(request)


class Quotas(BaseModel):
    quotas: dict[str, Optional[int]]


@router.put("/accounts/{account_id}/quotas")
def save_quotas(account_id: str, body: Quotas):
    a = fetchone("SELECT * FROM unipile_accounts WHERE account_id = %s", [account_id])
    if not a:
        raise HTTPException(404, "Compte introuvable")
    custom = dict(a.get("quotas") or {})
    for k, v in body.quotas.items():
        if k not in ACTIONS.get(a["provider"], []):
            raise HTTPException(400, f"Quota inconnu pour ce réseau : {k}")
        if v is None:
            custom.pop(k, None)
            continue
        if v < 0 or v > up.QUOTAS[k]["max"]:
            raise HTTPException(400, f"{up.QUOTAS[k]['label']} : entre 0 et {up.QUOTAS[k]['max']} au plus")
        custom[k] = int(v)
    row = execute("UPDATE unipile_accounts SET quotas = %s, updated_at = NOW() WHERE account_id = %s RETURNING *",
                  [json.dumps(custom), account_id])
    return account_view(row)


@router.post("/accounts/{account_id}/resume")
def resume(account_id: str):
    row = execute("UPDATE unipile_accounts SET paused_until = NULL, pause_reason = NULL, blocked = '{}', updated_at = NOW() "
                  "WHERE account_id = %s RETURNING *", [account_id])
    if not row:
        raise HTTPException(404, "Compte introuvable")
    return account_view(row)


# ── Décideurs LinkedIn d'une marque ───────────────────────────────────────────

DEMO_PEOPLE = [("Fondatrice", 100), ("Directrice marketing", 85), ("Responsable partenariats", 80)]
DEMO_NAMES = ["Camille Exemple", "Inès Exemple", "Chloé Fictif", "Léa Fictif", "Nina Test"]


def _demo_slug(name: str) -> str:
    import unicodedata
    ascii_ = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "-".join(ascii_.lower().split()) + "-demo"


@router.post("/decideurs/{brand_id}")
def decision_makers(brand_id: UUID):
    b = fetchone("SELECT * FROM brands WHERE id = %s", [str(brand_id)])
    if not b:
        raise HTTPException(404, "Marque introuvable")
    if is_demo():
        import random
        rng = random.Random(str(brand_id))
        names = rng.sample(DEMO_NAMES, 3)
        people = [{"nom": n, "role": r, "linkedin": f"https://www.linkedin.com/in/{_demo_slug(n)}/",
                   "linkedin_id": f"ACoDEMO{rng.randint(1000, 9999)}", "public_identifier": _demo_slug(n),
                   "score": s} for n, (r, s) in zip(names, DEMO_PEOPLE)]
        added = up.save_decision_makers(db, b, people)
        return {"added": len(added), "contacts": added, "demo": True}
    acc = up.usable_account(db, "LINKEDIN")
    if not acc:
        raise HTTPException(400, "Aucun compte LinkedIn connecté et actif : connecte-le dans Réglages → Messageries")
    cl = client()
    try:
        added = up.find_decision_makers(cl, db, b, acc)
    except up.QuotaError as e:
        raise HTTPException(429, f"{e}. Réessaie demain.")
    except up.UnipileError as e:
        _fail(e, "Recherche LinkedIn")
    finally:
        cl.close()
    return {"added": len(added), "contacts": added, "demo": False}


# ── Réception (public) ────────────────────────────────────────────────────────

def _secret_ok(value: str | None) -> bool:
    expected = get_key("unipile_webhook_secret")
    return bool(expected and value and hmac.compare_digest(value.encode(), expected.encode()))


def store_event(ev: dict, payload: dict | None = None) -> bool:
    """Même enregistrement que worker/outreach/unipile_inbox.store_event (clé unique → idempotent)."""
    row = execute("INSERT INTO unipile_events (event_key, kind, payload) VALUES (%s, %s, %s) "
                  "ON CONFLICT (event_key) DO NOTHING RETURNING id",
                  [ev["key"][:300], ev["kind"], json.dumps({**ev, "raw": payload} if payload else ev, default=str)])
    return bool(row)


def _refused(message: str, route: str = "/api/unipile/webhook"):
    """Appel refusé : avertissement dans le journal d'erreurs (les répétitions s'additionnent sur une seule ligne)."""
    from routers.logs import record
    record("warning", "webhook", message, context={"route": route})


@public_router.post("/api/unipile/webhook")
async def webhook(request: Request):
    """Appelé par Unipile. En-tête secret obligatoire ; on enregistre et on répond tout de suite (< 30 s)."""
    if not _secret_ok(request.headers.get(HEADER)):
        _refused("Webhook Unipile refusé : en-tête secret absent ou invalide")
        raise HTTPException(401, "En-tête secret absent ou invalide")
    try:
        payload = json.loads(await request.body() or b"{}")
    except ValueError:
        _refused("Webhook Unipile : corps illisible (JSON attendu)")
        raise HTTPException(400, "Corps JSON attendu")
    ev = up.parse_webhook(payload)
    if not ev:
        return {"ok": True, "stored": False}
    return {"ok": True, "stored": store_event(ev, payload)}


@public_router.api_route("/api/unipile/notify", methods=["GET", "POST"])
async def notify(request: Request, secret: str = ""):
    """Fin de connexion d'un compte (notify_url du lien hébergé) : {status, account_id, name}."""
    if not _secret_ok(secret):
        _refused("Retour de connexion Unipile refusé : secret absent ou invalide", "/api/unipile/notify")
        raise HTTPException(401, "Secret absent ou invalide")
    try:
        payload = json.loads(await request.body() or b"{}") if request.method == "POST" else dict(request.query_params)
    except ValueError:
        payload = {}
    account_id, status = payload.get("account_id"), str(payload.get("status") or "").upper()
    if not account_id:
        return {"ok": True, "stored": False}
    ev = {"kind": "account_status", "key": f"notify:{account_id}:{status}", "account_id": account_id, "status": status}
    return {"ok": True, "stored": store_event(ev, payload)}

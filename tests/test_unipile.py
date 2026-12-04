"""Unipile (LinkedIn, Instagram, WhatsApp) : client, tri des erreurs, connexion des comptes, webhook, réception,
envois des séquences (invitation ou message, attente d'acceptation, quotas, heures ouvrées, liste d'exclusion),
repli instagrapi, WhatsApp manuel par défaut, prospecteur LinkedIn et démo. Aucun appel réseau : HTTP simulé."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg2
import pytest
from fastapi.testclient import TestClient

import database as db
import main
import unipile as up
from database import execute, fetchall, fetchone
from outreach import instagram_dm as igdm
from outreach import sequences as seqs
from outreach import unipile_inbox as inbox
from outreach import unipile_send as us
from outreach import whatsapp as wa
from routers import unipile as unipile_router

ROOT = Path(__file__).resolve().parents[1]
H = {"x-api-key": "test-key"}
DSN = "api1.unipile.example:13111"
OFFICE = datetime(2026, 12, 8, 9, 30, tzinfo=timezone.utc)        # mardi 10 h 30 à Paris
SATURDAY = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clean_unipile():
    import os
    conn = psycopg2.connect(os.environ["DATABASE_URL"]); conn.autocommit = True
    conn.cursor().execute("TRUNCATE unipile_accounts, unipile_usage, unipile_events, linkedin_invites, contacts, suppressions CASCADE")
    conn.close()
    unipile_router.TRANSPORT = None
    yield
    unipile_router.TRANSPORT = None


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


class Fake:
    """Unipile simulé : routes (méthode, motif de chemin) → (statut, corps JSON). Garde chaque requête."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.calls = []

    def __call__(self, request: httpx.Request):
        path = request.url.path.replace("/api/v1", "", 1)
        self.calls.append((request.method, path, request))
        for (method, pattern), answer in self.routes.items():
            if method == request.method and re.fullmatch(pattern, path):
                status, body = answer(request) if callable(answer) else answer
                return httpx.Response(status, json=body)
        return httpx.Response(404, json={"type": "errors/resource_not_found", "title": "Not found"})

    def client(self):
        return up.Unipile(DSN, "cle-de-test", transport=httpx.MockTransport(self))

    def sent(self, method, pattern):
        return [r for m, p, r in self.calls if m == method and re.fullmatch(pattern, p)]


def keys(secret="secret-webhook"):
    db.set_setting("integrations", {}, {"unipile_dsn": DSN, "unipile_api_key": "cle-de-test", "unipile_webhook_secret": secret})


def account(provider="LINKEDIN", account_id=None, days=30, premium=(), own_id=None, **kw):
    return execute("INSERT INTO unipile_accounts (account_id, provider, name, status, premium, connected_at, own_id, quotas) "
                   "VALUES (%s, %s, 'Compte test', 'OK', %s, NOW() - %s * interval '1 day', %s, %s) RETURNING *",
                   [account_id or f"acc-{provider.lower()}", provider, list(premium), days, own_id or f"own-{provider.lower()}",
                    json.dumps(kw.get("quotas") or {})])


def brand(nom="Maison Lune", **kw):
    data = {"nom": nom, "domaine": nom.lower().replace(" ", "") + ".example", "secteur": "mode", "status": "qualified",
            "prenom_decideur": "Camille", **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
                   list(data.values()))


def creator(handle="lea.style.demo", **kw):
    data = {"instagram_handle": handle, "nom": "Léa", "niche": "mode", "status": "qualified", **kw}
    cols = list(data)
    return execute(f"INSERT INTO creators ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
                   list(data.values()))


def contact(brand_id, linkedin="https://www.linkedin.com/in/camille-exemple/", **kw):
    return execute("INSERT INTO contacts (brand_id, nom, linkedin, principal, whatsapp) VALUES (%s, %s, %s, TRUE, %s) RETURNING *",
                   [brand_id, kw.get("nom", "Camille Exemple"), linkedin, kw.get("whatsapp")])


def sequence(steps, canal="email", target="brand"):
    return execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('S', %s, %s, %s) RETURNING *",
                   [target, canal, json.dumps(steps)])


def enrol(seq, p, key="brand_id", step=0):
    return execute(f"INSERT INTO prospect_sequences (sequence_id, {key}, current_step, next_send_at) "
                   "VALUES (%s, %s, %s, NOW() - interval '1 minute') RETURNING *", [seq["id"], p["id"], step])


def due():
    execute("UPDATE prospect_sequences SET next_send_at = NOW() - interval '1 minute' WHERE status = 'active'")


def form(request) -> str:
    return request.content.decode("utf-8", "replace")


LI_STEPS = [{"canal": "linkedin", "subject": "", "body": "Bonjour {prenom}, ravie d'échanger avec vous ici. " + "x" * 260,
             "delay_days": 0},
            {"canal": "linkedin", "subject": "", "body": "Merci {prenom}, voulez-vous trois profils ?", "delay_days": 2}]


# ── Client et tri des erreurs ─────────────────────────────────────────────────

def test_shared_client_is_identical_in_api_and_worker():
    assert (ROOT / "api" / "unipile.py").read_bytes() == (ROOT / "worker" / "unipile.py").read_bytes()


def test_client_headers_and_error_triage():
    def answer(status, type_=None, headers=None):
        return lambda r: httpx.Response(status, json={"type": f"errors/{type_}", "title": "x"} if type_ else {}, headers=headers)

    seen = []
    cases = {
        "/acc401": answer(401, "disconnected_account"), "/acc403": answer(403, "account_restricted"),
        "/action": answer(403, "action_required"), "/resend": answer(422, "cannot_resend_yet"),
        "/limit": answer(422, "limit_exceeded"), "/slow": answer(429, None, {"retry-after": "30"}),
        "/rcpt": answer(422, "invalid_recipient"), "/blocked": answer(422, "blocked_recipient"),
        "/invite": answer(422, "already_invited_recently"), "/missing": answer(404), "/boom": answer(503),
    }

    def handler(request):
        seen.append(request)
        path = request.url.path.replace("/api/v1", "")
        if path == "/timeout":
            raise httpx.ReadTimeout("lent", request=request)
        return cases[path](request) if path in cases else httpx.Response(200, json={"items": []})

    cl = up.Unipile("https://api1.unipile.example:13111/api/v1", "cle", transport=httpx.MockTransport(handler))
    assert cl.request("GET", "/ok") == {"items": []}
    assert str(seen[0].url).startswith("https://api1.unipile.example:13111/api/v1/ok") and seen[0].headers["X-API-KEY"] == "cle"
    expected = {"/acc401": up.AccountError, "/acc403": up.AccountError, "/action": up.AccountError,
                "/resend": up.QuotaError, "/limit": up.QuotaError, "/slow": up.QuotaError, "/rcpt": up.RecipientError,
                "/blocked": up.RecipientError, "/invite": up.RecipientError, "/missing": up.RecipientError,
                "/boom": up.TransientError, "/timeout": up.TransientError}
    for path, cls in expected.items():
        with pytest.raises(cls) as e:
            cl.request("GET", path)
        if path == "/slow":
            assert e.value.retry_after == 30
        if path == "/acc401":
            assert e.value.type == "disconnected_account"       # préfixe « errors/ » retiré
    with pytest.raises(up.ConfigError):
        up.Unipile("", "")


def test_helpers():
    assert up.public_identifier("https://www.linkedin.com/in/Camille-Exemple/?x=1") == "camille-exemple"
    assert up.public_identifier("https://www.linkedin.com/company/maison-lune/") is None
    assert up.wa_attendee("+33612345678") == "33612345678@s.whatsapp.net"
    assert up.wa_number("33612345678@s.whatsapp.net") == "+33612345678" and up.wa_number("123@lid") is None
    assert up.account_state({"sources": [{"status": "OK"}, {"status": "CREDENTIALS"}]}) == "CREDENTIALS"
    assert len(up.truncate("Bonjour. " + "mot " * 100, 200)) <= 200
    assert up.note_limit([]) == 200 and up.note_limit(["premium"]) == 300


# ── Quotas, montée en charge, heures ouvrées ──────────────────────────────────

def test_quotas_ramp_up_and_caps(c):
    old = {"connected_at": datetime.now(timezone.utc) - timedelta(days=30), "quotas": {}}
    new = {"connected_at": datetime.now(timezone.utc) - timedelta(days=2), "quotas": {}}
    assert up.quota(old, "linkedin_invite") == 20 and up.quota(new, "linkedin_invite") == 10
    assert up.quota({**old, "quotas": {"linkedin_invite": 500}}, "linkedin_invite") == 80        # plafonné
    assert up.quota(old, "whatsapp_chat") == 10 and up.quota(new, "instagram_dm_hour") == 4
    acc = account("LINKEDIN")
    r = c.put(f"/api/unipile/accounts/{acc['account_id']}/quotas", json={"quotas": {"linkedin_invite": 81}})
    assert r.status_code == 400
    r = c.put(f"/api/unipile/accounts/{acc['account_id']}/quotas", json={"quotas": {"linkedin_invite": 35}})
    assert r.status_code == 200 and next(q for q in r.json()["quotas"] if q["action"] == "linkedin_invite")["effective"] == 35
    assert c.put(f"/api/unipile/accounts/{acc['account_id']}/quotas", json={"quotas": {"whatsapp_chat": 5}}).status_code == 400


def test_no_send_outside_office_hours_and_quota_reached():
    keys(); acc = account("LINKEDIN")
    b = brand(); contact(b["id"])
    s = sequence(LI_STEPS); enrol(s, b)
    fake = Fake()
    assert us.process(cl=fake.client(), sleep=lambda s: None, now=SATURDAY) == {"linkedin": 0, "instagram_dm": 0, "whatsapp": 0}
    assert fake.calls == []
    up.bump(db, acc["account_id"], "linkedin_profile", 80)                   # plafond de profils consultés atteint
    assert us.process(cl=fake.client(), sleep=lambda s: None, now=OFFICE)["linkedin"] == 0
    assert fake.calls == []
    ps = fetchone("SELECT * FROM prospect_sequences")
    assert ps["status"] == "active" and "Plafond" in ps["last_error"] and ps["next_send_at"] > datetime.now(timezone.utc)


# ── Connexion des comptes, webhooks ───────────────────────────────────────────

def test_save_keys_creates_webhooks_without_duplicates(c):
    hooks = [{"id": "w1", "source": "messaging", "request_url": "http://testserver/api/unipile/webhook"}]

    def create(request):
        body = json.loads(request.content)
        hooks.append({"id": f"w{len(hooks) + 1}", "source": body["source"], "request_url": body["request_url"]})
        return 201, {"object": "WebhookCreated", "webhook_id": hooks[-1]["id"]}

    fake = Fake({("GET", "/accounts"): (200, {"items": [
                    {"id": "li1", "type": "LINKEDIN", "name": "Camille", "created_at": "2026-11-01T10:00:00.000Z",
                     "connection_params": {"im": {"id": "ACoSELF", "publicIdentifier": "camille-fitted",
                                                  "premiumFeatures": ["premium"]}},
                     "sources": [{"id": "s", "status": "OK"}]}], "cursor": None}),
                 ("GET", "/webhooks"): lambda r: (200, {"items": hooks}), ("POST", "/webhooks"): create})
    unipile_router.TRANSPORT = httpx.MockTransport(fake)
    r = c.put("/api/unipile/keys", json={"dsn": f"https://{DSN}/api/v1", "api_key": "cle-de-test"})
    assert r.status_code == 200, r.text
    created = fake.sent("POST", "/webhooks")
    assert sorted(json.loads(x.content)["source"] for x in created) == ["account_status", "users"]     # messaging existait
    secret = db.get_key("unipile_webhook_secret")
    for x in created:
        body = json.loads(x.content)
        assert {"key": "Content-Type", "value": "application/json"} in body["headers"]
        assert {"key": "Unipile-Auth", "value": secret} in body["headers"] and len(secret) > 20
    assert db.get_key("unipile_dsn") == DSN and db.get_key("unipile_api_key") == "cle-de-test"
    acc = fetchone("SELECT * FROM unipile_accounts WHERE account_id = 'li1'")
    assert acc["status"] == "OK" and acc["own_id"] == "ACoSELF" and acc["premium"] == ["premium"]
    # deuxième enregistrement : aucun webhook de plus
    assert c.put("/api/unipile/keys", json={"dsn": DSN}).status_code == 200
    assert len(fake.sent("POST", "/webhooks")) == 2
    st = c.get("/api/unipile").json()
    assert st["configured"] and st["webhooks"]["ok"] and st["accounts"][0]["provider"] == "LINKEDIN"
    # clé refusée
    unipile_router.TRANSPORT = httpx.MockTransport(lambda r: httpx.Response(401, json={"type": "errors/unauthorized"}))
    assert c.put("/api/unipile/keys", json={"dsn": DSN, "api_key": "mauvaise"}).status_code == 400


def test_hosted_auth_link_and_reconnect(c):
    keys()
    fake = Fake({("POST", "/hosted/accounts/link"): (200, {"object": "HostedAuthUrl", "url": "https://account.unipile.example/x"})})
    unipile_router.TRANSPORT = httpx.MockTransport(fake)
    r = c.post("/api/unipile/connect", json={"provider": "LINKEDIN"})
    assert r.status_code == 200 and r.json()["url"] == "https://account.unipile.example/x"
    body = json.loads(fake.sent("POST", "/hosted/accounts/link")[0].content)
    assert body["type"] == "create" and body["providers"] == ["LINKEDIN"] and body["api_url"] == f"https://{DSN}"
    assert body["notify_url"].endswith("/api/unipile/notify?secret=secret-webhook") and body["name"] == "fitted-crm"
    assert "connexion=ok" in body["success_redirect_url"] and "connexion=echec" in body["failure_redirect_url"]
    assert body["disabled_features"] == ["linkedin_recruiter"] and body["expiresOn"].endswith("Z")
    assert c.post("/api/unipile/connect", json={"provider": "TELEGRAM"}).status_code == 422
    account("INSTAGRAM", account_id="ig1")
    assert c.post("/api/unipile/accounts/ig1/reconnect").status_code == 200
    body = json.loads(fake.sent("POST", "/hosted/accounts/link")[1].content)
    assert body["type"] == "reconnect" and body["reconnect_account"] == "ig1" and body["providers"] == ["INSTAGRAM"]


def test_webhook_requires_secret_and_is_idempotent(c):
    keys()
    payload = {"event": "message_received", "account_id": "acc-linkedin", "account_type": "LINKEDIN", "chat_id": "ch1",
               "message_id": "m1", "message": "Bonjour", "account_info": {"user_id": "own"},
               "sender": {"attendee_provider_id": "ACoX", "attendee_name": "Camille"}}
    anon = TestClient(main.app)
    assert anon.post("/api/unipile/webhook", json=payload).status_code == 401
    assert anon.post("/api/unipile/webhook", json=payload, headers={"Unipile-Auth": "faux"}).status_code == 401
    r = anon.post("/api/unipile/webhook", json=payload, headers={"Unipile-Auth": "secret-webhook"})
    assert r.status_code == 200 and r.json()["stored"] is True
    assert anon.post("/api/unipile/webhook", json=payload, headers={"Unipile-Auth": "secret-webhook"}).json()["stored"] is False
    assert fetchone("SELECT COUNT(*) AS n FROM unipile_events")["n"] == 1
    # retour de connexion d'un compte
    assert anon.post("/api/unipile/notify?secret=faux", json={"status": "CREATION_SUCCESS", "account_id": "a"}).status_code == 401
    assert anon.post("/api/unipile/notify?secret=secret-webhook",
                     json={"status": "CREATION_SUCCESS", "account_id": "a", "name": "fitted-crm"}).json()["stored"]


# ── Réception ─────────────────────────────────────────────────────────────────

def message_event(text, sender_id="ACoCAMILLE", url="https://www.linkedin.com/in/camille-exemple/", chat="ch-1",
                  mid="m-1", account_id="acc-linkedin", own="own-linkedin", account_type="LINKEDIN"):
    return up.parse_webhook({"event": "message_received", "account_id": account_id, "account_type": account_type,
                             "account_info": {"type": account_type, "user_id": own}, "chat_id": chat, "message_id": mid,
                             "message": text, "sender": {"attendee_provider_id": sender_id, "attendee_name": "Camille Exemple",
                                                         "attendee_profile_url": url}})


def test_inbound_linkedin_reply_attached_and_processed_like_email():
    account("LINKEDIN")
    b = brand(status="contacted"); contact(b["id"])
    s = sequence(LI_STEPS)
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status) VALUES (%s, %s, 1, 'active')",
            [s["id"], b["id"]])
    execute("INSERT INTO messages (type, direction, status, brand_id, sequence_id, body, account_id, variant) "
            "VALUES ('linkedin', 'outbound', 'sent', %s, %s, 'Note', 'acc-linkedin', 'invitation')", [b["id"], s["id"]])
    assert inbox.store_event(message_event("Bonjour, oui ça m'intéresse, on s'appelle jeudi ?"))
    assert not inbox.store_event(message_event("Bonjour, oui ça m'intéresse, on s'appelle jeudi ?"))     # doublon
    assert inbox.process_events() == 1
    m = fetchone("SELECT * FROM messages WHERE direction = 'inbound'")
    assert m["type"] == "linkedin" and m["brand_id"] == b["id"] and m["sentiment"] == "positive" and m["chat_id"] == "ch-1"
    assert m["sequence_id"] == s["id"]
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "replied"
    assert fetchone("SELECT status FROM brands WHERE id = %s", [b["id"]])["status"] == "replied"
    assert fetchone("SELECT title FROM tasks")["title"] == "Répondre à Camille Exemple (LinkedIn)"
    # message suivant dans le même fil : rattaché par le chat_id, même sans profil connu
    inbox.store_event(message_event("Autre chose", sender_id="ACoAUTRE", url=None, mid="m-2"))
    inbox.process_events()
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE direction = 'inbound' AND brand_id = %s", [b["id"]])["n"] == 2


def test_inbound_ignored_when_unknown_or_sent_by_self():
    account("LINKEDIN")
    before = fetchone("SELECT COUNT(*) AS n FROM brands")["n"]
    inbox.store_event(message_event("Bonjour, qui êtes-vous ?", sender_id="ACoINCONNU", url="https://www.linkedin.com/in/inconnu/",
                                    chat="ch-x", mid="m-x"))
    inbox.store_event(message_event("Mon propre message", sender_id="own-linkedin", chat="ch-y", mid="m-y"))
    assert inbox.process_events() == 0
    assert fetchone("SELECT COUNT(*) AS n FROM messages")["n"] == 0
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == before                        # aucun prospect créé
    rows = {r["event_key"]: r for r in fetchall("SELECT * FROM unipile_events")}
    assert rows["msg:m-x"]["status"] == "ignored" and "inconnu" in rows["msg:m-x"]["error"]
    assert rows["msg:m-y"]["status"] == "ignored"


def test_inbound_instagram_and_whatsapp_attached():
    account("INSTAGRAM"); account("WHATSAPP")
    cr = creator("lea.style.demo")
    b = brand("Pivoine", telephone="06 12 34 56 78")
    inbox.store_event(message_event("Coucou, avec plaisir !", sender_id="IG123", url="https://www.instagram.com/lea.style.demo/",
                                    chat="ig-ch", mid="ig-1", account_id="acc-instagram", own="own-instagram",
                                    account_type="INSTAGRAM"))
    inbox.store_event(message_event("Bonjour, intéressés, appelez-moi", sender_id="33612345678@s.whatsapp.net", url=None,
                                    chat="wa-ch", mid="wa-1", account_id="acc-whatsapp", own="own-whatsapp",
                                    account_type="WHATSAPP"))
    assert inbox.process_events() == 2
    ig = fetchone("SELECT * FROM messages WHERE type = 'instagram_dm'")
    assert ig["creator_id"] == cr["id"] and ig["direction"] == "inbound"
    assert fetchone("SELECT instagram_msg_id FROM creators")["instagram_msg_id"] == "IG123"
    assert fetchone("SELECT * FROM messages WHERE type = 'whatsapp'")["brand_id"] == b["id"]


def test_stop_reply_adds_linkedin_profile_to_exclusion_list():
    account("LINKEDIN")
    b = brand(status="contacted"); contact(b["id"])
    execute("INSERT INTO messages (type, direction, status, brand_id, body, account_id, chat_id) "
            "VALUES ('linkedin', 'outbound', 'sent', %s, 'Bonjour', 'acc-linkedin', 'ch-1')", [b["id"]])
    inbox.store_event(message_event("STOP"))
    inbox.process_events()
    assert fetchone("SELECT 1 FROM suppressions WHERE kind = 'linkedin' AND value = 'camille-exemple'")
    assert fetchone("SELECT status FROM brands WHERE id = %s", [b["id"]])["status"] == "lost"


def test_account_status_pauses_channel_and_ok_resumes():
    acc = account("LINKEDIN")
    inbox.store_event(up.parse_webhook({"AccountStatus": {"account_id": acc["account_id"], "account_type": "LINKEDIN",
                                                          "message": "CREDENTIALS"}}))
    inbox.process_events()
    a = fetchone("SELECT * FROM unipile_accounts")
    assert a["status"] == "CREDENTIALS" and a["paused_until"] > datetime.now(timezone.utc) and "reconnect" in a["pause_reason"]
    assert us.usable("LINKEDIN") is None
    us.set_status(acc["account_id"], "OK")
    a = fetchone("SELECT * FROM unipile_accounts")
    assert a["status"] == "OK" and a["paused_until"] is None and us.usable("LINKEDIN")


# ── Envois LinkedIn ───────────────────────────────────────────────────────────

def linkedin_fake(distance="SECOND_DEGREE"):
    return Fake({("GET", r"/users/camille-exemple"): (200, {"provider_id": "ACoCAMILLE", "public_identifier": "camille-exemple",
                                                             "network_distance": distance}),
                 ("POST", "/users/invite"): (201, {"object": "UserInvitationSent", "invitation_id": "inv-1"}),
                 ("POST", "/chats"): (201, {"object": "ChatStarted", "chat_id": "ch-new", "message_id": "msg-1"}),
                 ("POST", r"/chats/[^/]+/messages"): (201, {"object": "MessageSent", "message_id": "msg-2"})})


def test_invitation_then_wait_for_acceptance_then_message():
    keys(); account("LINKEDIN")
    b = brand(); contact(b["id"])
    s = sequence(LI_STEPS); enrol(s, b)
    fake = linkedin_fake()
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["linkedin"] == 1
    inv = fake.sent("POST", "/users/invite")
    assert len(inv) == 1 and not fake.sent("POST", "/chats")
    body = json.loads(inv[0].content)
    assert body["provider_id"] == "ACoCAMILLE" and len(body["message"]) <= 200          # compte sans abonnement payant
    assert fetchone("SELECT status FROM linkedin_invites")["status"] == "pending"
    assert fetchone("SELECT variant FROM messages")["variant"] == "invitation"
    assert fetchone("SELECT linkedin_id FROM contacts")["linkedin_id"] == "ACoCAMILLE"
    assert fetchone("SELECT current_step FROM prospect_sequences")["current_step"] == 1
    # étape message : l'invitation n'est pas acceptée → on attend, rien n'est envoyé
    due()
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["linkedin"] == 0
    ps = fetchone("SELECT * FROM prospect_sequences")
    assert ps["current_step"] == 1 and ps["last_error"].startswith("En attente de l'acceptation")
    assert not fake.sent("POST", "/chats")
    # acceptation (webhook new_relation) → le message part, avec la sortie polie
    inbox.store_event(up.parse_webhook({"event": "new_relation", "account_id": "acc-linkedin", "user_provider_id": "ACoCAMILLE",
                                        "user_public_identifier": "camille-exemple"}))
    inbox.process_events()
    assert fetchone("SELECT status FROM linkedin_invites")["status"] == "accepted"
    due()
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["linkedin"] == 1
    chat = fake.sent("POST", "/chats")[0]
    assert 'name="attendees_ids"' in form(chat) and "ACoCAMILLE" in form(chat)
    assert "Si ce n'est pas le bon moment, dites-le-moi simplement." in form(chat)
    m = fetchone("SELECT * FROM messages WHERE variant = 'message'")
    assert m["chat_id"] == "ch-new" and m["type"] == "linkedin" and m["step"] == 2
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "completed"
    assert up.used(db, "acc-linkedin", "linkedin_invite") == 1 and up.used(db, "acc-linkedin", "linkedin_message") == 1


def test_first_degree_gets_a_message_and_followup_reuses_chat():
    keys(); account("LINKEDIN", premium=["premium"])
    b = brand(); contact(b["id"])
    steps = [dict(LI_STEPS[0], body="Bonjour {prenom}, on en parle ? Si ce n'est pas le bon moment, dites-le-moi."), LI_STEPS[1]]
    s = sequence(steps); enrol(s, b)
    fake = linkedin_fake("FIRST_DEGREE")
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    assert not fake.sent("POST", "/users/invite") and len(fake.sent("POST", "/chats")) == 1
    assert form(fake.sent("POST", "/chats")[0]).count("pas le bon moment") == 1         # pas de doublon de la sortie
    due()
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    assert len(fake.sent("POST", "/chats")) == 1 and len(fake.sent("POST", "/chats/ch-new/messages")) == 1
    assert len(fake.sent("GET", "/users/camille-exemple")) == 1                         # profil consulté une seule fois


def test_invitation_not_accepted_in_time_skips_step():
    keys(); account("LINKEDIN")
    b = brand(); contact(b["id"])
    s = sequence(LI_STEPS + [{"subject": "Re", "body": "Email", "delay_days": 1}])
    enrol(s, b, step=1)
    execute("INSERT INTO linkedin_invites (account_id, brand_id, provider_id, status, invited_at) "
            "VALUES ('acc-linkedin', %s, 'ACoCAMILLE', 'pending', NOW() - interval '15 days')", [b["id"]])
    fake = linkedin_fake()
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    assert fake.calls == []
    assert fetchone("SELECT current_step FROM prospect_sequences")["current_step"] == 2
    assert fetchone("SELECT status FROM linkedin_invites")["status"] == "expired"
    assert "non acceptée après 14 jours" in fetchone("SELECT body FROM activities WHERE type = 'sequence'")["body"]


def test_exclusion_list_checked_before_linkedin_send():
    keys(); account("LINKEDIN")
    b = brand(); contact(b["id"])
    db.add_suppression("linkedin", "https://www.linkedin.com/in/camille-exemple/", "stop")
    s = sequence(LI_STEPS); enrol(s, b)
    fake = linkedin_fake()
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    assert fake.calls == [] and fetchone("SELECT status FROM prospect_sequences")["status"] == "stopped"


def test_error_triage_while_sending():
    keys(); account("LINKEDIN")
    b = brand(); contact(b["id"]); s = sequence(LI_STEPS); enrol(s, b)
    # destinataire injoignable : étape passée avec une activité, pas de nouvel essai
    fake = linkedin_fake(); fake.routes[("POST", "/users/invite")] = (422, {"type": "errors/cannot_invite_attendee"})
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    assert fetchone("SELECT current_step FROM prospect_sequences")["current_step"] == 1
    assert "injoignable" in fetchone("SELECT body FROM activities WHERE type = 'sequence'")["body"]
    # compte déconnecté : pause du canal, la fiche n'est pas pénalisée
    execute("DELETE FROM prospect_sequences"); execute("DELETE FROM contacts")
    b2 = brand("Autre"); contact(b2["id"]); enrol(s, b2)
    fake = linkedin_fake(); fake.routes[("GET", r"/users/camille-exemple")] = (401, {"type": "errors/disconnected_account"})
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    a = fetchone("SELECT * FROM unipile_accounts")
    assert a["paused_until"] > datetime.now(timezone.utc) and a["status"] == "CREDENTIALS"
    ps = fetchone("SELECT * FROM prospect_sequences")
    assert ps["status"] == "active" and ps["attempts"] == 0 and ps["current_step"] == 0
    # limite hebdomadaire d'invitations : action bloquée une semaine, report
    us.set_status("acc-linkedin", "OK")
    fake = linkedin_fake(); fake.routes[("POST", "/users/invite")] = (422, {"type": "errors/cannot_resend_yet"})
    due()
    us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)
    a = fetchone("SELECT * FROM unipile_accounts")
    assert "linkedin_invite" in a["blocked"] and us.room(a, "linkedin_invite") == 0
    assert fetchone("SELECT next_send_at FROM prospect_sequences")["next_send_at"] > datetime.now(timezone.utc) + timedelta(days=6)


# ── Instagram : Unipile ou repli instagrapi ───────────────────────────────────

def test_instagram_unipile_or_instagrapi_fallback(monkeypatch):
    cr = creator("lea.style.demo", instagram_pk="123")
    s = sequence([{"subject": "", "body": "Coucou {prenom} !", "delay_days": 0}], canal="instagram_dm", target="creator")
    enrol(s, cr, key="creator_id")
    sent = []
    monkeypatch.setattr(igdm, "configured", lambda: True)
    monkeypatch.setattr(igdm, "dm_paused", lambda: None)
    monkeypatch.setattr(igdm, "send_dm", lambda pk, text: sent.append((pk, text)) or "thread-1")
    monkeypatch.setattr(igdm, "thread_has_reply", lambda t: False)
    # Unipile configuré avec un compte Instagram : c'est lui qui envoie, instagrapi ne fait rien
    keys(); account("INSTAGRAM")
    assert seqs.process_sequences(cfg={}, pause=(0, 0))["instagram_dm"] == 0 and sent == []
    fake = Fake({("GET", r"/users/lea\.style\.demo"): (200, {"provider_id": "1", "provider_messaging_id": "IGMSG1"}),
                 ("POST", "/chats"): (201, {"chat_id": "ig-ch", "message_id": "ig-m"})})
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["instagram_dm"] == 1
    assert "IGMSG1" in form(fake.sent("POST", "/chats")[0]) and "dis-le-moi" in form(fake.sent("POST", "/chats")[0])
    assert fetchone("SELECT instagram_msg_id FROM creators")["instagram_msg_id"] == "IGMSG1"
    # sans compte Unipile : repli instagrapi
    execute("DELETE FROM unipile_accounts"); execute("UPDATE prospect_sequences SET status = 'active', current_step = 0")
    due()
    assert seqs.process_sequences(cfg={}, pause=(0, 0))["instagram_dm"] == 1 and sent[0][0] == "123"


# ── WhatsApp : manuel par défaut ──────────────────────────────────────────────

def test_whatsapp_manual_by_default_auto_only_for_brands(c):
    keys(); account("WHATSAPP", days=10)
    b = brand(whatsapp="+33612345678")
    manual = sequence([{"canal": "whatsapp", "subject": "", "body": "Bonjour {prenom}", "delay_days": 0}])
    enrol(manual, b)
    assert wa.whatsapp_steps() == 1 and fetchone("SELECT link FROM tasks")["link"].startswith("https://wa.me/33612345678")
    fake = Fake({("POST", "/chats"): (201, {"chat_id": "wa-ch", "message_id": "wa-m"})})
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["whatsapp"] == 0 and fake.calls == []
    # option « envoyer automatiquement » : envoi par Unipile, pas de tâche
    execute("DELETE FROM prospect_sequences"); execute("DELETE FROM tasks")
    auto = sequence([{"canal": "whatsapp", "auto": True, "subject": "", "body": "Bonjour {prenom}", "delay_days": 0}])
    enrol(auto, b)
    assert wa.whatsapp_steps() == 0
    assert us.process(cl=fake.client(), sleep=lambda x: None, now=OFFICE)["whatsapp"] == 1
    assert "33612345678@s.whatsapp.net" in form(fake.sent("POST", "/chats")[0])
    assert fetchone("SELECT type, chat_id FROM messages") == {"type": "whatsapp", "chat_id": "wa-ch"}
    # créateurs : l'option est refusée
    r = c.post("/api/sequences", json={"nom": "C", "canal": "email", "target_type": "creator", "steps": [
        {"subject": "Objet", "body": "Coucou", "delay_days": 0}, {"canal": "whatsapp", "auto": True, "body": "Coucou"}]})
    assert r.status_code == 400
    r = c.post("/api/sequences", json={"nom": "B", "canal": "email", "target_type": "brand", "steps": [
        {"subject": "Objet", "body": "Bonjour", "delay_days": 0}, {"canal": "linkedin", "body": "Bonjour", "accept_days": 10},
        {"canal": "whatsapp", "auto": True, "body": "Bonjour"}]})
    assert r.status_code == 201 and r.json()["steps"][1]["accept_days"] == 10 and r.json()["steps"][2]["auto"] is True


# ── Réponse depuis l'inbox ────────────────────────────────────────────────────

def test_inbox_reply_goes_through_linkedin_chat(c):
    keys(); account("LINKEDIN")
    b = brand(status="replied", email_contact="hello@maisonlune.example"); contact(b["id"])
    execute("INSERT INTO messages (type, direction, status, brand_id, body, account_id, chat_id, sentiment) "
            "VALUES ('linkedin', 'inbound', 'received', %s, 'Oui !', 'acc-linkedin', 'ch-9', 'positive')", [b["id"]])
    d = c.get(f"/api/conversations/brand/{b['id']}").json()
    assert d["reply"]["channel"] == "linkedin" and {o["channel"] for o in d["reply"]["options"]} == {"linkedin", "email"}
    assert d["conversation"]["channels"] == ["linkedin"]
    r = c.post(f"/api/conversations/brand/{b['id']}/reply", json={"body": "Merci Camille !", "channel": "linkedin"})
    assert r.status_code == 202 and r.json()["type"] == "linkedin"
    fake = Fake({("POST", r"/chats/ch-9/messages"): (201, {"message_id": "out-1"})})
    assert us.send_queued(cl=fake.client()) == 1
    m = fetchone("SELECT * FROM messages WHERE direction = 'outbound'")
    assert m["status"] == "sent" and m["external_id"] == "out-1" and "Merci Camille" in form(fake.sent("POST", r"/chats/ch-9/messages")[0])
    assert c.get("/api/conversations?channel=linkedin").json()["total"] == 1
    # compte à reconnecter : plus de fil LinkedIn proposé, l'email reprend la main
    execute("UPDATE unipile_accounts SET status = 'CREDENTIALS'")
    d = c.get(f"/api/conversations/brand/{b['id']}").json()
    assert d["reply"]["channel"] == "email"
    assert c.post(f"/api/conversations/brand/{b['id']}/reply", json={"body": "x", "channel": "linkedin"}).status_code == 400


# ── Prospecteur LinkedIn ──────────────────────────────────────────────────────

def test_linkedin_prospector_companies_and_decision_makers():
    from sources.linkedin import from_linkedin
    keys(); account("LINKEDIN")
    existing = brand("Lune Ancienne", domaine="lune.example", champs_manuels=["ville"], ville="Nantes")
    companies = [{"type": "COMPANY", "id": "111", "name": "Maison Lune", "profile_url": "https://www.linkedin.com/company/maison-lune/"},
                 {"type": "COMPANY", "id": "222", "name": "Atelier Brume", "profile_url": "https://www.linkedin.com/company/atelier-brume/"}]
    profiles = {"maison-lune": {"id": "111", "name": "Maison Lune", "website": "https://www.lune.example/",
                                "industry": ["Retail Apparel and Fashion"], "employee_count_range": {"from": 11, "to": 50},
                                "locations": [{"is_headquarter": True, "city": "Lyon", "postalCode": "69002", "country": "FR"}],
                                "public_identifier": "maison-lune"},
                "atelier-brume": {"id": "222", "name": "Atelier Brume", "website": "https://brume.example",
                                  "public_identifier": "atelier-brume"}}
    people = [{"type": "PEOPLE", "id": "ACoP1", "name": "Camille Exemple", "headline": "Fondatrice chez Maison Lune",
               "public_identifier": "camille-exemple"},
              {"type": "PEOPLE", "id": "ACoP2", "name": "Hugo Test", "headline": "Directeur marketing",
               "public_identifier": "hugo-test"},
              {"type": "PEOPLE", "id": "ACoP3", "name": "Nina Stagiaire", "headline": "Stagiaire logistique",
               "public_identifier": "nina-stagiaire"}]

    def search(request):
        body = json.loads(request.content)
        if body["category"] == "companies":
            assert body["api"] == "classic" and body["location"] == ["105015875"] and body["headcount"] == [{"min": 11, "max": 50}]
            return 200, {"items": companies, "cursor": None}
        return 200, {"items": people, "cursor": None}

    fake = Fake({("GET", "/linkedin/search/parameters"): (200, {"items": [{"id": "105015875", "title": "France"}]}),
                 ("POST", "/linkedin/search"): search,
                 ("GET", r"/linkedin/company/([a-z\-]+)"): lambda r: (200, profiles[r.url.path.rsplit("/", 1)[-1]])})
    search_row = execute("INSERT INTO searches (target, domaine, sources, max_results, options) VALUES ('brand', 'mode', "
                         "ARRAY['linkedin'], 10, %s) RETURNING *", [json.dumps({"effectif": ["11-50"], "decideurs": True})])
    stats = from_linkedin(dict(search_row), {"ig": ["marque de vêtements"], "manuels": {}}, 10, cl=fake.client(), sleep=lambda x: None)
    assert stats["found"] == 2 and stats["new"] == 1
    lune = fetchone("SELECT * FROM brands WHERE id = %s", [existing["id"]])           # rapprochée par le domaine
    assert lune["nom"] == "Lune Ancienne" and lune["ville"] == "Nantes"                  # saisie manuelle jamais écrasée
    assert lune["linkedin_url"] == "https://www.linkedin.com/company/maison-lune/" and lune["effectif"] == "11 à 50 salariés"
    brume = fetchone("SELECT * FROM brands WHERE nom = 'Atelier Brume'")
    assert brume["source"] == "linkedin" and brume["domaine"] == "brume.example"
    cts = fetchall("SELECT * FROM contacts WHERE brand_id = %s ORDER BY principal DESC", [lune["id"]])
    assert [x["nom"] for x in cts] == ["Camille Exemple", "Hugo Test"] and cts[0]["principal"] and not cts[1]["principal"]
    assert cts[0]["linkedin"].endswith("/in/camille-exemple/") and cts[0]["linkedin_id"] == "ACoP1"
    # relance : aucun doublon (marques ni contacts)
    search_row = execute("INSERT INTO searches (target, domaine, sources, max_results, options) VALUES ('brand', 'mode', "
                         "ARRAY['linkedin'], 10, %s) RETURNING *", [json.dumps({"effectif": ["11-50"], "decideurs": True})])
    stats = from_linkedin(dict(search_row), {"ig": ["marque de vêtements"], "manuels": {}}, 10, cl=fake.client(), sleep=lambda x: None)
    assert stats["new"] == 0 and fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == 2
    assert fetchone("SELECT COUNT(*) AS n FROM contacts WHERE brand_id = %s", [lune["id"]])["n"] == 2
    assert up.used(db, "acc-linkedin", "search_rows") > 0 and up.used(db, "acc-linkedin", "linkedin_company") == 4


def test_decision_makers_button_and_daily_cap(c):
    keys(); account("LINKEDIN")
    b = brand()
    db.add_suppression("linkedin", "hugo-test", "stop")
    fake = Fake({("POST", "/linkedin/search"): (200, {"items": [
        {"type": "PEOPLE", "id": "ACoP2", "name": "Hugo Test", "headline": "CEO", "public_identifier": "hugo-test"},
        {"type": "PEOPLE", "id": "ACoP1", "name": "Camille Exemple", "headline": "Head of Marketing",
         "public_identifier": "camille-exemple"}]})})
    unipile_router.TRANSPORT = httpx.MockTransport(fake)
    r = c.post(f"/api/unipile/decideurs/{b['id']}")
    assert r.status_code == 200 and r.json()["added"] == 1                               # Hugo est dans la liste d'exclusion
    body = json.loads(fake.sent("POST", "/linkedin/search")[0].content)
    assert body["category"] == "people" and "title" in body["advanced_keywords"]
    assert fetchone("SELECT prenom_decideur FROM brands WHERE id = %s", [b["id"]])["prenom_decideur"] == "Camille"
    up.bump(db, "acc-linkedin", "search_rows", 1000)
    assert c.post(f"/api/unipile/decideurs/{b['id']}").status_code == 429


# ── Démo : aucun appel réseau ─────────────────────────────────────────────────

def test_demo_has_fake_accounts_conversations_and_prospector(c):
    def no_network(request):
        raise AssertionError("appel réseau en mode démo")
    unipile_router.TRANSPORT = httpx.MockTransport(no_network)
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).status_code == 200
    st = c.get("/api/unipile", headers=D).json()
    assert st["demo"] and [a["provider"] for a in st["accounts"]] == ["LINKEDIN", "INSTAGRAM", "WHATSAPP"]
    assert all(a["status"] == "OK" for a in st["accounts"]) and st["accounts"][2]["ramping"]
    assert c.post("/api/unipile/connect", json={"provider": "LINKEDIN"}, headers=D).json()["demo"]
    assert c.put("/api/unipile/keys", json={"dsn": DSN, "api_key": "x"}, headers=D).status_code == 403
    convs = c.get("/api/conversations?channel=linkedin", headers=D).json()
    assert convs["total"] >= 1
    first = convs["data"][0]
    d = c.get(f"/api/conversations/brand/{first['id']}", headers=D).json()
    assert any(i.get("channel") == "linkedin" for i in d["items"])
    brand_id = c.get("/api/brands?limit=1", headers=D).json()["data"][0]["id"]
    assert c.post(f"/api/unipile/decideurs/{brand_id}", headers=D).json()["added"] >= 1
    s = c.post("/api/searches", json={"target": "brand", "domaine": "mode", "sources": ["linkedin"], "max_results": 10,
                                      "options": {"effectif": ["11-50"], "decideurs": True}}, headers=D)
    assert s.status_code == 201 and s.json()["options"]["decideurs"] is True
    settings = c.get("/api/settings", headers=D).json()
    assert settings["integrations"]["unipile_linkedin"] is True

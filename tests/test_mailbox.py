"""Boîte mail du CRM : tous les emails reçus enregistrés et classés, envoyés visibles, actions (lu, archivé, catégorie,
réponse dans le fil, fiche créée ou rattachée, exclusion), plusieurs boîtes connectées et mode démo."""
import json
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

import psycopg2
import pytest
from fastapi.testclient import TestClient

import main
import vault
from db import get_setting, set_setting
from database import execute, fetchall, fetchone
from outreach import accounts, mailbox, replies, sequences as seqs
from outreach.mailer import load_config, parse_raw

H = {"x-api-key": "test-key"}
CFG = {"mode": "smtp", "email": "hello@gofitted.fr", "from_name": "David de Fitted", "signature": "David", "daily_limit": 40}
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def fresh():
    execute("TRUNCATE mail_accounts, mailbox, suppressions, contacts CASCADE")
    replies._seen.clear(); replies._seen_by_account.clear()
    yield
    execute("TRUNCATE mail_accounts, mailbox, suppressions, contacts CASCADE")


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


class FakeMailer:
    def __init__(self, name=""):
        self.sent, self.name = [], name

    def send(self, msg, thread_ref=None):
        self.sent.append(msg)
        return {"external_id": msg["Message-ID"], "thread_ref": thread_ref or msg["Message-ID"]}


class Box:
    """Boîte relevée : rend les emails donnés une fois (clé « vu »), note la fenêtre demandée."""
    def __init__(self, mails):
        self.mails, self.days = mails, []

    def fetch_inbound(self, days, seen):
        self.days.append(days)
        out = [m for m in self.mails if m["key"] not in seen]
        seen.update(m["key"] for m in out)
        return out


def raw(sender, text, msgid, subject="Bonjour", headers=None, days_ago=0, to="hello@gofitted.fr", attach=None):
    r = EmailMessage()
    r["From"], r["To"], r["Subject"], r["Message-ID"] = sender, to, subject, msgid
    r["Date"] = format_datetime(datetime.now(timezone.utc) - timedelta(days=days_ago))
    for k, v in (headers or {}).items():
        r[k] = v
    r.set_content(text)
    if attach:
        r.add_attachment(b"x" * 1200, maintype="application", subtype="pdf", filename=attach)
    return {**parse_raw(r.as_bytes()), "key": f"k:{msgid}"}


def brand(nom="Maison Lune", email="hello@lune.example", **kw):
    data = {**dict(nom=nom, domaine=nom.lower().replace(" ", "") + ".example", email_contact=email, secteur="mode",
                   status="contacted", prenom_decideur="Camille"), **kw}
    return execute(f"INSERT INTO brands ({', '.join(data)}) VALUES ({', '.join(['%s'] * len(data))}) RETURNING *", list(data.values()))


def seq(account_id=None, nom="Premier contact"):
    steps = [{"subject": "Des créateurs pour {marque}", "body": "Bonjour {prenom},\n\nOn en parle ?", "delay_days": 0}]
    return execute("INSERT INTO sequences (nom, target_type, canal, steps, mail_account_id) VALUES (%s, 'brand', 'email', %s, %s) "
                   "RETURNING *", [nom, json.dumps(steps), account_id])


def first_contact(b):
    s = seq()
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], b["id"]])
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    return m.sent[0]["Message-ID"]


def account(email, default=False, limit=40, label=None, mode="smtp"):
    return execute("INSERT INTO mail_accounts (email, label, mode, config, secret, daily_limit, is_default, connected_at, from_name, signature) "
                   "VALUES (%s, %s, %s, '{}', %s, %s, %s, NOW(), %s, %s) RETURNING *",
                   [email, label, mode, vault.seal({"password": "pw"}), limit, default, f"{label or 'Fitted'}", f"Signé {label}"])


# ── Enregistrement et catégories ──────────────────────────────────────────────

def test_every_email_stored_once_with_category():
    b = brand()
    mails = {
        "nouveau": raw("Julie Fictive <julie@atelier-nord.example>", "Bonjour, je voudrais travailler avec vous.", "<n@x>",
                       attach="brief.pdf"),
        "notification": raw("Outil <news@outil.example>", "Les nouveautés du mois", "<l@x>",
                            headers={"List-Unsubscribe": "<mailto:u@outil.example>", "Precedence": "bulk"}),
        "notification ": raw("no-reply@banque.example", "Votre relevé est disponible", "<nr@x>"),
        "automatique": raw("pierre@client.example", "Je suis absent jusqu'au 12/12.", "<a@x>", subject="Réponse automatique : Bonjour",
                           headers={"Auto-Submitted": "auto-replied"}),
        "rejet": raw("MAILER-DAEMON@mx.example", "Address not found 5.1.1", "<b@x>", subject="Undelivered Mail Returned to Sender"),
        "prospect": raw("Camille <hello@lune.example>", "Une question sur vos tarifs", "<p@x>"),
        "autre": raw("associe@gofitted.fr", "Tu as vu ce lead ?", "<i@x>"),
    }
    own = {"hello@gofitted.fr", "associe@gofitted.fr"}
    for mail in mails.values():
        assert mailbox.store(mail, None, own)
        assert mailbox.store(mail, None, own) is None                    # une seule fois (Message-ID)
    rows = {r["external_id"]: r for r in fetchall("SELECT * FROM mailbox")}
    assert len(rows) == len(mails)
    for cat, mail in mails.items():
        assert rows[mail["message_id"]]["category"] == cat.strip(), cat
    assert rows["<p@x>"]["brand_id"] == b["id"]
    n = rows["<n@x>"]
    assert n["attachments"] == [{"name": "brief.pdf", "size": 1200, "type": "application/pdf"}]
    assert n["to_emails"] == ["hello@gofitted.fr"] and n["from_name"] == "Julie Fictive" and "travailler" in n["body"]


def test_poll_stores_everything_links_prospect_and_keeps_processing(c):
    b = brand()
    first = first_contact(b)
    brands_before = fetchone("SELECT COUNT(*) AS n FROM brands")["n"]
    queued_before = fetchone("SELECT COUNT(*) AS n FROM messages WHERE status = 'queued'")["n"]
    reply = raw("Camille <hello@lune.example>", "Oui, avec plaisir, on s'appelle ?", "<r1@lune.example>",
                subject="Re: Des créateurs pour Maison Lune", headers={"In-Reply-To": first})
    unknown = raw("Inconnu <paul@studio-ouest.example>", "Bonjour, vous travaillez avec des marques de sport ?", "<u1@x>")
    news = raw("news@media.example", "Lettre hebdo", "<nl@x>", headers={"List-Unsubscribe": "<https://media.example/u>"})
    box = Box([reply, unknown, news])
    assert replies.poll_replies(mailer=box, own_email=CFG["email"]) == 1
    # traitement habituel : la réponse rejoint la conversation, le prospect passe en « répondu »
    inbound = fetchall("SELECT * FROM messages WHERE direction = 'inbound'")
    assert len(inbound) == 1 and inbound[0]["sentiment"] == "positive"
    assert fetchone("SELECT status FROM brands WHERE id = %s", [b["id"]])["status"] == "replied"
    rows = {r["external_id"]: r for r in fetchall("SELECT * FROM mailbox")}
    assert rows["<r1@lune.example>"]["message_id"] == inbound[0]["id"] and rows["<r1@lune.example>"]["category"] == "prospect"
    assert rows["<u1@x>"]["category"] == "nouveau" and rows["<u1@x>"]["brand_id"] is None and rows["<nl@x>"]["category"] == "notification"
    # jamais de fiche créée toute seule, jamais rien d'envoyé
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == brands_before
    assert fetchone("SELECT COUNT(*) AS n FROM creators")["n"] == 0
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE status = 'queued'")["n"] == queued_before
    # nouveau passage : rien en double
    box.mails.append(reply)
    replies._seen.clear()
    replies.poll_replies(mailer=box, own_email=CFG["email"])
    assert fetchone("SELECT COUNT(*) AS n FROM mailbox")["n"] == 3
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE direction = 'inbound'")["n"] == 1


def test_history_30_days_then_usual_window():
    old = raw("ancien@client.example", "Un vieux message", "<old@x>", days_ago=12)
    box = Box([old])
    replies.poll_replies(mailer=box, own_email=CFG["email"])
    assert box.days == [30]
    assert fetchone("SELECT received_at FROM mailbox")["received_at"] < datetime.now(timezone.utc) - timedelta(days=11)
    assert not fetchall("SELECT 1 FROM messages")                   # historique : enregistré, pas traité
    replies.poll_replies(mailer=box, own_email=CFG["email"])
    assert box.days == [30, 3]
    assert get_setting("mailbox_backfill")[0].get(CFG["email"])


# ── API : liste, compteurs, lu, archivé, catégorie ───────────────────────────

def _seed_box():
    b = brand()
    for mail in (raw("julie@atelier-nord.example", "Bonjour, un partenariat ?", "<n1@x>"),
                 raw("julie@atelier-nord.example", "Je relance ma demande", "<n2@x>"),
                 raw("no-reply@outil.example", "Alerte", "<a1@x>"),
                 raw("hello@lune.example", "Nos tarifs ?", "<p1@x>")):
        mailbox.store(mail, None, {CFG["email"]})
    execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, to_email, from_email, sent_at) "
            "VALUES ('email', 'outbound', 'sent', %s, 'Des créateurs', 'Bonjour Camille', 'hello@lune.example', %s, NOW())",
            [b["id"], CFG["email"]])
    return b


def test_list_filters_counters_read_archive_category(c):
    _seed_box()
    d = c.get("/api/mailbox").json()
    assert d["total"] == 4 and d["counts"]["unread"] == 4 and d["counts"]["sent"] == 1
    assert d["counts"]["categories"]["nouveau"] == {"total": 2, "unread": 2}
    assert d["counts"]["categories"]["notification"]["total"] == 1 and d["counts"]["categories"]["prospect"]["total"] == 1
    assert [r["category"] for r in c.get("/api/mailbox?category=nouveau").json()["data"]] == ["nouveau", "nouveau"]
    assert c.get("/api/mailbox", params={"q": "relance"}).json()["total"] == 1
    sent = c.get("/api/mailbox?folder=sent").json()["data"]
    assert len(sent) == 1 and sent[0]["to_email"] == "hello@lune.example" and sent[0]["prospect"]["name"] == "Maison Lune"
    assert c.get(f"/api/mailbox/sent/{sent[0]['id']}").json()["body"] == "Bonjour Camille"
    nid = next(r["id"] for r in d["data"] if r["subject"] == "Bonjour" and "relance" in r["preview"])
    assert c.post(f"/api/mailbox/{nid}/read", json={"value": True}).json()["read"]
    assert c.get("/api/mailbox?unread=true").json()["total"] == 3
    assert c.get("/api/mailbox/summary").json() == {"unread_nouveau": 1, "unread": 3, "accounts": []}
    c.post(f"/api/mailbox/{nid}/read", json={"value": False})
    assert c.get("/api/mailbox/summary").json()["unread_nouveau"] == 2
    c.post(f"/api/mailbox/{nid}/archive", json={"value": True})
    assert c.get("/api/mailbox").json()["total"] == 3 and c.get("/api/mailbox?folder=archived").json()["total"] == 1
    c.post(f"/api/mailbox/{nid}/archive", json={"value": False})
    assert c.post(f"/api/mailbox/{nid}/category", json={"category": "autre"}).status_code == 200
    row = fetchone("SELECT category, category_manual FROM mailbox WHERE id = %s", [nid])
    assert row == {"category": "autre", "category_manual": True}
    assert c.post(f"/api/mailbox/{nid}/category", json={"category": "spam"}).status_code == 422


def test_reply_in_thread_with_exclusion_checked(c):
    mailbox.store(raw("Julie <julie@atelier-nord.example>", "Bonjour, un partenariat ?", "<n1@atelier-nord.example>",
                      subject="Partenariat"), None, set())
    mid = fetchone("SELECT id FROM mailbox")["id"]
    r = c.post(f"/api/mailbox/{mid}/reply", json={"body": "Bonjour Julie, avec plaisir."})
    assert r.status_code == 202 and r.json()["subject"] == "Re: Partenariat"
    out = fetchone("SELECT * FROM messages WHERE direction = 'outbound'")
    target = fetchone("SELECT * FROM messages WHERE id = %s", [out["reply_to"]])
    assert target["external_id"] == "<n1@atelier-nord.example>" and target["handled_at"] is not None
    assert out["to_email"] == "julie@atelier-nord.example" and out["status"] == "queued" and out["brand_id"] is None
    m = FakeMailer()
    assert seqs.send_queued(mailer=m, cfg=CFG) == 1
    assert m.sent[0]["In-Reply-To"] == "<n1@atelier-nord.example>" and m.sent[0]["References"] == "<n1@atelier-nord.example>"
    assert not fetchall("SELECT 1 FROM activities")                     # pas de fiche : rien à journaliser
    # liste d'exclusion : refus
    c.post("/api/suppressions", json={"value": "atelier-nord.example", "kind": "domain"})
    r = c.post(f"/api/mailbox/{mid}/reply", json={"body": "Encore moi"})
    assert r.status_code == 409 and "exclusion" in r.json()["detail"]
    assert c.get(f"/api/mailbox/{mid}").json()["reply"]["reason"].startswith("Dans la liste d'exclusion")
    # adresse qui n'accepte pas de réponse
    mailbox.store(raw("no-reply@outil.example", "Alerte", "<a1@x>"), None, set())
    aid = fetchone("SELECT id FROM mailbox WHERE external_id = '<a1@x>'")["id"]
    assert c.post(f"/api/mailbox/{aid}/reply", json={"body": "?"}).status_code == 400
    # une réponse de Julie à notre réponse n'est pas prise pour une réponse de prospect (pas de fiche)
    back = raw("julie@atelier-nord.example", "Merci !", "<n2@atelier-nord.example>", headers={"In-Reply-To": m.sent[0]["Message-ID"]})
    assert replies.process_inbound(back, CFG["email"]) is False
    assert not fetchall("SELECT 1 FROM tasks")


def test_create_fiche_dedup_and_attach(c):
    mailbox.store(raw("Julie Fictive <julie@atelier-nord.example>", "Bonjour, un partenariat ?", "<n1@x>"), None, set())
    mailbox.store(raw("contact@atelier-nord.example", "Bonjour, c'est encore nous", "<n2@x>"), None, set())
    mailbox.store(raw("Léa <lea.style@gmail.com>", "Coucou, je suis créatrice", "<g1@x>"), None, set())
    ids = {r["external_id"]: r["id"] for r in fetchall("SELECT id, external_id FROM mailbox")}
    sug = c.get(f"/api/mailbox/{ids['<n1@x>']}").json()["suggestion"]
    assert sug["kind"] == "brand" and sug["nom"] == "Atelier Nord" and sug["existing"] is None
    r = c.post(f"/api/mailbox/{ids['<n1@x>']}/create-prospect", json={}).json()
    assert r["created"] and r["prospect"]["kind"] == "brand" and r["prospect"]["name"] == "Atelier Nord"
    b = fetchone("SELECT * FROM brands WHERE id = %s", [r["prospect"]["id"]])
    assert b["domaine"] == "atelier-nord.example" and b["email_decideur"] == "julie@atelier-nord.example" and b["prenom_decideur"] == "Julie"
    # l'email est dans la conversation
    conv = c.get(f"/api/conversations/brand/{b['id']}").json()
    assert any(i["type"] == "message" and i["subject"] == "Bonjour" for i in conv["items"])
    assert fetchone("SELECT category FROM mailbox WHERE id = %s", [ids["<n1@x>"]])["category"] == "prospect"
    # même domaine : la fiche existante est reprise, pas de doublon
    r2 = c.post(f"/api/mailbox/{ids['<n2@x>']}/create-prospect", json={}).json()
    assert not r2["created"] and r2["prospect"]["id"] == str(b["id"])
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == 1
    assert fetchone("SELECT 1 FROM contacts WHERE brand_id = %s AND email = 'contact@atelier-nord.example'", [b["id"]])
    # webmail : créateur, compte Instagram demandé
    assert c.post(f"/api/mailbox/{ids['<g1@x>']}/create-prospect", json={}).status_code == 400
    r3 = c.post(f"/api/mailbox/{ids['<g1@x>']}/create-prospect", json={"instagram_handle": "@Lea.Style"}).json()
    cr = fetchone("SELECT * FROM creators WHERE id = %s", [r3["prospect"]["id"]])
    assert r3["created"] and cr["instagram_handle"] == "lea.style" and cr["email"] == "lea.style@gmail.com"
    # rattacher à une fiche existante (recherche)
    mailbox.store(raw("paul@ailleurs.example", "Bonjour", "<x1@x>"), None, set())
    xid = fetchone("SELECT id FROM mailbox WHERE external_id = '<x1@x>'")["id"]
    found = c.get("/api/mailbox/fiches", params={"q": "atelier"}).json()["data"]
    assert found[0]["id"] == str(b["id"])
    assert c.post(f"/api/mailbox/{xid}/attach", json={"kind": "brand", "id": str(b["id"])}).json()["prospect"]["name"] == "Atelier Nord"
    assert fetchone("SELECT brand_id FROM mailbox WHERE id = %s", [xid])["brand_id"] == b["id"]
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE brand_id = %s AND direction = 'inbound'", [b["id"]])["n"] == 3


def test_exclude_sender(c):
    b = brand(email="julie@atelier-nord.example")
    s = seq()
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], b["id"]])
    mailbox.store(raw("julie@atelier-nord.example", "Stop", "<n1@x>"), None, set())
    mid = fetchone("SELECT id FROM mailbox")["id"]
    r = c.post(f"/api/mailbox/{mid}/exclude", json={"scope": "email"}).json()
    assert r["added"] and r["stopped"] == 1
    assert fetchone("SELECT reason FROM suppressions WHERE value = 'julie@atelier-nord.example'")["reason"] == "manuel"
    mailbox.store(raw("lea@gmail.com", "x", "<g@x>"), None, set())
    gid = fetchone("SELECT id FROM mailbox WHERE external_id = '<g@x>'")["id"]
    assert c.post(f"/api/mailbox/{gid}/exclude", json={"scope": "domain"}).status_code == 400


# ── Plusieurs boîtes ──────────────────────────────────────────────────────────

def test_single_config_becomes_default_account():
    set_setting("mail", {"mode": "smtp", "email": "Hello@GoFitted.fr", "smtp_host": "smtp.example", "from_name": "David",
                         "daily_limit": 25}, {"password": "pw-1"})
    sql = (ROOT / "api" / "schema.sql").read_text()
    conn = psycopg2.connect(main.os.environ["DATABASE_URL"]); conn.autocommit = True
    conn.cursor().execute(sql); conn.cursor().execute(sql)           # rejouable : une seule boîte
    conn.close()
    rows = fetchall("SELECT * FROM mail_accounts")
    assert len(rows) == 1 and rows[0]["is_default"] and rows[0]["email"] == "hello@gofitted.fr" and rows[0]["daily_limit"] == 25
    assert rows[0]["config"] == {"smtp_host": "smtp.example"} and vault.unseal(rows[0]["secret"]) == {"password": "pw-1"}
    cfg = load_config()
    assert cfg["account_id"] == str(rows[0]["id"]) and cfg["password"] == "pw-1" and cfg["from_name"] == "David"


def test_poll_all_accounts_dedup_and_filter(c, monkeypatch):
    a, b = account("lea@gofitted.fr", default=True, label="Léa"), account("hugo@gofitted.fr", label="Hugo")
    p = brand()
    shared = raw("Julie <julie@atelier-nord.example>", "Bonjour à vous deux", "<both@x>", to="lea@gofitted.fr, hugo@gofitted.fr")
    only_b = raw("hello@lune.example", "Une question pour Hugo", "<hb@x>", to="hugo@gofitted.fr")
    boxes = {"lea@gofitted.fr": Box([shared]), "hugo@gofitted.fr": Box([dict(shared), only_b])}
    monkeypatch.setattr(replies, "get_mailer", lambda cfg: boxes[cfg["email"]])
    replies.poll_replies()
    assert fetchone("SELECT COUNT(*) AS n FROM mailbox")["n"] == 3                # une ligne par boîte
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE direction = 'inbound'")["n"] == 1   # traité une fois
    assert fetchone("SELECT mail_account_id FROM messages WHERE direction = 'inbound'")["mail_account_id"] == b["id"]
    d = c.get("/api/mailbox").json()
    assert d["total"] == 2
    grouped = next(r for r in d["data"] if r["from_email"] == "julie@atelier-nord.example")
    assert grouped["boxes"] == ["hugo@gofitted.fr", "lea@gofitted.fr"]
    assert c.get("/api/mailbox", params={"account": str(a["id"])}).json()["total"] == 1
    assert c.get("/api/mailbox", params={"account": str(b["id"])}).json()["total"] == 2
    assert {x["email"] for x in d["accounts"]} == {"lea@gofitted.fr", "hugo@gofitted.fr"}
    # lu sur une boîte : lu partout
    c.post(f"/api/mailbox/{grouped['id']}/read", json={"value": True})
    assert fetchone("SELECT COUNT(*) AS n FROM mailbox WHERE external_id = '<both@x>' AND read_at IS NULL")["n"] == 0
    # filtre « Boîte » des conversations
    convs = c.get("/api/conversations", params={"account": str(b["id"])}).json()["data"]
    assert [x["name"] for x in convs] == ["Maison Lune"]
    assert c.get("/api/conversations", params={"account": str(a["id"])}).json()["data"] == []
    th = c.get(f"/api/conversations/brand/{p['id']}").json()
    assert next(i for i in th["items"] if i["type"] == "message")["mailbox"] == "hugo@gofitted.fr"
    assert th["reply"]["from"] == "hugo@gofitted.fr"
    assert fetchone("SELECT last_poll_at FROM mail_accounts WHERE id = %s", [a["id"]])["last_poll_at"]


def test_sequences_send_from_their_account_with_daily_limit(monkeypatch):
    a, b = account("lea@gofitted.fr", default=True, limit=1, label="Léa"), account("hugo@gofitted.fr", limit=5, label="Hugo")
    s_default, s_hugo = seq(nom="Défaut"), seq(str(b["id"]), nom="Hugo")
    for i in range(2):
        for s, tag in ((s_default, "d"), (s_hugo, "h")):
            p = brand(f"Marque {tag}{i}", f"c{i}@{tag}{i}.example")
            execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], p["id"]])
    fakes = {"lea@gofitted.fr": FakeMailer(), "hugo@gofitted.fr": FakeMailer()}
    monkeypatch.setattr(seqs, "get_mailer", lambda cfg: fakes[cfg["email"]])
    assert seqs.process_sequences(pause=(0, 0))["email"] == 3
    assert len(fakes["lea@gofitted.fr"].sent) == 1 and len(fakes["hugo@gofitted.fr"].sent) == 2   # limite de Léa : 1 par jour
    assert "hugo@gofitted.fr" in fakes["hugo@gofitted.fr"].sent[0]["From"] and "Hugo" in fakes["hugo@gofitted.fr"].sent[0]["From"]
    assert "Signé Hugo" in fakes["hugo@gofitted.fr"].sent[0].get_content()
    rows = fetchall("SELECT m.mail_account_id, m.from_email, s.nom FROM messages m JOIN sequences s ON s.id = m.sequence_id")
    assert {(r["nom"], r["from_email"], r["mail_account_id"]) for r in rows} == {
        ("Défaut", "lea@gofitted.fr", a["id"]), ("Hugo", "hugo@gofitted.fr", b["id"])}
    assert accounts.sent_today("lea@gofitted.fr") == 1
    assert seqs.process_sequences(pause=(0, 0))["email"] == 0          # Léa a atteint sa limite, Hugo n'a plus rien


def test_reply_leaves_from_the_account_of_the_thread(c, monkeypatch):
    a, b = account("lea@gofitted.fr", default=True, label="Léa"), account("hugo@gofitted.fr", label="Hugo")
    p = brand()
    execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, external_id, from_email, sentiment, mail_account_id) "
            "VALUES ('email', 'inbound', 'received', %s, 'Re: Bonjour', 'Oui', '<in@lune>', 'hello@lune.example', 'positive', %s)",
            [p["id"], b["id"]])
    r = c.post(f"/api/conversations/brand/{p['id']}/reply", json={"body": "Super, je vous appelle."}).json()
    assert r["mail_account_id"] == str(b["id"])
    mailbox.store(raw("julie@atelier-nord.example", "Bonjour Léa", "<to-lea@x>"), a["id"], set())
    mid = fetchone("SELECT id FROM mailbox")["id"]
    assert c.post(f"/api/mailbox/{mid}/reply", json={"body": "Bonjour Julie"}).status_code == 202
    fakes = {"lea@gofitted.fr": FakeMailer(), "hugo@gofitted.fr": FakeMailer()}
    monkeypatch.setattr(seqs, "get_mailer", lambda cfg: fakes[cfg["email"]])
    assert seqs.send_queued() == 2
    assert [m["To"] for m in fakes["hugo@gofitted.fr"].sent] == ["hello@lune.example"]
    assert [m["To"] for m in fakes["lea@gofitted.fr"].sent] == ["julie@atelier-nord.example"]
    assert fakes["lea@gofitted.fr"].sent[0]["In-Reply-To"] == "<to-lea@x>"
    # pause d'une boîte : seuls ses messages attendent
    execute("UPDATE mail_accounts SET health = %s WHERE id = %s",
            [json.dumps({"state": "quota", "paused_until": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}), b["id"]])
    c.post(f"/api/conversations/brand/{p['id']}/reply", json={"body": "Encore un mot"})
    c.post(f"/api/mailbox/{mid}/reply", json={"body": "Et un autre"})
    assert seqs.send_queued() == 1
    assert fetchone("SELECT COUNT(*) AS n FROM messages WHERE status = 'queued'")["n"] == 1


def test_settings_accounts_api(c, monkeypatch):
    from routers import settings as st
    monkeypatch.setattr(st, "test_smtp", lambda *a: None); monkeypatch.setattr(st, "test_imap", lambda *a: None)
    body = {"email": "lea@gofitted.fr", "password": "pw", "smtp_host": "smtp.example", "smtp_port": 587,
            "imap_host": "imap.example", "label": "Léa"}
    first = c.post("/api/settings/mail/accounts/smtp", json=body).json()
    second = c.post("/api/settings/mail/accounts/smtp", json={**body, "email": "hugo@gofitted.fr", "label": "Hugo"}).json()
    assert first["is_default"] and not second["is_default"] and first["connected"] and "pw" not in json.dumps(second)
    s = c.get("/api/settings").json()
    assert [a["email"] for a in s["mail_accounts"]] == ["lea@gofitted.fr", "hugo@gofitted.fr"]
    assert s["mail"]["email"] == "lea@gofitted.fr" and get_setting("mail")[1] == {"password": "pw"}   # reflet de la boîte par défaut
    c.patch(f"/api/settings/mail/accounts/{second['id']}", json={"from_name": "Hugo de Fitted", "signature": "Hugo", "daily_limit": 20})
    assert c.post(f"/api/settings/mail/accounts/{second['id']}/default").status_code == 200
    assert load_config()["email"] == "hugo@gofitted.fr" and load_config()["daily_limit"] == 20
    assert get_setting("mail")[0]["from_name"] == "Hugo de Fitted"
    # pause propre à une boîte, signalée avec son adresse
    execute("UPDATE mail_accounts SET health = %s WHERE id = %s",
            [json.dumps({"state": "quota", "message": "Limite Gmail", "paused_until": "2099-01-01T00:00:00+00:00"}), first["id"]])
    s = c.get("/api/settings").json()
    assert s["pauses"]["mail"]["email"] == "lea@gofitted.fr" and len(s["pauses"]["mail_accounts"]) == 1
    # déconnecter la boîte par défaut : l'autre le devient
    assert c.delete(f"/api/settings/mail/accounts/{second['id']}").status_code == 204
    assert load_config()["email"] == "lea@gofitted.fr"
    # Google : l'état dit quelle boîte est connectée
    c.put("/api/settings/google", json={"client_id": "abc.apps.googleusercontent.com", "client_secret": "sec"})
    url = c.get("/api/settings/google/url", params={"account": "new"}).json()["url"]
    state = url.split("state=")[1]
    assert ".new." in state
    class R:
        def __init__(s, code, data): s.status_code, s._d = code, data
        def json(s): return s._d
    monkeypatch.setattr(st.httpx, "post", lambda *a, **k: R(200, {"access_token": "at", "refresh_token": "rt"}))
    monkeypatch.setattr(st.httpx, "get", lambda *a, **k: R(200, {"emailAddress": "Associe@GoFitted.fr"}))
    pub = TestClient(main.app, follow_redirects=False)
    assert pub.get(f"/oauth/google/callback?code=x&state={state}").headers["location"].endswith("?mail=ok")
    rows = {r["email"]: r for r in fetchall("SELECT * FROM mail_accounts")}
    assert rows["associe@gofitted.fr"]["mode"] == "google" and rows["lea@gofitted.fr"]["is_default"]
    # reconnecter une boîte précise avec une autre adresse : refusé
    url = c.get("/api/settings/google/url", params={"account": str(first["id"])}).json()["url"]
    assert pub.get(f"/oauth/google/callback?code=x&state={url.split('state=')[1]}").headers["location"].endswith("?mail=autre")
    # séquence : boîte d'envoi choisie
    seq_body = {"nom": "Par Léa", "canal": "email", "target_type": "brand", "mail_account_id": str(first["id"]),
                "steps": [{"subject": "Bonjour", "body": "Bonjour", "delay_days": 0}]}
    assert c.post("/api/sequences", json=seq_body).json()["mail_account_id"] == str(first["id"])
    assert c.post("/api/sequences", json={**seq_body, "mail_account_id": "00000000-0000-0000-0000-000000000001"}).status_code == 400


# ── Démo ──────────────────────────────────────────────────────────────────────

def test_demo_mailbox(c):
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).json() == {"ok": True}
    d = c.get("/api/mailbox?limit=200", headers=D).json()
    assert d["total"] >= 25 and all(d["counts"]["categories"][k]["total"] for k in ("prospect", "nouveau", "automatique", "rejet", "notification"))
    assert all(r["from_email"].endswith(".example") for r in d["data"])
    assert len(d["accounts"]) == 2 and all(a["email"].endswith(".example") for a in d["accounts"])
    assert c.get("/api/mailbox?folder=sent", headers=D).json()["total"] >= 5
    assert any(len(r["boxes"]) == 2 for r in d["data"])                       # reçu par les deux boîtes
    s = c.get("/api/settings", headers=D).json()
    assert len(s["mail_accounts"]) == 2
    assert len(c.get("/api/mailbox/summary", headers=D).json()["accounts"]) == 2          # filtre « Boîte » des deux vues
    assert not [r for r in d["data"] if r["category"] == "prospect" and r["from_email"].endswith("@fitted.example")]
    lea = next(r for r in d["data"] if r["from_email"] == "lea.voyage@mail.example")
    assert c.get(f"/api/mailbox/{lea['id']}", headers=D).json()["suggestion"]["kind"] == "creator"   # messagerie fictive

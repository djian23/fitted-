"""Messagerie en conversations : regroupement, états, report, réponse dans le fil, relances adaptées à la réponse,
jours fériés, suggestion IA (simulée) et mode démo."""
import json
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

import pytest
from fastapi.testclient import TestClient

import main
from db import set_setting
from database import execute, fetchall, fetchone
import calendar_fr as cal
import llm
from outreach import followups, replies, sequences as seqs, suggest
from outreach.mailer import parse_raw
from routers.conversations import intent, split_body

H = {"x-api-key": "test-key"}
CFG = {"mode": "smtp", "email": "hello@gofitted.fr", "from_name": "David de Fitted", "signature": "David\nFitted", "daily_limit": 40}


class FakeMailer:
    def __init__(self): self.sent = []
    def send(self, msg, thread_ref=None):
        self.sent.append(msg)
        return {"external_id": msg["Message-ID"], "thread_ref": thread_ref or msg["Message-ID"]}


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


def brand(nom="Maison Lune", email="hello@lune.fr", **kw):
    data = {**dict(nom=nom, domaine=nom.lower().replace(" ", "") + ".example", email_contact=email, secteur="mode",
                   status="contacted", prenom_decideur="Camille"), **kw}
    return execute(f"INSERT INTO brands ({', '.join(data)}) VALUES ({', '.join(['%s'] * len(data))}) RETURNING *", list(data.values()))


def creator(handle="lea.style", email="lea@mail.example", **kw):
    data = {**dict(instagram_handle=handle, nom="Léa Martin", niche="mode", email=email, status="contacted"), **kw}
    return execute(f"INSERT INTO creators ({', '.join(data)}) VALUES ({', '.join(['%s'] * len(data))}) RETURNING *", list(data.values()))


def seq(target="brand"):
    steps = [{"subject": "Des créateurs pour {marque}", "body": "Bonjour {prenom},\n\nOn en parle ?", "delay_days": 0},
             {"subject": "", "body": "Bonjour {prenom}, je me permets de relancer.", "delay_days": 3}]
    return execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('Premier contact', %s, 'email', %s) RETURNING *",
                   [target, json.dumps(steps)])


def msg(p, direction="outbound", hours_ago=1, col="brand_id", **kw):
    at = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    data = {col: p["id"], "type": "email", "direction": direction, "status": "sent" if direction == "outbound" else "received",
            "subject": "Des créateurs pour vous", "body": "Bonjour", "sent_at": at, "created_at": at, **kw}
    return execute(f"INSERT INTO messages ({', '.join(data)}) VALUES ({', '.join(['%s'] * len(data))}) RETURNING *", list(data.values()))


def inbound_mail(sender, text, msgid, reply_to=None, subject="Re: Des créateurs pour Maison Lune", auto=False):
    r = EmailMessage(); r["From"] = sender; r["Subject"] = subject; r["Message-ID"] = msgid
    if reply_to:
        r["In-Reply-To"] = reply_to
    if auto:
        r["Auto-Submitted"] = "auto-replied"
    r.set_content(text)
    return parse_raw(r.as_bytes())


def first_contact(b):
    """Premier email de séquence réellement « envoyé » (FakeMailer) : renvoie son Message-ID."""
    s = seq()
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], b["id"]])
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    return m.sent[0]["Message-ID"]


def conv_of(c, name, **params):
    rows = c.get("/api/conversations", params={"q": name, **params}).json()["data"]
    return next((r for r in rows if r["name"] == name), None)


# ── Regroupement et ordre ─────────────────────────────────────────────────────

def test_one_conversation_per_prospect_in_order(c):
    s = seq()
    b = brand()
    m1 = msg(b, hours_ago=72, sequence_id=s["id"], step=1)
    msg(b, hours_ago=48, sequence_id=s["id"], step=2, subject="Re: Des créateurs pour vous")
    msg(b, "inbound", hours_ago=5, sentiment="positive", subject="Re: Des créateurs pour vous", reply_to=m1["id"],
        body="Oui, avec plaisir !\n\nLe 1 déc. 2026 à 10:00, Fitted <hello@gofitted.fr> a écrit :\n> Bonjour Camille")
    msg(b, hours_ago=30, type="instagram_dm", subject=None, body="Coucou depuis Instagram")
    msg(b, hours_ago=20, type="whatsapp", subject=None, body="Message WhatsApp")
    execute("INSERT INTO activities (brand_id, type, body, created_at) VALUES (%s, 'note', 'Appel prévu jeudi', NOW() - interval '10 hours')", [b["id"]])
    other = brand("Autre", "a@autre.example")
    msg(other, hours_ago=2)

    r = c.get("/api/conversations").json()
    assert r["total"] == 2 and r["counts"]["state"]["all"] == 2
    lune = conv_of(c, "Maison Lune")
    assert lune["channels"] == ["email", "instagram_dm", "whatsapp"] and lune["count"] == 5
    assert lune["state"] == "to_handle" and lune["sentiment"] == "positive" and lune["last"]["direction"] == "inbound"
    assert lune["last"]["preview"] == "Oui, avec plaisir !"                      # la citation n'est pas dans l'aperçu

    d = c.get(f"/api/conversations/brand/{b['id']}").json()
    items = d["items"]
    assert [i["at"] for i in items] == sorted(i["at"] for i in items)
    kinds = [(i["type"], i.get("channel")) for i in items]
    assert kinds == [("message", "email"), ("message", "email"), ("message", "instagram_dm"), ("message", "whatsapp"),
                     ("note", None), ("message", "email")]
    assert [i.get("step_label") for i in items[:2]] == ["Premier message", "Relance 1"]
    last = items[-1]
    assert last["body"] == "Oui, avec plaisir !" and "a écrit" in last["quoted"] and last["direction"] == "inbound"
    assert d["reply"]["reply_to"] == last["id"] and d["reply"]["subject"] == "Re: Des créateurs pour vous"
    assert d["suggested_reply"] == "creneau"


def test_split_body_and_intent():
    p = split_body("Merci !\n\nDe : Fitted\nEnvoyé : lundi\nObjet : Re\n\nBonjour Camille")
    assert p["body"] == "Merci !" and "Bonjour Camille" in p["quoted"]
    assert intent("Quels sont vos tarifs ?", "brand", "neutral") == "tarifs"
    assert intent("Pas maintenant, nos budgets sont bouclés. Recontactez-moi en mars.", "brand", "neutral") == "plus_tard"
    assert intent("Comment ça marche concrètement ?", "brand", "neutral") == "fonctionnement"
    assert intent("Oui carrément, envoie-moi le lien", "creator", "positive") == "inscription"
    assert intent("Oui, envoyez-moi des profils. On lance une collection en mars.", "brand", "positive") == "profils"


# ── États, filtres, report, actions ───────────────────────────────────────────

def test_states_filters_and_actions(c):
    s = seq()
    a = brand("Alpha", "a@alpha.example")
    msg(a, hours_ago=30); msg(a, "inbound", hours_ago=3, sentiment="positive")
    b = brand("Bravo", "b@bravo.example")
    msg(b, hours_ago=30)
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, next_send_at) VALUES (%s, %s, 1, NOW() + interval '2 days')",
            [s["id"], b["id"]])
    w = brand("Charlie", "c@charlie.example")
    msg(w, hours_ago=40)
    lost = brand("Delta", "d@delta.example", status="lost")
    msg(lost, hours_ago=50); msg(lost, "inbound", hours_ago=45, sentiment="negative")
    e = creator()
    msg(e, hours_ago=10, col="creator_id", type="instagram_dm", subject=None)
    msg(e, "inbound", hours_ago=1, col="creator_id", type="instagram_dm", subject=None, sentiment="neutral", body="C'est payé combien ?")

    r = c.get("/api/conversations").json()
    assert r["counts"]["state"] == {"all": 5, "to_handle": 2, "waiting": 1, "scheduled": 1, "snoozed": 0, "done": 1}
    assert [x["state"] for x in r["data"][:2]] == ["to_handle", "to_handle"]          # À traiter d'abord
    assert [x["name"] for x in r["data"][:2]] == ["@lea.style", "Alpha"]               # puis par date
    assert {x["name"] for x in c.get("/api/conversations?state=to_handle").json()["data"]} == {"Alpha", "@lea.style"}
    f = c.get("/api/conversations?kind=creator").json()
    assert f["total"] == 1 and f["counts"]["state"]["to_handle"] == 1 and f["counts"]["kind"] == {"brand": 4, "creator": 1}
    ch = c.get("/api/conversations?channel=instagram_dm").json()
    assert ch["total"] == 1 and ch["counts"]["channel"]["email"] == 4
    assert c.get("/api/conversations?sentiment=positive").json()["data"][0]["name"] == "Alpha"
    assert c.get("/api/conversations?q=charlie").json()["total"] == 1
    assert c.get("/api/conversations?limit=2&offset=2").json()["total"] == 5
    assert conv_of(c, "Bravo")["next"]["label"] == "Relance 1"
    assert conv_of(c, "Delta")["state"] == "done"
    assert c.get(f"/api/conversations/creator/{e['id']}").json()["suggested_reply"] == "tarifs"
    assert c.get("/api/stats").json()["to_handle"] == 2

    # Reporter : date future seulement, puis la conversation revient
    assert c.post(f"/api/conversations/brand/{a['id']}/snooze", json={"until": date.today().isoformat()}).status_code == 400
    until = (date.today() + timedelta(days=3)).isoformat()
    assert c.post(f"/api/conversations/brand/{a['id']}/snooze", json={"until": until}).status_code == 200
    alpha = conv_of(c, "Alpha")
    assert alpha["state"] == "snoozed" and alpha["snoozed_until"].startswith(until)
    assert c.get("/api/stats").json()["to_handle"] == 1
    c.post(f"/api/conversations/brand/{a['id']}/snooze", json={"until": None})
    assert conv_of(c, "Alpha")["state"] == "to_handle"

    # Traité, puis remis à traiter
    c.post(f"/api/conversations/brand/{a['id']}/handled", json={"handled": True})
    assert conv_of(c, "Alpha")["state"] == "waiting" and c.get("/api/stats").json()["to_handle"] == 1
    assert fetchone("SELECT handled_at FROM messages WHERE brand_id = %s AND direction = 'inbound'", [a["id"]])["handled_at"]
    c.post(f"/api/conversations/brand/{a['id']}/handled", json={"handled": False})
    assert conv_of(c, "Alpha")["state"] == "to_handle"

    # Arrêter la séquence
    assert c.post(f"/api/conversations/brand/{b['id']}/stop-sequence").json() == {"stopped": 1}
    assert conv_of(c, "Bravo")["state"] == "waiting"

    # Perdu avec motif
    assert c.post(f"/api/conversations/brand/{w['id']}/lost", json={"motif": ""}).status_code == 422
    c.post(f"/api/conversations/brand/{w['id']}/lost", json={"motif": "Pas de budget"})
    assert fetchone("SELECT status, motif_perte FROM brands WHERE id = %s", [w["id"]]) == {"status": "lost", "motif_perte": "Pas de budget"}
    assert conv_of(c, "Charlie")["state"] == "done"
    assert c.get("/api/conversations?state=done").json()["total"] == 2


# ── Réponse dans le même fil ──────────────────────────────────────────────────

def test_reply_goes_in_the_same_thread(c):
    b = brand()
    first = first_contact(b)
    assert replies.process_inbound(inbound_mail("Camille <hello@lune.fr>", "Oui, on peut s'appeler ?", "<r1@lune.example>", first), CFG["email"])
    assert conv_of(c, "Maison Lune")["state"] == "to_handle"
    d = c.get(f"/api/conversations/brand/{b['id']}").json()
    inbound = [i for i in d["items"] if i["type"] == "message"][-1]
    r = c.post(f"/api/conversations/brand/{b['id']}/reply", json={"body": "Bonjour Camille, jeudi 11 h ?", "reply_to": d["reply"]["reply_to"]})
    assert r.status_code == 202 and r.json()["status"] == "queued" and r.json()["reply_to"] == inbound["id"]
    assert r.json()["subject"] == "Re: Des créateurs pour Maison Lune"
    assert conv_of(c, "Maison Lune")["state"] == "waiting"                          # répondu : plus à traiter
    assert not fetchone("SELECT 1 FROM tasks WHERE brand_id = %s AND done_at IS NULL", [b["id"]])   # « Répondre à » faite

    m = FakeMailer()
    assert seqs.send_queued(mailer=m, cfg=CFG) == 1
    sent = m.sent[0]
    assert sent["In-Reply-To"] == "<r1@lune.example>" and "<r1@lune.example>" in sent["References"]
    assert sent["Subject"] == "Re: Des créateurs pour Maison Lune"
    items = [i for i in c.get(f"/api/conversations/brand/{b['id']}").json()["items"] if i["type"] == "message"]
    assert items[-1]["direction"] == "outbound" and items[-1]["status"] == "sent"

    # garde-fous : pas d'adresse, liste d'exclusion
    nomail = brand("Sans Mail", None)
    assert c.post(f"/api/conversations/brand/{nomail['id']}/reply", json={"body": "x"}).status_code == 400
    assert c.get(f"/api/conversations/brand/{nomail['id']}").json()["reply"]["channel"] is None
    execute("INSERT INTO suppressions (kind, value, reason) VALUES ('email', 'hello@lune.fr', 'stop')")
    try:
        assert c.post(f"/api/conversations/brand/{b['id']}/reply", json={"body": "Encore moi"}).status_code == 409
        assert conv_of(c, "Maison Lune")["state"] == "done" and conv_of(c, "Maison Lune")["unsubscribed"]
    finally:
        execute("DELETE FROM suppressions WHERE value = 'hello@lune.fr'")


# ── Relances adaptées à la réponse ────────────────────────────────────────────

def test_later_date_parsing():
    T = date(2026, 12, 4)
    assert followups.later_date("Recontactez-moi en mars", T) == date(2027, 3, 1)
    assert followups.later_date("plutôt début septembre", T) == date(2027, 9, 1)
    assert followups.later_date("revenez vers nous dans 2 mois", T) == date(2027, 2, 4)
    assert followups.later_date("le mois prochain", T) == date(2027, 1, 4)              # 1er janvier férié, puis week-end
    assert followups.later_date("à la rentrée", T) == date(2027, 9, 1)
    assert followups.later_date("merci, oui", T) is None


def test_reply_later_schedules_task_and_snoozes(c):
    b = brand()
    first = first_contact(b)
    text = "Bonjour, ce n'est pas le bon moment. Recontactez-moi en mars, merci."
    assert replies.process_inbound(inbound_mail("hello@lune.fr", text, "<l1@lune.example>", first), CFG["email"])
    when = followups.later_date(text)
    assert when and when.month == 3 and cal.is_business_day(when)
    task = fetchone("SELECT title, due_date FROM tasks WHERE brand_id = %s", [b["id"]])
    assert task["due_date"] == when and task["title"].startswith("Relancer Maison Lune") and "mars" in task["title"]
    assert not fetchone("SELECT 1 FROM tasks WHERE title LIKE 'Répondre à%%'")               # pas de « Répondre à »
    assert fetchone("SELECT status FROM prospect_sequences WHERE brand_id = %s", [b["id"]])["status"] != "active"
    st = fetchone("SELECT snoozed_until FROM conversation_state WHERE brand_id = %s", [b["id"]])
    assert st["snoozed_until"] == cal.at_paris(when)
    conv = conv_of(c, "Maison Lune")
    assert conv["state"] == "snoozed" and c.get("/api/stats").json()["to_handle"] == 0
    assert c.get(f"/api/conversations/brand/{b['id']}").json()["suggested_reply"] == "plus_tard"


def test_negative_reply_marks_lost_with_reason(c):
    b = brand()
    first = first_contact(b)
    text = "Merci, mais nous travaillons déjà avec une agence et ne sommes pas intéressés."
    assert replies.process_inbound(inbound_mail("hello@lune.fr", text, "<n1@lune.example>", first), CFG["email"])
    row = fetchone("SELECT status, motif_perte FROM brands WHERE id = %s", [b["id"]])
    assert row["status"] == "lost" and row["motif_perte"]
    assert fetchone("SELECT status FROM prospect_sequences WHERE brand_id = %s", [b["id"]])["status"] != "active"
    assert conv_of(c, "Maison Lune")["state"] == "done"


def _business_morning(days_back=1):
    d = cal.paris_today() - timedelta(days=days_back)
    while not cal.is_business_day(d):
        d -= timedelta(days=1)
    return cal.at_paris(d, 10)


def test_positive_reply_becomes_answer_today_after_two_business_hours(c):
    b = brand()
    first = first_contact(b)
    assert replies.process_inbound(inbound_mail("Camille <hello@lune.fr>", "Oui, ça m'intéresse, on s'appelle ?", "<p1@lune.example>", first), CFG["email"])
    assert fetchone("SELECT title FROM tasks WHERE brand_id = %s", [b["id"]])["title"] == "Répondre à Camille"
    assert fetchone("SELECT status FROM prospect_sequences WHERE brand_id = %s", [b["id"]])["status"] != "active"
    start = _business_morning()
    execute("UPDATE messages SET created_at = %s WHERE direction = 'inbound'", [start])
    execute("UPDATE messages SET created_at = %s WHERE direction = 'outbound'", [start - timedelta(days=1)])
    assert followups.reply_reminders(now=start + timedelta(hours=1)) == 0              # 1 heure ouvrée : on attend
    assert followups.reply_reminders(now=start + timedelta(hours=3)) == 1
    tasks = fetchall("SELECT title, due_date FROM tasks WHERE brand_id = %s AND done_at IS NULL", [b["id"]])
    assert len(tasks) == 1 and tasks[0]["title"] == "Répondre aujourd'hui à Maison Lune (réponse positive)"
    assert followups.reply_reminders(now=start + timedelta(hours=4)) == 0              # jamais en double
    # une réponse de notre part arrête le rappel
    execute("DELETE FROM tasks")
    msg(b, hours_ago=0)
    assert followups.reply_reminders(now=datetime.now(timezone.utc) + timedelta(days=2)) == 0


def test_out_of_office_reschedules_after_return():
    b = brand()
    first = first_contact(b)
    back = cal.paris_today() + timedelta(days=10)
    text = f"Je suis absente jusqu'au {back:%d/%m/%Y} inclus. Je vous répondrai à mon retour."
    assert replies.process_inbound(inbound_mail("hello@lune.fr", text, "<a1@lune.example>", first, auto=True), CFG["email"])
    ps = fetchone("SELECT status, next_send_at FROM prospect_sequences WHERE brand_id = %s", [b["id"]])
    assert ps["status"] == "active"
    assert ps["next_send_at"] == cal.at_paris(cal.next_business_day(back + timedelta(days=1)))


def test_inbound_lead_is_to_handle(c):
    b = brand("Linge Nacre", "elise@nacre.example", status="discovered")
    mail = inbound_mail("Élise <elise@nacre.example>", "Bonjour, comment ça marche pour travailler avec des créatrices ?",
                        "<lead1@nacre.example>", subject="Collaboration")
    assert replies.process_inbound(mail, CFG["email"])
    row = fetchone("SELECT direction, sentiment FROM messages WHERE brand_id = %s", [b["id"]])
    assert row["direction"] == "inbound" and row["sentiment"] in ("positive", "neutral")
    conv = conv_of(c, "Linge Nacre")
    assert conv["state"] == "to_handle" and conv["pending"] == 1
    assert fetchone("SELECT 1 FROM activities WHERE brand_id = %s AND body LIKE '%%lead entrant%%'", [b["id"]])
    assert c.get(f"/api/conversations/brand/{b['id']}").json()["suggested_reply"] == "fonctionnement"


# ── Jours ouvrés et fériés ────────────────────────────────────────────────────

def test_french_holidays_and_office_hours():
    assert cal.easter(2027) == date(2027, 3, 28) and cal.easter(2026) == date(2026, 4, 5) and cal.easter(2024) == date(2024, 3, 31)
    h = cal.holidays(2027)
    assert h[date(2027, 3, 29)] == "Lundi de Pâques" and date(2027, 5, 6) in h and date(2027, 5, 17) in h
    assert {date(2027, 1, 1), date(2027, 5, 1), date(2027, 5, 8), date(2027, 7, 14), date(2027, 8, 15), date(2027, 11, 1),
            date(2027, 11, 11), date(2027, 12, 25)} <= set(h) and len(h) == 11
    assert not cal.is_business_day(date(2027, 3, 29)) and cal.next_business_day(date(2027, 5, 6)) == date(2027, 5, 7)
    assert cal.next_business_day(date(2027, 5, 15)) == date(2027, 5, 18)                 # samedi → mardi (Pentecôte)
    # heures de bureau à Paris (hiver UTC+1, été UTC+2)
    assert cal.at_paris(date(2027, 1, 5)) == datetime(2027, 1, 5, 8, tzinfo=timezone.utc)
    assert cal.at_paris(date(2027, 7, 1)) == datetime(2027, 7, 1, 7, tzinfo=timezone.utc)
    assert cal.next_office_slot(datetime(2026, 12, 24, 18, tzinfo=timezone.utc)) == datetime(2026, 12, 28, 8, tzinfo=timezone.utc)
    assert cal.is_office_time(datetime(2027, 3, 30, 9, tzinfo=timezone.utc))
    assert not cal.is_office_time(datetime(2027, 3, 29, 9, tzinfo=timezone.utc))
    assert cal.business_hours_between(datetime(2026, 12, 4, 16, tzinfo=timezone.utc), datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)) == 2.5


def test_sequence_followup_lands_in_office_hours():
    b = brand()
    first_contact(b)
    nxt = fetchone("SELECT next_send_at FROM prospect_sequences WHERE brand_id = %s", [b["id"]])["next_send_at"]
    assert cal.is_office_time(nxt) and nxt > datetime.now(timezone.utc) + timedelta(days=2)


# ── Suggestion de réponse (IA gratuite simulée) ───────────────────────────────

def test_ai_suggestion_scrubbed_and_mocked(c, monkeypatch):
    b = brand()
    msg(b, hours_ago=5, body="Bonjour Camille, on en parle ?")
    msg(b, "inbound", hours_ago=1, sentiment="neutral",
        body="Quels sont vos tarifs ? Écrivez-moi sur camille.perso@lune.example ou au 06 12 34 56 78.")
    r = c.post(f"/api/conversations/brand/{b['id']}/suggest")
    assert r.status_code == 409 and "Réglages" in r.json()["detail"]                   # aucune clé : expliqué
    assert c.get(f"/api/conversations/brand/{b['id']}").json()["ai"]["available"] is False

    set_setting("worker_status", {"llm": {"order": ["groq"]}, "seen_at": datetime.now(timezone.utc).isoformat()}, {})
    r = c.post(f"/api/conversations/brand/{b['id']}/suggest")
    assert r.status_code == 202 and r.json()["status"] == "pending"
    assert fetchone("SELECT 1 FROM job_requests WHERE job = 'suggest_replies' AND status = 'pending'")

    seen = {}
    def fake_ask_json(system, user, max_tokens=2500, client=None):
        seen["system"], seen["user"] = system, user
        return {"reponse": "Bonjour Camille,\n\nMerci pour votre question : nous établissons un devis après un court échange. Mardi vous irait ?"}
    monkeypatch.setattr(llm, "ask_json", fake_ask_json)
    assert suggest.suggest_replies() == 1
    assert "camille.perso@lune.example" not in seen["user"] and "06 12 34 56 78" not in seen["user"]
    assert "tarifs" in seen["user"] and "vouvoiement" in seen["user"]
    s = c.get(f"/api/conversations/brand/{b['id']}/suggestion").json()
    assert s["status"] == "done" and s["text"].startswith("Bonjour Camille")

    def down(*a, **k):
        raise llm.LLMUnavailable("Quota atteint")
    monkeypatch.setattr(llm, "ask_json", down)
    c.post(f"/api/conversations/brand/{b['id']}/suggest")
    suggest.suggest_replies()
    s = c.get(f"/api/conversations/brand/{b['id']}/suggestion").json()
    assert s["status"] == "failed" and "Quota" in s["error"]


# ── Mode démo ─────────────────────────────────────────────────────────────────

def test_demo_conversations(c):
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).status_code == 200
    r = c.get("/api/conversations", params={"limit": 200}, headers=D).json()
    by = {x["name"]: x for x in r["data"]}
    assert by["Sorbier Déco"]["state"] == "snoozed" and by["Sorbier Déco"]["snoozed_until"][5:7] == "03"
    assert by["Opalis Bijoux"]["state"] == "scheduled" and by["Opalis Bijoux"]["sentiment"] == "auto"
    assert by["Bougies Orme"]["state"] == "done"
    assert by["Linge Nacre"]["state"] == "to_handle" and by["Céramiques Lune"]["state"] == "to_handle"
    assert by["@clara.atelier.demo"]["channels"] == ["instagram_dm"]
    assert by["Pivoine Beauté"]["channels"] == ["email", "whatsapp"]
    assert r["data"][0]["state"] == "to_handle" and r["counts"]["state"]["to_handle"] >= 4
    lune = c.get(f"/api/conversations/brand/{by['Céramiques Lune']['id']}", headers=D).json()
    assert lune["suggested_reply"] == "tarifs" and lune["ai"]["available"] and 2 <= len([i for i in lune["items"] if i["type"] == "message"]) <= 6
    s = c.post(f"/api/conversations/brand/{by['Céramiques Lune']['id']}/suggest", headers=D).json()
    assert s["status"] == "done" and s["demo"] and s["text"].startswith("Bonjour Nadia")
    gres = c.get(f"/api/conversations/brand/{by['Grésille Couture']['id']}", headers=D).json()
    assert any(i.get("quoted") for i in gres["items"])
    assert c.get("/api/conversations").json()["total"] == 0                            # le vrai CRM n'est pas touché

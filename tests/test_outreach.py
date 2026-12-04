import base64, json, httpx
from email.message import EmailMessage
from datetime import datetime, timezone
import database as db
from database import execute, fetchall, fetchone
from outreach import sequences as seqs, replies
from outreach.mailer import compose, parse_raw, GoogleMailer, MailError

CFG = {"mode": "smtp", "email": "hello@gofitted.fr", "from_name": "David de Fitted", "signature": "David\nFitted", "daily_limit": 40}

class FakeMailer:
    def __init__(self, fail=None): self.sent, self.fail = [], fail
    def send(self, msg, thread_ref=None):
        if self.fail: raise MailError(self.fail)
        self.sent.append(msg); return {"external_id": msg["Message-ID"], "thread_ref": thread_ref or msg["Message-ID"]}

def seq(canal="email", target="brand", steps=None, **kw):
    steps = steps or [{"subject": "Des créateurs pour {marque}", "body": "Bonjour {prenom},\n\n{accroche}.\n\nOn en parle ?", "delay_days": 0},
                      {"subject": "", "body": "Bonjour {prenom}, je me permets de relancer.", "delay_days": 3}]
    return execute("INSERT INTO sequences (nom, target_type, canal, steps, auto_enroll, auto_domaine, auto_score_min) VALUES ('S', %s, %s, %s, %s, %s, 3) RETURNING *",
                   [target, canal, json.dumps(steps), kw.get("auto", False), kw.get("dom")])

def brand(nom="Maison Lune", email="hello@lune.fr", **kw):
    data = {**dict(nom=nom, domaine=nom.lower().replace(" ", "") + ".fr", email_contact=email, secteur="mode", status="qualified", score=4), **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s']*len(cols))}) RETURNING *", list(data.values()))

def test_sequence_full_cycle_with_reply():
    s = seq(auto=True, dom="mode")
    b = brand(prenom_decideur="Camille", a_pub_meta=True)
    brand("Sans Mail", email=None); brand("Autre Domaine", secteur="food"); brand("Déjà Signée", status="signed")
    assert seqs.auto_enroll() == 1 and seqs.auto_enroll() == 0           # une seule fois, même domaine, joignable
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0)) == {"email": 1, "instagram_dm": 0}
    mail = m.sent[0]
    assert mail["Subject"] == "Des créateurs pour Maison Lune" and "Camille" in mail["To"] and "hello@lune.fr" in mail["To"]
    body = mail.get_body(("plain",)).get_content()
    assert "Bonjour Camille," in body and "J'ai vu que Maison Lune fait déjà de la publicité" in body
    assert "David\nFitted" in body and "répondez simplement STOP" in body
    assert fetchone("SELECT status FROM brands WHERE id=%s", [b["id"]])["status"] == "contacted"
    ps = fetchone("SELECT * FROM prospect_sequences"); assert ps["current_step"] == 1 and ps["next_send_at"] > datetime.now(timezone.utc)
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 0     # la relance attend 3 jours
    # 3 jours plus tard : relance dans le même fil
    execute("UPDATE prospect_sequences SET next_send_at = NOW() - interval '1 minute'")
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    assert m.sent[1]["Subject"] == "Re: Des créateurs pour Maison Lune" and m.sent[1]["In-Reply-To"] == mail["Message-ID"]
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "completed"
    # réponse positive du prospect
    r = EmailMessage(); r["From"] = "Camille <hello@lune.fr>"; r["Subject"] = "Re: Des créateurs"; r["Message-ID"] = "<r1@lune.fr>"
    r["In-Reply-To"] = mail["Message-ID"]; r.set_content("Bonjour, oui ça m'intéresse, on s'appelle ?\n\nLe 3 déc. 2026, Fitted a écrit :\n> Bonjour")
    parsed = parse_raw(r.as_bytes())
    assert replies.process_inbound(parsed, CFG["email"]) and not replies.process_inbound(parsed, CFG["email"])   # pas de doublon
    inbound = fetchone("SELECT * FROM messages WHERE direction='inbound'")
    assert inbound["sentiment"] == "positive" and inbound["body"] == "Bonjour, oui ça m'intéresse, on s'appelle ?" and inbound["sequence_id"] == s["id"]
    assert fetchone("SELECT status FROM brands WHERE id=%s", [b["id"]])["status"] == "replied"
    assert fetchone("SELECT title FROM tasks")["title"] == "Répondre à Camille"

def test_negative_reply_stops_followups_and_bounce():
    seq(); b = brand(); c = brand("Rebond", email="x@rebond.fr")
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) SELECT s.id, b.id, NOW() FROM sequences s, brands b")
    m = FakeMailer(); assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 2
    ids = {x["To"].split("<")[1].strip(">"): x["Message-ID"] for x in m.sent}
    r = EmailMessage(); r["From"] = "hello@lune.fr"; r["Subject"] = "Re"; r["Message-ID"] = "<n1@lune.fr>"; r["References"] = ids["hello@lune.fr"]
    r.set_content("Merci mais nous ne sommes pas intéressés, merci de ne plus nous contacter.")
    assert replies.process_inbound(parse_raw(r.as_bytes()), CFG["email"])
    assert fetchone("SELECT status FROM brands WHERE id=%s", [b["id"]])["status"] == "lost"
    assert fetchone("SELECT status FROM prospect_sequences WHERE brand_id=%s", [b["id"]])["status"] == "replied"
    # rejet : le message d'origine est cité dans le corps du rapport
    bounce = EmailMessage(); bounce["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"; bounce["Subject"] = "Delivery Status Notification (Failure)"
    bounce["Message-ID"] = "<b1@google.com>"; bounce.set_content(f"Address not found\n\nMessage-ID: {ids['x@rebond.fr']}")
    p = parse_raw(bounce.as_bytes()); assert p["bounce"] and not p["auto"]
    assert replies.process_inbound(p, CFG["email"])
    assert fetchone("SELECT status FROM messages WHERE brand_id=%s AND direction='outbound'", [c["id"]])["status"] == "bounced"
    assert fetchone("SELECT status, last_error FROM prospect_sequences WHERE brand_id=%s", [c["id"]]) == {"status": "failed", "last_error": "Adresse rejetée"}
    assert fetchone("SELECT status FROM brands WHERE id=%s", [c["id"]])["status"] == "contacted"
    # absence automatique : enregistrée, mais ne change rien
    execute("UPDATE brands SET status='contacted' WHERE id=%s", [b["id"]])
    a = EmailMessage(); a["From"] = "hello@lune.fr"; a["Subject"] = "Réponse automatique : absente"; a["Message-ID"] = "<a1@lune.fr>"; a["Auto-Submitted"] = "auto-replied"
    a["In-Reply-To"] = ids["hello@lune.fr"]; a.set_content("Je suis absente jusqu'au 10.")
    assert replies.process_inbound(parse_raw(a.as_bytes()), CFG["email"])
    assert fetchone("SELECT sentiment FROM messages WHERE external_id='<a1@lune.fr>'")["sentiment"] == "auto"
    assert fetchone("SELECT status FROM brands WHERE id=%s", [b["id"]])["status"] == "contacted"
    # un mail d'un inconnu n'entre pas dans le CRM
    u = EmailMessage(); u["From"] = "inconnu@ailleurs.fr"; u["Subject"] = "Hello"; u["Message-ID"] = "<u@x>"; u.set_content("x")
    assert not replies.process_inbound(parse_raw(u.as_bytes()), CFG["email"])

def test_limits_and_failures():
    seq(); brand("A", "a@a.fr"); brand("B", "b@b.fr"); brand("C", None)
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) SELECT s.id, b.id, NOW() FROM sequences s, brands b")
    # panne de boîte mail : on s'arrête, personne n'est pénalisé
    assert seqs.process_sequences(mailer=FakeMailer(fail="Connexion SMTP impossible"), cfg=CFG, pause=(0, 0))["email"] == 0
    assert fetchone("SELECT COUNT(*) n FROM prospect_sequences WHERE status='active' AND attempts=0")["n"] == 3
    # plafond du jour : 1 seul envoi
    m = FakeMailer(); assert seqs.process_sequences(mailer=m, cfg={**CFG, "daily_limit": 1}, pause=(0, 0))["email"] == 1
    assert seqs.process_sequences(mailer=m, cfg={**CFG, "daily_limit": 1}, pause=(0, 0))["email"] == 0
    seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    st = {r["nom"]: (r["status"], r["last_error"]) for r in fetchall("SELECT b.nom, ps.status, ps.last_error FROM prospect_sequences ps JOIN brands b ON b.id=ps.brand_id")}
    assert st["C"] == ("failed", "Pas d'adresse email") and st["A"][0] == "active" and st["B"][0] == "active"
    # séquence en pause : plus rien ne part
    execute("UPDATE sequences SET active = FALSE"); execute("UPDATE prospect_sequences SET next_send_at = NOW() - interval '1 hour' WHERE status='active'")
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 0

def test_creator_dm_and_manual_email():
    seq(canal="instagram_dm", target="creator", steps=[{"body": "Salut {prenom} ! {accroche}. Ça te dit d'en parler ?", "delay_days": 0}])
    c = execute("INSERT INTO creators (instagram_handle, instagram_pk, nom, niche, status, score, marques_partenaires, email) VALUES ('lea.style','42','léa martin','mode','qualified',4,'{sezane}','lea@mail.fr') RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, creator_id, next_send_at) SELECT s.id, %s, NOW() FROM sequences s", [c["id"]])
    sent = []
    assert seqs.process_sequences(cfg=None, dm_sender=lambda pk, text: sent.append((pk, text)) or "t1")["instagram_dm"] == 1
    assert sent == [("42", "Salut Léa ! J'ai vu ta collaboration avec @sezane. Ça te dit d'en parler ?")]
    assert fetchone("SELECT status FROM creators")["status"] == "contacted"
    # email écrit à la main depuis la fiche
    execute("INSERT INTO messages (type, direction, status, creator_id, subject, body, to_email) VALUES ('email','outbound','queued',%s,'Suite','Bonjour Léa','lea@mail.fr')", [c["id"]])
    m = FakeMailer(); assert seqs.send_queued(mailer=m, cfg=CFG) == 1
    row = fetchone("SELECT * FROM messages WHERE type='email'")
    assert row["status"] == "sent" and row["external_id"] and "STOP" not in m.sent[0].get_body(("plain",)).get_content()
    execute("INSERT INTO messages (type, direction, status, creator_id, subject, body, to_email) VALUES ('email','outbound','queued',%s,'x','y','lea@mail.fr')", [c["id"]])
    assert seqs.send_queued(cfg=None) == 0
    assert fetchone("SELECT status, error FROM messages WHERE subject='x'") == {"status": "failed", "error": "Aucune boîte mail connectée (Réglages → Email)"}

def test_google_mailer():
    calls = []
    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path))
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"}) if b"refresh_token=rt" in req.content else httpx.Response(400, json={"error": "invalid_grant"})
        assert req.headers["Authorization"] == "Bearer at"
        if req.url.path.endswith("/messages/send"):
            raw = base64.urlsafe_b64decode(json.loads(req.content)["raw"]); assert b"Subject: Bonjour" in raw
            return httpx.Response(200, json={"id": "g1", "threadId": "th1"})
        if req.url.path.endswith("/messages/g1"):
            return httpx.Response(200, json={"payload": {"headers": [{"name": "Message-Id", "value": "<CAreal@mail.gmail.com>"}]}})
        if req.url.path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "in1"}]})
        if req.url.path.endswith("/messages/in1"):
            r = EmailMessage(); r["From"] = "a@b.fr"; r["Subject"] = "Re"; r["Message-ID"] = "<in1@b.fr>"; r.set_content("Avec plaisir")
            return httpx.Response(200, json={"raw": base64.urlsafe_b64encode(r.as_bytes()).decode().rstrip("="), "threadId": "th1"})
    cfg = {"mode": "google", "email": "hello@gofitted.fr", "client_id": "c", "client_secret": "s", "refresh_token": "rt"}
    g = GoogleMailer(cfg, http=httpx.Client(transport=httpx.MockTransport(handler)))
    out = g.send(compose(cfg, "a@b.fr", "A", "Bonjour", "Corps"))
    assert out == {"external_id": "<CAreal@mail.gmail.com>", "thread_ref": "th1"}
    seen = set(); inbound = g.fetch_inbound(seen=seen)
    assert inbound[0]["thread_ref"] == "th1" and inbound[0]["text"] == "Avec plaisir" and g.fetch_inbound(seen=seen) == []
    bad = GoogleMailer({**cfg, "refresh_token": "revoked"}, http=httpx.Client(transport=httpx.MockTransport(handler)))
    try: bad.send(compose(cfg, "a@b.fr", "A", "x", "y")); assert False
    except MailError as e: assert "reconnecte" in str(e)

def test_settings_roundtrip_encrypted():
    db.set_setting("mail", {"mode": "smtp", "email": "a@b.fr"}, {"password": "secret-pw"})
    raw = fetchone("SELECT value::text AS v FROM settings WHERE key='mail'")["v"]
    assert "secret-pw" not in raw and db.get_setting("mail") == ({"mode": "smtp", "email": "a@b.fr"}, {"password": "secret-pw"})
    db.set_setting("mail", {"mode": "smtp", "email": "c@d.fr"})            # sans secret : on garde l'ancien
    assert db.get_setting("mail")[1] == {"password": "secret-pw"}
    db.set_setting("integrations", {}, {"hiker_api_key": "hk"}); assert db.get_key("HIKER_API_KEY") == "hk"

"""Fiabilité et délivrabilité : tri des erreurs d'envoi, liste d'exclusion, classement des réponses,
en-têtes, domaines partagés, extraction d'emails, SSRF, réessais d'analyse, DMs."""
import base64, json, smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import database as db
from database import execute, fetchall, fetchone
from outreach import instagram_dm as igdm, replies, sequences as seqs
from outreach.mailer import (AuthError, BlockedError, GoogleMailer, MailError, QuotaError, RecipientError,
                             TransientError, compose, mail_paused, parse_raw, smtp_error)

CFG = {"mode": "smtp", "email": "hello@gofitted.fr", "from_name": "David de Fitted", "signature": "David\nFitted", "daily_limit": 40}
GCFG = {"mode": "google", "email": "hello@gofitted.fr", "client_id": "c", "client_secret": "s", "refresh_token": "rt", "daily_limit": 40}


@pytest.fixture(autouse=True)
def reset():
    execute("TRUNCATE suppressions")
    seqs._queued_retry.clear()
    yield


class FakeMailer:
    """errors : adresse → exception levée à l'envoi."""
    def __init__(self, errors=None):
        self.sent, self.errors = [], errors or {}
    def send(self, msg, thread_ref=None):
        to = msg["To"].split("<")[-1].strip(">")
        if to in self.errors:
            raise self.errors[to]
        self.sent.append(msg)
        return {"external_id": msg["Message-ID"], "thread_ref": thread_ref or msg["Message-ID"]}


def seq(canal="email", target="brand", steps=None):
    steps = steps or [{"subject": "Des créateurs pour {marque}", "body": "Bonjour,\n\n{accroche}.", "delay_days": 0},
                      {"subject": "", "body": "Je relance.", "delay_days": 3}]
    return execute("INSERT INTO sequences (nom, target_type, canal, steps, auto_enroll, auto_score_min) VALUES ('S', %s, %s, %s, TRUE, 3) RETURNING *",
                   [target, canal, json.dumps(steps)])


def brand(nom, email, **kw):
    data = {**dict(nom=nom, domaine=nom.lower().replace(" ", "") + ".fr", email_contact=email, secteur="mode", status="qualified", score=60), **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def enroll_all():
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) "
            "SELECT s.id, b.id, NOW() - (row_number() OVER (ORDER BY b.created_at)) * interval '1 minute' FROM sequences s, brands b "
            "ON CONFLICT DO NOTHING")


def ps_of(b):
    return fetchone("SELECT * FROM prospect_sequences WHERE brand_id = %s", [b["id"]])


# ───────── B1 : une adresse refusée ne bloque jamais la file ─────────

def test_recipient_error_fails_only_that_prospect():
    seq(); bad = brand("Mauvaise", "x@mauvaise"); good = brand("Bonne", "a@bonne.fr")
    enroll_all()                                                  # la mauvaise adresse passe en premier
    m = FakeMailer({"x@mauvaise": RecipientError("Gmail : adresse refusée (Invalid To header)")})
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    assert ps_of(bad)["status"] == "failed" and "Invalid To" in ps_of(bad)["last_error"]
    assert ps_of(good)["current_step"] == 1
    failed = fetchone("SELECT * FROM messages WHERE brand_id = %s", [bad["id"]])
    assert failed["status"] == "failed" and "Invalid To" in failed["error"]
    assert not fetchall("SELECT * FROM suppressions")            # adresse mal formée : pas une exclusion


def test_permanent_recipient_error_goes_to_suppressions():
    seq(); b = brand("Inconnue", "nobody@inconnue.fr"); brand("Autre", "a@autre.fr"); enroll_all()
    m = FakeMailer({"nobody@inconnue.fr": RecipientError("Adresse refusée (550 5.1.1)", permanent=True, status="5.1.1")})
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    assert fetchone("SELECT kind, value, reason FROM suppressions") == {"kind": "email", "value": "nobody@inconnue.fr", "reason": "rebond"}
    assert ps_of(b)["status"] == "failed"


def test_three_refusals_in_a_row_pause_sending():
    seq()
    for i in range(4):
        brand(f"R{i}", f"r{i}@r{i}.fr")
    enroll_all()
    m = FakeMailer({f"r{i}@r{i}.fr": RecipientError("refusée") for i in range(4)})
    seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    assert fetchone("SELECT COUNT(*) n FROM prospect_sequences WHERE status = 'failed'")["n"] == 3
    assert mail_paused() and db.get_setting("mail_health")[0]["state"] == "refused"


@pytest.mark.parametrize("err,state", [(QuotaError("limite", minutes=60), "quota"), (AuthError("déconnecté"), "auth"),
                                       (BlockedError("5.7.1 spam"), "blocked")])
def test_mailbox_errors_stop_the_pass_without_penalty(err, state):
    seq(); a = brand("A", "a@a.fr"); b = brand("B", "b@b.fr"); enroll_all()
    m = FakeMailer({"a@a.fr": err, "b@b.fr": err})
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 0
    for x in (a, b):
        assert ps_of(x)["status"] == "active" and ps_of(x)["attempts"] == 0
    assert db.get_setting("mail_health")[0]["state"] == state and mail_paused()
    # pendant la pause, plus rien ne part, même avec une boîte en état
    assert seqs.process_sequences(mailer=FakeMailer(), cfg=CFG, pause=(0, 0))["email"] == 0
    # pause terminée : on reprend, et l'état redevient normal
    db.set_setting("mail_health", {"state": state, "paused_until": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}, {})
    assert seqs.process_sequences(mailer=FakeMailer(), cfg=CFG, pause=(0, 0))["email"] == 2
    assert db.get_setting("mail_health")[0]["state"] == "ok"


def test_network_error_postpones_without_penalty():
    seq(); a = brand("A", "a@a.fr"); enroll_all()
    m = FakeMailer({"a@a.fr": TransientError("Gmail injoignable", minutes=30)})
    seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    ps = ps_of(a)
    assert ps["status"] == "active" and ps["attempts"] == 0 and ps["next_send_at"] > datetime.now(timezone.utc) + timedelta(minutes=25)
    # refus temporaire propre au destinataire (greylisting) : essai compté, on continue avec les autres
    b = brand("B", "b@b.fr"); c = brand("C", "c@c.fr")
    execute("DELETE FROM prospect_sequences"); enroll_all()
    m = FakeMailer({"a@a.fr": TransientError("450", minutes=60, per_recipient=True)})
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 2
    assert ps_of(a)["attempts"] == 1 and ps_of(a)["status"] == "active"


def test_gmail_errors_are_classified():
    def make(status, body):
        def handler(req):
            if req.url.host == "oauth2.googleapis.com":
                return httpx.Response(200, json={"access_token": "at"})
            return httpx.Response(status, json=body)
        return GoogleMailer(GCFG, http=httpx.Client(transport=httpx.MockTransport(handler)))
    msg = lambda: compose(GCFG, "a@b.fr", "A", "x", "y")
    cases = [
        (400, {"error": {"code": 400, "message": "Invalid To header", "errors": [{"reason": "invalidArgument"}]}}, RecipientError),
        (429, {"error": {"code": 429, "message": "User-rate limit exceeded", "errors": [{"reason": "rateLimitExceeded"}]}}, QuotaError),
        (403, {"error": {"code": 403, "message": "Daily Limit Exceeded", "errors": [{"reason": "dailyLimitExceeded"}]}}, QuotaError),
        (403, {"error": {"code": 403, "message": "Insufficient Permission", "errors": [{"reason": "insufficientPermissions"}]}}, AuthError),
        (400, {"error": {"code": 400, "message": "Precondition check failed.", "errors": [{"reason": "failedPrecondition"}]}}, AuthError),
        (503, {"error": {"code": 503, "message": "Backend Error"}}, TransientError),
    ]
    for status, body, cls in cases:
        with pytest.raises(cls):
            make(status, body).send(msg())
    # panne réseau → réessai, jamais une exception non triée
    def down(req): raise httpx.ConnectError("boom", request=req)
    with pytest.raises(TransientError):
        GoogleMailer(GCFG, http=httpx.Client(transport=httpx.MockTransport(down))).send(msg())
    # fil supprimé : on renvoie hors fil
    calls = []
    def thread(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path.endswith("/send"):
            calls.append("threadId" in json.loads(req.content))
            if calls[-1]:
                return httpx.Response(404, json={"error": {"message": "Requested entity was not found: thread"}})
            return httpx.Response(200, json={"id": "g2", "threadId": "new"})
        return httpx.Response(200, json={"payload": {"headers": []}})
    out = GoogleMailer(GCFG, http=httpx.Client(transport=httpx.MockTransport(thread))).send(msg(), thread_ref="gone")
    assert calls == [True, False] and out["thread_ref"] == "new"


def test_smtp_errors_are_classified():
    e = smtp_error(smtplib.SMTPRecipientsRefused({"a@b.fr": (550, b"5.1.1 user unknown")}))
    assert isinstance(e, RecipientError) and e.permanent
    e = smtp_error(smtplib.SMTPRecipientsRefused({"a@b.fr": (450, b"4.2.0 greylisted")}))
    assert isinstance(e, TransientError) and e.per_recipient
    assert isinstance(smtp_error(smtplib.SMTPDataError(554, b"5.7.1 Message rejected as spam")), BlockedError)
    assert isinstance(smtp_error(smtplib.SMTPDataError(550, b"5.4.5 Daily user sending quota exceeded")), QuotaError)
    assert isinstance(smtp_error(smtplib.SMTPAuthenticationError(535, b"bad")), AuthError)
    assert isinstance(smtp_error(smtplib.SMTPServerDisconnected("closed")), TransientError)


def test_sent_today_counts_bounces():
    b = brand("A", "a@a.fr")
    for st in ("sent", "bounced", "failed"):
        execute("INSERT INTO messages (type, direction, status, brand_id, body, sent_at) VALUES ('email','outbound',%s,%s,'x',NOW())", [st, b["id"]])
    assert seqs.sent_today("email") == 2


def test_queued_messages_retry_with_counter():
    b = brand("A", "a@a.fr")
    q = lambda to: execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, to_email) "
                           "VALUES ('email','outbound','queued',%s,'Suite','Bonjour',%s) RETURNING id", [b["id"], to])["id"]
    m1, m2 = q("a@a.fr"), q("bad@a")
    net = FakeMailer({"a@a.fr": TransientError("réseau")})
    assert seqs.send_queued(mailer=net, cfg=CFG) == 0
    row = fetchone("SELECT status, error FROM messages WHERE id = %s", [m1])
    assert row["status"] == "queued" and row["error"].startswith("Essai 1/5")
    assert fetchone("SELECT status FROM messages WHERE id = %s", [m2])["status"] == "queued"   # passage arrêté, rien de perdu
    # délai de réessai : le message réseau attend, l'autre part (et se fait refuser)
    m = FakeMailer({"bad@a": RecipientError("adresse refusée")})
    assert seqs.send_queued(mailer=m, cfg=CFG) == 0
    assert fetchone("SELECT status FROM messages WHERE id = %s", [m2])["status"] == "failed"
    seqs._queued_retry.clear()
    assert seqs.send_queued(mailer=FakeMailer(), cfg=CFG) == 1
    assert fetchone("SELECT status, error FROM messages WHERE id = %s", [m1]) == {"status": "sent", "error": None}
    # cinq pannes de suite : abandon
    m3 = q("a@a.fr")
    for _ in range(5):
        seqs._queued_retry.clear(); seqs.send_queued(mailer=net, cfg=CFG)
    assert fetchone("SELECT status, error FROM messages WHERE id = %s", [m3])["status"] == "failed"
    # boîte déconnectée : le message reste en file
    m4 = q("a@a.fr"); execute("DELETE FROM settings WHERE key = 'mail_health'")
    seqs.send_queued(mailer=FakeMailer({"a@a.fr": AuthError("reconnecte")}), cfg=CFG)
    assert fetchone("SELECT status FROM messages WHERE id = %s", [m4])["status"] == "queued"


# ───────── Liste d'exclusion ─────────

def test_suppression_checked_before_every_send_and_at_enrollment():
    s = seq()
    a = brand("Lune", "hello@lune.fr"); b = brand("Bloom", "contact@bloom.fr", domaine="bloom.fr")
    c = brand("Kaia", "k@kaia.fr", instagram_handle="kaia.studio"); d = brand("Ok", "ok@ok.fr")
    db.add_suppression("email", "Hello@Lune.fr", "stop")
    db.add_suppression("domain", "https://www.bloom.fr/", "manuel")
    db.add_suppression("instagram", "@Kaia.Studio", "refus")
    assert seqs.auto_enroll() == 1                                  # seule « Ok » est inscrite
    enroll_all()                                                    # inscription à la main : vérifiée à l'envoi
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    for x in (a, b, c):
        ps = ps_of(x)
        assert ps["status"] == "stopped" and ps["last_error"].startswith("Dans la liste d'exclusion"), ps
    assert "a répondu STOP" in ps_of(a)["last_error"]
    # un email écrit à la main vers une adresse exclue ne part pas non plus
    execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, to_email) VALUES ('email','outbound','queued',%s,'x','y','hello@lune.fr')", [a["id"]])
    assert seqs.send_queued(mailer=m, cfg=CFG) == 0
    assert "liste d'exclusion" in fetchone("SELECT error FROM messages WHERE status = 'failed'")["error"]
    # sous-domaine et domaine de l'adresse
    assert db.find_suppression(emails=["jean@shop.bloom.fr"]) and db.find_suppression(domains=["boutique.bloom.fr"])
    assert db.find_suppression(emails=["x@gmail.com"]) is None
    assert db.normalize_suppression("email", "pas une adresse") is None


def reply(to_msg, text, subject="Re: Des créateurs", frm="hello@lune.fr", mid="<r@x>"):
    r = EmailMessage(); r["From"] = frm; r["Subject"] = subject; r["Message-ID"] = mid; r["In-Reply-To"] = to_msg["Message-ID"]
    r.set_content(text)
    return parse_raw(r.as_bytes())


def first_send(email="hello@lune.fr", **kw):
    seq(); b = brand("Lune", email, **kw); enroll_all()
    m = FakeMailer(); seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    return b, m.sent[0]


def test_stop_reply_feeds_suppressions():
    b, sent = first_send(instagram_handle="lune.paris")
    assert replies.process_inbound(reply(sent, "STOP"), CFG["email"])
    assert fetchone("SELECT status FROM brands")["status"] == "lost"
    got = {(r["kind"], r["value"], r["reason"]) for r in fetchall("SELECT * FROM suppressions")}
    assert got == {("email", "hello@lune.fr", "stop"), ("domain", "lune.fr", "stop"), ("instagram", "lune.paris", "stop")}


def test_unsubscribe_subject_only():
    b, sent = first_send()
    r = EmailMessage(); r["From"] = "hello@lune.fr"; r["Subject"] = "STOP"; r["Message-ID"] = "<u@x>"; r.set_content("")
    assert replies.process_inbound(parse_raw(r.as_bytes()), CFG["email"])          # lien « Se désabonner » (mailto)
    assert fetchone("SELECT reason FROM suppressions WHERE kind = 'email'")["reason"] == "stop"


def test_refusal_without_optout_is_lost_but_not_excluded():
    b, sent = first_send()
    assert replies.process_inbound(reply(sent, "Merci mais ça ne nous intéresse pas."), CFG["email"])
    assert fetchone("SELECT status FROM brands")["status"] == "lost" and not fetchall("SELECT * FROM suppressions")


def test_explicit_refusal_is_excluded():
    b, sent = first_send()
    assert replies.process_inbound(reply(sent, "Merci de ne plus nous contacter."), CFG["email"])
    assert fetchone("SELECT reason FROM suppressions WHERE kind = 'email'")["reason"] == "refus"


def dsn(original_id, status, recipient="hello@lune.fr", text="Delivery failed"):
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from email.mime.message import MIMEMessage
    from email.message import Message
    outer = MIMEMultipart("report", report_type="delivery-status")
    outer["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"; outer["Subject"] = "Delivery Status Notification (Failure)"
    outer["Message-ID"] = f"<dsn{status}@google.com>"
    outer.attach(MIMEText(text))
    ds = Message(); ds.set_type("message/delivery-status")
    block = Message(); block["Final-Recipient"] = f"rfc822; {recipient}"; block["Action"] = "failed"; block["Status"] = status
    ds.set_payload([Message(), block])
    outer.attach(ds)
    orig = Message(); orig["Message-ID"] = original_id; orig.set_payload("x")
    outer.attach(MIMEMessage(orig, "rfc822-headers") if False else MIMEText(f"Message-ID: {original_id}"))
    return parse_raw(outer.as_bytes())


def test_hard_bounce_soft_bounce_and_policy_bounce():
    b, sent = first_send()
    p = dsn(sent["Message-ID"], "4.2.2")
    assert p["bounce"] and p["bounce_status"] == "4.2.2" and p["bounce_recipient"] == "hello@lune.fr"
    assert replies.process_inbound(p, CFG["email"])
    assert ps_of(b)["status"] == "active" and not fetchall("SELECT * FROM suppressions")       # temporaire : rien
    assert replies.process_inbound(dsn(sent["Message-ID"], "5.1.1"), CFG["email"])
    assert ps_of(b)["status"] == "failed" and fetchone("SELECT status FROM messages WHERE direction='outbound'")["status"] == "bounced"
    assert fetchone("SELECT kind, value, reason FROM suppressions") == {"kind": "email", "value": "hello@lune.fr", "reason": "rebond"}
    # refus d'authentification (DMARC) : tout s'arrête et on alerte
    execute("TRUNCATE brands, prospect_sequences, messages, sequences, suppressions CASCADE")
    b, sent = first_send(email="x@y.fr")
    assert replies.process_inbound(dsn(sent["Message-ID"], "5.7.26", recipient="x@y.fr"), CFG["email"])
    assert db.get_setting("mail_health")[0]["state"] == "blocked" and mail_paused()
    assert not fetchall("SELECT * FROM suppressions")


# ───────── B2 : classement des réponses ─────────

def test_classify_ignores_our_footer_and_quotes():
    footer = seqs.footer("brand")
    cases = {
        "Oui ça m'intéresse !\n\n" + footer: "positive",                                      # pied non cité (mail HTML)
        "Oui ça m'intéresse !\n" + seqs.OPT_OUT.replace(", ", ",\n"): "positive",               # pied replié sur 2 lignes
        "Avec plaisir\n\nLe lun. 3 déc. 2026 à 10:00, David de Fitted <hello@gofitted.fr>\na écrit :\nBonjour\n" + footer: "positive",
        "Volontiers\n\nDe : David <hello@gofitted.fr>\nEnvoyé : lundi 3 décembre 2026\nÀ : a@b.fr\nObjet : x\n\nrépondez STOP": "positive",
        "Hello !\n\nOn Mon, Dec 3, 2026 at 10:00 AM David <hello@gofitted.fr> wrote:\n> répondez STOP": "neutral",
        "Pas pour le moment mais recontactez-moi en mars": "neutral",
        "Pas de budget énorme mais intéressé, dites-m'en plus": "neutral",
        "Je ne souhaite plus recevoir vos messages STOP": "negative",
        "Je suis absente jusqu'au 12/12, je vous répondrai à mon retour.": "auto",
        "Bonjour, Marie ne fait plus partie de la société.": "auto",
        "Je suis absente la semaine prochaine mais intéressée, on se cale un call ?": "positive",
    }
    for text, want in cases.items():
        assert replies.classify(text) == want, text
    html = ('<div dir="ltr">Oui, on en parle quand vous voulez&nbsp;!</div><br><div class="gmail_quote">'
            '<div class="gmail_attr">Le lun. 3 déc., David a écrit :</div><blockquote>' + seqs.OPT_OUT + '</blockquote></div>')
    m = EmailMessage(); m["From"] = "a@b.fr"; m["Subject"] = "Re"; m["Message-ID"] = "<h@b>"; m.set_content(html, subtype="html")
    assert parse_raw(m.as_bytes())["text"] == "Oui, on en parle quand vous voulez !"


def test_return_date_and_departure():
    assert replies.return_date("je suis absente, de retour le 12/12", today=date(2026, 12, 4)) == date(2026, 12, 12)
    assert replies.return_date("absent jusqu'au 8 janvier", today=date(2026, 12, 4)) == date(2027, 1, 8)
    b, sent = first_send()
    execute("UPDATE prospect_sequences SET next_send_at = NOW()")
    a = reply(sent, "Je suis absente, de retour le 20/12.", subject="Réponse automatique", mid="<a@x>")
    assert a["auto"] and replies.process_inbound(a, CFG["email"])
    assert ps_of(b)["next_send_at"].date() >= date(2026, 12, 21) or ps_of(b)["next_send_at"] > datetime.now(timezone.utc)
    d = reply(sent, "Bonjour, Camille a quitté la société. Merci d'écrire à paul@lune.fr", subject="Automatic reply", mid="<d@x>")
    assert replies.process_inbound(d, CFG["email"])
    assert ps_of(b)["status"] == "stopped" and fetchone("SELECT title FROM tasks")["title"].startswith("Trouver un nouveau contact")
    assert fetchone("SELECT reason FROM suppressions")["reason"] == "parti"


def test_poll_marks_seen_only_after_processing(monkeypatch):
    replies._seen.clear()
    class Box:
        def fetch_inbound(self, days, seen):
            seen.add("k1"); return [{"key": "k1", "message_id": "<z@z>", "from_email": "a@b.fr"}]
    monkeypatch.setattr(replies, "process_inbound", lambda m, own, sig="": (_ for _ in ()).throw(RuntimeError("base")))
    assert replies.poll_replies(mailer=Box(), own_email="me@x.fr") == 0 and "k1" not in replies._seen


def test_gmail_fetch_paginates_and_reads_archived():
    queries = []
    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"})
        if req.url.path.endswith("/messages"):
            queries.append(dict(req.url.params))
            if "pageToken" not in req.url.params:
                return httpx.Response(200, json={"messages": [{"id": "m1"}], "nextPageToken": "p2"})
            return httpx.Response(200, json={"messages": [{"id": "m2"}]})
        r = EmailMessage(); r["From"] = "a@b.fr"; r["Subject"] = "Re"; r["Message-ID"] = f"<{req.url.path[-2:]}@b>"; r.set_content("ok")
        return httpx.Response(200, json={"raw": base64.urlsafe_b64encode(r.as_bytes()).decode(), "threadId": "t"})
    g = GoogleMailer(GCFG, http=httpx.Client(transport=httpx.MockTransport(handler)))
    got = g.fetch_inbound(seen=set())
    assert len(got) == 2 and "in:inbox" not in queries[0]["q"] and "-from:me" in queries[0]["q"] and got[0]["key"] == "gmail:m1"


# ───────── En-têtes ─────────

def test_headers_plain_text_and_unsubscribe():
    msg = compose(CFG, "a@b.fr", "A", "Objet", "Bonjour   \r\n\r\n\r\nSuite", unsubscribe=True)
    assert msg["Date"] and msg["Message-ID"].endswith("@gofitted.fr>")
    assert msg["List-Unsubscribe"] == "<mailto:hello@gofitted.fr?subject=STOP>" and msg["List-Unsubscribe-Post"] is None
    assert msg.get_content_type() == "text/plain" and msg.get_content() == "Bonjour\n\nSuite\n"
    one = compose({**CFG, "unsubscribe_url": "https://api.gofitted.fr/u/tok"}, "a@b.fr", "A", "x", "y", unsubscribe=True)
    assert "https://api.gofitted.fr/u/tok" in one["List-Unsubscribe"] and one["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert compose(CFG, "a@b.fr", "A", "x", "y")["List-Unsubscribe"] is None          # email écrit à la main
    b, sent = first_send()
    assert sent["List-Unsubscribe"] and sent.get_content_type() == "text/plain"


# ───────── B3, B9 : domaines et emails ─────────

def test_shared_hosts_and_aggregators():
    from textutils import web_domain
    assert web_domain("https://maboutique.myshopify.com/collections") == "maboutique.myshopify.com"
    assert web_domain("https://autre.myshopify.com") == "autre.myshopify.com"
    assert web_domain("lune.wixsite.com/site") == "lune.wixsite.com"
    for h in ("x.wordpress.com", "y.square.site", "z.webflow.io", "w.carrd.co", "v.business.site"):
        assert web_domain(f"https://{h}/") == h
    assert web_domain("https://linktr.ee/lune") is None and web_domain("https://beacons.ai/lune") is None
    assert web_domain("https://www.maisonlune.fr/") == "maisonlune.fr" and web_domain("https://shop.brand.co.uk") == "brand.co.uk"


def test_email_decoding_and_agency_footer():
    from textutils import clean_emails
    from enrichment.website import pick_email
    key = 0x2a; cf = f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in "bonjour@lune.fr")
    html = (f'<a href="mailto:%20contact@lune.fr">x</a> {{"email":"\\u003ehello@lune.fr"}} '
            f'<span data-cfemail="{cf}">[email protected]</span> a&#64;lune.fr')
    assert {"contact@lune.fr", "hello@lune.fr", "bonjour@lune.fr", "a@lune.fr"} <= set(clean_emails(html))
    assert pick_email('Site par <a href="mailto:studio@agence-web.com">Agence</a>', "lune.fr") is None
    assert pick_email('<a href="mailto:lune.paris@gmail.com">écrire</a>', "lune.fr") == "lune.paris@gmail.com"
    assert pick_email('<a href="mailto:contact@maison-lune.com">x</a>', "maisonlune.fr") == "contact@maison-lune.com"


# ───────── B15 : SSRF, B16 : réessais ─────────

def test_redirect_to_internal_address_is_refused(monkeypatch):
    from enrichment import website
    hits = []
    def handler(req):
        hits.append(str(req.url))
        if req.url.host == "lune.fr":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/admin"})
        if req.url.host == "rebind.fr":
            return httpx.Response(302, headers={"location": "https://evil.fr/"})
        return httpx.Response(200, headers={"content-type": "text/html"}, text="secret")
    monkeypatch.setattr(website, "_resolve", lambda host: ["10.0.0.5"] if host == "evil.fr" else ["93.184.216.34"])
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True, event_hooks={"request": [website.guard_request]})
    assert website.fetch(client, "https://lune.fr/") is None and website.fetch(client, "https://rebind.fr/") is None
    assert hits == ["https://lune.fr/", "https://rebind.fr/"]        # les adresses internes ne sont jamais appelées
    assert website.make_client()._event_hooks["request"] == [website.guard_request]


def test_unreachable_site_is_retried_later():
    from enrichment.website import enrich_brands
    execute("INSERT INTO brands (nom, domaine) VALUES ('Panne', 'panne.fr')")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert enrich_brands(client=client) == 0
    b = fetchone("SELECT * FROM brands")
    assert b["enriched_at"] is None and "Site injoignable (essai 1)" in fetchone("SELECT body FROM activities")["body"]
    assert enrich_brands(client=client) == 0 and fetchone("SELECT COUNT(*) n FROM activities")["n"] == 1   # pas avant demain
    execute("UPDATE activities SET created_at = NOW() - interval '8 days'")
    for _ in range(3):
        enrich_brands(client=client); execute("UPDATE activities SET created_at = NOW() - interval '8 days'")
    assert fetchone("SELECT enriched_at FROM brands")["enriched_at"] is not None                      # abandon au 4e essai
    assert fetchone("SELECT COUNT(*) n FROM activities")["n"] == 4


def test_creator_cache_verdict_does_not_hide_brand():
    from enrichment.profiles import enrich_brand_instagram
    from test_worker import make_hiker
    execute("INSERT INTO brands (nom, instagram_handle) VALUES ('Maison Lune', 'maisonlune')")
    execute("INSERT INTO instagram_checked (handle, followers, verdict) VALUES ('maisonlune', 150000, 'hors_taille')")
    assert enrich_brand_instagram(hiker=make_hiker()) == 1
    assert fetchone("SELECT verdict FROM instagram_checked")["verdict"] == "hors_taille"            # verdict créateur intact


# ───────── B6 : DMs Instagram ─────────

def dm_setup(steps=None):
    s = seq(canal="instagram_dm", target="creator", steps=steps or [{"body": "Salut !", "delay_days": 0}, {"body": "Je relance", "delay_days": 2}])
    c = execute("INSERT INTO creators (instagram_handle, instagram_pk, nom, status, score) VALUES ('lea.style','42','Léa','qualified',60) RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, creator_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], c["id"]])
    return c


def test_dm_account_error_pauses_without_penalty():
    c = dm_setup()
    def blocked(pk, text): raise igdm.DMAccountError("challenge")
    assert seqs.process_sequences(cfg=None, dm_sender=blocked)["instagram_dm"] == 0
    ps = fetchone("SELECT * FROM prospect_sequences")
    assert ps["status"] == "active" and ps["attempts"] == 0 and igdm.dm_paused()
    class ChallengeRequired(Exception): pass
    assert isinstance(igdm.classify_error(ChallengeRequired("x")), igdm.DMAccountError)
    class UserNotFound(Exception): pass
    assert isinstance(igdm.classify_error(UserNotFound("x")), igdm.DMRecipientError)


def test_dm_disabled_without_account_and_recipient_error():
    c = dm_setup()
    assert seqs.process_sequences(cfg=None)["instagram_dm"] == 0                 # aucun compte : rien, personne pénalisé
    assert fetchone("SELECT status, attempts FROM prospect_sequences") == {"status": "active", "attempts": 0}
    seq(canal="instagram_dm", target="creator")
    assert seqs.auto_enroll() == 0
    def closed(pk, text): raise igdm.DMRecipientError("DMs fermés")
    seqs.process_sequences(cfg=None, dm_sender=closed)
    assert fetchone("SELECT status FROM prospect_sequences WHERE creator_id = %s", [c["id"]])["status"] == "failed"


def test_dm_reply_stops_followup_and_suppression():
    c = dm_setup()
    sent = []
    sender = lambda pk, text: sent.append(text) or "th1"
    assert seqs.process_sequences(cfg=None, dm_sender=sender, dm_reply_checker=lambda t: True)["instagram_dm"] == 1
    execute("UPDATE prospect_sequences SET next_send_at = NOW()")
    assert seqs.process_sequences(cfg=None, dm_sender=sender, dm_reply_checker=lambda t: t == "th1")["instagram_dm"] == 0
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "replied" and len(sent) == 1
    assert fetchone("SELECT status FROM creators")["status"] == "replied"
    # un compte exclu ne reçoit pas de DM
    execute("UPDATE prospect_sequences SET status = 'active', current_step = 0, next_send_at = NOW()")
    db.add_suppression("instagram", "lea.style", "stop")
    assert seqs.process_sequences(cfg=None, dm_sender=sender)["instagram_dm"] == 0
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "stopped"


# ───────── API ─────────

@pytest.fixture
def api():
    from routers import prospects, suppressions
    app = FastAPI()
    app.include_router(suppressions.router, prefix="/api/suppressions")
    app.include_router(prospects.make_router("brand"), prefix="/api/brands")
    return TestClient(app)


def test_api_suppressions(api):
    r = api.post("/api/suppressions", json={"value": "Contact@Lune.FR"})
    assert r.status_code == 201 and (r.json()["kind"], r.json()["value"], r.json()["reason"]) == ("email", "contact@lune.fr", "manuel")
    assert api.post("/api/suppressions", json={"value": "contact@lune.fr"}).status_code == 409
    assert api.post("/api/suppressions", json={"value": "gmail.com", "kind": "domain"}).status_code == 400
    assert api.post("/api/suppressions", json={"value": "pas bon", "kind": "email"}).status_code == 400
    assert api.post("/api/suppressions", json={"value": "@Bloom.Paris"}).json()["value"] == "bloom.paris"
    assert api.post("/api/suppressions", json={"value": "https://www.kaia.fr/shop", "kind": "domain"}).json()["value"] == "kaia.fr"
    lst = api.get("/api/suppressions").json()
    assert lst["total"] == 3 and lst["counts"] == {"email": 1, "domain": 1, "instagram": 1}
    assert api.get("/api/suppressions?search=lune").json()["total"] == 1 and api.get("/api/suppressions?kind=domain").json()["total"] == 1
    assert api.get("/api/suppressions/check?value=jean@kaia.fr").json()["excluded"] is True
    sid = lst["data"][0]["id"]
    assert api.delete(f"/api/suppressions/{sid}").status_code == 204 and api.delete(f"/api/suppressions/{sid}").status_code == 404
    # ajout manuel : les relances en cours vers ce contact s'arrêtent
    s = seq(); b = brand("Zed", "z@zed.fr"); enroll_all()
    assert api.post("/api/suppressions", json={"value": "zed.fr", "kind": "domain"}).json()["stopped"] == 1
    assert ps_of(b)["status"] == "stopped"


def test_api_delete_prospect_with_exclusion(api):
    b = brand("Kaia", "hello@kaia.fr", instagram_handle="kaia.studio", email_decideur="ana@kaia.fr")
    o = brand("Garde", "g@garde.fr")
    assert api.delete(f"/api/brands/{o['id']}").status_code == 204 and not fetchall("SELECT * FROM suppressions")
    assert api.delete(f"/api/brands/{b['id']}?exclude=true").status_code == 204
    got = {(r["kind"], r["value"]) for r in fetchall("SELECT * FROM suppressions WHERE reason = 'suppression'")}
    assert got == {("email", "hello@kaia.fr"), ("email", "ana@kaia.fr"), ("instagram", "kaia.studio"), ("domain", "kaia.fr")}
    # retrouvée plus tard par une recherche : jamais recontactée
    nb = brand("Kaia", "hello@kaia.fr", domaine="kaia.fr"); seq(); assert seqs.auto_enroll() == 0

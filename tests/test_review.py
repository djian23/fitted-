"""Revue de la vague 2 : un test par bug corrigé."""
import base64
import json
from datetime import datetime, timezone
from email.message import EmailMessage

import httpx

from database import execute, fetchall, fetchone
from outreach import sequences as seqs
from outreach.mailer import GoogleMailer, QuotaError

from test_outreach import CFG, FakeMailer, brand, seq


def _enrol_all(order_by_name=True):
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) "
            "SELECT s.id, b.id, NOW() - (CASE WHEN b.nom = 'Bad' THEN interval '1 hour' ELSE interval '1 minute' END) "
            "FROM sequences s, brands b")


def test_bad_address_does_not_block_sequence_queue():
    """compose() lève (adresse non ASCII, retour à la ligne dans un en-tête) : la fiche est comptée en échec et
    repoussée, les suivantes partent. Avant : l'exception remontait, la ligne restait en tête de file."""
    seq()
    brand("Bad", "andré@marque.fr")
    brand("Good", "hello@good.fr")
    _enrol_all()
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    assert "hello@good.fr" in m.sent[0]["To"]
    bad = fetchone("SELECT ps.* FROM prospect_sequences ps JOIN brands b ON b.id = ps.brand_id WHERE b.nom = 'Bad'")
    assert bad["status"] == "active" and bad["attempts"] == 1 and bad["last_error"].startswith("Erreur inattendue")
    assert bad["next_send_at"] > datetime.now(timezone.utc)
    # trois passages ratés : la fiche passe en échec, elle ne revient plus
    for _ in range(2):
        execute("UPDATE prospect_sequences SET next_send_at = NOW() - interval '1 minute' WHERE id = %s", [bad["id"]])
        seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    assert fetchone("SELECT status FROM prospect_sequences WHERE id = %s", [bad["id"]])["status"] == "failed"


def test_header_injection_in_name_is_not_sent():
    seq()
    brand("Inj", "hello@inj.fr", prenom_decideur="Camille\r\nBcc: espion@ailleurs.fr")
    _enrol_all()
    m = FakeMailer()
    seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))
    for msg in m.sent:                       # soit refusé, soit envoyé sans en-tête injecté
        assert msg["Bcc"] is None and "espion" not in str(msg["To"])


def test_claim_prevents_double_send(monkeypatch):
    """Job manuel + cron (ou deux workers pendant un déploiement) lisent la même file : un seul envoi."""
    seq()
    brand("A", "a@a.fr")
    _enrol_all()
    stale = seqs.pending("email", 10)          # lu par le passage concurrent avant que le premier n'envoie
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    monkeypatch.setattr(seqs, "pending", lambda canal, limit: stale if canal == "email" else [])
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 0
    assert len(m.sent) == 1


def test_process_sequences_lock():
    seq()
    brand("A", "a@a.fr")
    _enrol_all()
    m = FakeMailer()
    seqs._sending.acquire()
    try:
        assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0)) == {"email": 0, "instagram_dm": 0}
    finally:
        seqs._sending.release()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1


def test_claim_prevents_double_dm(monkeypatch):
    seq(canal="instagram_dm", target="creator", steps=[{"body": "Salut {prenom}", "delay_days": 0}])
    c = execute("INSERT INTO creators (instagram_handle, instagram_pk, nom, niche, status, score) "
                "VALUES ('lea','42','léa','mode','qualified',4) RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, creator_id, next_send_at) SELECT s.id, %s, NOW() FROM sequences s",
            [c["id"]])
    stale = seqs.pending("instagram_dm", 10)
    sent = []
    sender = lambda pk, text: sent.append(pk) or "t1"
    assert seqs.process_sequences(cfg=None, dm_sender=sender)["instagram_dm"] == 1
    monkeypatch.setattr(seqs, "pending", lambda canal, limit: stale if canal == "instagram_dm" else [])
    assert seqs.process_sequences(cfg=None, dm_sender=sender)["instagram_dm"] == 0
    assert sent == ["42"]


def test_send_queued_bad_address_does_not_block_outbox():
    c = execute("INSERT INTO creators (instagram_handle, nom, niche, status, score) VALUES ('x','x','mode','qualified',4) RETURNING *")
    execute("INSERT INTO messages (type, direction, status, creator_id, subject, body, to_email, created_at) "
            "VALUES ('email','outbound','queued',%s,'a','b','andré@marque.fr', NOW() - interval '1 hour')", [c["id"]])
    execute("INSERT INTO messages (type, direction, status, creator_id, subject, body, to_email) "
            "VALUES ('email','outbound','queued',%s,'ok','b','ok@marque.fr')", [c["id"]])
    m = FakeMailer()
    assert seqs.send_queued(mailer=m, cfg=CFG) == 1
    rows = {r["subject"]: r for r in fetchall("SELECT subject, status, error FROM messages")}
    assert rows["ok"]["status"] == "sent"
    assert rows["a"]["status"] == "failed" and rows["a"]["error"].startswith("Erreur inattendue")


def _raw(mid: str) -> str:
    r = EmailMessage()
    r["From"] = "a@b.fr"; r["Subject"] = "Re"; r["Message-ID"] = f"<{mid}@b.fr>"; r.set_content("Merci")
    return base64.urlsafe_b64encode(r.as_bytes()).decode()


def _gmail(ids, quota_on=(), missing=()):
    calls = []

    def handler(req: httpx.Request):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "at"})
        path = req.url.path
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": i} for i in ids]})
        mid = path.rsplit("/", 1)[1]
        calls.append(mid)
        if mid in quota_on:
            return httpx.Response(429, json={"error": {"message": "User-rate limit exceeded",
                                                       "errors": [{"reason": "userRateLimitExceeded"}]}})
        if mid in missing:
            return httpx.Response(404, json={"error": {"message": "Requested entity was not found."}})
        return httpx.Response(200, json={"raw": _raw(mid), "threadId": "th"})

    cfg = {"mode": "google", "email": "hello@gofitted.fr", "client_id": "c", "client_secret": "s", "refresh_token": "rt"}
    return GoogleMailer(cfg, http=httpx.Client(transport=httpx.MockTransport(handler))), calls


def test_fetch_inbound_keeps_what_was_read_on_quota():
    """Avant : un 429 au 3e message faisait perdre les 2 premiers (déjà marqués « vus », jamais traités)."""
    g, _ = _gmail(["m1", "m2", "m3"], quota_on={"m3"})
    seen = set()
    out = g.fetch_inbound(seen=seen)
    assert [m["key"] for m in out] == ["gmail:m1", "gmail:m2"] and seen == {"gmail:m1", "gmail:m2"}
    # quota dès le premier message : l'erreur remonte (poll_replies la journalise), rien n'est marqué vu
    g, _ = _gmail(["m3"], quota_on={"m3"})
    seen = set()
    try:
        g.fetch_inbound(seen=seen)
        assert False
    except QuotaError:
        assert seen == set()


def test_fetch_inbound_caps_raw_reads_and_skips_deleted():
    ids = [f"m{i}" for i in range(5)]
    g, calls = _gmail(ids, missing={"m0"})
    seen = set()
    first = g.fetch_inbound(seen=seen, max_raw=3)
    assert len(calls) == 3 and [m["key"] for m in first] == ["gmail:m1", "gmail:m2"]
    assert "gmail:m0" in seen                 # message supprimé : on ne bute plus dessus
    second = g.fetch_inbound(seen=seen, max_raw=3)
    assert [m["key"] for m in second] == ["gmail:m3", "gmail:m4"] and len(calls) == 5


def test_registre_429_retries_same_page(monkeypatch):
    """Avant : un 429 faisait passer à la page suivante, la page limitée n'était jamais relue."""
    from sources import brands as src
    from test_worker import new_search
    execute("DELETE FROM keyword_runs")
    monkeypatch.setattr(src.time, "sleep", lambda s: None)
    pages, hits = [], {"n": 0}

    def reg(request):
        page = int(request.url.params["page"])
        pages.append(page)
        if page == 1 and hits["n"] == 0:
            hits["n"] += 1
            return httpx.Response(429)
        return httpx.Response(200, json={"total_pages": 2, "results": [
            {"siren": f"10000000{page}", "nom_complet": f"Atelier Page {page}", "siege": {}, "dirigeants": []}]})

    s = new_search(target="brand", sources=["registre"], followers_min=None, followers_max=None)
    src.from_registre(httpx.Client(transport=httpx.MockTransport(reg)), s, {"naf": ["47.71Z"]}, 10)
    assert pages == [1, 1, 2]
    assert fetchone("SELECT 1 AS ok FROM brands WHERE siren = '100000001'")
    execute("DELETE FROM keyword_runs")

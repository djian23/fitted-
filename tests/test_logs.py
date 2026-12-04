"""Journal d'erreurs : collecte côté robot (handler), masquage des secrets, erreurs 500 et webhooks de l'API,
alertes rassemblées depuis les tables existantes, robot hors ligne, filtres, résolu/rouvrir, export, purge, démo."""
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg2
import psycopg2.extras
import pytest
from fastapi.testclient import TestClient

import errorlog
import main
from db import execute, fetchall, fetchone, set_setting

ROOT = Path(__file__).resolve().parents[1]
H = {"x-api-key": "test-key"}
DSN = __import__("os").environ["DATABASE_URL"]


@pytest.fixture(autouse=True)
def empty():
    errorlog.reset_breadcrumbs()
    for t in ("error_log", "unipile_events", "unipile_accounts", "apify_usage", "mail_accounts"):
        execute(f"DELETE FROM {t}")
    yield


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


def connect():
    return psycopg2.connect(DSN)


def rows():
    return fetchall("SELECT * FROM error_log ORDER BY first_seen")


@pytest.fixture
def handler():
    h = errorlog.DbHandler(connect)
    loggers = [logging.getLogger(n) for n in ("outreach.mailer", "sources.hiker", "apscheduler.executors.default",
                                               "outreach.unipile_send", "searches")]
    for lg in loggers:
        lg.addHandler(h)
    yield h
    for lg in loggers:
        lg.removeHandler(h)


# ── Robot : handler ───────────────────────────────────────────────────────────

def test_shared_module_is_identical_in_api_and_worker():
    assert (ROOT / "api" / "errorlog.py").read_bytes() == (ROOT / "worker" / "errorlog.py").read_bytes()


def test_handler_writes_warnings_and_groups_repetitions(handler):
    log = logging.getLogger("outreach.mailer")
    log.info("Rien de grave")                                            # INFO : jamais écrit
    log.error("Message 1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3 refusé pour lea@exemple.fr (550)",
              extra=errorlog.ctx(prospect_kind="brand", prospect_id="1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3"))
    log.error("Message 9a4e28ba-2fa1-11d2-883f-0010b3a6b2c4 refusé pour tom@exemple.fr (551)")
    logging.getLogger("sources.hiker").warning("HikerAPI /v2/user → 429")
    r = rows()
    assert len(r) == 2
    mail, hiker = r
    assert mail["count"] == 2 and mail["level"] == "error" and mail["category"] == "email" and mail["source"] == "robot"
    assert "tom@exemple.fr" in mail["message"]                          # dernier message gardé
    assert mail["context"]["logger"] == "outreach.mailer" and "where" in mail["context"]
    assert mail["last_seen"] >= mail["first_seen"]
    assert hiker["level"] == "warning" and hiker["category"] == "recherche" and hiker["count"] == 1


def test_handler_keeps_traceback_and_exception_text(handler):
    try:
        raise ValueError("adresse mal formée password=hunter2")
    except ValueError:
        logging.getLogger("outreach.mailer").exception("Email en file 42 en échec", extra=errorlog.ctx(message_id=42))
    (r,) = rows()
    assert r["message"].startswith("Email en file 42 en échec : adresse mal formée")
    assert "Traceback" in r["detail"] and "ValueError" in r["detail"]
    assert "hunter2" not in r["message"] + r["detail"] and "[masqué]" in r["detail"]
    assert r["context"]["message_id"] == 42


class FakeResponse:
    status_code, reason_phrase = 429, "Too Many Requests"
    text = '{"error": "rate limited", "api_key": "cle-secrete-123"}'

    class request:
        method, url = "GET", "https://api.hikerapi.com/v2/user/by/username?username=lea&access_key=cle-secrete-456"


class FakeHTTPError(Exception):
    response = FakeResponse()

    @property
    def request(self):                                     # comme httpx : lève quand la requête n'est pas renseignée
        raise RuntimeError("The .request property has not been set")


def test_occurrence_keeps_scope_breadcrumbs_service_response_and_environment(monkeypatch):
    """Ce que faisait le robot juste avant, le contexte de la portée, la réponse du service, où dans le code, la version."""
    monkeypatch.setitem(errorlog._ENV, "version", "abc1234")
    h = errorlog.DbHandler(connect, level=logging.INFO)
    log = logging.getLogger("sources.hiker")
    log.addHandler(h)
    log.setLevel(logging.INFO)
    try:
        errorlog.reset_breadcrumbs()
        with errorlog.scope(job="recurring_searches", search_id="s-1", mail_account="equipe@exemple.fr"):
            log.info("Recherche mode : 40 comptes à vérifier")
            log.info("GET https://api.hikerapi.com/v2/user?access_key=cle-secrete-789 → 200")
            try:
                raise FakeHTTPError("HikerAPI → 429")
            except FakeHTTPError:
                log.exception("Recherche interrompue", extra=errorlog.ctx(prospect_kind="creator"))
        log.info("après la portée")
        log.warning("Sans portée")
    finally:
        log.removeHandler(h)
        log.setLevel(logging.NOTSET)
    r, plain = rows()
    assert r["count"] == 1 and r["exc_type"] == "FakeHTTPError" and r["version"] == r["first_version"] == "abc1234"
    assert "test_logs.py:" in r["location"] and "test_occurrence_keeps" in r["location"]
    assert r["context"]["job"] == "recurring_searches" and r["context"]["search_id"] == "s-1"
    assert r["context"]["prospect_kind"] == "creator"
    assert "job" not in plain["context"]                                   # la portée ne déborde pas
    (ev,) = fetchall("SELECT * FROM error_log_events WHERE log_id = %s", [r["id"]])
    assert [b["message"] for b in ev["breadcrumbs"]][-2:] == [
        "Recherche mode : 40 comptes à vérifier", "GET https://api.hikerapi.com/v2/user?access_key=[masqué] → 200"]
    assert ev["http"]["status"] == 429 and ev["http"]["reason"] == "Too Many Requests"
    assert "cle-secrete" not in json.dumps(ev["http"]) and "rate limited" in ev["http"]["body"]
    assert ev["http"]["method"] == "GET" and "username=lea" in ev["http"]["url"]
    assert ev["env"]["service"] == "worker" and ev["env"]["version"] == "abc1234" and "uptime_s" in ev["env"]
    assert "Traceback" in ev["detail"]
    # l'avertissement suivant voit l'erreur dans son fil d'Ariane
    (ev2,) = fetchall("SELECT * FROM error_log_events WHERE log_id = %s", [plain["id"]])
    assert [b["message"] for b in ev2["breadcrumbs"]][-2:] == ["Recherche interrompue", "après la portée"]
    assert errorlog.http_info(ValueError("x")) is None


def test_occurrences_are_capped_and_counted_per_day(handler):
    log = logging.getLogger("outreach.mailer")
    for i in range(errorlog.MAX_EVENTS + 5):
        log.error(f"Lecture IMAP interrompue après {i} message(s)", extra=errorlog.ctx(step=i))
    (r,) = rows()
    assert r["count"] == errorlog.MAX_EVENTS + 5
    ev = fetchall("SELECT context FROM error_log_events WHERE log_id = %s ORDER BY id", [r["id"]])
    assert len(ev) == errorlog.MAX_EVENTS and ev[-1]["context"]["step"] == errorlog.MAX_EVENTS + 4   # les plus récentes
    assert fetchone("SELECT SUM(n) AS n FROM error_log_days WHERE log_id = %s", [r["id"]])["n"] == errorlog.MAX_EVENTS + 5


def test_scheduled_job_crash_is_logged_once_with_its_context(handler):
    """Une tâche qui plante : une seule entrée (pas de doublon APScheduler), avec la tâche, sa durée et le fil d'Ariane."""
    import scheduler
    aps = logging.getLogger("apscheduler.executors.default")
    mailer_log = logging.getLogger("outreach.mailer")
    handler.setLevel(logging.INFO)
    mailer_log.setLevel(logging.INFO)
    scheduler.logger.addHandler(handler)

    def poll():
        mailer_log.info("Relevé de equipe@exemple.fr : 3 nouveaux")
        raise KeyError("thread_ref")
    job = scheduler._job("poll_replies", poll)
    try:
        with pytest.raises(KeyError) as ex:
            job()
        aps.error('Job "_poll_replies (trigger: interval[0:10:00])" raised an exception', exc_info=ex.value.args and
                  (type(ex.value), ex.value, ex.value.__traceback__))
    finally:
        mailer_log.setLevel(logging.NOTSET)
        scheduler.logger.removeHandler(handler)
    (r,) = rows()
    assert r["message"] == "La tâche « Lecture des réponses » a planté : 'thread_ref'" and r["category"] == "email"
    assert r["context"]["job"] == "poll_replies" and "duration_s" in r["context"] and r["context"]["job_started"]
    assert "test_logs.py:" in r["location"] and "poll" in r["location"] and r["exc_type"] == "KeyError"
    ev = fetchone("SELECT breadcrumbs FROM error_log_events WHERE log_id = %s", [r["id"]])
    assert ev["breadcrumbs"][-1]["message"] == "Relevé de equipe@exemple.fr : 3 nouveaux"


def test_handler_never_raises_when_database_is_down_and_retries_later():
    state = {"down": True}

    def flaky():
        if state["down"]:
            raise psycopg2.OperationalError("could not connect to server: Connection refused")
        return connect()

    h = errorlog.DbHandler(flaky, maxlen=5, retry_after=3600)
    log = logging.getLogger("test.errorlog.down")
    log.propagate = False
    log.addHandler(h)
    try:
        for i in range(20):
            log.error(f"Panne {i}")                                     # ne lève pas
        assert len(h.queue) == 5 and h.down_until > 0 and "OperationalError" in h.last_error
        assert rows() == []
        state["down"] = False
        log.error("Encore une")                                          # en attente : pas de nouvel essai tout de suite
        assert rows() == []
        assert h.drain(force=True) == 5 and len(h.queue) == 0
        # la file bornée a gardé les 5 dernières : « Panne 16 » à « Panne 19 » (même empreinte) et « Encore une »
        assert {(r["message"], r["count"]) for r in rows()} == {("Panne 19", 4), ("Encore une", 1)}
    finally:
        log.removeHandler(h)


def test_handler_has_no_recursion():
    calls = {"n": 0}
    log = logging.getLogger("outreach.mailer.recursion")
    log.propagate = False

    def logging_connect():
        calls["n"] += 1
        log.error("Erreur émise pendant l'écriture du journal")         # serait réécrite à l'infini sans garde
        return connect()

    h = errorlog.DbHandler(logging_connect)
    log.addHandler(h)
    try:
        log.error("Erreur d'origine")
    finally:
        log.removeHandler(h)
    assert calls["n"] == 1
    assert [r["message"] for r in rows()] == ["Erreur d'origine"]
    # un handler qui échoue dans la construction de l'entrée ne lève rien non plus
    bad = logging.LogRecord("x", logging.ERROR, __file__, 1, "%s %s", ("un seul argument",), None)
    errorlog.DbHandler(connect).emit(bad)


def test_scheduler_messages_and_categories(handler):
    aps = logging.getLogger("apscheduler.executors.default")
    try:
        raise RuntimeError("boum")
    except RuntimeError:
        aps.error('Job "_poll_replies (trigger: interval[0:10:00], next run at: 2026-12-04 10:00:00 CET)" raised an exception',
                  exc_info=True)
    aps.warning('Run time of job "_tick (trigger: interval[0:00:10])" was missed by 0:00:12')    # ignoré
    (r,) = rows()
    assert r["message"] == "La tâche « Lecture des réponses » a planté : boum" and r["category"] == "email"
    assert errorlog.category_for("outreach.unipile_send", "Unipile : compte LinkedIn Léa en pause") == "linkedin"
    assert errorlog.category_for("outreach.unipile_inbox", "Événement Unipile abc non traité") == "webhook"
    assert errorlog.category_for("outreach.sequences", "DM @lea : erreur") == "dm"
    assert errorlog.category_for("scheduler", "Job manuel analyse_ia en échec") == "ia"
    assert errorlog.category_for("enrichment.website", "x") == "enrichissement"
    assert errorlog.category_for("llm", "x") == "ia" and errorlog.category_for("sources.apify", "x") == "recherche"
    assert errorlog.category_for("outreach.mailer", "x", psycopg2.OperationalError("down")) == "base"
    assert errorlog.category_for("inconnu", "x") == "systeme"


def test_worker_job_listener_and_scheduler_context():
    import scheduler
    from types import SimpleNamespace
    scheduler._job_event(SimpleNamespace(job_id="tick", exception=None))
    before = scheduler._last_job
    scheduler._job_event(SimpleNamespace(job_id="poll_replies", exception=ValueError("x")))
    assert scheduler._last_job["label"] == "Lecture des réponses" and scheduler._last_job["ok"] is False
    assert before is None or before["id"] != "tick"


# ── Masquage ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, secret", [
    ("GET https://api.example.com/v1?token=abcd1234&page=2", "abcd1234"),
    ("https://generativelanguage.googleapis.com/v1/models?key=AIzaSyDexemple1234567890abcdef", "AIzaSyDexemple"),
    ("Authorization: Bearer sk-or-v1-0123456789abcdef0123456789", "sk-or-v1"),
    ("headers={'Authorization': 'Basic dXNlcjpwYXNz'}", "dXNlcjpwYXNz"),
    ('{"X-API-KEY": "outscraper-cle-123", "accept": "json"}', "outscraper-cle-123"),
    ("x-api-key: cle-unipile-42", "cle-unipile-42"),
    ("Unipile-Auth: secret-du-webhook", "secret-du-webhook"),
    ("{'password': 'mot de passe long', 'email': 'a@b.fr'}", "mot de passe long"),
    ("login(user, password=hunter2) a échoué", "hunter2"),
    ("client_secret=GOCSPX-abc&refresh_token=1//0gabc", "GOCSPX"),
    ("secret: chut", "chut"),
    ("postgresql://fitted:S3cretPass@db.railway.internal:5432/railway", "S3cretPass"),
    ("https://user:motdepasse@proxy.example.com/x", "motdepasse"),
    ("clé ghp_abcdefghijklmnopqrstuvwxyz0123456789 refusée", "ghp_abcdefghij"),
    ("jeton eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U", "eyJhbGciOi"),
])
def test_secrets_are_masked(raw, secret):
    out = errorlog.redact(raw)
    assert secret not in out and "[masqué]" in out


def test_masking_keeps_useful_text():
    keep = ["prospect 1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3 en échec", "Envois suspendus (auth) : Identifiants refusés",
            'File "/usr/local/lib/python3.12/site-packages/httpx/_client.py", line 1014, in send',
            "apscheduler.executors.default", "Adresse lea@exemple.fr refusée (550 5.1.1)", "HikerAPI /v2/user/by/username → 429"]
    for t in keep:
        assert errorlog.redact(t) == t
    ctx = errorlog.redact_obj({"api_key": "x", "nested": {"refresh_token": "y", "n": 3}, "prospect_id": "abc",
                               "url": "https://h.example/?token=zzz"})
    assert ctx == {"api_key": "[masqué]", "nested": {"refresh_token": "[masqué]", "n": 3}, "prospect_id": "abc",
                   "url": "https://h.example/?token=[masqué]"}
    e = errorlog.make_entry("robot", "error", "email", "Échec password=abc", "trace token=def", {"secret": "ghi"})
    assert "abc" not in e["message"] and "def" not in e["detail"] and e["context"]["secret"] == "[masqué]"


def test_fingerprint_ignores_numbers_and_identifiers():
    a = errorlog.fingerprint("robot", "email", "Envoi 1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3 refusé pour a@b.fr (550) @lea")
    b = errorlog.fingerprint("robot", "email", "Envoi 9b4e28ba-2fa1-11d2-883f-0010b3a6b2c9 refusé pour z@y.fr (421) @tom")
    assert a == b
    assert a != errorlog.fingerprint("robot", "dm", "Envoi 1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3 refusé pour a@b.fr (550)")
    assert a != errorlog.fingerprint("api", "email", "Envoi 1b4e28ba-2fa1-11d2-883f-0010b3a6b2c3 refusé pour a@b.fr (550) @lea")


# ── API : erreurs 500 et webhooks ─────────────────────────────────────────────

def test_api_500_is_recorded_without_body_and_response_unchanged():
    def boom(prospect_id: str):
        raise RuntimeError("panne interne avec password=hunter2")
    main.app.add_api_route("/api/contracts/_boom/{prospect_id}", boom, methods=["POST"])
    try:
        client = TestClient(main.app, raise_server_exceptions=False)
        r = client.post("/api/contracts/_boom/42?token=jeton-dans-url&page=2", json={"note": "corps-confidentiel-xyz"},
                        headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit Safari/604.1",
                                 "referer": "https://dashboard.example/contracts?vue=realises"})
        assert r.status_code == 500 and r.text == "Internal Server Error"
        client.post("/api/contracts/_boom/43", json={"note": "autre"})
    finally:
        main.app.router.routes = [rt for rt in main.app.router.routes if getattr(rt, "path", "") != "/api/contracts/_boom/{prospect_id}"]
    (row,) = rows()
    assert row["source"] == "api" and row["level"] == "error" and row["category"] == "contrats" and row["count"] == 2
    assert row["message"].startswith("Erreur serveur sur POST /api/contracts/_boom/{prospect_id} : RuntimeError")
    assert row["context"]["route"] == "/api/contracts/_boom/{prospect_id}" and row["context"]["method"] == "POST"
    everything = json.dumps({k: str(v) for k, v in row.items()})
    assert "corps-confidentiel" not in everything and "jeton-dans-url" not in everything and "hunter2" not in everything
    assert "RuntimeError" in row["detail"]
    first, last = fetchall("SELECT * FROM error_log_events WHERE log_id = %s ORDER BY id", [row["id"]])
    ctx = first["context"]
    assert ctx["params"] == ["page", "token"] and ctx["path_params"] == ["prospect_id"]     # noms seulement
    assert ctx["client"] == "Safari · iPhone" and ctx["page"] == "/contracts" and ctx["duration_ms"] >= 0
    assert ctx["path"] == "/api/contracts/_boom/42" and len(ctx["request_id"]) == 8
    assert "params" not in last["context"] and last["context"]["path"] == "/api/contracts/_boom/43"
    assert "test_logs.py:" in row["location"] and row["exc_type"] == "RuntimeError" and first["env"]["service"] == "api"
    assert "jeton-dans-url" not in json.dumps(first, default=str) and "corps-confidentiel" not in json.dumps(first, default=str)


def test_http_errors_are_not_recorded(c):
    assert c.get("/api/brands/00000000-0000-0000-0000-000000000000").status_code == 404
    assert rows() == []


def test_unipile_webhook_refusals_are_grouped_warnings(c):
    pub = TestClient(main.app)
    for _ in range(3):
        assert pub.post("/api/unipile/webhook", json={"x": 1}, headers={"Unipile-Auth": "faux-secret-123"}).status_code == 401
    assert pub.get("/api/unipile/notify?secret=faux").status_code == 401
    r = rows()
    assert len(r) == 2
    hook = next(x for x in r if "Webhook" in x["message"])
    assert hook["level"] == "warning" and hook["category"] == "webhook" and hook["count"] == 3
    assert "faux-secret" not in json.dumps(r, default=str)
    d = c.get(f"/api/logs/{hook['id']}").json()
    assert d["advice"]["action"]["to"] == "/settings#messageries"


# ── Sources existantes rassemblées, robot hors ligne ──────────────────────────

def test_alerts_gather_existing_sources(c):
    now = datetime.now(timezone.utc)
    set_setting("worker_status", {"seen_at": (now - timedelta(minutes=12)).isoformat()}, {})
    execute("INSERT INTO mail_accounts (email, mode, health) VALUES ('equipe@exemple.fr', 'smtp', %s)",
            [json.dumps({"state": "quota", "message": "Limite d'envoi atteinte.", "at": now.isoformat(),
                         "paused_until": (now + timedelta(hours=2)).isoformat()})])
    set_setting("dm_health", {"state": "paused", "message": "Instagram bloque les DM.",
                              "paused_until": (now + timedelta(hours=3)).isoformat()}, {})
    execute("INSERT INTO unipile_accounts (account_id, provider, name, status) VALUES ('acc-li', 'LINKEDIN', 'Léa', 'CREDENTIALS')")
    execute("INSERT INTO apify_usage (day, actor, runs, results, cost_usd) VALUES ((NOW() AT TIME ZONE 'Europe/Paris')::date, 'a', 1, 10, 9)")
    execute("INSERT INTO job_requests (job, status, error, finished_at) VALUES ('analyse_ia', 'failed', 'Interrompu par un redémarrage du worker', NOW())")
    execute("INSERT INTO job_requests (job, status, finished_at, requested_at) VALUES ('score_all', 'failed', NOW() - interval '1 hour', NOW() - interval '2 hours'), "
            "('score_all', 'done', NOW(), NOW())")                     # dernier lancement réussi : plus d'alerte
    bid = execute("INSERT INTO brands (nom) VALUES ('Maison Test') RETURNING id")["id"]
    for st, err in (("failed", "Échec après 4 essais : timeout"), ("bounced", "Rebond 550 : refusé"), ("sent", None)):
        execute("INSERT INTO messages (type, direction, brand_id, body, status, error, sent_at) VALUES ('email', 'outbound', %s, 'x', %s, %s, NOW())",
                [bid, st, err])
    execute("INSERT INTO searches (target, domaine, status, error, finished_at) VALUES ('brand', 'mode', 'failed', 'Quota Outscraper atteint', NOW())")
    execute("INSERT INTO unipile_events (event_key, kind, payload, status, error, processed_at) VALUES ('k', 'message', '{}', 'failed', 'boum', NOW())")

    a = c.get("/api/logs/alerts").json()
    assert a["worker"]["online"] is False and a["worker"]["offline_since"]
    keys = {x["key"]: x for x in a["alerts"]}
    assert {"worker", "dm", "apify", "job:analyse_ia", "messages", "searches", "unipile_events"} <= set(keys)
    assert "job:score_all" not in keys
    assert any(k.startswith("mail:") for k in keys) and any(k.startswith("unipile:LINKEDIN") for k in keys)
    assert keys["worker"]["level"] == "error" and a["alerts"][0]["level"] == "error"           # erreurs d'abord
    assert keys["job:analyse_ia"]["action"]["to"] == "/settings#automatisations"
    assert keys["unipile:LINKEDIN:Léa"]["action"]["to"] == "/settings#messageries"
    msgs = keys["messages"]
    assert "1 envoi raté et 1 rebond" in msgs["title"] and len(msgs["items"]) == 2
    assert msgs["items"][0]["kind"] == "brand" and msgs["items"][0]["id"] == str(bid) and msgs["items"][0]["label"] == "Maison Test"
    assert error_count_untouched()                                     # rien n'est recopié dans error_log

    s = c.get("/api/logs/summary").json()
    assert s["worker"]["online"] is False and s["unresolved_24h"] == 0
    assert s["worker"]["last_job"]["id"] == "score_all" and s["worker"]["last_job"]["ok"] is True


def error_count_untouched():
    return fetchone("SELECT COUNT(*) AS n FROM error_log")["n"] == 0


def test_worker_online_and_never_seen(c):
    execute("DELETE FROM settings WHERE key = 'worker_status'")
    a = c.get("/api/logs/alerts").json()
    w = next(x for x in a["alerts"] if x["key"] == "worker")
    assert "jamais" in w["message"]
    set_setting("worker_status", {"seen_at": datetime.now(timezone.utc).isoformat(),
                                  "last_job": {"id": "poll_replies", "label": "Lecture des réponses", "ok": True,
                                               "at": datetime.now(timezone.utc).isoformat()}}, {})
    a = c.get("/api/logs/alerts").json()
    assert a["worker"]["online"] is True and not any(x["key"] == "worker" for x in a["alerts"])
    assert a["worker"]["last_job"]["label"] == "Lecture des réponses"


# ── Liste, filtres, résolu, export ────────────────────────────────────────────

def seed_entries():
    with main.cursor() as cur:
        ids = {}
        for key, src, lvl, cat, msg in [("smtp", "robot", "error", "email", "Envois d'emails suspendus (auth) : mot de passe d'application requis"),
                                        ("hiker", "robot", "warning", "recherche", "HikerAPI /v2 → 429 quota"),
                                        ("api", "api", "error", "api", "Erreur serveur sur GET /api/x : KeyError"),
                                        ("old", "robot", "error", "ia", "IA : clé Groq refusée")]:
            ids[key] = errorlog.write(cur, errorlog.make_entry(src, lvl, cat, msg, "Traceback…", {"logger": "t"}))
        cur.execute("UPDATE error_log SET last_seen = NOW() - interval '10 days', first_seen = NOW() - interval '12 days' WHERE id = %s",
                    [ids["old"]])
    return ids


def test_list_filters_counts_detail_resolve(c):
    ids = seed_entries()
    bid = execute("INSERT INTO brands (nom) VALUES ('Atelier Test') RETURNING id")["id"]
    execute("UPDATE error_log SET context = %s WHERE id = %s", [json.dumps({"prospect_kind": "brand", "prospect_id": str(bid),
                                                                             "mail_account": "equipe@exemple.fr"}), ids["smtp"]])
    r = c.get("/api/logs").json()                                          # par défaut : non résolues, 7 jours
    assert r["total"] == 3 and r["counts"]["level"] == {"error": 2, "warning": 1}
    assert r["counts"]["category"] == {"email": 1, "recherche": 1, "api": 1} and r["categories"]["email"] == "Emails"
    assert c.get("/api/logs?period=30j").json()["total"] == 4
    assert c.get("/api/logs?period=24h&level=error").json()["total"] == 2
    f = c.get("/api/logs?level=error&category=email").json()
    assert f["total"] == 1 and f["counts"]["category"] == {"email": 1, "api": 1}    # compteurs sans le filtre de catégorie
    assert c.get("/api/logs?source=api").json()["data"][0]["id"] == str(ids["api"])
    assert c.get("/api/logs?q=hikerapi").json()["total"] == 1
    assert c.get("/api/logs?limit=2&page=2").json()["pages"] == 2
    assert c.get("/api/logs?level=fatal").status_code == 422

    d = c.get(f"/api/logs/{ids['smtp']}").json()
    assert d["detail"] == "Traceback…" and "mot de passe d'application" in d["advice"]["text"]
    assert d["advice"]["action"]["to"] == "/settings#mail"
    assert {"type": "prospect", "kind": "brand", "id": str(bid), "label": "Fiche Atelier Test"} in d["links"]
    assert any(l.get("to") == "/settings#mail" for l in d["links"])
    assert d["subject"] == "Atelier Test · equipe@exemple.fr"
    assert d["explain"]["what"] and d["explain"]["impact"] and d["explain"]["fix"] == d["advice"]["text"]
    assert len(d["days"]) == 14 and d["frames"] == [] and len(d["events"]) == 1 and d["env"]["service"] == "worker"
    listed = next(x for x in c.get("/api/logs").json()["data"] if x["id"] == str(ids["smtp"]))
    assert listed["subject"] == "Atelier Test · equipe@exemple.fr" and listed["today"] == 1
    assert c.get("/api/logs/00000000-0000-0000-0000-000000000000").status_code == 404

    assert c.post(f"/api/logs/{ids['smtp']}/resolve").json()["resolved_at"]
    assert c.get("/api/logs").json()["total"] == 2 and c.get("/api/logs?status=resolved").json()["total"] == 1
    assert c.get("/api/logs/summary").json()["unresolved_24h"] == 1
    assert c.post(f"/api/logs/{ids['smtp']}/reopen").json()["resolved_at"] is None
    # une erreur résolue qui revient est rouverte, et compte une occurrence de plus
    c.post(f"/api/logs/{ids['smtp']}/resolve")
    with main.cursor() as cur:
        errorlog.write(cur, errorlog.make_entry("robot", "error", "email", "Envois d'emails suspendus (auth) : mot de passe d'application requis"))
    again = fetchone("SELECT * FROM error_log WHERE id = %s", [ids["smtp"]])
    assert again["resolved_at"] is None and again["count"] == 2

    assert c.post("/api/logs/resolve-all", json={"category": "recherche"}).json() == {"resolved": 1}
    assert c.post("/api/logs/resolve-all", json={}).json() == {"resolved": 3}
    assert c.get("/api/logs?period=all").json()["total"] == 0


TRACE = """Traceback (most recent call last):
  File "/app/scheduler.py", line 40, in run
    return fn()
  File "/app/outreach/mailer.py", line 212, in compose
    msg["To"] = formataddr((to_name, to_email))
  File "/usr/local/lib/python3.12/email/utils.py", line 91, in formataddr
    address.encode('ascii')
  File "/usr/local/lib/python3.12/site-packages/httpx/_client.py", line 10, in send
    raise exc
UnicodeEncodeError: 'ascii' codec can't encode character '\\xe9' in position 7
"""


def test_detail_shows_frames_occurrences_history_and_related(c):
    bid = execute("INSERT INTO brands (nom) VALUES ('Maison Ocre') RETURNING id")["id"]
    other = execute("INSERT INTO brands (nom) VALUES ('Maison Lin') RETURNING id")["id"]
    with main.cursor() as cur:
        for pid in (other, bid):
            lid = errorlog.write(cur, errorlog.make_entry(
                "robot", "error", "email", "Envoi séquence en échec : 'ascii' codec can't encode", TRACE,
                {"prospect_kind": "brand", "prospect_id": str(pid), "mail_account": "equipe@exemple.fr"},
                exc_type="UnicodeEncodeError", location="outreach/mailer.py:212 · compose",
                breadcrumbs=[{"at": "2026-12-04T10:00:00+00:00", "level": "info", "logger": "outreach.sequences",
                              "message": "Étape 2 pour Maison"}],
                env={"service": "worker", "version": "abc1234"}))
        rel = errorlog.write(cur, errorlog.make_entry("robot", "warning", "email", "Lecture IMAP interrompue", None,
                                                      {"mail_account": "equipe@exemple.fr"}))
    d = c.get(f"/api/logs/{lid}").json()
    assert d["count"] == 2 and d["today"] == 2 and d["days"][-1]["n"] == 2 and d["location"] == "outreach/mailer.py:212 · compose"
    assert [f["file"] for f in d["frames"]] == ["scheduler.py", "outreach/mailer.py", "email/utils.py", "httpx/_client.py"]
    assert [f["app"] for f in d["frames"]] == [True, True, False, False] and d["frames"][1]["fn"] == "compose"
    assert d["frames"][1]["code"] == 'msg["To"] = formataddr((to_name, to_email))'
    assert d["exceptions"] == ["UnicodeEncodeError: 'ascii' codec can't encode character '\\xe9' in position 7"]
    assert [e["subject"] for e in d["events"]] == ["Maison Ocre · equipe@exemple.fr", "Maison Lin · equipe@exemple.fr"]
    assert d["breadcrumbs"][0]["message"] == "Étape 2 pour Maison" and d["env"]["version"] == "abc1234"
    assert "caractère" in d["explain"]["what"] and d["explain"]["impact"]
    assert [x["id"] for x in d["related"]] == [str(rel)]
    one = c.get(f"/api/logs/{lid}/events/{d['events'][0]['id']}").json()
    assert one["frames"][1]["fn"] == "compose" and "UnicodeEncodeError" in one["detail"]
    assert c.get(f"/api/logs/{rel}/events/{d['events'][0]['id']}").status_code == 404


def test_export_csv(c):
    seed_entries()
    r = c.get("/api/logs/export?period=30j")
    assert r.status_code == 200 and "journal-erreurs" in r.headers["content-disposition"]
    lines = r.text.lstrip("﻿").strip().splitlines()
    assert lines[0].startswith("Dernière fois;Première fois;Occurrences;Niveau;Catégorie") and len(lines) == 5
    assert "Recherches" in r.text and "Avertissement" in r.text
    assert len(c.get("/api/logs/export?level=warning").text.strip().splitlines()) == 2


def test_advice_for_known_errors():
    from routers.logs import advice, explain
    cases = [({"category": "email", "message": "Envois suspendus (auth) : Identifiants refusés"}, "/settings#mail"),
             ({"category": "linkedin", "message": "Compte à reconnecter (CREDENTIALS)"}, "/settings#messageries"),
             ({"category": "recherche", "message": "Apify : plafond journalier atteint (BudgetError)"}, "/settings#outils"),
             ({"category": "recherche", "message": "HikerAPI → 401 clé invalide"}, "/settings#outils"),
             ({"category": "ia", "message": "Groq : 429 quota du jour"}, "/settings#outils"),
             ({"category": "systeme", "message": "Job manuel score_all en échec : Interrompu par un redémarrage du worker"},
              "/settings#automatisations")]
    for entry, to in cases:
        assert advice(entry)["action"]["to"] == to, entry
    api = explain({"category": "api", "message": "Erreur serveur"})
    assert "bug du CRM" in api["what"] and "rapport complet" in api["fix"] and api["impact"]
    db = explain({"category": "base", "message": "could not connect"})
    assert "base de données" in db["what"] and "Postgres" in db["fix"]
    gmail = explain({"category": "email", "message": "534-5.7.9 Application-specific password required"})
    assert "mot de passe d'application" in gmail["what"] and "rien n'est perdu" in gmail["impact"]
    for cats, pattern, what, impact, fix, where in __import__("routers.logs").logs.ADVICE:     # chaque règle est complète
        assert what and impact and fix, pattern


# ── Purge ─────────────────────────────────────────────────────────────────────

def test_purge_old_entries_and_row_cap():
    with main.cursor() as cur:
        for i, (days, resolved) in enumerate([(40, True), (40, False), (100, False), (1, True), (0, False)]):
            lid = errorlog.write(cur, errorlog.make_entry("robot", "error", "email", f"Erreur {chr(65 + i)}"))
            cur.execute("UPDATE error_log SET last_seen = NOW() - %s * interval '1 day', "
                        "resolved_at = CASE WHEN %s THEN NOW() END WHERE id = %s", [days, resolved, lid])
        assert errorlog.purge(cur) == 2                                    # résolue de 40 jours, non résolue de 100 jours
        cur.execute("SELECT message FROM error_log ORDER BY message")
        assert [r["message"] for r in cur.fetchall()] == ["Erreur B", "Erreur D", "Erreur E"]
        assert errorlog.purge(cur, max_rows=2) == 1                        # plafond : la résolue part d'abord
        cur.execute("SELECT message FROM error_log ORDER BY message")
        assert [r["message"] for r in cur.fetchall()] == ["Erreur B", "Erreur E"]


# ── Démo ──────────────────────────────────────────────────────────────────────

def test_demo_logs_without_network(c, monkeypatch):
    def no_network(request):
        raise AssertionError("appel réseau en mode démo")
    import routers.unipile as unipile_router
    monkeypatch.setattr(unipile_router, "TRANSPORT", httpx.MockTransport(no_network))
    monkeypatch.setattr(httpx, "get", lambda *a, **k: no_network(None))
    monkeypatch.setattr(httpx, "post", lambda *a, **k: no_network(None))
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).status_code == 200
    r = c.get("/api/logs?status=all&period=all&limit=100", headers=D).json()
    assert r["total"] >= 15
    assert any(x["count"] > 1 for x in r["data"]) and any(x["resolved_at"] for x in r["data"])
    assert len({x["category"] for x in r["data"]}) >= 8 and {x["source"] for x in r["data"]} == {"robot", "api"}
    a = c.get("/api/logs/alerts", headers=D).json()
    assert a["worker"]["online"] is True
    assert any(x["key"].startswith("unipile:INSTAGRAM") and x["until"] for x in a["alerts"])
    s = c.get("/api/logs/summary", headers=D).json()
    assert s["unresolved_24h"] >= 2 and s["worker"]["last_job"]["label"]
    one = next(x for x in r["data"] if x["context"].get("prospect_id"))
    d = c.get(f"/api/logs/{one['id']}", headers=D).json()
    assert any(l["type"] == "prospect" for l in d["links"]) and d["advice"]["text"]
    assert d["events"] and d["subject"] and d["explain"]["impact"] and d["env"]["version"]
    full = [c.get(f"/api/logs/{x['id']}", headers=D).json() for x in r["data"]]
    assert any(x["breadcrumbs"] and x["http"] and x["frames"] == [] for x in full)                 # HikerAPI 429
    assert any(x["frames"] and x["location"] for x in full) and any(sum(dd["n"] for dd in x["days"]) > 3 for x in full)
    assert all(len(x["events"]) == min(x["count"], 20) for x in full)
    assert any(len({e["subject"] for e in x["events"]}) > 1 for x in full)                         # plusieurs fiches touchées
    assert c.post(f"/api/logs/{one['id']}/resolve", headers=D).status_code == 200      # écrit dans la démo seulement
    assert c.get("/api/logs?status=all&period=all").json()["total"] == 0                # le vrai journal est intact
    assert c.get("/api/logs/export?period=all", headers=D).text.count("\n") >= 16

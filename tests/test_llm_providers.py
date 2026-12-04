"""IA gratuite multi-fournisseurs (worker/llm.py) : rotation, budgets, pauses, exclusion, ancien état.
Aucun appel réseau : les fournisseurs sont simulés par httpx.MockTransport."""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

import llm
from database import get_setting, set_setting

SYSTEM, USER = "Réponds en JSON.", "Fiches : []"
OK = [{"id": "1", "score": 80}]
LLM_KEYS = [k for p in llm.PROVIDERS.values() for k in (p.key, *p.extra_keys) if k]


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for k in LLM_KEYS + ["LLM_DAILY_REQUESTS"]:
        monkeypatch.delenv(k.upper(), raising=False)
    for p in llm.PROVIDERS:
        monkeypatch.delenv(f"LLM_BUDGET_{p.upper()}", raising=False)
    llm._discovered.clear()
    monkeypatch.setattr(llm, "_models", [])
    monkeypatch.setattr(llm, "_models_at", 0.0)
    yield


def keys(**values):
    set_setting("integrations", {}, values)


def prefs(**values):
    set_setting("llm_prefs", values, {})


def answer(data=OK):
    return httpx.Response(200, json={"choices": [{"message": {"content": "```json\n" + json.dumps(data) + "\n```"}}]})


class Fake:
    """Transport simulé : handler(provider_id, model, request) -> httpx.Response. Garde la trace des appels."""

    def __init__(self, handler):
        self.handler, self.calls = handler, []

    def __call__(self, request: httpx.Request):
        host = request.url.host
        pid = next((p.id for p in llm.PROVIDERS.values() if httpx.URL(p.base_url.replace("{account_id}", "x")).host == host), host)
        if request.method == "GET":                      # découverte des modèles : liste par défaut
            return httpx.Response(404, json={})
        body = json.loads(request.content)
        self.calls.append((pid, body["model"], request))
        return self.handler(pid, body["model"], request)

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self))

    def providers(self):
        return [pid for pid, _, _ in self.calls]


def state():
    return get_setting("llm_state")[0]


def test_available_needs_a_key_or_keyless_opt_in():
    assert llm.available() is False
    keys(cloudflare_api_token="t")                       # Cloudflare sans identifiant de compte : incomplet
    assert llm.available() is False
    keys(cloudflare_api_token="t", cloudflare_account_id="acc123")
    assert llm.available() is True and [p.id for p in llm.active_providers()] == ["cloudflare"]
    keys()
    prefs(keyless=["ovhcloud"])                          # accès anonyme d'OVHcloud, activé dans les réglages
    assert llm.available() is True
    prefs()
    keys(openrouter_api_key="k")                         # l'ancienne clé seule suffit toujours
    assert llm.available() is True


def test_cloudflare_url_uses_account_id_and_ovh_sends_no_key():
    keys(cloudflare_api_token="cf-token", cloudflare_account_id="acc123")
    fake = Fake(lambda pid, model, req: answer())
    assert llm.ask_json(SYSTEM, USER, client=fake.client()) == OK
    req = fake.calls[0][2]
    assert "/accounts/acc123/ai/v1/chat/completions" in str(req.url) and req.headers["authorization"] == "Bearer cf-token"
    keys()
    prefs(keyless=["ovhcloud"])
    fake = Fake(lambda pid, model, req: answer())
    llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.providers() == ["ovhcloud"] and "authorization" not in fake.calls[0][2].headers


def test_rotation_moves_to_next_provider_when_one_is_exhausted():
    keys(groq_api_key="g", gemini_api_key="gm")

    def handler(pid, model, req):
        if pid == "groq":
            return httpx.Response(429, json={"error": {"message": f"Rate limit reached for model `{model}` on tokens per day (TPD): Limit 200000"}})
        return answer()

    fake = Fake(handler)
    assert llm.ask_json(SYSTEM, USER, client=fake.client()) == OK
    assert fake.providers() == ["groq", "groq", "groq", "gemini"]
    s = state()
    groq, gemini = s["providers"]["groq"], s["providers"]["gemini"]
    tomorrow = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    assert len(groq["cooldown"]) == 3 and all(v > tomorrow or v[11:16] == "00:05" for v in groq["cooldown"].values())
    assert groq["requests"] == 3 and groq["calls"] == 0 and gemini["calls"] == 1 and gemini["last_model"] == "gemini-3.5-flash-lite"
    assert s["requests"] == 4 and s["calls"] == 1 and s["last_provider"] == "gemini"
    # Les modèles Groq épuisés pour la journée ne sont plus essayés : on va droit à Gemini.
    fake2 = Fake(handler)
    llm.ask_json(SYSTEM, USER, client=fake2.client())
    assert fake2.providers() == ["gemini"]


def test_account_wide_daily_quota_pauses_the_whole_provider():
    keys(openrouter_api_key="or", cloudflare_api_token="t", cloudflare_account_id="a")

    def handler(pid, model, req):
        if pid == "cloudflare":
            return httpx.Response(429, json={"success": False, "errors": [{"code": 4006, "message": "you have used up your daily free allocation of 10,000 neurons"}]})
        return httpx.Response(429, json={"error": {"code": 429, "message": "Rate limit exceeded: free-models-per-day"}})

    fake = Fake(handler)
    with pytest.raises(llm.LLMUnavailable, match="tous les fournisseurs"):
        llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.providers() == ["cloudflare", "openrouter"]          # un seul essai chacun, pas tous les modèles
    s = state()
    assert s["providers"]["cloudflare"]["paused_until"] > datetime.now(timezone.utc).isoformat()
    assert s["providers"]["openrouter"]["paused_until"] and s["paused_until"]
    fake2 = Fake(handler)
    with pytest.raises(llm.LLMUnavailable):
        llm.ask_json(SYSTEM, USER, client=fake2.client())
    assert fake2.calls == []


def test_each_provider_has_its_own_daily_budget():
    keys(groq_api_key="g", sambanova_api_key="s")
    prefs(budgets={"groq": 2})
    fake = Fake(lambda pid, model, req: answer())
    for _ in range(4):
        llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.providers() == ["groq", "groq", "sambanova", "sambanova"]
    s = state()["providers"]
    assert s["groq"]["requests"] == 2 and s["sambanova"]["requests"] == 2
    # SambaNova : 40 requêtes par jour par défaut. Une fois atteint, plus rien.
    s["sambanova"]["requests"] = 40
    set_setting("llm_state", {**state(), "providers": s}, {})
    with pytest.raises(llm.LLMUnavailable, match="tous les fournisseurs"):
        llm.ask_json(SYSTEM, USER, client=fake.client())
    assert len(fake.calls) == 4


def test_openrouter_budget_still_follows_the_old_variable(monkeypatch):
    monkeypatch.setenv("LLM_DAILY_REQUESTS", "1")
    keys(openrouter_api_key="or")
    fake = Fake(lambda pid, model, req: answer())
    llm.ask_json(SYSTEM, USER, client=fake.client())
    with pytest.raises(llm.LLMUnavailable):
        llm.ask_json(SYSTEM, USER, client=fake.client())
    assert len(fake.calls) == 1


def test_cooldowns_by_kind_of_failure():
    keys(nvidia_api_key="n")
    models = list(llm.PROVIDERS["nvidia"].models)
    replies = {
        models[0]: httpx.Response(429, headers={"retry-after": "30"}, json={"error": {"message": "Too many requests"}}),
        models[1]: httpx.Response(503, json={"error": {"message": "overloaded"}}),
        models[2]: httpx.Response(404, json={"error": {"message": "not found"}}),
    }
    fake = Fake(lambda pid, model, req: replies.get(model, answer()))
    with pytest.raises(llm.LLMUnavailable):                    # 3 essais par fournisseur, tous ratés
        llm.ask_json(SYSTEM, USER, client=fake.client())
    now = datetime.now(timezone.utc)
    cool = {m: datetime.fromisoformat(v) - now for m, v in state()["providers"]["nvidia"]["cooldown"].items()}
    assert timedelta(seconds=20) < cool[models[0]] < timedelta(seconds=40)       # Retry-After respecté
    assert timedelta(minutes=4) < cool[models[1]] <= timedelta(minutes=5)        # panne : 5 min
    assert timedelta(hours=23) < cool[models[2]] <= timedelta(hours=24)          # 404 : modèle écarté pour la journée
    # Le suivant prend le relais ; une réponse illisible met le modèle de côté 30 min.
    replies[models[3]] = httpx.Response(200, json={"choices": [{"message": {"content": "Désolé, je ne peux pas."}}]})
    assert llm.ask_json(SYSTEM, USER, client=fake.client()) == OK
    s = state()["providers"]["nvidia"]
    assert s["last_model"] == models[4] and models[3] in s["cooldown"]
    assert [m for _, m, _ in fake.calls] == models[:3] + models[3:5]


def test_refused_key_skips_provider_without_stopping_the_rotation():
    keys(groq_api_key="faux", gemini_api_key="gm")
    fake = Fake(lambda pid, model, req: httpx.Response(401, json={"error": {"message": "Invalid API Key"}}) if pid == "groq" else answer())
    assert llm.ask_json(SYSTEM, USER, client=fake.client()) == OK
    s = state()["providers"]["groq"]
    assert fake.providers() == ["groq", "gemini"] and s["paused_until"] and "Clé refusée" in s["last_error"]


def test_providers_that_train_come_last_and_can_be_excluded():
    keys(openrouter_api_key="or", nvidia_api_key="n", sambanova_api_key="s")
    prefs(order=["openrouter", "nvidia", "sambanova"])
    assert [p.id for p in llm.active_providers()] == ["sambanova", "openrouter", "nvidia"]
    fake = Fake(lambda pid, model, req: answer())
    llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.providers() == ["sambanova"]
    prefs(order=["openrouter", "nvidia"], exclude_training=True)
    assert [p.id for p in llm.active_providers()] == ["sambanova"]
    keys(openrouter_api_key="or", nvidia_api_key="n")
    assert llm.available() is False
    with pytest.raises(llm.LLMUnavailable, match="exclus"):
        llm.ask_json(SYSTEM, USER, client=fake.client())


def test_old_openrouter_only_state_is_migrated():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    later = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    set_setting("llm_state", {"day": today, "calls": 8, "failures": 2, "requests": 10, "models": 9,
                              "cooldown": {"google/gemma-4-31b-it:free": later}, "used": {"x:free": 8},
                              "paused_until": later, "last_model": "x:free", "last_error": "Quota"}, {})
    s = llm._state()
    o = s["providers"]["openrouter"]
    assert o["requests"] == 10 and o["calls"] == 8 and o["paused_until"] == later and o["cooldown"]
    keys(openrouter_api_key="or")
    fake = Fake(lambda pid, model, req: answer())
    with pytest.raises(llm.LLMUnavailable):                        # la pause d'OpenRouter est respectée
        llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.calls == []
    keys(openrouter_api_key="or", groq_api_key="g")
    llm.ask_json(SYSTEM, USER, client=fake.client())
    assert fake.providers() == ["groq"]                            # OpenRouter reste en pause
    s = state()
    assert s["providers"]["openrouter"]["requests"] == 10 and s["requests"] == 11 and s["calls"] == 9
    # Un ancien état d'hier : compteurs remis à zéro, pauses encore en cours gardées.
    set_setting("llm_state", {"day": "2020-01-01", "requests": 45, "cooldown": {"m:free": later, "old:free": "2020-01-01T00:00:00+00:00"}}, {})
    o = llm._state()["providers"]["openrouter"]
    assert o["requests"] == 0 and list(o["cooldown"]) == ["m:free"]


def test_gemini_error_list_and_gemma_without_system_message():
    keys(gemini_api_key="gm")
    first = llm.PROVIDERS["gemini"].models[0]

    def handler(pid, model, req):
        if "gemma" not in model:
            return httpx.Response(429, json=[{"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED",
                                                        "details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}])
        return answer()

    prefs(budgets={"gemini": 10})
    fake = Fake(handler)
    with pytest.raises(llm.LLMUnavailable):
        llm.ask_json(SYSTEM, USER, client=fake.client())
    cool = state()["providers"]["gemini"]["cooldown"]
    assert first in cool and cool[first][11:16] == "08:05"         # remise à zéro à minuit, heure du Pacifique
    for m in llm.PROVIDERS["gemini"].models:
        if "gemma" not in m:
            cool[m] = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
    st = state()
    st["providers"]["gemini"]["cooldown"] = cool
    set_setting("llm_state", st, {})
    llm.ask_json(SYSTEM, USER, client=fake.client())
    sent = json.loads(fake.calls[-1][2].content)
    assert "gemma" in sent["model"] and [m["role"] for m in sent["messages"]] == ["user"] and SYSTEM in sent["messages"][0]["content"]


def test_model_discovery_keeps_defaults_then_known_families():
    keys(groq_api_key="g")
    online = {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "whisper-large-v3"}, {"id": "moonshotai/kimi-k3"},
                       {"id": "meta-llama/llama-prompt-guard-2-86m"}, {"id": "qwen/qwen3.8-27b"}]}

    def transport(req):
        if req.method == "GET":
            assert req.headers["authorization"] == "Bearer g"
            return httpx.Response(200, json=online)
        return answer()

    c = httpx.Client(transport=httpx.MockTransport(transport))
    assert llm.provider_models(llm.PROVIDERS["groq"], c, "g") == ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "moonshotai/kimi-k3"]
    assert llm.describe()["providers"]["groq"]["models"][0] == "openai/gpt-oss-120b"


def test_settings_api_exposes_each_provider_and_saves_prefs():
    from fastapi.testclient import TestClient
    import main
    from routers import settings as st
    # La copie légère de l'API suit le registre du robot.
    assert set(st.LLM_PROVIDERS) == set(llm.PROVIDERS) and st.LLM_DEFAULT_ORDER == llm.DEFAULT_ORDER
    for pid, p in llm.PROVIDERS.items():
        assert st.LLM_PROVIDERS[pid]["keys"] == [k for k in (p.key, *p.extra_keys) if k]
        assert st.LLM_PROVIDERS[pid]["trains"] == p.trains and all(k in st.INTEGRATION_KEYS for k in st.LLM_PROVIDERS[pid]["keys"])
    with TestClient(main.app) as c:
        c.headers.update({"x-api-key": "test-key"})
        assert c.put("/api/settings/integrations", json={"groq_api_key": "g", "cloudflare_api_token": "t"}).status_code == 200
        keys_saved = get_setting("integrations")[1]
        assert keys_saved == {"groq_api_key": "g", "cloudflare_api_token": "t"}
        later = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        set_setting("llm_state", {"day": today, "requests": 12, "calls": 10, "providers": {
            "groq": {"requests": 12, "calls": 10, "cooldown": {"openai/gpt-oss-120b": later}, "model_list": ["openai/gpt-oss-120b"],
                     "models": 3, "last_model": "qwen/qwen3.8-27b", "last_error": "x"}}}, {})
        s = c.get("/api/settings").json()["llm"]
        by = {p["id"]: p for p in s["providers"]}
        assert [p["id"] for p in s["providers"]][-3:] == ["nvidia", "zai", "openrouter"]
        assert by["groq"]["configured"] and by["groq"]["requests_today"] == 12 and by["groq"]["cooling"] == ["openai/gpt-oss-120b"]
        assert by["cloudflare"]["partial"] and not by["cloudflare"]["configured"]
        assert s["active"] == 1 and s["budget"] == 240 and by["openrouter"]["trains"]
        assert c.put("/api/settings/llm", json={"order": ["inconnu"]}).status_code == 400
        assert c.put("/api/settings/llm", json={"keyless": ["groq"]}).status_code == 400
        r = c.put("/api/settings/llm", json={"order": ["gemini", "groq"], "exclude_training": True, "keyless": ["ovhcloud"],
                                             "budgets": {"groq": 100}})
        assert r.status_code == 200
        s = c.get("/api/settings").json()["llm"]
        by = {p["id"]: p for p in s["providers"]}
        assert s["order"][:2] == ["gemini", "groq"] and s["exclude_training"] and by["openrouter"]["excluded"]
        assert by["ovhcloud"]["configured"] and by["groq"]["budget"] == 100 and s["active"] == 2 and s["budget"] == 300
        # Le robot lit les mêmes réglages.
        assert [p.id for p in llm.active_providers()] == ["groq", "ovhcloud"]
        # Ancien état (OpenRouter seul, à la racine) : affiché comme celui d'OpenRouter.
        set_setting("llm_state", {"day": today, "requests": 7, "calls": 5, "cooldown": {"m:free": later}}, {})
        by = {p["id"]: p for p in c.get("/api/settings").json()["llm"]["providers"]}
        assert by["openrouter"]["requests_today"] == 7 and by["openrouter"]["cooling"] == ["m:free"]


def test_ai_analysis_runs_unchanged_on_another_provider():
    from database import execute, fetchone
    from enrichment import ai
    bid = execute("INSERT INTO brands (nom, secteur, status) VALUES ('Maison Test', 'mode', 'discovered') RETURNING id")["id"]
    assert ai.analyse(client=Fake(lambda *a: answer()).client()) == 0          # aucune IA branchée : rien ne part
    keys(sambanova_api_key="s")

    def handler(pid, model, req):
        user = json.loads(req.content)["messages"][-1]["content"]
        cards = json.loads(user.split("Fiches :\n", 1)[1])
        return answer([{"id": c["id"], "score": 77, "raison": "Marque e-commerce active.",
                        "accroche": "J'ai vu votre dernière collection en ligne", "domaine": "mode"} for c in cards])

    fake = Fake(handler)
    assert ai.analyse(client=fake.client()) == 1 and fake.providers() == ["sambanova"]
    row = fetchone("SELECT score_ia, accroche_ia FROM brands WHERE id = %s", [bid])
    assert row["score_ia"] == 77 and row["accroche_ia"].startswith("J'ai vu")

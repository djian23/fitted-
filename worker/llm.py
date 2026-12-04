"""IA gratuite : rotation entre plusieurs fournisseurs, puis entre leurs modèles.

Pourquoi plusieurs fournisseurs : le quota gratuit d'OpenRouter vaut pour tout le compte (50 requêtes
par jour). Changer de modèle chez lui ne donne pas une requête de plus. Chaque fournisseur a en
revanche son propre quota : en les enchaînant, on additionne les paliers gratuits.

- PROVIDERS décrit chaque fournisseur : adresse compatible OpenAI, clé, modèles, limites, politique
  sur les données. Voir docs/equipe/ia-gratuites.md pour les sources.
- Ordre : celui des réglages (llm_prefs.order), sinon DEFAULT_ORDER. Les fournisseurs dont le palier
  gratuit peut servir à l'entraînement passent toujours en dernier, et llm_prefs.exclude_training
  les écarte complètement.
- Chaque fournisseur a son budget du jour et ses propres pauses. Un modèle qui atteint sa limite
  (429), plante (5xx) ou répond n'importe quoi est mis de côté ; un quota du jour épuisé met en pause
  le modèle ou tout le fournisseur jusqu'à la remise à zéro, selon le fournisseur.
- L'état est gardé dans settings.llm_state (par fournisseur dans « providers », totaux à la racine) :
  le dashboard l'affiche dans Réglages. L'ancien format (OpenRouter seul) est repris tel quel.
"""
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

from config import USER_AGENT
from database import get_key, get_setting, set_setting

logger = logging.getLogger(__name__)

API = "https://openrouter.ai/api/v1"
REFRESH = 6 * 3600
MAX_TRIES = int(os.environ.get("LLM_MAX_TRIES", "8"))        # essais par question, tous fournisseurs confondus
PER_PROVIDER_TRIES = 3                                         # essais par fournisseur avant de passer au suivant
# Le quota gratuit d'OpenRouter est commun à tout le compte : 50 requêtes par jour, 1 000 par jour
# une fois 10 $ de crédits achetés. Changer de modèle ne donne pas plus de requêtes : on garde une marge.
DAILY_BUDGET = int(os.environ.get("LLM_DAILY_REQUESTS", "45"))

# Utilisée si la liste d'OpenRouter est injoignable. Elle change souvent : la liste en ligne prime.
FALLBACK = [
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3.5-lightning:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "mistralai/mistral-small-3.2-24b-instruct:free",
    "qwen/qwen3-235b-a22b:free",
    "deepseek/deepseek-chat-v3.1:free",
    "openrouter/free",
]
# Familles qui suivent bien une consigne en français et rendent du JSON propre : essayées d'abord.
PREFERRED = ("gemma", "llama-3.3", "llama-4", "mistral", "qwen", "deepseek", "nemotron", "glm", "kimi", "gpt-oss")


@dataclass
class Provider:
    id: str
    name: str
    base_url: str                     # peut contenir {account_id} (Cloudflare)
    key: str | None                   # nom de la clé dans les réglages (integrations) ; None = sans clé
    models: tuple                     # modèles par défaut, du meilleur au moins bon
    budget: int                       # requêtes par jour qu'on s'autorise (marge comprise)
    rpm: int                          # requêtes par minute du palier gratuit (indicatif)
    trains: bool                      # le palier gratuit peut servir à entraîner des modèles
    host: str                         # pays d'hébergement
    auth: str = "bearer"              # "bearer" ou "none" (accès anonyme)
    extra_keys: tuple = ()            # autres réglages obligatoires (identifiant de compte Cloudflare)
    models_path: str | None = "/models"   # découverte des modèles ; None = liste fixe
    families: tuple = ()              # familles retenues à la découverte
    skip: tuple = ()                  # mots qui écartent un modèle découvert (embeddings, audio…)
    reset_hour: int = 0               # heure UTC de remise à zéro des quotas du jour
    day_scope: str = "model"          # "provider" : le quota du jour est commun à tout le compte
    rate_cooldown: int = 120          # pause d'un modèle après un 429 « par minute » sans Retry-After
    headers: dict = field(default_factory=dict)


PROVIDERS: dict[str, Provider] = {p.id: p for p in [
    Provider(
        "groq", "Groq", "https://api.groq.com/openai/v1", "groq_api_key",
        models=("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"),
        # 1 000 requêtes et 200 000 tokens par jour et par modèle : ≈ 80 analyses par modèle.
        budget=240, rpm=30, trains=False, host="États-Unis",
        families=("gpt-oss", "qwen", "llama", "kimi", "gemma", "mistral", "deepseek"),
        skip=("guard", "whisper", "orpheus", "tts", "compound", "safeguard"), rate_cooldown=60),
    Provider(
        "gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini_api_key",
        models=("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash",
                "gemma-4-31b-it", "gemma-4-26b-a4b-it"),
        # Quotas par projet et par modèle, visibles seulement dans AI Studio : budget prudent.
        budget=250, rpm=10, trains=False, host="États-Unis / UE (Google)",
        families=("flash", "gemma"),
        skip=("embedding", "tts", "image", "live", "audio", "veo", "imagen", "genie", "decision", "omni",
              "robotics", "computer-use", "aqa"),
        reset_hour=8, rate_cooldown=60),     # remise à zéro à minuit, heure du Pacifique
    Provider(
        "cloudflare", "Cloudflare Workers AI", "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        "cloudflare_api_token", extra_keys=("cloudflare_account_id",),
        models=("@cf/google/gemma-4-26b-a4b-it", "@cf/openai/gpt-oss-120b",
                "@cf/mistralai/mistral-small-3.1-24b-instruct", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
        # 10 000 « neurons » par jour pour tout le compte : ≈ 300 analyses avec Gemma 4, ≈ 55 avec Llama 70B.
        budget=150, rpm=300, trains=False, host="Réseau mondial Cloudflare",
        models_path=None, day_scope="provider", rate_cooldown=60),
    Provider(
        "ovhcloud", "OVHcloud AI Endpoints", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1", None, auth="none",
        models=("Mistral-Small-3.2-24B-Instruct-2506", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-120b",
                "Qwen3.6-27B", "DeepSeek-V4.1-Flash-1017", "gemma-4-26b-a4b"),
        # Accès anonyme : 2 requêtes par minute, par adresse IP et par modèle, sans quota du jour publié.
        budget=200, rpm=2, trains=False, host="France (UE)",
        families=("mistral-small", "llama-3", "gpt-oss-120b", "qwen3.6", "qwen3.8", "deepseek", "gemma"),
        skip=("embed", "guard", "vl", "whisper", "tts", "nvr", "diffusion", "olala", "clef", "solaria", "bge"),
        rate_cooldown=65),
    Provider(
        "sambanova", "SambaNova", "https://api.sambanova.ai/v1", "sambanova_api_key",
        models=("gpt-oss-120b", "gemma-4-31B-it"),
        # Palier gratuit (sans moyen de paiement) : 20 requêtes par jour et par modèle.
        budget=40, rpm=20, trains=False, host="États-Unis", models_path=None, rate_cooldown=60),
    Provider(
        "nvidia", "NVIDIA NIM", "https://integrate.api.nvidia.com/v1", "nvidia_api_key",
        models=("nvidia/nemotron-3.5-lightning-30b-a3b", "mistralai/mistral-large-4-1t-a52b", "z-ai/glm-5.3-flash",
                "moonshotai/kimi-k3.1-pro", "minimaxai/minimax-m3.1-flash"),
        # 40 requêtes par minute, pas de quota du jour publié ; conditions d'essai (évaluation).
        budget=300, rpm=40, trains=True, host="États-Unis",
        families=("nemotron-3.5-lightning", "mistral-large", "glm", "kimi", "minimax", "gemma-4", "llama-3.3",
                  "gpt-oss", "qwen3"),
        skip=("embed", "safety", "guard", "clip", "vlm", "reason", "riva", "detector", "calibration", "starcoder",
              "gliner", "omni", "nemoguard", "retriever"),
        rate_cooldown=60),
    Provider(
        "zai", "Z.ai (GLM)", "https://api.z.ai/api/paas/v4", "zai_api_key",
        models=("glm-4.7-flash", "glm-4.5-flash"),
        # Modèles « Flash » gratuits ; limites non publiées (environ une requête à la fois).
        budget=200, rpm=60, trains=True, host="Singapour / Chine", models_path=None, rate_cooldown=30),
    Provider(
        "openrouter", "OpenRouter", API, "openrouter_api_key",
        models=tuple(FALLBACK), budget=DAILY_BUDGET, rpm=20, trains=True, host="États-Unis (selon le modèle)",
        day_scope="provider", rate_cooldown=600,
        headers={"HTTP-Referer": "https://fitted.fr", "X-Title": "Fitted CRM"}),
]}

# Meilleur rapport qualité / quota d'abord. Ceux qui peuvent entraîner sur les données restent en dernier.
DEFAULT_ORDER = ["groq", "gemini", "cloudflare", "ovhcloud", "sambanova", "nvidia", "zai", "openrouter"]

_models: list[str] = []
_models_at = 0.0
_discovered: dict[str, tuple[float, list[str]]] = {}


class LLMUnavailable(Exception):
    """Pas de clé, quotas du jour atteints ou aucun modèle disponible."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Réglages ─────────────────────────────────────────────────────────────────

def prefs() -> dict:
    """Réglages de l'IA choisis dans le dashboard (settings.llm_prefs, non secrets)."""
    p, _ = get_setting("llm_prefs")
    return {"order": [i for i in (p.get("order") or []) if i in PROVIDERS],
            "exclude_training": bool(p.get("exclude_training")),
            "keyless": [i for i in (p.get("keyless") or []) if i in PROVIDERS],
            "budgets": {k: int(v) for k, v in (p.get("budgets") or {}).items()
                        if k in PROVIDERS and str(v).isdigit()}}


def budget(p: Provider, pr: dict | None = None) -> int:
    pr = pr or prefs()
    if p.id in pr["budgets"]:
        return pr["budgets"][p.id]
    env = os.environ.get(f"LLM_BUDGET_{p.id.upper()}")
    if env and env.isdigit():
        return int(env)
    if p.id == "openrouter":
        return int(os.environ.get("LLM_DAILY_REQUESTS", DAILY_BUDGET))
    return p.budget


def configured(p: Provider, pr: dict | None = None) -> bool:
    """Clé (et identifiant de compte s'il en faut un) présents ; accès anonyme activé dans les réglages."""
    if p.auth == "none":
        return p.id in (pr or prefs())["keyless"]
    return bool(get_key(p.key)) and all(get_key(k) for k in p.extra_keys)


def ordered(pr: dict | None = None) -> list[Provider]:
    """Tous les fournisseurs dans l'ordre d'essai : celui des réglages, ceux qui entraînent à la fin."""
    pr = pr or prefs()
    ids = pr["order"] + [i for i in DEFAULT_ORDER if i not in pr["order"]]
    ids += [i for i in PROVIDERS if i not in ids]
    return sorted((PROVIDERS[i] for i in ids), key=lambda p: p.trains)     # tri stable


def active_providers(pr: dict | None = None) -> list[Provider]:
    pr = pr or prefs()
    return [p for p in ordered(pr) if configured(p, pr) and not (pr["exclude_training"] and p.trains)]


def available() -> bool:
    """Vrai si au moins un fournisseur autorisé a sa clé (ou un accès anonyme activé)."""
    return bool(active_providers())


# ── Modèles ──────────────────────────────────────────────────────────────────

def _rank(model: dict) -> tuple:
    mid = model["id"]
    pref = next((i for i, p in enumerate(PREFERRED) if p in mid), len(PREFERRED))
    reasoning = bool((model.get("reasoning") or {}).get("mandatory"))
    return (mid == "openrouter/free", reasoning, pref, -(model.get("context_length") or 0))


def free_models(client: httpx.Client | None = None) -> list[str]:
    """Modèles texte gratuits d'OpenRouter, du plus fiable au moins fiable. « openrouter/free » en dernier."""
    global _models, _models_at
    if _models and time.time() - _models_at < REFRESH:
        return _models
    try:
        c = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT})
        data = c.get(f"{API}/models").json().get("data", [])
        free = [m for m in data
                if (m["id"].endswith(":free") or m["id"] == "openrouter/free"
                    or ((m.get("pricing") or {}).get("prompt") == "0" and (m.get("pricing") or {}).get("completion") == "0"))
                and (m.get("architecture") or {}).get("output_modalities", ["text"]) == ["text"]
                and "/api/v1/chat/completions" in (m.get("endpoints") or ["/api/v1/chat/completions"])]
        if free:
            _models, _models_at = [m["id"] for m in sorted(free, key=_rank)], time.time()
            return _models
    except Exception as e:
        logger.warning(f"Liste des modèles OpenRouter indisponible : {e}")
    return _models or FALLBACK


def _base(p: Provider) -> str:
    return p.base_url.format(account_id=get_key("cloudflare_account_id")) if "{account_id}" in p.base_url else p.base_url


def _headers(p: Provider, key: str) -> dict:
    h = {"User-Agent": USER_AGENT, **p.headers}
    if p.auth == "bearer" and key:
        h["Authorization"] = f"Bearer {key}"
    return h


def provider_models(p: Provider, client: httpx.Client | None = None, key: str = "") -> list[str]:
    """Modèles à essayer chez ce fournisseur. Liste en ligne relue toutes les 6 h quand il en publie une :
    on garde les modèles par défaut encore présents, puis les autres modèles des familles connues."""
    if p.id == "openrouter":
        return free_models(client)
    if not p.models_path or client is None:
        return list(p.models)
    at, cached = _discovered.get(p.id, (0.0, []))
    if cached and time.time() - at < REFRESH:
        return cached
    models = list(p.models)
    try:
        r = client.get(_base(p) + p.models_path, headers=_headers(p, key), timeout=20)
        data = r.json().get("data", []) if r.status_code == 200 else []
        online = [str(m.get("id", "")).removeprefix("models/") for m in data if isinstance(m, dict)]
        if online:
            low = {m.lower(): m for m in online}
            keep = [low[m.lower()] for m in p.models if m.lower() in low]
            extra = [m for m in online if m not in keep
                     and any(f in m.lower() for f in p.families) and not any(s in m.lower() for s in p.skip)]
            models = (keep + extra)[:10] or list(p.models)
            _discovered[p.id] = (time.time(), models)
            return models
    except Exception as e:
        logger.warning(f"Liste des modèles {p.name} indisponible : {e}")
    _discovered[p.id] = (time.time() - REFRESH + 1800, models)        # on réessaiera dans 30 min
    return models


def describe() -> dict:
    """Pour le heartbeat : budget, modèles connus et état de chaque fournisseur (sans appel réseau)."""
    pr = prefs()
    out = {}
    for p in ordered(pr):
        models = _models if p.id == "openrouter" and _models else _discovered.get(p.id, (0, list(p.models)))[1]
        out[p.id] = {"budget": budget(p, pr), "models": list(models)[:12], "configured": configured(p, pr),
                     "trains": p.trains}
    return {"providers": out, "order": [p.id for p in active_providers(pr)]}


# ── État partagé (base) ───────────────────────────────────────────────────────

_PROVIDER_FIELDS = ("requests", "calls", "failures", "cooldown", "used", "paused_until", "last_error",
                    "last_error_at", "last_model", "last_ok_at", "models", "model_list")


def _fresh(ps: dict, now: str) -> dict:
    """Compteurs du jour remis à zéro ; pauses encore en cours gardées."""
    return {"requests": 0, "calls": 0, "failures": 0, "used": {},
            "cooldown": {k: v for k, v in (ps.get("cooldown") or {}).items() if v > now},
            "paused_until": ps["paused_until"] if (ps.get("paused_until") or "") > now else None,
            **{k: ps.get(k) for k in ("last_error", "last_error_at", "last_model", "last_ok_at", "models", "model_list")}}


def _state() -> dict:
    state, _ = get_setting("llm_state")
    today, now = _now().strftime("%Y-%m-%d"), _now().isoformat()
    if "providers" not in state:
        # Ancien format (OpenRouter seul) : tout était à la racine.
        legacy = {k: state.get(k) for k in _PROVIDER_FIELDS if k in state}
        state = {"day": state.get("day"), "providers": {"openrouter": legacy} if legacy else {}}
    if state.get("day") != today:
        state = {"day": today, "providers": {pid: _fresh(ps, now) for pid, ps in state["providers"].items()}}
    for ps in state["providers"].values():
        ps.setdefault("cooldown", {})
        ps.setdefault("used", {})
    return state


def _pstate(state: dict, pid: str) -> dict:
    ps = state["providers"].setdefault(pid, {})
    for k, v in (("requests", 0), ("calls", 0), ("failures", 0), ("cooldown", {}), ("used", {})):
        ps.setdefault(k, v)
    return ps


def _totals(state: dict):
    """Totaux à la racine : lus par les anciens écrans et par le résumé du dashboard."""
    ps = state["providers"]
    for k in ("requests", "calls", "failures"):
        state[k] = sum(p.get(k, 0) for p in ps.values())
    state["models"] = sum(p.get("models") or 0 for p in ps.values())
    last = max(ps.items(), key=lambda kv: kv[1].get("last_ok_at") or "", default=(None, {}))
    if last[0] and last[1].get("last_ok_at"):
        state["last_provider"], state["last_model"], state["last_ok_at"] = last[0], last[1].get("last_model"), last[1]["last_ok_at"]
    errors = sorted(((pid, p) for pid, p in ps.items() if p.get("last_error")),
                    key=lambda kv: kv[1].get("last_error_at") or "")
    state["last_error"] = (f"{PROVIDERS[errors[-1][0]].name if errors[-1][0] in PROVIDERS else errors[-1][0]} · "
                           f"{errors[-1][1]['last_error']}") if errors else None


def _save(state: dict):
    _totals(state)
    set_setting("llm_state", state, {})


def _err(ps: dict, message: str):
    ps["failures"] = ps.get("failures", 0) + 1
    ps["last_error"], ps["last_error_at"] = message[:300], _now().isoformat()


def _cool(ps: dict, model: str, seconds: int, reason: str, provider: str = ""):
    ps["cooldown"][model] = (_now() + timedelta(seconds=seconds)).isoformat()
    _err(ps, f"{model} : {reason}")
    logger.info(f"IA : {provider} {model} mis de côté {max(1, seconds // 60)} min ({reason})")


def _tomorrow() -> str:
    return _next_reset(0)


def _next_reset(hour: int) -> str:
    """Prochaine remise à zéro des quotas du jour (à hour:05 UTC)."""
    now = _now()
    t = now.replace(hour=hour, minute=5, second=0, microsecond=0)
    if t <= now:
        t += timedelta(days=1)
    return t.isoformat()


def parse_json(text: str):
    """Extrait le premier objet ou tableau JSON d'une réponse (tolère ```json … ``` et le texte autour)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    starts = [i for i in (text.find("["), text.find("{")) if i >= 0]
    if not starts:
        raise ValueError("pas de JSON dans la réponse")
    start = min(starts)
    closing = "]" if text[start] == "[" else "}"
    end = text.rfind(closing)
    return json.loads(text[start:end + 1])


# ── Question ─────────────────────────────────────────────────────────────────

# Messages d'erreur qui signalent un quota du jour (et non une limite par minute).
DAY_QUOTA = re.compile(r"per[- _]?day|perday|daily|free-models-per-day|\brpd\b|\btpd\b|neurons", re.I)


def _error(r: httpx.Response) -> tuple[dict, str]:
    """(corps JSON, message d'erreur lisible), quel que soit le format du fournisseur."""
    try:
        body = r.json() if "json" in r.headers.get("content-type", "") else {}
    except ValueError:
        body = {}
    if isinstance(body, list):                      # Gemini renvoie parfois [{"error": …}]
        body = body[0] if body and isinstance(body[0], dict) else {}
    if not isinstance(body, dict):
        return {}, ""
    err = body.get("error")
    if isinstance(err, dict):
        msg = str(err.get("message") or "") + " " + json.dumps(err.get("metadata") or err.get("details") or {})[:400]
        return body, msg.strip() or json.dumps(err)[:300]
    if isinstance(err, str):
        return body, err
    if body.get("errors") and body.get("success") is False:          # Cloudflare
        return body, "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in body["errors"])[:400]
    return body, ""


def _retry_after(r: httpx.Response, default: int) -> int:
    try:
        return max(10, min(3600, int(float(r.headers.get("retry-after", "")) + 1)))
    except ValueError:
        return default


def _messages(p: Provider, model: str, system: str, user: str) -> list[dict]:
    # Les modèles Gemma de l'API Gemini refusent les consignes système : on les met dans la question.
    if p.id == "gemini" and "gemma" in model:
        return [{"role": "user", "content": f"{system}\n\n{user}"}]
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def ask_json(system: str, user: str, max_tokens: int = 2500, client: httpx.Client | None = None):
    """Pose la question au premier modèle gratuit disponible et renvoie le JSON de sa réponse.
    Passe au modèle suivant, puis au fournisseur suivant, en cas de limite, de panne ou de réponse illisible."""
    pr = prefs()
    providers = active_providers(pr)
    if not providers:
        if any(configured(p, pr) for p in PROVIDERS.values()):
            raise LLMUnavailable("Seuls des fournisseurs exclus (entraînement sur les données) sont configurés")
        raise LLMUnavailable("Aucune clé d'IA gratuite configurée")
    state = _state()
    c = client or httpx.Client(timeout=90)
    tried, skipped = 0, []
    now = _now().isoformat
    try:
        for p in providers:
            ps = _pstate(state, p.id)
            if (ps.get("paused_until") or "") > now():
                skipped.append(f"{p.name} en pause")
                continue
            limit = budget(p, pr)
            if ps["requests"] >= limit:
                skipped.append(f"{p.name} : budget du jour atteint ({limit})")
                continue
            key = get_key(p.key) if p.key else ""
            models = provider_models(p, c, key)
            ps["models"], ps["model_list"] = len(models), models[:12]
            url = _base(p) + "/chat/completions"
            here = 0
            for model in models:
                if tried >= MAX_TRIES or here >= PER_PROVIDER_TRIES or ps["requests"] >= limit:
                    break
                if ps["cooldown"].get(model, "") > now():
                    continue
                tried += 1
                here += 1
                ps["requests"] += 1
                try:
                    r = c.post(url, headers=_headers(p, key), json={
                        "model": model, "temperature": 0.2, "max_tokens": max_tokens,
                        "messages": _messages(p, model, system, user)})
                except httpx.HTTPError as e:
                    _cool(ps, model, 300, f"injoignable ({type(e).__name__})", p.name)
                    continue
                body, msg = _error(r)
                code = r.status_code
                if code == 429 or (isinstance(body.get("error"), dict) and body["error"].get("code") == 429):
                    if DAY_QUOTA.search(msg) or "limit: 0" in msg:
                        until = _next_reset(p.reset_hour)
                        if p.day_scope == "provider":
                            ps["paused_until"] = until
                            _err(ps, "Quota gratuit du jour atteint")
                            logger.info(f"IA : {p.name} en pause jusqu'à demain (quota du jour)")
                            break
                        ps["cooldown"][model] = until
                        _err(ps, f"{model} : quota du jour atteint")
                        continue
                    _cool(ps, model, _retry_after(r, p.rate_cooldown), "limite atteinte", p.name)
                    continue
                if code == 401:
                    ps["paused_until"] = (_now() + timedelta(hours=1)).isoformat()
                    _err(ps, "Clé refusée par le fournisseur")
                    logger.warning(f"IA : clé {p.name} refusée")
                    break
                if code == 402:
                    _cool(ps, model, 6 * 3600, "crédits requis", p.name)
                    continue
                if 400 <= code < 500:
                    _cool(ps, model, 24 * 3600 if code == 404 else 3600, f"indisponible ({code})", p.name)
                    continue
                if code >= 500 or body.get("error"):
                    _cool(ps, model, 300, f"erreur {code}", p.name)
                    continue
                try:
                    content = body["choices"][0]["message"].get("content") or ""
                    data = parse_json(content)
                except (KeyError, IndexError, ValueError, TypeError, AttributeError):
                    _cool(ps, model, 1800, "réponse illisible", p.name)
                    continue
                ps["calls"] += 1
                ps["used"][model] = ps["used"].get(model, 0) + 1
                ps["last_model"], ps["last_ok_at"] = model, _now().isoformat()
                return data
            if tried >= MAX_TRIES:
                break
        paused = [p for p in providers if (_pstate(state, p.id).get("paused_until") or "") > now()
                  or _pstate(state, p.id)["requests"] >= budget(p, pr)]
        if len(paused) == len(providers):
            raise LLMUnavailable("Quotas gratuits du jour atteints chez tous les fournisseurs")
        raise LLMUnavailable("Aucun modèle gratuit disponible pour le moment" + (f" ({', '.join(skipped)})" if skipped else ""))
    finally:
        # Pause générale (ancien format) : seulement si tous les fournisseurs sont arrêtés pour la journée.
        pauses = [_pstate(state, p.id).get("paused_until") or "" for p in providers]
        state["paused_until"] = min(pauses) if pauses and all(x > now() for x in pauses) else None
        _save(state)
        if client is None:
            c.close()

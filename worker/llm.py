"""IA gratuite via OpenRouter, avec rotation automatique entre les modèles gratuits.

- La liste des modèles gratuits est relue chez OpenRouter toutes les 6 h (liste de secours sinon).
- Quand un modèle atteint sa limite (429), plante (5xx) ou répond n'importe quoi, il est mis
  de côté un moment et on passe au suivant.
- Le quota journalier d'OpenRouter sur les modèles gratuits est commun à tous : quand il est
  atteint, on s'arrête jusqu'au lendemain au lieu d'essayer tous les modèles pour rien.
L'état (modèles écartés, appels du jour, dernière erreur) est gardé dans settings.llm_state :
le dashboard l'affiche dans Réglages.
"""
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx

from config import USER_AGENT
from database import get_key, get_setting, set_setting

logger = logging.getLogger(__name__)

API = "https://openrouter.ai/api/v1"
REFRESH = 6 * 3600
MAX_TRIES = 6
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

_models: list[str] = []
_models_at = 0.0


class LLMUnavailable(Exception):
    """Pas de clé, quota du jour atteint ou aucun modèle disponible."""


def available() -> bool:
    return bool(get_key("openrouter_api_key"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _rank(model: dict) -> tuple:
    mid = model["id"]
    pref = next((i for i, p in enumerate(PREFERRED) if p in mid), len(PREFERRED))
    reasoning = bool((model.get("reasoning") or {}).get("mandatory"))
    return (mid == "openrouter/free", reasoning, pref, -(model.get("context_length") or 0))


def free_models(client: httpx.Client | None = None) -> list[str]:
    """Modèles texte gratuits, du plus fiable au moins fiable. Le routeur « openrouter/free » en dernier."""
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


# ── État partagé (base) ───────────────────────────────────────────────────────

def _state() -> dict:
    state, _ = get_setting("llm_state")
    today = _now().strftime("%Y-%m-%d")
    if state.get("day") != today:
        state = {"day": today, "calls": 0, "failures": 0, "requests": 0, "cooldown": {
            k: v for k, v in (state.get("cooldown") or {}).items() if v > _now().isoformat()}}
    state.setdefault("cooldown", {})
    state.setdefault("used", {})
    return state


def _save(state: dict):
    set_setting("llm_state", state, {})


def _cool(state: dict, model: str, seconds: int, reason: str):
    state["cooldown"][model] = (_now() + timedelta(seconds=seconds)).isoformat()
    state["failures"] = state.get("failures", 0) + 1
    state["last_error"] = f"{model} : {reason}"[:300]
    logger.info(f"IA : {model} mis de côté {seconds // 60} min ({reason})")


def _tomorrow() -> str:
    t = _now() + timedelta(days=1)
    return t.replace(hour=0, minute=5, second=0, microsecond=0).isoformat()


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


def ask_json(system: str, user: str, max_tokens: int = 2500, client: httpx.Client | None = None):
    """Pose la question au premier modèle gratuit disponible et renvoie le JSON de sa réponse.
    Passe au modèle suivant en cas de limite, de panne ou de réponse illisible."""
    key = get_key("openrouter_api_key")
    if not key:
        raise LLMUnavailable("Clé OpenRouter manquante")
    state = _state()
    if state.get("paused_until", "") > _now().isoformat():
        raise LLMUnavailable("Quota gratuit du jour atteint")
    if state.get("requests", 0) >= DAILY_BUDGET:
        raise LLMUnavailable(f"Budget du jour atteint ({DAILY_BUDGET} requêtes)")
    c = client or httpx.Client(timeout=90)
    headers = {"Authorization": f"Bearer {key}", "HTTP-Referer": "https://fitted.fr", "X-Title": "Fitted CRM"}
    tried = 0
    try:
        for model in free_models(c):
            if state["cooldown"].get(model, "") > _now().isoformat():
                continue
            if tried >= MAX_TRIES:
                break
            tried += 1
            state["requests"] = state.get("requests", 0) + 1
            try:
                r = c.post(f"{API}/chat/completions", headers=headers, json={
                    "model": model, "temperature": 0.2, "max_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            except httpx.HTTPError as e:
                _cool(state, model, 300, f"injoignable ({type(e).__name__})")
                continue
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            err = (body.get("error") or {}) if isinstance(body, dict) else {}
            msg = str(err.get("message") or "") + " " + json.dumps(err.get("metadata") or {})[:300]
            if r.status_code == 429 or err.get("code") == 429:
                if "per-day" in msg or "per day" in msg.lower() or "free-models-per-day" in msg:
                    state["paused_until"] = _tomorrow()
                    state["last_error"] = "Quota gratuit du jour atteint chez OpenRouter"
                    raise LLMUnavailable("Quota gratuit du jour atteint")
                _cool(state, model, 600, "limite atteinte")
                continue
            if r.status_code == 401:
                state["last_error"] = "Clé OpenRouter refusée"
                raise LLMUnavailable("Clé OpenRouter refusée")
            if r.status_code == 402:
                _cool(state, model, 6 * 3600, "crédits requis")
                continue
            if 400 <= r.status_code < 500:
                _cool(state, model, 24 * 3600 if r.status_code == 404 else 3600, f"indisponible ({r.status_code})")
                continue
            if r.status_code >= 500 or err:
                _cool(state, model, 300, f"erreur {r.status_code}")
                continue
            try:
                content = body["choices"][0]["message"].get("content") or ""
                data = parse_json(content)
            except (KeyError, IndexError, ValueError, TypeError):
                _cool(state, model, 1800, "réponse illisible")
                continue
            state["calls"] = state.get("calls", 0) + 1
            state["used"][model] = state["used"].get(model, 0) + 1
            state["last_model"], state["last_ok_at"] = model, _now().isoformat()
            return data
        raise LLMUnavailable("Aucun modèle gratuit disponible pour le moment")
    finally:
        state["models"] = len(free_models(c))
        _save(state)

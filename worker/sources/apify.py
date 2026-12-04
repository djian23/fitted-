"""Client Apify (TikTok) et maîtrise du coût.

Acteurs utilisés (schémas d'entrée et de sortie lus sur l'API publique d'Apify, builds 0.0.668 et 0.0.538) :
- clockworks~tiktok-scraper : vidéos d'un hashtag ou d'une recherche, chacune avec son auteur (authorMeta : name,
  fans, video, signature, bioLink, privateAccount…) ;
- clockworks~tiktok-profile-scraper : dernières vidéos de profils donnés (playCount, diggCount, commentCount,
  shareCount, createTimeISO, textLanguage, locationCreated, isPinned) avec l'auteur complet (dont region).

Appel : POST /v2/acts/{acteur}/run-sync-get-dataset-items (le run attend au plus 300 s et renvoie les résultats).
Chaque appel est borné deux fois : maxItems (résultats facturés au plus) et maxTotalChargeUsd (coût total au plus).
Les deux acteurs sont facturés à l'événement (« pay per event ») : un prix par résultat, plus un petit forfait de
démarrage. Le coût est estimé ici au tarif le plus cher (offre gratuite d'Apify) et additionné par jour dans
apify_usage : au-delà du plafond journalier (Réglages → Outils de recherche), plus aucun appel ne part.
"""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from database import execute, fetchone, get_setting

logger = logging.getLogger(__name__)

BASE_URL = "https://api.apify.com/v2"
SEARCH_ACTOR = "clockworks~tiktok-scraper"
PROFILE_ACTOR = "clockworks~tiktok-profile-scraper"

# Tarifs en dollars (pricingInfos, offre « FREE », la plus chère ; relevés le 4 décembre 2026)
PRICES = {
    SEARCH_ACTOR: {"start": 0.001, "result": 0.0037, "country": 0.0013},   # country : « Scrape as in country » (FR)
    PROFILE_ACTOR: {"start": 0.0, "result": 0.003, "country": 0.0},
}
MIN_CHARGE_USD = {SEARCH_ACTOR: 0.5}        # minimalMaxTotalChargeUsd de l'acteur : en dessous, Apify refuse le run
DEFAULT_DAILY_BUDGET_USD = 5.0              # plafond journalier par défaut (modifiable dans Réglages)
PARIS = ZoneInfo("Europe/Paris")


class ApifyError(RuntimeError):
    pass


class BudgetError(ApifyError):
    """Plafond journalier atteint : la recherche s'arrête proprement, rien n'est facturé."""


def price_per_item(actor: str, country: bool = False) -> float:
    p = PRICES[actor]
    return p["result"] + (p["country"] if country else 0.0)


def estimate(actor: str, items: int, country: bool = False) -> float:
    return round(PRICES[actor]["start"] + max(0, items) * price_per_item(actor, country), 4)


# ── Plafond journalier ────────────────────────────────────────────────────────

def _today():
    return datetime.now(PARIS).date()


def daily_budget() -> float:
    cfg, _ = get_setting("tiktok")
    try:
        v = float(cfg.get("daily_budget_usd", DEFAULT_DAILY_BUDGET_USD))
    except (TypeError, ValueError):
        v = DEFAULT_DAILY_BUDGET_USD
    return max(0.0, v)


def spent_today() -> float:
    row = fetchone("SELECT COALESCE(SUM(cost_usd), 0) AS c FROM apify_usage WHERE day = %s", [_today()])
    return float(row["c"]) if row else 0.0


def remaining_today() -> float:
    return max(0.0, round(daily_budget() - spent_today(), 4))


def record_usage(actor: str, results: int, cost: float) -> None:
    execute("INSERT INTO apify_usage (day, actor, runs, results, cost_usd) VALUES (%s, %s, 1, %s, %s) "
            "ON CONFLICT (day, actor) DO UPDATE SET runs = apify_usage.runs + 1, "
            "results = apify_usage.results + EXCLUDED.results, cost_usd = apify_usage.cost_usd + EXCLUDED.cost_usd",
            [_today(), actor, results, round(cost, 4)])


# ── Client ────────────────────────────────────────────────────────────────────

class Apify:
    def __init__(self, token: str, client: httpx.Client | None = None, timeout: int = 280):
        if not token:
            raise ApifyError("Jeton Apify manquant (Réglages → Outils de recherche)")
        self.client = client or httpx.Client(base_url=BASE_URL, timeout=timeout + 40)
        self.headers = {"Authorization": f"Bearer {token}", "accept": "application/json"}
        self.timeout = timeout
        self.runs = 0
        self.items = 0           # résultats reçus (facturés)
        self.cost = 0.0          # coût estimé de cette recherche, en dollars

    def run(self, actor: str, payload: dict, max_items: int, budget_usd: float, country: bool = False) -> list[dict]:
        """Lance l'acteur et renvoie ses résultats. max_items et budget_usd bornent ce que ce run peut coûter ;
        le plafond du jour est vérifié avant l'appel."""
        left = remaining_today()
        budget = round(min(budget_usd, left), 4)
        floor = MIN_CHARGE_USD.get(actor, 0.0)
        if budget <= 0.01 or budget < floor:
            raise BudgetError(f"Plafond TikTok du jour atteint ({daily_budget():.2f} $) : la recherche reprendra demain, "
                              "ou augmente le plafond dans Réglages → Outils de recherche")
        per_item = price_per_item(actor, country)
        max_items = max(1, min(int(max_items), int((budget - PRICES[actor]["start"]) / per_item)))
        params = {"maxItems": max_items, "maxTotalChargeUsd": f"{budget:.2f}", "timeout": self.timeout, "clean": 1}
        self.runs += 1
        try:
            resp = self.client.post(f"/acts/{actor}/run-sync-get-dataset-items", params=params, json=payload,
                                    headers=self.headers)
        except httpx.HTTPError as e:
            raise ApifyError(f"Apify injoignable : {e}") from e
        if resp.status_code in (401, 403):
            raise ApifyError("Jeton Apify refusé : vérifie-le dans Réglages → Outils de recherche")
        if resp.status_code == 402:
            raise ApifyError("Crédit Apify épuisé : recharge le compte sur console.apify.com")
        if resp.status_code == 408:
            raise ApifyError("Apify a mis trop de temps à répondre : relance la recherche")
        if resp.status_code not in (200, 201):
            try:
                detail = (resp.json().get("error") or {}).get("message") or ""
            except ValueError:
                detail = ""
            logger.warning(f"Apify {actor} → {resp.status_code} {detail[:200]}")
            raise ApifyError(f"Apify a refusé la demande ({resp.status_code}){' : ' + detail[:160] if detail else ''}")
        try:
            data = resp.json()
        except ValueError as e:
            raise ApifyError("Réponse d'Apify illisible") from e
        items = [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
        billed = min(len(items), max_items)
        cost = estimate(actor, billed, country)
        self.items += billed
        self.cost = round(self.cost + cost, 4)
        record_usage(actor, billed, cost)
        return items

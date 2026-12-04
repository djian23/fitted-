"""Client HikerAPI (Instagram). Routes vérifiées sur l'OpenAPI 1.8.4 :
/g2/hashtag/medias, /v2/fbsearch/accounts, /v2/user/by/username, /g2/user/medias, /gql/user/about.
"""
import logging
import time

import httpx

logger = logging.getLogger(__name__)
BASE_URL = "https://api.hikerapi.com"


class HikerError(RuntimeError):
    pass


class Hiker:
    def __init__(self, api_key: str, client: httpx.Client | None = None, pause: float = 0.3):
        if not api_key:
            raise HikerError("Clé HikerAPI manquante (Réglages → Intégrations)")
        self.client = client or httpx.Client(base_url=BASE_URL, timeout=30)
        self.headers = {"x-access-key": api_key, "accept": "application/json"}
        self.pause = pause
        self.requests = 0

    def _get(self, path: str, **params):
        params = {k: v for k, v in params.items() if v is not None}
        for attempt in range(3):
            self.requests += 1
            try:
                resp = self.client.get(path, params=params, headers=self.headers)
            except httpx.HTTPError as e:
                if attempt == 2:
                    raise HikerError(f"HikerAPI injoignable : {e}") from e
                time.sleep(2 * (attempt + 1))
                continue
            if resp.status_code == 200:
                if self.pause:
                    time.sleep(self.pause)
                return resp.json()
            if resp.status_code == 404:
                return None
            if resp.status_code in (401, 403):
                raise HikerError("Clé HikerAPI refusée (vérifie-la dans Réglages → Intégrations)")
            if resp.status_code == 402:
                raise HikerError("Crédit HikerAPI épuisé : recharge le compte sur hikerapi.com")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            logger.warning(f"HikerAPI {path} → {resp.status_code}")
            return None
        return None

    def hashtag_medias(self, name: str, page_id: str | None = None) -> tuple[list, str | None]:
        data = self._get("/g2/hashtag/medias", name=name, page_id=page_id) or {}
        return (data.get("response") or {}).get("items") or [], data.get("next_page_id")

    def search_accounts(self, query: str, page_token: str | None = None) -> tuple[list, str | None]:
        data = self._get("/v2/fbsearch/accounts", query=query, page_token=page_token) or {}
        return data.get("users") or [], data.get("page_token")

    def user(self, username: str) -> dict | None:
        data = self._get("/v2/user/by/username", username=username)
        if not data:
            return None
        return data.get("user") or data

    def medias(self, user_id: str) -> list:
        data = self._get("/g2/user/medias", user_id=str(user_id)) or {}
        return (data.get("response") or {}).get("items") or []

    def country(self, user_id: str) -> str | None:
        data = self._get("/gql/user/about", id=str(user_id)) or {}
        return (data.get("country") or "").strip() or None

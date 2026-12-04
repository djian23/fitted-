import json
import re
import unicodedata
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from db import execute, fetchall, fetchone, is_demo

router = APIRouter()
SOURCES = {"instagram", "google_maps", "meta_ads", "registre", "linkedin"}
CREATOR_SOURCES = ("instagram", "tiktok")         # créateurs : Instagram (HikerAPI) et/ou TikTok (Apify)
HEADCOUNTS = {"1-10", "11-50", "51-200", "201-500", "501-1000"}     # source LinkedIn : tranches d'effectif


class SearchOptions(BaseModel):
    effectif: list[str] = Field(default_factory=list, max_length=5)
    decideurs: bool = False                     # source LinkedIn : chercher aussi les décideurs des marques trouvées
    pays: Optional[Literal["FR", "all"]] = None  # source TikTok : France seulement (par défaut) ou tous pays
    actif_jours: Optional[int] = Field(None, ge=7, le=365)   # source TikTok : dernière vidéo il y a moins de N jours


class SearchCreate(BaseModel):
    target: Literal["brand", "creator"]
    domaine: str = Field(min_length=2, max_length=40)
    keywords: list[str] = Field(default_factory=list, max_length=8)
    ville: Optional[str] = Field(None, max_length=60)
    sources: list[str] = Field(default_factory=list)
    followers_min: Optional[int] = Field(None, ge=0, le=50_000_000)
    followers_max: Optional[int] = Field(None, ge=0, le=50_000_000)
    max_results: int = Field(30, ge=5, le=200)
    recurrente: bool = False
    options: Optional[SearchOptions] = None


class SearchUpdate(BaseModel):
    recurrente: bool


def apify_ready() -> bool:
    """Jeton Apify enregistré dans Réglages (ou connu du robot par sa variable d'environnement)."""
    from db import get_setting
    _, keys = get_setting("integrations")
    worker, _ = get_setting("worker_status")
    return bool(keys.get("apify_api_token") or (worker.get("keys") or {}).get("apify_api_token"))


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())[:40]


@router.get("")
def list_searches():
    return {"data": fetchall("SELECT * FROM searches ORDER BY created_at DESC LIMIT 100")}


@router.post("", status_code=201)
def create_search(body: SearchCreate):
    domaine = slugify(body.domaine)
    if len(domaine) < 2:
        raise HTTPException(400, "Domaine invalide")
    keywords = [k.strip()[:40] for k in body.keywords if k.strip()]
    if body.target == "creator":
        fmin, fmax = body.followers_min or 5_000, body.followers_max or 100_000
        if fmin >= fmax:
            raise HTTPException(400, "La tranche d'abonnés est invalide")
        sources = [s for s in CREATOR_SOURCES if s in body.sources] or ["instagram"]
    else:
        fmin = fmax = None
        sources = [s for s in body.sources if s in SOURCES] or ["registre"]
    options = {}
    if body.options and "linkedin" in sources:
        options = {"effectif": [h for h in body.options.effectif if h in HEADCOUNTS], "decideurs": body.options.decideurs}
    if body.target == "creator" and "tiktok" in sources:
        o = body.options or SearchOptions()
        options = {"pays": o.pays or "FR", "actif_jours": o.actif_jours or 60}
        if not is_demo() and not apify_ready():
            raise HTTPException(400, "Source TikTok : ajoute d'abord ton jeton Apify (Réglages → Outils de recherche)")
    if "linkedin" in sources:
        from routers.unipile import linkedin_ready
        if not is_demo() and not linkedin_ready():
            raise HTTPException(400, "Source LinkedIn : connecte d'abord Unipile et un compte LinkedIn (Réglages → Messageries)")
    return execute(
        "INSERT INTO searches (target, domaine, keywords, ville, sources, followers_min, followers_max, max_results, recurrente, "
        "options) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        [body.target, domaine, keywords, (body.ville or "").strip() or None, sources, fmin, fmax,
         body.max_results, body.recurrente, json.dumps(options)])


@router.post("/{search_id}/rerun", status_code=202)
def rerun(search_id: UUID):
    row = fetchone("SELECT status FROM searches WHERE id = %s", [str(search_id)])
    if not row:
        raise HTTPException(404, "Recherche introuvable")
    if row["status"] in ("pending", "running"):
        raise HTTPException(409, "Cette recherche est déjà en cours")
    return execute("UPDATE searches SET status = 'pending', error = NULL WHERE id = %s RETURNING *", [str(search_id)])


@router.patch("/{search_id}")
def update(search_id: UUID, body: SearchUpdate):
    row = execute("UPDATE searches SET recurrente = %s WHERE id = %s RETURNING *", [body.recurrente, str(search_id)])
    if not row:
        raise HTTPException(404, "Recherche introuvable")
    return row


@router.delete("/{search_id}", status_code=204)
def delete(search_id: UUID):
    execute("DELETE FROM searches WHERE id = %s AND status <> 'running'", [str(search_id)])

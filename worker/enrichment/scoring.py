"""
Score les marques et créateurs via un modèle OpenRouter gratuit.
Score /5 basé sur les signaux disponibles.
"""
import json
import logging
from openai import OpenAI
from config import OPENROUTER_API_KEY
from database import get_db

logger = logging.getLogger(__name__)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={"HTTP-Referer": "https://fitted.fr"},
)

FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

BRAND_SCORING_PROMPT = """Tu es un expert en marketing d'influence. Score cette marque de 0 à 5 pour sa propension à payer des créateurs.

Données :
{data}

Critères :
- +1 si secteur mode/beauté/food/lifestyle/sport
- +1 si a_pub_meta = true (budget pub existant)
- +1 si est_ecommerce = true (vente en ligne)
- +1 si dirigeant identifié avec email
- +1 si société < 3 ans (startup = ouverte à l'influence)

Réponds UNIQUEMENT avec un JSON : {{"score": N, "niche": "mot-clé niche", "raison": "1 phrase max"}}"""

CREATOR_SCORING_PROMPT = """Tu es un expert en marketing d'influence. Score ce créateur de 0 à 5 pour son attractivité pour des marques françaises.

Données :
{data}

Critères :
- +1 si engagement_rate > 2%
- +1 si partenariats_count > 0 (déjà collaboré avec des marques)
- +1 si email disponible (joignable facilement)
- +1 si ville en France (audience locale)
- +1 si avg_views > 5000 OU followers > 30000

Réponds UNIQUEMENT avec un JSON : {{"score": N, "niche": "mot-clé niche", "raison": "1 phrase max"}}"""

def score_with_llm(prompt: str) -> dict:
    try:
        resp = client.chat.completions.create(
            model=FREE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=100,
            temperature=0,
        )
        text = resp.choices[0].message.content.strip()
        return json.loads(text)
    except Exception as e:
        logger.debug(f"scoring LLM error: {e}")
        return {}

def score_brands(limit: int = 100):
    db = get_db()
    result = (
        db.table("brands")
        .select("*")
        .eq("score", 0)
        .not_.eq("status", "signed")
        .limit(limit)
        .execute()
    )
    brands = result.data or []
    updated = 0
    for brand in brands:
        data = {
            "secteur": brand.get("secteur"),
            "a_pub_meta": brand.get("a_pub_meta"),
            "est_ecommerce": brand.get("est_ecommerce"),
            "email_decideur": bool(brand.get("email_decideur")),
            "date_creation": brand.get("date_creation"),
        }
        result_llm = score_with_llm(BRAND_SCORING_PROMPT.format(data=json.dumps(data, ensure_ascii=False)))
        if result_llm.get("score") is not None:
            update = {"score": result_llm["score"]}
            if result_llm.get("niche"):
                update["secteur"] = result_llm["niche"]
            if result_llm["score"] >= 2:
                update["status"] = "qualified"
            db.table("brands").update(update).eq("id", brand["id"]).execute()
            updated += 1
    logger.info(f"Scoring marques: {updated} mises à jour")
    return updated

def score_creators(limit: int = 100):
    db = get_db()
    result = (
        db.table("creators")
        .select("*")
        .eq("score", 0)
        .limit(limit)
        .execute()
    )
    creators = result.data or []
    updated = 0
    for creator in creators:
        data = {
            "followers": creator.get("followers"),
            "engagement_rate": creator.get("engagement_rate"),
            "partenariats_count": creator.get("partenariats_count"),
            "email": bool(creator.get("email")),
            "avg_views": creator.get("avg_views"),
            "pays": creator.get("pays"),
        }
        result_llm = score_with_llm(CREATOR_SCORING_PROMPT.format(data=json.dumps(data, ensure_ascii=False)))
        if result_llm.get("score") is not None:
            update = {"score": result_llm["score"]}
            if result_llm.get("niche"):
                update["niche"] = result_llm["niche"]
            if result_llm["score"] >= 3:
                update["status"] = "qualified"
            db.table("creators").update(update).eq("id", creator["id"]).execute()
            updated += 1
    logger.info(f"Scoring créateurs: {updated} mis à jour")
    return updated

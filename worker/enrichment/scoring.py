import json
import logging
from openai import OpenAI
from config import OPENROUTER_API_KEY
from database import get_brands_unscored, get_creators_unscored, update_brand, update_creator

logger = logging.getLogger(__name__)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={"HTTP-Referer": "https://fitted.fr"},
)
FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

BRAND_PROMPT = """Score cette marque de 0 à 5 (propension à payer des créateurs).
Données : {data}
Critères : +1 secteur mode/beauté/food/lifestyle, +1 a_pub_meta, +1 est_ecommerce, +1 email dirigeant connu, +1 société < 3 ans.
JSON uniquement : {{"score": N, "niche": "mot-clé", "raison": "1 phrase"}}"""

CREATOR_PROMPT = """Score ce créateur de 0 à 5 (attractivité pour des marques).
Données : {data}
Critères : +1 engagement > 2%, +1 partenariats > 0, +1 email dispo, +1 pays FR, +1 avg_views > 5000.
JSON uniquement : {{"score": N, "niche": "mot-clé", "raison": "1 phrase"}}"""

def score_llm(prompt: str) -> dict:
    try:
        resp = client.chat.completions.create(
            model=FREE_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=100,
            temperature=0,
        )
        return json.loads(resp.choices[0].message.content.strip())
    except Exception as e:
        logger.debug(f"LLM scoring: {e}")
        return {}

def score_brands(limit: int = 100):
    brands, updated = get_brands_unscored(limit), 0
    for b in brands:
        data = {
            "secteur": b.get("secteur"), "a_pub_meta": b.get("a_pub_meta"),
            "est_ecommerce": b.get("est_ecommerce"),
            "email_decideur": bool(b.get("email_decideur")),
            "date_creation": str(b.get("date_creation") or ""),
        }
        r = score_llm(BRAND_PROMPT.format(data=json.dumps(data, ensure_ascii=False)))
        if r.get("score") is not None:
            patch = {"score": r["score"]}
            if r.get("niche"):
                patch["secteur"] = r["niche"]
            if r["score"] >= 2:
                patch["status"] = "qualified"
            update_brand(b["id"], patch)
            updated += 1
    logger.info(f"Scoring marques: {updated}")
    return updated

def score_creators(limit: int = 100):
    creators, updated = get_creators_unscored(limit), 0
    for c in creators:
        data = {
            "followers": c.get("followers"), "engagement_rate": c.get("engagement_rate"),
            "partenariats_count": c.get("partenariats_count"),
            "email": bool(c.get("email")), "avg_views": c.get("avg_views"), "pays": c.get("pays"),
        }
        r = score_llm(CREATOR_PROMPT.format(data=json.dumps(data, ensure_ascii=False)))
        if r.get("score") is not None:
            patch = {"score": r["score"]}
            if r.get("niche"):
                patch["niche"] = r["niche"]
            if r["score"] >= 3:
                patch["status"] = "qualified"
            update_creator(c["id"], patch)
            updated += 1
    logger.info(f"Scoring créateurs: {updated}")
    return updated

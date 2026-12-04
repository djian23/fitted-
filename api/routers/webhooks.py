import os
import base64
from fastapi import APIRouter, Request, HTTPException

router = APIRouter()

@router.post("/gmail")
async def gmail_webhook(request: Request):
    body = await request.json()
    message = body.get("message", {})
    data = message.get("data", "")
    if data:
        base64.b64decode(data).decode("utf-8")
    return {"ok": True}

@router.post("/trigger/{job_name}")
async def trigger_job(job_name: str, request: Request):
    secret = request.headers.get("x-secret")
    if secret != os.environ.get("API_SECRET_KEY"):
        raise HTTPException(403, "Unauthorized")
    valid = ["scrape_brands", "scrape_creators", "send_sequences", "poll_replies", "score_all"]
    if job_name not in valid:
        raise HTTPException(400, f"Unknown job: {job_name}")
    return {"triggered": job_name, "note": "Le worker exécute ce job au prochain cycle planifié"}

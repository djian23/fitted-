import os
import base64
from fastapi import APIRouter, Request, HTTPException
from supabase import create_client

router = APIRouter()

def get_db():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

@router.post("/gmail")
async def gmail_webhook(request: Request):
    """Reçoit les notifications Gmail Pub/Sub et enregistre les réponses."""
    body = await request.json()
    message = body.get("message", {})
    data = message.get("data", "")

    if not data:
        return {"ok": True}

    decoded = base64.b64decode(data).decode("utf-8")
    # La notification Pub/Sub indique juste qu'il y a un nouveau message
    # Le worker poll_replies s'occupe de récupérer le contenu réel via Gmail API
    return {"ok": True, "received": decoded[:50]}

@router.post("/trigger/{job_name}")
async def trigger_job(job_name: str, request: Request):
    """Déclenche manuellement un job du worker via l'API."""
    secret = request.headers.get("x-secret")
    if secret != os.environ.get("API_SECRET_KEY"):
        raise HTTPException(403, "Unauthorized")

    valid_jobs = ["scrape_brands", "scrape_creators", "send_sequences", "poll_replies"]
    if job_name not in valid_jobs:
        raise HTTPException(400, f"Unknown job: {job_name}")

    # Enregistre la demande dans Supabase — le worker poll et exécute
    db = get_db()
    db.table("job_requests").upsert({"job": job_name, "requested_at": "now()"}).execute()
    return {"triggered": job_name}

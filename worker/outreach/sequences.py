"""
Gère les séquences d'outreach multi-étapes.
Étape 1 : message initial
Étape 2 : relance J+3 si pas de réponse
"""
import logging
from datetime import datetime, timezone, timedelta
from database import get_db, get_pending_sequences
from outreach.email_sender import send_brand_email
from outreach.instagram_dm import send_dm

logger = logging.getLogger(__name__)

def process_sequences():
    """Traite toutes les séquences dont le next_send_at est passé."""
    pending = get_pending_sequences()
    db = get_db()
    sent = 0

    for ps in pending:
        seq    = ps.get("sequences") or {}
        brand  = ps.get("brands")
        creator = ps.get("creators")
        steps  = seq.get("steps", [])
        step_idx = ps.get("current_step", 0)

        if step_idx >= len(steps):
            db.table("prospect_sequences").update({"status": "completed"}).eq("id", ps["id"]).execute()
            continue

        step = steps[step_idx]
        canal = seq.get("canal", "email")
        success = False

        if canal == "email" and brand:
            success = send_brand_email(
                brand,
                step.get("body", ""),
                sequence_id=ps["sequence_id"],
                step=step_idx + 1,
            )
        elif canal == "instagram_dm" and creator:
            success = send_dm(
                creator,
                sequence_id=ps["sequence_id"],
                step=step_idx + 1,
            )

        if success:
            sent += 1
            next_step = step_idx + 1
            if next_step < len(steps):
                delay_days = steps[next_step].get("delay_days", 3)
                next_send = datetime.now(timezone.utc) + timedelta(days=delay_days)
                db.table("prospect_sequences").update({
                    "current_step": next_step,
                    "next_send_at": next_send.isoformat(),
                }).eq("id", ps["id"]).execute()
            else:
                db.table("prospect_sequences").update({"status": "completed"}).eq("id", ps["id"]).execute()

    logger.info(f"Séquences: {sent} messages envoyés")
    return sent

def enqueue_brands_for_sequence(sequence_id: str, limit: int = 20):
    """Ajoute les marques qualifiées dans la séquence donnée."""
    db = get_db()
    seq = db.table("sequences").select("*").eq("id", sequence_id).single().execute()
    if not seq.data:
        raise ValueError(f"Séquence {sequence_id} introuvable")

    brands = db.table("brands").select("id").eq("status", "qualified").gte("score", 2).limit(limit).execute()
    now = datetime.now(timezone.utc)
    rows = []
    for brand in (brands.data or []):
        rows.append({
            "sequence_id": sequence_id,
            "brand_id": brand["id"],
            "current_step": 0,
            "status": "active",
            "next_send_at": now.isoformat(),
        })
    if rows:
        db.table("prospect_sequences").insert(rows).execute()
    logger.info(f"Enqueued {len(rows)} marques dans la séquence {sequence_id}")
    return len(rows)

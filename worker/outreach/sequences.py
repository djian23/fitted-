import logging
from datetime import datetime, timezone, timedelta
from database import (
    fetchone, fetchall, execute,
    get_pending_sequences, update_prospect_sequence,
)
from outreach.email_sender import send_brand_email
from outreach.instagram_dm import send_dm

logger = logging.getLogger(__name__)

def process_sequences():
    pending, sent = get_pending_sequences(), 0
    for ps in pending:
        seq     = ps.get("sequences") or {}
        brand   = ps.get("brands")
        creator = ps.get("creators")
        steps   = seq.get("steps", [])
        idx     = ps.get("current_step", 0)

        if idx >= len(steps):
            update_prospect_sequence(ps["id"], {"status": "completed"})
            continue

        step    = steps[idx]
        canal   = seq.get("canal", "email")
        success = False

        if canal == "email" and brand:
            success = send_brand_email(brand, step.get("body", ""), ps["sequence_id"], idx + 1)
        elif canal == "instagram_dm" and creator:
            success = send_dm(creator, ps["sequence_id"], idx + 1)

        if success:
            sent += 1
            next_idx = idx + 1
            if next_idx < len(steps):
                delay = steps[next_idx].get("delay_days", 3)
                next_send = (datetime.now(timezone.utc) + timedelta(days=delay)).isoformat()
                update_prospect_sequence(ps["id"], {"current_step": next_idx, "next_send_at": next_send})
            else:
                update_prospect_sequence(ps["id"], {"status": "completed"})

    logger.info(f"Séquences: {sent} messages envoyés")
    return sent

def enqueue_brands_for_sequence(sequence_id: str, limit: int = 20):
    seq = fetchone("SELECT id FROM sequences WHERE id = %s", [sequence_id])
    if not seq:
        raise ValueError(f"Séquence {sequence_id} introuvable")
    brands = fetchall(
        "SELECT id FROM brands WHERE status = 'qualified' AND score >= 2 LIMIT %s", [limit]
    )
    now = datetime.now(timezone.utc).isoformat()
    for b in brands:
        execute(
            "INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status, next_send_at) "
            "VALUES (%s, %s, 0, 'active', %s)",
            [sequence_id, b["id"], now],
        )
    logger.info(f"Enqueued {len(brands)} marques → séquence {sequence_id}")
    return len(brands)

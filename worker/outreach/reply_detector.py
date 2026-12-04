"""
Détecte les réponses aux emails via Gmail API (polling toutes les 15 min).
Met à jour le statut des prospects et enregistre les messages entrants.
"""
import logging
from datetime import datetime, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from config import GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN
from database import get_db, save_message

logger = logging.getLogger(__name__)

def get_gmail_service():
    creds = Credentials(
        token=None,
        refresh_token=GMAIL_REFRESH_TOKEN,
        client_id=GMAIL_CLIENT_ID,
        client_secret=GMAIL_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)

def get_message_text(service, msg_id: str) -> str:
    msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
    payload = msg.get("payload", {})
    parts = payload.get("parts", [payload])
    for part in parts:
        if part.get("mimeType") == "text/plain":
            import base64
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    return ""

def poll_replies():
    if not all([GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN]):
        logger.debug("Gmail API non configurée, skip poll_replies")
        return 0

    db = get_db()
    try:
        service = get_gmail_service()

        # Cherche les emails reçus non lus dans les 24h
        results = service.users().messages().list(
            userId="me",
            q="is:unread in:inbox newer_than:1d",
            maxResults=50,
        ).execute()

        messages = results.get("messages", [])
        new_replies = 0

        for msg_meta in messages:
            msg = service.users().messages().get(
                userId="me", id=msg_meta["id"], format="metadata",
                metadataHeaders=["From", "Subject", "In-Reply-To", "Message-ID"]
            ).execute()

            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            in_reply_to = headers.get("In-Reply-To", "")
            from_addr   = headers.get("From", "")
            subject     = headers.get("Subject", "")

            # Vérifie si c'est une réponse à un de nos envois
            sent_msg = db.table("messages").select("*").eq("external_id", in_reply_to).execute()
            if not sent_msg.data:
                continue

            original = sent_msg.data[0]
            text = get_message_text(service, msg_meta["id"])
            now  = datetime.now(timezone.utc).isoformat()

            # Enregistre la réponse
            save_message({
                "type": "email",
                "direction": "inbound",
                "brand_id": original.get("brand_id"),
                "creator_id": original.get("creator_id"),
                "subject": subject,
                "body": text[:2000],
                "external_id": headers.get("Message-ID"),
                "sent_at": now,
                "replied_at": now,
            })

            # Met à jour le statut du prospect
            if original.get("brand_id"):
                db.table("brands").update({
                    "status": "replied",
                }).eq("id", original["brand_id"]).execute()
                db.table("prospect_sequences").update({
                    "status": "replied",
                }).eq("brand_id", original["brand_id"]).eq("status", "active").execute()
            elif original.get("creator_id"):
                db.table("creators").update({
                    "status": "replied",
                }).eq("id", original["creator_id"]).execute()

            # Marque l'email comme lu
            service.users().messages().modify(
                userId="me", id=msg_meta["id"],
                body={"removeLabelIds": ["UNREAD"]}
            ).execute()

            new_replies += 1

        logger.info(f"poll_replies: {new_replies} nouvelles réponses")
        return new_replies

    except Exception as e:
        logger.error(f"poll_replies error: {e}")
        return 0

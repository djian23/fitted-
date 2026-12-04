import base64
import logging
from datetime import datetime, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from config import GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN
from database import get_message_by_external_id, save_message, update_brand, update_creator, update_prospect_sequence, fetchall

logger = logging.getLogger(__name__)

def get_gmail_service():
    creds = Credentials(
        token=None, refresh_token=GMAIL_REFRESH_TOKEN,
        client_id=GMAIL_CLIENT_ID, client_secret=GMAIL_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)

def get_text(service, msg_id: str) -> str:
    msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
    for part in (msg.get("payload", {}).get("parts") or [msg.get("payload", {})]):
        if part.get("mimeType") == "text/plain":
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    return ""

def poll_replies():
    if not all([GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REFRESH_TOKEN]):
        return 0
    try:
        service  = get_gmail_service()
        results  = service.users().messages().list(
            userId="me", q="is:unread in:inbox newer_than:1d", maxResults=50,
        ).execute()
        new = 0
        for meta in results.get("messages", []):
            msg = service.users().messages().get(
                userId="me", id=meta["id"], format="metadata",
                metadataHeaders=["From", "Subject", "In-Reply-To", "Message-ID"],
            ).execute()
            headers     = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            in_reply_to = headers.get("In-Reply-To", "")
            original    = get_message_by_external_id(in_reply_to)
            if not original:
                continue
            text = get_text(service, meta["id"])
            now  = datetime.now(timezone.utc).isoformat()
            save_message({
                "type": "email", "direction": "inbound",
                "brand_id": original.get("brand_id"), "creator_id": original.get("creator_id"),
                "subject": headers.get("Subject", ""), "body": text[:2000],
                "external_id": headers.get("Message-ID"), "sent_at": now,
            })
            if original.get("brand_id"):
                update_brand(original["brand_id"], {"status": "replied"})
                rows = fetchall(
                    "SELECT id FROM prospect_sequences WHERE brand_id = %s AND status = 'active'",
                    [original["brand_id"]],
                )
                for r in rows:
                    update_prospect_sequence(r["id"], {"status": "replied"})
            elif original.get("creator_id"):
                update_creator(original["creator_id"], {"status": "replied"})
            service.users().messages().modify(
                userId="me", id=meta["id"], body={"removeLabelIds": ["UNREAD"]}
            ).execute()
            new += 1
        logger.info(f"poll_replies: {new} nouvelles réponses")
        return new
    except Exception as e:
        logger.error(f"poll_replies: {e}")
        return 0

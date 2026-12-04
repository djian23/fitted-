"""
Envoi de DMs Instagram aux créateurs via instagrapi.
Limite : ~20-30 DMs/jour par compte secondaire.
"""
import time
import logging
from config import INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD, MAX_DMS_PER_DAY
from database import save_message, get_db

logger = logging.getLogger(__name__)

_client = None
_dms_sent_today = 0

def get_client():
    global _client
    if _client is not None:
        return _client
    if not INSTAGRAM_USERNAME or not INSTAGRAM_PASSWORD:
        raise RuntimeError("Credentials Instagram non configurés")
    from instagrapi import Client
    cl = Client()
    cl.login(INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD)
    _client = cl
    return cl

def build_dm(creator: dict) -> str:
    prenom = (creator.get("nom") or "").split()[0] if creator.get("nom") else ""
    niche  = creator.get("niche") or "ton univers"
    return (
        f"Salut {prenom} 👋\n\n"
        f"J'ai vu ton contenu sur {niche} — vraiment top !\n\n"
        f"Je suis chez Fitted, on connecte des créateurs comme toi avec des marques françaises "
        f"qui cherchent à travailler avec des profils authentiques.\n\n"
        f"Tu serais ouvert·e à en discuter ? 🙂"
    )

def send_dm(creator: dict, sequence_id: str = None, step: int = 1) -> bool:
    global _dms_sent_today
    if _dms_sent_today >= MAX_DMS_PER_DAY:
        logger.warning("Limite DMs journalière atteinte")
        return False

    pk = creator.get("instagram_pk")
    if not pk:
        return False

    text = build_dm(creator)
    try:
        cl = get_client()
        thread = cl.direct_send(text, user_ids=[int(pk)])
        _dms_sent_today += 1

        from datetime import datetime, timezone
        save_message({
            "type": "instagram_dm",
            "direction": "outbound",
            "creator_id": creator["id"],
            "sequence_id": sequence_id,
            "step": step,
            "body": text,
            "external_id": str(thread.id) if thread else None,
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })

        get_db().table("creators").update({"status": "contacted"}).eq("id", creator["id"]).execute()
        time.sleep(60)  # Pause entre chaque DM
        return True

    except Exception as e:
        logger.error(f"DM Instagram error creator={creator.get('instagram_handle')}: {e}")
        return False

def reset_daily_counter():
    global _dms_sent_today
    _dms_sent_today = 0

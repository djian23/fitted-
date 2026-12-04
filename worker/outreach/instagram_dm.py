"""Envoi de DMs Instagram via instagrapi (compte secondaire conseillé).
La session est conservée en base pour ne pas se reconnecter à chaque redémarrage."""
import logging
import random
import time

from database import get_key, get_setting, set_setting

logger = logging.getLogger(__name__)
_client = None


def get_client():
    global _client
    if _client is not None:
        return _client
    username, password = get_key("instagram_username"), get_key("instagram_password")
    if not username or not password:
        raise RuntimeError("compte Instagram non configuré (Réglages → Intégrations)")
    from instagrapi import Client
    cl = Client()
    cl.delay_range = [2, 5]
    _, saved = get_setting("instagram_session")
    if saved.get("username") == username and saved.get("settings"):
        cl.set_settings(saved["settings"])
    cl.login(username, password)
    set_setting("instagram_session", {}, {"username": username, "settings": cl.get_settings()})
    _client = cl
    return cl


def send_dm(instagram_pk: str, text: str) -> str | None:
    thread = get_client().direct_send(text, user_ids=[int(instagram_pk)])
    time.sleep(random.uniform(60, 120))        # rythme humain entre deux messages
    return str(thread.id) if thread else None

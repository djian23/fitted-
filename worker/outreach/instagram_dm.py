"""Envoi de DMs Instagram via instagrapi (compte secondaire conseillé).
La session est conservée en base pour ne pas se reconnecter à chaque redémarrage.

Les erreurs sont triées : un problème du COMPTE (connexion, vérification, limite, blocage) met les DMs en pause
sans toucher au prospect ; seul un problème propre au destinataire (compte introuvable, DMs fermés) l'écarte."""
import logging
import random
import time
from datetime import datetime, timedelta, timezone

from database import get_key, get_setting, set_setting

logger = logging.getLogger(__name__)
_client = None


class DMAccountError(RuntimeError):
    """Le compte d'envoi est en cause : on met les DMs en pause, le prospect n'y est pour rien."""


class DMRecipientError(RuntimeError):
    """Le destinataire est en cause (compte supprimé, DMs fermés) : on l'écarte."""


# Noms des exceptions instagrapi (comparés par nom : la bibliothèque n'est pas toujours installée)
ACCOUNT_ERRORS = {
    "LoginRequired", "ChallengeRequired", "ChallengeError", "ChallengeRedirection", "ChallengeUnknownStep",
    "SelectContactPointRecoveryForm", "RecaptchaChallengeForm", "SubmitPhoneNumberForm", "FeedbackRequired",
    "PleaseWaitFewMinutes", "RateLimitError", "ClientThrottledError", "BadPassword", "BadCredentials",
    "TwoFactorRequired", "ProxyAddressIsBlocked", "SentryBlock", "ClientForbiddenError", "ClientLoginRequired",
    "ReloginAttemptExceeded", "ClientConnectionError", "ClientRequestTimeout", "ClientUnauthorizedError",
    "ConsentRequired", "GeoBlockRequired", "CheckpointRequired", "AccountSuspended",
}
RECIPIENT_ERRORS = {"UserNotFound", "DirectThreadNotFound", "ClientNotFoundError", "PrivateAccount",
                    "DirectMessageNotFound", "UserIdNotFound"}
RECIPIENT_HINTS = ("can't message", "cannot message", "not allowed to message", "n'accepte pas", "user not found")


def classify_error(e: Exception) -> Exception:
    if isinstance(e, (DMAccountError, DMRecipientError)):
        return e
    names = {c.__name__ for c in type(e).__mro__}
    if names & RECIPIENT_ERRORS or any(h in str(e).lower() for h in RECIPIENT_HINTS):
        return DMRecipientError(f"Instagram : destinataire injoignable ({type(e).__name__})")
    if names & ACCOUNT_ERRORS or isinstance(e, (ConnectionError, TimeoutError, OSError)):
        return DMAccountError(f"Instagram : compte d'envoi bloqué ou déconnecté ({type(e).__name__}) : {str(e)[:120]}")
    return e                                    # inconnue : l'appelant réessaie plus tard


def configured() -> bool:
    return bool(get_key("instagram_username") and get_key("instagram_password"))


def get_client():
    global _client
    if _client is not None:
        return _client
    username, password = get_key("instagram_username"), get_key("instagram_password")
    if not username or not password:
        raise DMAccountError("compte Instagram non configuré (Réglages → Intégrations)")
    from instagrapi import Client
    cl = Client()
    cl.delay_range = [2, 5]
    _, saved = get_setting("instagram_session")
    if saved.get("username") == username and saved.get("settings"):
        cl.set_settings(saved["settings"])
    try:
        cl.login(username, password)
    except Exception as e:
        err = classify_error(e)
        raise (err if isinstance(err, DMAccountError) else DMAccountError(f"Connexion Instagram impossible : {e}")) from e
    set_setting("instagram_session", {}, {"username": username, "settings": cl.get_settings()})
    _client = cl
    return cl


def reset_client():
    global _client
    _client = None


def send_dm(instagram_pk: str, text: str) -> str | None:
    try:
        thread = get_client().direct_send(text, user_ids=[int(instagram_pk)])
    except (DMAccountError, DMRecipientError):
        raise
    except Exception as e:
        err = classify_error(e)
        if isinstance(err, DMAccountError):
            reset_client()
        raise err from e
    time.sleep(random.uniform(60, 120))        # rythme humain entre deux messages
    return str(thread.id) if thread else None


def thread_has_reply(thread_id: str) -> bool:
    """Le créateur a-t-il répondu dans ce fil ? (lu avant chaque relance)"""
    try:
        cl = get_client()
        messages = cl.direct_messages(int(thread_id), amount=20)
    except (DMAccountError, DMRecipientError):
        raise
    except Exception as e:
        raise classify_error(e) from e
    me = str(getattr(cl, "user_id", "") or "")
    return any(str(getattr(m, "user_id", "")) not in ("", me) for m in messages)


# ── Pause du canal (réglage « dm_health ») ────────────────────────────────────

def dm_paused() -> str | None:
    h = get_setting("dm_health")[0]
    until = h.get("paused_until")
    if until and datetime.fromisoformat(until) > datetime.now(timezone.utc):
        return h.get("message") or "pause"
    return None


def pause_dms(message: str, hours: int = 6):
    now = datetime.now(timezone.utc)
    set_setting("dm_health", {"state": "paused", "message": message[:300], "at": now.isoformat(),
                              "paused_until": (now + timedelta(hours=hours)).isoformat()}, {})
    logger.error(f"DMs Instagram en pause {hours} h : {message}")

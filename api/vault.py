"""Lecture/écriture des réglages chiffrés (table settings).

Fichier identique dans api/ et worker/ : les deux services partagent SECRETS_KEY.
Format d'une ligne : value = {"public": {...}, "secret": "<jeton Fernet>"}.
"""
import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet | None:
    key = os.environ.get("SECRETS_KEY", "")
    if not key:
        return None
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def available() -> bool:
    return _fernet() is not None


def seal(secret: dict) -> str:
    f = _fernet()
    if f is None:
        raise RuntimeError("SECRETS_KEY non configurée")
    return f.encrypt(json.dumps(secret).encode()).decode()


def unseal(token: str | None) -> dict:
    f = _fernet()
    if not token or f is None:
        return {}
    try:
        return json.loads(f.decrypt(token.encode()))
    except (InvalidToken, ValueError):
        return {}


def read(value: dict | None) -> tuple[dict, dict]:
    """(public, secret) à partir de la colonne value."""
    value = value or {}
    return dict(value.get("public") or {}), unseal(value.get("secret"))


def pack(public: dict, secret: dict) -> dict:
    return {"public": public, "secret": seal(secret) if secret else None}

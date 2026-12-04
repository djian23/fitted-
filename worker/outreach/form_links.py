"""{lien_formulaire} dans les séquences : lien personnel vers le formulaire par défaut de la cible, créé au moment
de l'envoi (même format que l'API, api/forms_lib.py : jeton aléatoire, seule son empreinte SHA-256 est stockée).
Une fois l'email parti, le jeton est masqué dans la copie gardée dans messages."""
import hashlib
import logging
import os
import re
import secrets

from database import execute, fetchone, get_setting

logger = logging.getLogger(__name__)

LINK_DAYS = 60
TOKEN_RE = re.compile(r"(/f/)(?!public/)[A-Za-z0-9_-]{32}(?![A-Za-z0-9_-])")


def base_url() -> str:
    """Adresse du dashboard : variable d'environnement, sinon celle enregistrée par l'API."""
    if os.environ.get("DASHBOARD_URL"):
        return os.environ["DASHBOARD_URL"].rstrip("/")
    if os.environ.get("RAILWAY_SERVICE_DASHBOARD_URL"):
        return f"https://{os.environ['RAILWAY_SERVICE_DASHBOARD_URL']}"
    return (get_setting("forms_base_url")[0].get("url") or "http://localhost:5173").rstrip("/")


def create_link(kind: str, p: dict, channel: str = "sequence") -> str:
    """Nouveau lien personnel ; à défaut de formulaire par défaut, le lien public ; sinon rien."""
    try:
        form = fetchone("SELECT id, public_slug, settings FROM forms WHERE target = %s AND active "
                        "ORDER BY is_default DESC, slug IS NULL, created_at LIMIT 1", [kind])
        if not form:
            return ""
        if not p or not p.get("id"):
            slug = form["public_slug"] if (form["settings"] or {}).get("public") else None
            return f"{base_url()}/f/public/{slug}" if slug else ""
        token = secrets.token_urlsafe(24)
        col = "brand_id" if kind == "brand" else "creator_id"
        execute(f"INSERT INTO form_links (form_id, {col}, token_hash, channel, expires_at) "
                f"VALUES (%s, %s, %s, %s, NOW() + interval '{LINK_DAYS} days')",
                [form["id"], p["id"], hashlib.sha256(token.encode()).hexdigest(), channel])
        return f"{base_url()}/f/{token}"
    except Exception as e:                       # un lien manquant ne doit jamais bloquer un envoi
        logger.warning(f"Lien de formulaire non créé : {e}")
        return ""


class FormLink:
    """Valeur paresseuse de {lien_formulaire} : le lien n'est créé que si le message contient la variable."""

    def __init__(self, kind: str, p: dict):
        self.kind, self.p, self._url = kind, p, None

    def __str__(self) -> str:
        if self._url is None:
            self._url = create_link(self.kind, self.p)
        return self._url


def redact(text: str | None) -> str | None:
    """Masque le jeton des liens personnels dans la copie gardée d'un message (le lien public reste)."""
    return TOKEN_RE.sub(r"\1[lien personnel]", text) if text else text


def redact_message(message_id):
    row = fetchone("SELECT body FROM messages WHERE id = %s", [message_id])
    if row and TOKEN_RE.search(row["body"] or ""):
        execute("UPDATE messages SET body = %s WHERE id = %s", [redact(row["body"]), message_id])

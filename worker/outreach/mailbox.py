"""Boîte mail du CRM : chaque email reçu est enregistré (table mailbox), quel que soit son type, avant le traitement
des réponses de prospects (outreach/replies.py), qui reste le même.

Catégories, calculées au relevé (modifiables à la main depuis l'inbox) :
  prospect      réponse à un de nos envois, ou email d'une fiche connue
  nouveau       expéditeur inconnu qui écrit vraiment : possible lead entrant (aucune fiche n'est créée toute seule)
  automatique   absence, réponse automatique
  rejet         rebond (adresse inexistante, refus du serveur)
  notification  no-reply, newsletters, alertes (en-têtes List-Unsubscribe, List-Id, Precedence bulk…)
  autre         le reste (emails entre nos propres boîtes, messages vides)

Rien n'est jamais envoyé d'ici."""
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from database import execute, fetchone, get_setting, set_setting

logger = logging.getLogger(__name__)

BACKFILL_DAYS = 30            # premier relevé d'une boîte : un mois d'historique…
BACKFILL_MAX = 500            # … plafonné en nombre d'emails
WINDOW_DAYS = 3               # ensuite : la fenêtre habituelle du relevé des réponses
BODY_MAX = 20000

NOREPLY = re.compile(
    r"^(?:no[-_.]?reply|noreply|do[-_.]?not[-_.]?reply|donotreply|ne[-_.]?pas[-_.]?repondre|nepasrepondre|"
    r"notifications?|notify|alerts?|alertes?|newsletters?|news|mailer|bounces?|marketing|digest|updates?|"
    r"info-?lettre|automated|system|calendar-notification)(?:[-_.+].*)?$")
NOTIF_SUBJECT = re.compile(
    r"\b(?:newsletter|votre facture|your invoice|re[çc]u de paiement|receipt|confirmation de commande|order confirmation|"
    r"security alert|alerte de s[ée]curit[ée]|code de v[ée]rification|verification code|webinar|se d[ée]sabonner)\b", re.I)
AUTO_SUBJECT = ("réponse automatique", "reponse automatique", "automatic reply", "auto reply", "auto-reply",
                "out of office", "absence", "absent", "auto:", "autoreply", "message automatique")


def _clean(text: str) -> str:
    lines = [re.sub(r"[ \t\xa0]+", " ", l).strip() for l in (text or "").replace("\r", "").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:BODY_MAX]


def external_id(mail: dict) -> str:
    """Message-ID, ou une empreinte stable si l'email n'en a pas."""
    if mail.get("message_id"):
        return mail["message_id"]
    seed = f"{mail.get('key')}|{mail.get('from_email')}|{mail.get('subject')}|{mail.get('date')}"
    return f"<sans-id-{hashlib.sha1(seed.encode()).hexdigest()[:24]}@fitted>"


def _domain(email: str | None) -> str:
    return (email or "").lower().rsplit("@", 1)[-1]


def categorize(mail: dict, known: bool = False, own: set | None = None) -> str:
    """Catégorie d'un email reçu. known : l'expéditeur est une fiche, ou l'email répond à un de nos envois."""
    own = own or set()
    sender = (mail.get("from_email") or "").lower()
    local = sender.split("@")[0]
    subject = (mail.get("subject") or "").lower().strip()
    precedence = (mail.get("precedence") or "").lower()
    auto_sub = (mail.get("auto_submitted") or "").lower()
    if mail.get("bounce"):
        return "rejet"
    listed = bool(mail.get("list_unsubscribe") or mail.get("list_id")) or precedence in ("bulk", "list", "junk")
    auto_reply = ("auto-replied" in auto_sub or precedence == "auto_reply"
                  or any(subject.startswith(k) for k in AUTO_SUBJECT))
    if auto_reply and not listed:
        return "automatique"
    if mail.get("auto") and not listed and not auto_sub.startswith("auto-generated"):
        return "automatique"                       # X-Autoreply, X-Autorespond…
    if listed or NOREPLY.match(local) or auto_sub.startswith("auto-generated") or NOTIF_SUBJECT.search(subject):
        return "notification"
    if known:
        return "prospect"
    if sender in own or (own and _domain(sender) in {_domain(o) for o in own}):
        return "autre"                             # entre nos propres boîtes (même domaine)
    text = (mail.get("full_text") or mail.get("text") or "").strip()
    if not sender or not text:
        return "autre"
    return "nouveau"


def _known(mail: dict) -> tuple[str | None, str | None, bool]:
    """(brand_id, creator_id, répond à un envoi) : fiche de l'expéditeur, ou fiche du message d'origine."""
    from outreach.followups import find_prospect
    from outreach.replies import find_original
    brand_id = creator_id = None
    try:
        original = find_original({"refs": mail.get("refs") or [], "all_ids": mail.get("all_ids") or [],
                                      "thread_ref": mail.get("thread_ref"), "bounce": bool(mail.get("bounce")),
                                      "bounce_recipient": mail.get("bounce_recipient"),
                                  "from_email": (mail.get("from_email") or "").lower()})
    except Exception:
        original = None
    if original:
        brand_id, creator_id = original.get("brand_id"), original.get("creator_id")
    elif mail.get("from_email") and not mail.get("bounce"):
        found = find_prospect(mail["from_email"])
        if found:
            kind, p = found
            brand_id, creator_id = (p["id"], None) if kind == "brand" else (None, p["id"])
    return brand_id, creator_id, bool(original)


def store(mail: dict, account_id=None, own: set | None = None) -> str | None:
    """Enregistre l'email (une fois par boîte et par Message-ID). Renvoie l'id de la ligne créée, None si déjà là.
    Un même email reçu par une autre de nos boîtes reprend son état (lu, archivé, catégorie, fiche)."""
    ext = external_id(mail)
    sibling = fetchone("SELECT read_at, archived_at, category, category_manual, brand_id, creator_id, message_id "
                       "FROM mailbox WHERE external_id = %s ORDER BY created_at LIMIT 1", [ext])
    if sibling:
        brand_id, creator_id, category = sibling["brand_id"], sibling["creator_id"], sibling["category"]
    else:
        brand_id, creator_id, replying = _known(mail)
        category = categorize(mail, known=bool(brand_id or creator_id or replying), own=own)
    received = mail.get("date") if isinstance(mail.get("date"), datetime) else None
    now = datetime.now(timezone.utc)
    if received is None or received > now + timedelta(hours=1):
        received = now                                     # date absente ou dans le futur : l'heure du relevé
    row = execute(
        """INSERT INTO mailbox (account_id, external_id, thread_ref, in_reply_to, refs, from_email, from_name, to_emails,
                                cc_emails, subject, body, attachments, received_at, category, category_manual, message_id,
                                brand_id, creator_id, read_at, archived_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT ((COALESCE(account_id, '00000000-0000-0000-0000-000000000000'::uuid)), external_id) DO NOTHING
           RETURNING id""",
        [str(account_id) if account_id else None, ext, mail.get("thread_ref"), mail.get("in_reply_to"),
         list(mail.get("refs") or [])[:30], (mail.get("from_email") or "").lower() or None, (mail.get("from_name") or "")[:200] or None,
         list(mail.get("to") or []), list(mail.get("cc") or []), (mail.get("subject") or "")[:300] or None,
         _clean(mail.get("full_text") or mail.get("text") or ""), json.dumps(mail.get("attachments") or []), received,
         category, bool(sibling and sibling["category_manual"]), sibling["message_id"] if sibling else None,
         brand_id, creator_id, sibling["read_at"] if sibling else None, sibling["archived_at"] if sibling else None])
    return str(row["id"]) if row else None


def link(mail: dict, account_id=None):
    """Après le traitement des réponses : si l'email a rejoint une conversation, la ligne de la boîte est liée à la
    fiche et au message, et le message garde la boîte qui l'a reçu."""
    ext = external_id(mail)
    m = fetchone("SELECT id, brand_id, creator_id, mail_account_id FROM messages WHERE direction = 'inbound' "
                 "AND type = 'email' AND external_id = %s ORDER BY created_at LIMIT 1", [ext])
    if not m:
        return
    execute("""UPDATE mailbox SET message_id = %s, brand_id = COALESCE(%s, brand_id), creator_id = COALESCE(%s, creator_id),
                      category = CASE WHEN category_manual OR category NOT IN ('nouveau', 'autre') THEN category
                                      ELSE 'prospect' END
               WHERE external_id = %s""", [m["id"], m["brand_id"], m["creator_id"], ext])
    if account_id and not m["mail_account_id"]:
        execute("UPDATE messages SET mail_account_id = %s WHERE id = %s", [str(account_id), m["id"]])


# ── Historique au premier relevé ──────────────────────────────────────────────

def window(account_id=None, email: str | None = None) -> int:
    """Jours à relire : l'historique (30 jours) tant que la boîte n'a pas été relevée en entier, sinon 3 jours."""
    if account_id:
        row = fetchone("SELECT backfilled_at FROM mail_accounts WHERE id = %s", [str(account_id)])
        return WINDOW_DAYS if (row or {}).get("backfilled_at") else BACKFILL_DAYS
    done = get_setting("mailbox_backfill")[0]
    return WINDOW_DAYS if (email or "").lower() in done else BACKFILL_DAYS


def after_poll(days: int, fetched: int, account_id=None, email: str | None = None, batch: int = 80):
    """Historique terminé quand un passage rend moins d'emails qu'un lot complet, ou que le plafond est atteint."""
    if days != BACKFILL_DAYS:
        return
    stored = fetchone("SELECT COUNT(*) AS n FROM mailbox WHERE account_id IS NOT DISTINCT FROM %s",
                      [str(account_id) if account_id else None])["n"]
    if fetched >= batch and stored < BACKFILL_MAX:
        return
    if account_id:
        execute("UPDATE mail_accounts SET backfilled_at = NOW() WHERE id = %s", [str(account_id)])
    else:
        done = get_setting("mailbox_backfill")[0]
        set_setting("mailbox_backfill", {**done, (email or "").lower(): datetime.now(timezone.utc).isoformat()}, {})


def recent(mail: dict, days: int = WINDOW_DAYS) -> bool:
    """Assez récent pour le traitement des réponses (qui ne regarde que les derniers jours)."""
    d = mail.get("date")
    if not isinstance(d, datetime):
        return True
    return d >= datetime.now(timezone.utc) - timedelta(days=days, hours=12)

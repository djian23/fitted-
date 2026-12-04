"""Détection des réponses : rattache chaque email reçu à l'envoi d'origine,
le classe (positif / négatif / neutre / automatique / rejet) et met le CRM à jour."""
import logging
import re
from datetime import datetime, timezone

from database import execute, fetchone, log_activity, save_message
from outreach.mailer import MailError, get_mailer, load_config

logger = logging.getLogger(__name__)
_seen: set[str] = set()

NEGATIVE = [
    r"pas int[ée]ress", r"non merci", r"\bstop\b", r"d[ée]sinscri", r"d[ée]sabonn",
    r"ne (?:plus|pas) (?:me |nous )?(?:recevoir|contacter|recontacter|[ée]crire|solliciter|d[ée]marcher)",
    r"retir(?:er|ez)[- ](?:moi|nous|mon|notre)", r"supprim(?:er|ez) (?:mon|notre|mes|nos)",
    r"pas (?:pour le moment|pour l[’']instant|actuellement|dans l[’']imm[ée]diat|d[’']actualit[ée])",
    r"aucun (?:int[ée]r[êe]t|besoin|budget)", r"pas (?:de|le) budget", r"pas (?:de )?besoin",
    r"ne souhait\w+ pas", r"ne donn\w+ pas suite", r"pas donner suite", r"ne correspond pas",
    r"cess(?:er|ez) (?:de|vos)", r"\bspam\b", r"d[ée]j[àa] (?:une agence|un prestataire|ce qu[’']il)",
    r"not interested", r"unsubscribe", r"remove me", r"no thanks?",
]
POSITIVE = [
    r"int[ée]ress", r"avec plaisir", r"volontiers", r"pourquoi pas", r"en savoir plus", r"plus d[’']info",
    r"dites[- ]m[’']?en", r"\b(?:rdv|rendez[- ]vous|visio|call|appel)\b", r"calendly", r"disponib",
    r"cr[ée]neau", r"[ée]chang(?:er|eons)", r"discut(?:er|ons)", r"envoy(?:ez|er)[- ](?:moi|nous)",
    r"tarifs?", r"combien", r"je suis partant", r"carr[ée]ment", r"bonne id[ée]e", r"\boui\b",
    r"comment (?:ça|cela) (?:marche|fonctionne)", r"sounds good", r"interested", r"let[’']?s talk",
]
QUOTE_START = re.compile(
    r"^(?:le .{4,80} a [ée]crit\s*:?|on .{4,80} wrote\s*:?|-{2,}\s*(?:original message|message d[’']origine).*|"
    r"de\s*:.*|from\s*:.*|envoy[ée] (?:depuis|de mon).*|sent from my.*|--\s*)$", re.I)


def strip_quoted(text: str) -> str:
    lines = []
    for line in (text or "").replace("\r", "").split("\n"):
        if QUOTE_START.match(line.strip()):
            break
        if not line.lstrip().startswith(">"):
            lines.append(line)
    return "\n".join(lines).strip()


def classify(text: str) -> str:
    t = strip_quoted(text).lower().replace("’", "'")
    if any(re.search(p, t) for p in NEGATIVE):
        return "negative"
    if any(re.search(p, t) for p in POSITIVE):
        return "positive"
    return "neutral"


def find_original(mail: dict) -> dict | None:
    ids = mail["refs"] + mail["all_ids"]
    if ids:
        row = fetchone("SELECT * FROM messages WHERE direction = 'outbound' AND external_id = ANY(%s) "
                       "ORDER BY created_at DESC LIMIT 1", [ids])
        if row:
            return row
    if mail.get("thread_ref"):
        row = fetchone("SELECT * FROM messages WHERE direction = 'outbound' AND thread_ref = %s "
                       "ORDER BY created_at DESC LIMIT 1", [mail["thread_ref"]])
        if row:
            return row
    if mail["from_email"] and not mail["bounce"]:
        return fetchone(
            "SELECT m.* FROM messages m LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id "
            "WHERE m.direction = 'outbound' AND m.type = 'email' AND "
            "(lower(m.to_email) = %s OR lower(b.email_contact) = %s OR lower(b.email_decideur) = %s OR lower(c.email) = %s) "
            "ORDER BY m.created_at DESC LIMIT 1", [mail["from_email"]] * 4)
    return None


def apply_reply(original: dict, sentiment: str, label: str):
    kind = "brand" if original.get("brand_id") else "creator"
    table, col = ("brands", "brand_id") if kind == "brand" else ("creators", "creator_id")
    pid = original[col]
    if sentiment == "auto":
        return
    if sentiment == "bounce":
        execute("UPDATE messages SET status = 'bounced' WHERE id = %s", [original["id"]])
        execute(f"UPDATE prospect_sequences SET status = 'failed', last_error = 'Adresse rejetée' "
                f"WHERE {col} = %s AND status = 'active'", [pid])
        log_activity(kind, pid, "system", "Email rejeté : l'adresse semble invalide")
        return
    execute(f"UPDATE prospect_sequences SET status = 'replied' WHERE {col} = %s AND status = 'active'", [pid])
    if sentiment == "negative":
        execute(f"UPDATE {table} SET status = 'lost' WHERE id = %s "
                "AND status IN ('discovered', 'qualified', 'contacted', 'replied')", [pid])
        log_activity(kind, pid, "status", "Réponse négative reçue → Perdu, relances arrêtées")
        return
    execute(f"UPDATE {table} SET status = 'replied' WHERE id = %s "
            "AND status IN ('discovered', 'qualified', 'contacted')", [pid])
    title = f"Répondre à {label}"
    if not fetchone(f"SELECT 1 FROM tasks WHERE {col} = %s AND done_at IS NULL AND title = %s", [pid, title]):
        execute(f"INSERT INTO tasks ({col}, title) VALUES (%s, %s)", [pid, title])
    log_activity(kind, pid, "status",
                 "Réponse positive reçue, relances arrêtées" if sentiment == "positive"
                 else "Réponse reçue, relances arrêtées")


def process_inbound(mail: dict, own_email: str) -> bool:
    if not mail.get("message_id") or mail["from_email"] == own_email.lower():
        return False
    if fetchone("SELECT 1 FROM messages WHERE direction = 'inbound' AND external_id = %s", [mail["message_id"]]):
        return False
    original = find_original(mail)
    if not original:
        return False
    sentiment = "bounce" if mail["bounce"] else "auto" if mail["auto"] else classify(mail["text"])
    save_message({
        "type": "email", "direction": "inbound", "status": "received",
        "brand_id": original.get("brand_id"), "creator_id": original.get("creator_id"),
        "sequence_id": original.get("sequence_id"), "subject": mail["subject"],
        "body": strip_quoted(mail["text"]) or mail["text"] or "(message vide)",
        "external_id": mail["message_id"], "thread_ref": original.get("thread_ref"),
        "from_email": mail["from_email"], "sentiment": sentiment,
        "sent_at": datetime.now(timezone.utc),
    })
    apply_reply(original, sentiment, mail["from_name"] or mail["from_email"])
    return True


def poll_replies(mailer=None, own_email: str | None = None) -> int:
    if mailer is None:
        cfg = load_config()
        if not cfg:
            return 0
        mailer, own_email = get_mailer(cfg), cfg["email"]
    try:
        mails = mailer.fetch_inbound(days=3, seen=_seen)
    except MailError as e:
        logger.warning(str(e))
        raise
    new = sum(1 for m in mails if process_inbound(m, own_email or ""))
    if new:
        logger.info(f"{new} nouvelle(s) réponse(s)")
    return new

"""Suites automatiques après une réponse, selon son contenu.

- « pas maintenant, recontactez-moi en mars » : tâche datée « Relancer … », conversation reportée jusqu'à cette date
  (elle revient alors dans « À traiter »), séquence arrêtée (fait par apply_reply) ;
- réponse négative : motif de perte renseigné (le statut Perdu et l'arrêt des relances sont faits par apply_reply) ;
- réponse positive restée sans réponse 2 heures ouvrées : la tâche devient « Répondre aujourd'hui » (reply_reminders) ;
- premier message d'un prospect connu qu'on n'a jamais contacté par email (lead entrant) : enregistré, « À traiter ».

Les dates tombent toujours un jour ouvré (calendar_fr : week-ends et jours fériés exclus).
"""
import logging
import re
from datetime import date, datetime, timedelta, timezone

from calendar_fr import at_paris, business_hours_between, next_business_day, paris_today
from database import execute, fetchall, fetchone, log_activity, save_message

logger = logging.getLogger(__name__)

MONTHS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre",
          "decembre"]
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
             "décembre"]
NUMBERS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "huit": 8, "quelques": 3}


def _fold(text: str) -> str:
    t = (text or "").lower().replace("’", "'")
    for a, b in (("é", "e"), ("è", "e"), ("ê", "e"), ("û", "u"), ("ù", "u"), ("à", "a"), ("ç", "c"), ("ô", "o"), ("î", "i")):
        t = t.replace(a, b)
    return t


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, 28))


def later_date(text: str, today: date | None = None) -> date | None:
    """Date à laquelle le prospect demande à être recontacté (« en mars », « dans 3 mois », « à la rentrée »…),
    ramenée au premier jour ouvré. None s'il n'en donne pas."""
    today = today or paris_today()
    t = _fold(text)
    d = None
    months = "|".join(MONTHS)
    m = re.search(rf"\b(debut|fin|mi-?|courant|des|en|au mois de|a partir de|apres|avant|vers|pour)\s*(?:d')?\s*({months})\b(?:\s+(20\d\d))?", t)
    if m:
        month = MONTHS.index(m.group(2)) + 1
        day = {"fin": 20, "mi": 15, "mi-": 15}.get(m.group(1), 1)
        year = int(m.group(3)) if m.group(3) else today.year
        d = date(year, month, day)
        if m.group(1) == "apres":
            d = _add_months(date(year, month, 1), 1)
        if not m.group(3) and d <= today:
            d = d.replace(year=d.year + 1)
    if d is None:
        m = re.search(r"\bdans (\d+|un|une|deux|trois|quatre|cinq|six|huit|quelques) (mois|semaines?)\b", t)
        if m:
            n = int(m.group(1)) if m.group(1).isdigit() else NUMBERS[m.group(1)]
            d = _add_months(today, n) if m.group(2) == "mois" else today + timedelta(weeks=n)
    if d is None:
        m = re.search(r"\b[qt]([1-4])\s*(20\d\d)\b", t)
        if m:
            d = date(int(m.group(2)), 3 * int(m.group(1)) - 2, 1)
    if d is None:
        rules = [
            (r"semaine prochaine", lambda: today + timedelta(days=7 - today.weekday())),
            (r"mois prochain", lambda: _add_months(today.replace(day=1), 1)),
            (r"(?:prochain|au) (?:trimestre)", lambda: date(today.year + (today.month > 9), (((today.month - 1) // 3 + 1) % 4) * 3 + 1, 1)),
            (r"(?:prochain|au) semestre", lambda: date(today.year + 1, 1, 1) if today.month > 6 else date(today.year, 7, 1)),
            (r"annee prochaine|l'an prochain", lambda: date(today.year + 1, 1, 5)),
            (r"apres les fetes|debut d'annee|en debut d'annee|janvier prochain", lambda: date(today.year + (today.month > 1), 1, 5)),
            (r"a la rentree|en septembre", lambda: date(today.year + (today.month >= 9), 9, 1)),
            (r"apres l'ete|cet automne", lambda: date(today.year + (today.month >= 9), 9, 1)),
        ]
        for pattern, value in rules:
            if re.search(pattern, t):
                d = value()
                break
    if d is None or d <= today or d > today + timedelta(days=550):
        return None
    return next_business_day(d)


def _set_snooze(kind: str, pid, until: datetime):
    col = "brand_id" if kind == "brand" else "creator_id"
    execute(f"INSERT INTO conversation_state ({col}, snoozed_until) VALUES (%s, %s) "
            f"ON CONFLICT ({col}) WHERE {col} IS NOT NULL DO UPDATE SET snoozed_until = EXCLUDED.snoozed_until, updated_at = NOW()",
            [pid, until])


def _name(kind: str, pid) -> str:
    if kind == "brand":
        return (fetchone("SELECT nom FROM brands WHERE id = %s", [pid]) or {}).get("nom") or "la marque"
    h = (fetchone("SELECT instagram_handle FROM creators WHERE id = %s", [pid]) or {}).get("instagram_handle")
    return f"@{h}" if h else "le créateur"


def schedule_later(kind: str, pid, when: date) -> str:
    """Tâche « Relancer » à cette date et conversation reportée jusque-là (sans doublon)."""
    col = "brand_id" if kind == "brand" else "creator_id"
    asked = f"{MONTHS_FR[when.month - 1]} {when.year}" if when.day <= 7 else f"{when:%d/%m/%Y}"
    title = f"Relancer {_name(kind, pid)} : a demandé à être recontacté en {asked}"[:200]
    open_task = fetchone(f"SELECT id FROM tasks WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Relancer %%'", [pid])
    if open_task:
        execute("UPDATE tasks SET title = %s, due_date = %s WHERE id = %s", [title, when, open_task["id"]])
    else:
        execute(f"INSERT INTO tasks ({col}, title, due_date) VALUES (%s, %s, %s)", [pid, title, when])
    _set_snooze(kind, pid, at_paris(when))
    log_activity(kind, pid, "sequence", f"Demande à être recontacté : relance programmée le {when:%d/%m/%Y}, conversation reportée")
    return title


LOSS_REASONS = [
    (r"agence|prestataire|deja (?:nos|des) (?:propres )?(?:influenceu|createu)|travaill\w* deja", "Travaille déjà avec une agence ou ses propres créateurs"),
    (r"budget", "Pas de budget pour l'influence"),
    (r"ne correspond pas|pas pour nous|not for us|pas notre cible", "Offre jugée hors cible"),
    (r"ne travaill\w+ pas avec (?:des )?(?:influenceu|createu)", "Ne travaille pas avec des créateurs"),
    (r"pas d'actualite", "Pas d'actualité"),
]


def loss_reason(text: str, optout: bool = False) -> str:
    """Motif de perte lisible, tiré de la réponse négative."""
    if optout:
        return "A demandé à ne plus être contacté"
    t = _fold(text)
    for pattern, label in LOSS_REASONS:
        if re.search(pattern, t):
            return label
    return "Pas intéressé (réponse négative)"


def after_reply(kind: str, pid, sentiment: str, info: dict) -> bool:
    """Appelé par replies.apply_reply une fois le statut et les relances mis à jour.
    Renvoie True si la suite est déjà prise en charge (pas de tâche « Répondre à … » à créer)."""
    table = "brands" if kind == "brand" else "creators"
    text = (info or {}).get("text") or ""
    if sentiment == "negative":
        execute(f"UPDATE {table} SET motif_perte = COALESCE(motif_perte, %s) WHERE id = %s AND status = 'lost'",
                [loss_reason(text, bool((info or {}).get("optout"))), pid])
        return True
    if sentiment == "neutral" and text:
        when = later_date(text)
        if when:
            schedule_later(kind, pid, when)
            return True
    return False


# ── Réponse positive restée sans suite ────────────────────────────────────────

def reply_reminders(now: datetime | None = None) -> int:
    """Réponse positive sans réponse de notre part depuis 2 heures ouvrées : tâche « Répondre aujourd'hui »
    (la tâche « Répondre à … » déjà créée est renommée et ramenée à aujourd'hui, jamais dupliquée)."""
    now = now or datetime.now(timezone.utc)
    rows = fetchall(
        """SELECT DISTINCT ON (COALESCE(m.brand_id, m.creator_id)) m.id, m.brand_id, m.creator_id, m.created_at
           FROM messages m
           LEFT JOIN conversation_state cs ON (cs.brand_id = m.brand_id OR cs.creator_id = m.creator_id)
           WHERE m.direction = 'inbound' AND m.sentiment = 'positive' AND m.handled_at IS NULL
             AND m.created_at > NOW() - interval '30 days'
             AND NOT EXISTS (SELECT 1 FROM messages o WHERE o.direction = 'outbound' AND o.created_at > m.created_at
                             AND o.status NOT IN ('failed', 'bounced')
                             AND (o.brand_id = m.brand_id OR o.creator_id = m.creator_id))
             AND (cs.snoozed_until IS NULL OR cs.snoozed_until <= NOW())
           ORDER BY COALESCE(m.brand_id, m.creator_id), m.created_at""")
    today, done = paris_today(now), 0
    for r in rows:
        if business_hours_between(r["created_at"], now) < 2:
            continue
        kind, col = ("brand", "brand_id") if r["brand_id"] else ("creator", "creator_id")
        pid = r[col]
        title = f"Répondre aujourd'hui à {_name(kind, pid)} (réponse positive)"[:200]
        if fetchone(f"SELECT 1 FROM tasks WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Répondre aujourd''hui%%'", [pid]):
            continue
        task = fetchone(f"SELECT id FROM tasks WHERE {col} = %s AND done_at IS NULL AND title LIKE 'Répondre à %%' "
                        "ORDER BY created_at LIMIT 1", [pid])
        if task:
            execute("UPDATE tasks SET title = %s, due_date = %s WHERE id = %s", [title, today, task["id"]])
        else:
            execute(f"INSERT INTO tasks ({col}, title, due_date) VALUES (%s, %s, %s)", [pid, title, today])
        done += 1
    if done:
        logger.info(f"{done} réponse(s) positive(s) en attente : tâche « Répondre aujourd'hui »")
    return done


# ── Lead entrant ──────────────────────────────────────────────────────────────

def find_prospect(email: str) -> tuple[str, dict] | None:
    """Fiche dont l'adresse (ou celle d'un de ses contacts) est celle de l'expéditeur."""
    e = (email or "").strip().lower()
    if not e:
        return None
    b = fetchone("SELECT * FROM brands WHERE lower(email_contact) = %s OR lower(email_decideur) = %s "
                 "OR id IN (SELECT brand_id FROM contacts WHERE lower(email) = %s AND brand_id IS NOT NULL) LIMIT 1", [e, e, e])
    if b:
        return "brand", b
    c = fetchone("SELECT * FROM creators WHERE lower(email) = %s "
                 "OR id IN (SELECT creator_id FROM contacts WHERE lower(email) = %s AND creator_id IS NOT NULL) LIMIT 1", [e, e])
    return ("creator", c) if c else None


def inbound_lead(mail: dict, signature: str = "") -> bool:
    """Email d'un prospect connu, jamais contacté par email : enregistré dans sa conversation (« À traiter »)."""
    from outreach.replies import analyse, apply_reply, auto_info, strip_quoted
    if mail.get("bounce") or not mail.get("from_email"):
        return False
    found = find_prospect(mail["from_email"])
    if not found:
        return False
    kind, p = found
    col = "brand_id" if kind == "brand" else "creator_id"
    if mail.get("auto"):
        sentiment, info = "auto", auto_info(mail.get("text") or "")
    else:
        info = analyse(mail.get("text") or "", signature)
        sentiment = info["sentiment"]
    save_message({
        "type": "email", "direction": "inbound", "status": "received", col: p["id"],
        "subject": mail.get("subject"), "body": strip_quoted(mail.get("text") or "") or mail.get("text") or "(message vide)",
        "external_id": mail["message_id"], "thread_ref": mail.get("thread_ref"), "from_email": mail["from_email"],
        "sentiment": sentiment, "sent_at": datetime.now(timezone.utc),
    })
    if sentiment != "auto":
        log_activity(kind, p["id"], "system", "Premier message reçu sans prise de contact de notre part (lead entrant)")
        apply_reply({col: p["id"], "to_email": None}, sentiment, mail.get("from_name") or mail["from_email"], mail=mail, info=info)
    return True

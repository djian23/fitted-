"""Détection des réponses : rattache chaque email reçu à l'envoi d'origine,
le classe (positif / négatif / neutre / automatique / rejet) et met le CRM à jour.

Avant de classer, on retire la citation du message d'origine ET notre propre pied de message :
sinon le mot STOP de notre mention de désinscription ferait passer un « oui » en « Perdu »."""
import logging
import re
from datetime import date, datetime, timedelta, timezone

from database import execute, fetchone, log_activity, save_message, suppress_prospect
from outreach.mailer import MailError, get_mailer, load_config, set_mail_health

logger = logging.getLogger(__name__)
_seen: set[str] = set()

# Demande explicite de ne plus être contacté → Perdu ET liste d'exclusion permanente
OPTOUT = [
    r"d[ée]sinscri", r"d[ée]sabonn", r"unsubscribe", r"remove me", r"\bopt[- ]?out\b",
    r"ne (?:plus|pas) (?:me |nous )?(?:recevoir|contacter|recontacter|[ée]crire|solliciter|d[ée]marcher|relancer|envoyer)",
    r"ne (?:m|nous)['\s]?(?:[ée]crivez|contactez|sollicitez|relancez|envoyez)(?: \w+)? plus",
    r"retir(?:er|ez)[- ](?:moi|nous|mon adresse|notre adresse|mes coordonn|nos coordonn)",
    r"(?:me|nous) retirer de", r"retir\w* (?:de|des) (?:votre|vos) (?:liste|fichier|base|envois)",
    r"supprim(?:er|ez) (?:mon|notre|mes|nos) (?:adresse|coordonn|donn|e-?mail|mail|contact)",
    r"cess(?:er|ez) (?:de (?:me|nous) |vos (?:envois|messages|mails|e-?mails|relances|sollicitations))",
    r"\bspam\b", r"laissez[- ](?:moi|nous) tranquille", r"plus de (?:mails?|e-?mails?|messages?|relances?)",
]
STOP_WORD = re.compile(r"\bstop\b", re.I)
# Refus : Perdu, mais pas d'exclusion (la marque pourra être recontactée par un humain un jour)
REFUSAL = [
    r"pas int[ée]ress", r"plus int[ée]ress", r"ne (?:m|nous)['\s]?int[ée]ress\w* (?:pas|plus)", r"non merci",
    r"aucun (?:int[ée]r[êe]t|besoin|budget)", r"pas (?:de|le) budget", r"pas (?:de )?besoin",
    r"ne souhait\w+ pas", r"ne donn\w+ pas suite", r"pas donner suite", r"ne correspond pas",
    r"d[ée]j[àa] (?:une agence|un prestataire|ce qu'il|tout ce qu'il|nos (?:propres )?influenceu|travaill)",
    r"pas d'actualit[ée]", r"pas pour nous", r"passe(?:r|ons)? (?:notre|mon) tour", r"pas convaincu",
    r"ne travaill\w+ pas avec (?:des )?(?:influenceu|cr[ée]ateu)",
    r"not interested", r"no thanks?\b", r"not for us",
]
# « Pas maintenant » : ni oui ni non → neutre (un humain décide)
SOFT_NO = [r"pas (?:pour le moment|pour l'instant|actuellement|dans l'imm[ée]diat|maintenant|tout de suite|cette ann[ée]e)",
           r"not (?:right )?now"]
# « Recontactez-moi plus tard » : neutre, même s'il y a un refus pour l'instant
MONTHS_FR = "janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|septembre|octobre|novembre|d[ée]cembre"
LATER = [
    r"recontact(?:ez|er)[- ](?:moi|nous)", r"(?:revenez|revenir) vers (?:moi|nous)", r"reprenez contact",
    r"reprendre contact", r"(?<!au )plus tard", r"dans (?:quelques|\d+|deux|trois|six) (?:mois|semaines)",
    rf"\b(?:en|d[èe]s|courant|fin|d[ée]but|mi-?)\s?(?:{MONTHS_FR})\b", r"l'ann[ée]e prochaine", r"[àa] la rentr[ée]e",
    r"apr[èe]s les f[êe]tes", r"(?:au|le) (?:prochain )?(?:trimestre|semestre)", r"\b[qt][1-4] 20\d\d",
    r"maybe later", r"reach out (?:again|later|in)", r"get back to (?:me|us) (?:in|later)",
]
POSITIVE = [
    r"int[ée]ress", r"avec plaisir", r"volontiers", r"pourquoi pas", r"en savoir plus", r"plus d'info",
    r"dites[- ]m'?en", r"\b(?:rdv|rendez[- ]vous|visio|call|appel)\b", r"calendly", r"disponib",
    r"cr[ée]neau", r"[ée]chang(?:er|eons)", r"discut(?:er|ons)", r"envoy(?:ez|er)[- ](?:moi|nous)",
    r"tarifs?", r"combien", r"je suis partant", r"carr[ée]ment", r"bonne id[ée]e", r"\boui\b",
    r"comment (?:ça|cela) (?:marche|fonctionne)", r"sounds good", r"interested", r"let'?s talk",
]
STRONG_POSITIVE = [r"int[ée]ress", r"avec plaisir", r"volontiers", r"calendly", r"\b(?:rdv|rendez[- ]vous|visio|call)\b",
                   r"tarifs?", r"combien", r"partant", r"envoy(?:ez|er)[- ](?:moi|nous)"]
# Réponses automatiques reconnaissables au texte (quand l'en-tête ne le dit pas)
AUTO_TEXT = [
    r"je suis (?:actuellement |en ce moment )?(?:absente?|en (?:cong[ée]s?|vacances|d[ée]placement|formation))",
    r"\babsente? (?:du|jusqu|à partir)", r"(?:de|serai) retour (?:le|au bureau|lundi|mardi|mercredi|jeudi|vendredi)",
    r"en cong[ée] (?:maternit|parental)", r"n'ai pas acc[èe]s [àa] (?:mes|ma) (?:mails|e-?mails|messages|messagerie)",
    r"acc[èe]s (?:limit[ée]|restreint) [àa] (?:mes|ma)", r"out of (?:the )?office", r"i am (?:currently )?(?:away|out of)",
    r"r[ée]ponse automatique", r"message automatique", r"automatic reply",
]
DEPARTED = [
    r"ne fait plus partie", r"a quitt[ée] (?:la soci[ée]t[ée]|l'entreprise|ses fonctions|notre|la marque|l'[ée]quipe)",
    r"n'est plus (?:en poste|au sein|dans l'entreprise|chez)", r"no longer (?:with|works|employed|part of)",
    r"cette (?:adresse|bo[îi]te)(?: e-?mail| mail)? (?:n'est plus|ne sera plus)", r"has left the company",
]
HARD_BOUNCE_TEXT = re.compile(
    r"address not found|user unknown|unknown user|no such user|does not exist|doesn't exist|n'existe pas|"
    r"adresse (?:est )?introuvable|introuvable|invalid recipient|recipient address rejected|mailbox unavailable|"
    r"mailbox not found|account (?:is )?disabled|utilisateur inconnu|destinataire inconnu", re.I)
AUTH_BOUNCE = ("5.7.23", "5.7.25", "5.7.26", "5.7.27", "5.7.7", "5.7.9")     # SPF / DKIM / DMARC : tout le domaine
SUBJECT_STOP = re.compile(r"\s*(?:re\s*:\s*)?(?:stop|unsubscribe|d[ée]sinscription|d[ée]sabonnement|d[ée]sinscrire)\s*[.!]?\s*",
                          re.I)

QUOTE_LINE = re.compile(
    r"^(?:le\b.{4,250}\ba [ée]crit\s*:?|on\b.{4,250}\bwrote\s*:?|"
    r"-{2,}\s*(?:original message|message d'origine|message original|forwarded message|message transf[ée]r[ée]).*|"
    r"_{8,}|envoy[ée] (?:depuis|de mon|à partir de).*|sent from my.*|get outlook for.*|t[ée]l[ée]chargez outlook.*|--\s*)$",
    re.I)
HEADER_FROM = re.compile(r"^\*?(?:de|from)\s*:\*?\s*\S", re.I)
HEADER_NEXT = re.compile(r"^\*?(?:envoy[ée]|sent|date|objet|subject|[àa]|to|cc)\s*:\*?", re.I)


FOOTER_VERB = re.compile(r"r[ée]pond(?:ez|s|re)|reply|[ée]cri(?:vez|s|re)|envoy(?:ez|er)|tape[zr]?|indiquez", re.I)


def _norm(text: str) -> str:
    return (text or "").replace("\r", "").replace("’", "'").replace("\xa0", " ")


def strip_quoted(text: str) -> str:
    """Garde seulement ce que le prospect a écrit : coupe à la citation (Gmail, Outlook, Apple Mail…)."""
    lines = _norm(text).split("\n")
    out = []
    for i, line in enumerate(lines):
        s = line.strip()
        two = f"{s} {lines[i + 1].strip()}" if i + 1 < len(lines) else s    # « Le …, X <x@y>\na écrit : » replié
        if QUOTE_LINE.match(s) or (s.lower().startswith(("le ", "on ")) and QUOTE_LINE.match(two)):
            break
        if HEADER_FROM.match(s) and any(HEADER_NEXT.match(n.strip()) for n in lines[i + 1:i + 6]):
            break                                                                # bloc « De : / Envoyé : / Objet : »
        if not s.startswith(">"):
            out.append(line)
    return "\n".join(out).strip()


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-zà-ÿ]{3,}", s.lower()))


def own_footers() -> list[str]:
    """Nos mentions de désinscription en vigueur (vouvoiement, tutoiement…), lues à chaque fois :
    la formule peut changer. Tout texte OPT_OUT* de sequences.py est pris en compte."""
    try:
        from outreach import sequences
    except Exception:
        return []
    out = [v for k, v in vars(sequences).items() if k.startswith("OPT_OUT") and isinstance(v, str) and v.strip()]
    for kind in ("brand", "creator"):
        try:
            out += [line for line in sequences.footer(kind).split("\n") if line.strip()]
        except Exception:
            pass
    return list(dict.fromkeys(out))


def strip_own(text: str, signature: str = "") -> str:
    """Retire notre pied de message (mention STOP, origine des coordonnées, signature) s'il est resté dans la réponse."""
    footers = own_footers()
    t = _norm(text)
    for chunk in [*footers, signature, *(x for f in footers for x in re.split(r"(?<=[.!?])\s+", f))]:
        words = (chunk or "").split()
        if len(words) >= 3:
            t = re.sub(r"\s+".join(map(re.escape, words)), " ", t, flags=re.I)
    refs = [_words(f) for f in footers if STOP_WORD.search(f)]
    sig = {l.strip().lower() for l in (signature or "").split("\n") if len(l.strip()) > 2}

    def like_footer(seg: str, ratio: float = 0.5) -> bool:
        """Ressemble à notre mention STOP (même reformulée ou coupée), sans être une phrase du prospect."""
        w = _words(seg)
        if not w or STOP_WORD.search(seg) is None or not FOOTER_VERB.search(seg):
            return False                       # « répondez STOP » : un prospect ne se dit pas ça à lui-même
        return any(len(w & ref) >= 3 and len(w & ref) / len(w) >= ratio for ref in refs)

    def fragment(seg: str) -> bool:
        w = _words(seg)
        return len(w) >= 3 and any(len(w & ref) / len(w) >= 0.8 for ref in refs)

    lines, out, i = t.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if line.strip().lower() in sig or like_footer(line):
            i += 1
            continue
        if i + 1 < len(lines) and fragment(line) and like_footer(line + " " + lines[i + 1]):
            i += 2                                                               # mention coupée sur deux lignes
            continue
        out.append(line)
        i += 1
    return "\n".join(out).strip()


def clean_reply(text: str, signature: str = "") -> str:
    return strip_own(strip_quoted(text), signature)


def _hits(patterns, t: str) -> list[str]:
    return [p for p in patterns if re.search(p, t)]


def analyse(text: str, signature: str = "") -> dict:
    """{sentiment, optout, reason, departed, back_on} à partir du texte nettoyé."""
    t = clean_reply(text, signature).lower()
    res = {"sentiment": "neutral", "optout": False, "reason": None, "departed": False, "back_on": None, "text": t}
    if not t.strip():
        return res
    stop = STOP_WORD.search(t) and (len(t) < 300 or re.search(r"^\W*stop\W*$", t, re.M))
    optout = _hits(OPTOUT, t)
    if stop or optout:
        reason = "stop" if stop or any("sinscri" in p or "abonn" in p or "unsub" in p or "opt" in p for p in optout) else "refus"
        return {**res, "sentiment": "negative", "optout": True, "reason": reason}
    refusal = _hits(REFUSAL, t)
    rest = t
    for p in OPTOUT + REFUSAL + SOFT_NO:                      # « pas intéressé » ne doit pas compter comme « intéressé »
        rest = re.sub(rf"(?:{p})\w*", " ", rest)
    positive = _hits(POSITIVE, rest)
    departed = bool(_hits(DEPARTED, t))
    if departed or (_hits(AUTO_TEXT, t) and not _hits(STRONG_POSITIVE, rest)):
        return {**res, "sentiment": "auto", "departed": departed, "back_on": return_date(t)}
    if _hits(LATER, t):
        return {**res, "sentiment": "neutral"}
    if refusal:
        return {**res, "sentiment": "neutral" if positive else "negative"}
    if _hits(SOFT_NO, t):
        return {**res, "sentiment": "neutral"}
    return {**res, "sentiment": "positive" if positive else "neutral"}


def classify(text: str) -> str:
    return analyse(text)["sentiment"]


def auto_info(text: str) -> dict:
    """Réponse automatique (en-tête) : la personne a-t-elle quitté la société ? quand revient-elle ?"""
    t = strip_quoted(text).lower()
    return {"departed": bool(_hits(DEPARTED, t)), "back_on": return_date(t)}


_MONTH_NUM = {m: i + 1 for i, m in enumerate(
    ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"])}


def return_date(t: str, today: date | None = None) -> date | None:
    """« de retour le 12/12 », « absente jusqu'au 8 janvier » → date de retour (dans l'année qui vient)."""
    today = today or datetime.now(timezone.utc).date()
    t = t.lower().replace("é", "e").replace("û", "u").replace("è", "e")
    m = re.search(r"(?:retour|jusqu'au|jusqu'a|until|back on)\D{0,25}?(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?", t)
    day = month = year = None
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        year = int(m.group(3)) if m.group(3) else None
    else:
        m = re.search(r"(?:retour|jusqu'au|jusqu'a)\D{0,25}?(\d{1,2})(?:er)? (" + "|".join(_MONTH_NUM) + r")", t)
        if m:
            day, month = int(m.group(1)), _MONTH_NUM[m.group(2)]
    if not day:
        return None
    if year and year < 100:
        year += 2000
    try:
        d = date(year or today.year, month, day)
    except ValueError:
        return None
    if not year and d < today - timedelta(days=7):
        d = d.replace(year=d.year + 1)
    return d if today <= d <= today + timedelta(days=200) else None


def find_original(mail: dict) -> dict | None:
    # Seulement nos envois à une fiche : une réponse écrite depuis la boîte mail à un inconnu n'a pas de prospect.
    ids = mail["refs"] + mail["all_ids"]
    if ids:
        row = fetchone("SELECT * FROM messages WHERE direction = 'outbound' AND external_id = ANY(%s) "
                       "AND (brand_id IS NOT NULL OR creator_id IS NOT NULL) ORDER BY created_at DESC LIMIT 1", [ids])
        if row:
            return row
    if mail.get("thread_ref"):
        row = fetchone("SELECT * FROM messages WHERE direction = 'outbound' AND thread_ref = %s "
                       "AND (brand_id IS NOT NULL OR creator_id IS NOT NULL) ORDER BY created_at DESC LIMIT 1",
                       [mail["thread_ref"]])
        if row:
            return row
    if mail.get("bounce_recipient"):
        row = fetchone("SELECT * FROM messages WHERE direction = 'outbound' AND type = 'email' AND lower(to_email) = %s "
                       "AND (brand_id IS NOT NULL OR creator_id IS NOT NULL) ORDER BY created_at DESC LIMIT 1",
                       [mail["bounce_recipient"].lower()])
        if row:
            return row
    if mail["from_email"] and not mail["bounce"]:
        return fetchone(
            "SELECT m.* FROM messages m LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id "
            "WHERE m.direction = 'outbound' AND m.type = 'email' AND (m.brand_id IS NOT NULL OR m.creator_id IS NOT NULL) AND "
            "(lower(m.to_email) = %s OR lower(b.email_contact) = %s OR lower(b.email_decideur) = %s OR lower(c.email) = %s) "
            "ORDER BY m.created_at DESC LIMIT 1", [mail["from_email"]] * 4)
    return None


def _bounce(original: dict, mail: dict, kind: str, col: str, pid):
    """Rebond : définitif (5.1.x, adresse inexistante) → exclusion ; temporaire (4.x.x) → rien ;
    refus pour spam ou authentification (5.7.x) → pause des envois et alerte."""
    status = (mail.get("bounce_status") or "").strip()
    text = mail.get("text") or ""
    rcpt = mail.get("bounce_recipient") or original.get("to_email")
    if status.startswith("4."):
        log_activity(kind, pid, "system", f"Remise retardée ({status}) : le serveur du destinataire réessaie")
        return
    if status.startswith("5.7"):
        execute("UPDATE messages SET status = 'bounced', error = %s WHERE id = %s", [f"Rebond {status} : refusé", original["id"]])
        execute(f"UPDATE prospect_sequences SET status = 'failed', last_error = %s WHERE {col} = %s AND status = 'active'",
                [f"Refusé par le serveur du destinataire ({status})", pid])
        log_activity(kind, pid, "system", f"Email refusé par le serveur du destinataire ({status}) : vérifier la délivrabilité")
        recent = fetchone("SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND status = 'bounced' "
                          "AND error LIKE 'Rebond 5.7%%' AND sent_at > NOW() - interval '1 day'")["n"]
        if status in AUTH_BOUNCE or recent >= 2:
            set_mail_health("blocked", f"Emails refusés pour spam ou authentification ({status}) : envois suspendus "
                                       "24 h. Vérifie SPF, DKIM et DMARC du domaine d'envoi.", minutes=24 * 60)
        return
    hard = status.startswith("5.1") or (status in ("", "5.0.0") and HARD_BOUNCE_TEXT.search(text) is not None)
    execute("UPDATE messages SET status = 'bounced', error = %s WHERE id = %s",
            [f"Rebond {status or '5.x'} : " + ("adresse inexistante" if hard else "rejeté"), original["id"]])
    execute(f"UPDATE prospect_sequences SET status = 'failed', last_error = 'Adresse rejetée' "
            f"WHERE {col} = %s AND status = 'active'", [pid])
    if hard and rcpt:
        table = "brands" if kind == "brand" else "creators"
        p = fetchone(f"SELECT * FROM {table} WHERE id = %s", [pid]) or {}
        suppress_prospect(kind, p, "rebond", emails=[rcpt], whole=False)
        log_activity(kind, pid, "system", f"Email rejeté : l'adresse {rcpt} n'existe pas, ajoutée à la liste d'exclusion")
    else:
        log_activity(kind, pid, "system", "Email rejeté : l'adresse semble invalide")


def apply_reply(original: dict, sentiment: str, label: str, mail: dict | None = None, info: dict | None = None):
    kind = "brand" if original.get("brand_id") else "creator"
    table, col = ("brands", "brand_id") if kind == "brand" else ("creators", "creator_id")
    pid = original[col]
    info = info or {}
    if sentiment == "bounce":
        _bounce(original, mail or {}, kind, col, pid)
        return
    if sentiment == "auto":
        if info.get("departed"):
            addr = (mail or {}).get("from_email") or original.get("to_email")
            execute(f"UPDATE prospect_sequences SET status = 'stopped', last_error = 'Contact parti' "
                    f"WHERE {col} = %s AND status = 'active'", [pid])
            if addr:
                p = fetchone(f"SELECT * FROM {table} WHERE id = %s", [pid]) or {}
                suppress_prospect(kind, p, "parti", emails=[addr], whole=False)
            title = "Trouver un nouveau contact : la personne a quitté la société"
            if not fetchone(f"SELECT 1 FROM tasks WHERE {col} = %s AND done_at IS NULL AND title = %s", [pid, title]):
                execute(f"INSERT INTO tasks ({col}, title) VALUES (%s, %s)", [pid, title])
            log_activity(kind, pid, "system", f"Réponse automatique : {addr or 'le contact'} ne fait plus partie de la société")
        elif info.get("back_on"):
            from calendar_fr import at_paris, next_business_day     # lendemain du retour, s'il est ouvré, à 9 h (Paris)
            back = at_paris(next_business_day(info["back_on"] + timedelta(days=1)))
            execute(f"UPDATE prospect_sequences SET next_send_at = GREATEST(next_send_at, %s) "
                    f"WHERE {col} = %s AND status = 'active'", [back, pid])
            log_activity(kind, pid, "system", f"Absent jusqu'au {info['back_on']:%d/%m} : prochaine relance après son retour")
        return
    execute(f"UPDATE prospect_sequences SET status = 'replied' WHERE {col} = %s AND status = 'active'", [pid])
    if sentiment == "negative":
        execute(f"UPDATE {table} SET status = 'lost' WHERE id = %s "
                "AND status IN ('discovered', 'qualified', 'contacted', 'replied')", [pid])
        if info.get("optout"):
            p = fetchone(f"SELECT * FROM {table} WHERE id = %s", [pid]) or {}
            extra = [(mail or {}).get("from_email"), original.get("to_email")]
            suppress_prospect(kind, p, info.get("reason") or "stop", emails=[e for e in extra if e])
            log_activity(kind, pid, "status", "Demande de ne plus être contacté → Perdu, ajouté à la liste d'exclusion")
        else:
            log_activity(kind, pid, "status", "Réponse négative reçue → Perdu, relances arrêtées")
        from outreach.followups import after_reply                  # motif de perte
        after_reply(kind, pid, sentiment, info)
        return
    execute(f"UPDATE {table} SET status = 'replied' WHERE id = %s "
            "AND status IN ('discovered', 'qualified', 'contacted')", [pid])
    from outreach.followups import after_reply                      # « recontactez-moi en mars » : tâche datée, report
    if after_reply(kind, pid, sentiment, info):
        return
    title = f"Répondre à {label}"
    if not fetchone(f"SELECT 1 FROM tasks WHERE {col} = %s AND done_at IS NULL AND title = %s", [pid, title]):
        execute(f"INSERT INTO tasks ({col}, title) VALUES (%s, %s)", [pid, title])
    log_activity(kind, pid, "status",
                 "Réponse positive reçue, relances arrêtées" if sentiment == "positive"
                 else "Réponse reçue (à lire : ni oui ni non), relances arrêtées")


def process_inbound(mail: dict, own_email: str, signature: str = "") -> bool:
    if not mail.get("message_id") or mail["from_email"] == own_email.lower():
        return False
    if fetchone("SELECT 1 FROM messages WHERE direction = 'inbound' AND external_id = %s", [mail["message_id"]]):
        return False
    original = find_original(mail)
    if not original:
        from outreach.followups import inbound_lead                 # prospect connu, jamais contacté : lead entrant
        return inbound_lead(mail, signature)
    info = {}
    if mail["bounce"]:
        sentiment = "bounce"
    elif SUBJECT_STOP.fullmatch(mail.get("subject") or ""):          # lien « Se désabonner » (mailto ?subject=STOP)
        sentiment, info = "negative", {"optout": True, "reason": "stop"}
    elif mail["auto"]:                                               # en-tête « réponse automatique » : fiable
        sentiment, info = "auto", auto_info(mail["text"])
    else:
        info = analyse(mail["text"], signature)
        sentiment = info["sentiment"]
    body = strip_quoted(mail["text"]) or mail["text"] or "(message vide)"
    save_message({
        "type": "email", "direction": "inbound", "status": "received",
        "brand_id": original.get("brand_id"), "creator_id": original.get("creator_id"),
        "sequence_id": original.get("sequence_id"), "subject": mail["subject"],
        "body": body,
        "external_id": mail["message_id"], "thread_ref": original.get("thread_ref"),
        "from_email": mail["from_email"], "sentiment": sentiment,
        "sent_at": datetime.now(timezone.utc),
    })
    apply_reply(original, sentiment, mail["from_name"] or mail["from_email"], mail=mail, info=info)
    return True


def poll_replies(mailer=None, own_email: str | None = None, signature: str = "") -> int:
    """Relève les boîtes connectées, l'une après l'autre. Chaque email reçu est d'abord enregistré dans la boîte mail
    du CRM (outreach/mailbox.py), puis traité comme avant : réponse de prospect, rebond, lead entrant. Un même email
    reçu par deux boîtes n'est traité qu'une fois (Message-ID déjà enregistré dans messages)."""
    if mailer is not None:                                    # boîte fournie (tests, appel direct)
        return _poll_one(mailer, None, own_email or "", signature, _seen)
    from outreach import accounts
    configs = accounts.active_configs()
    if not configs:                                           # ancienne boîte unique (réglage « mail » ou Railway)
        cfg = load_config()
        if not cfg:
            return 0
        mailer = get_mailer(cfg)
        try:
            return _poll_one(mailer, None, cfg["email"], cfg.get("signature") or "", _seen)
        finally:
            if hasattr(mailer, "close"):
                mailer.close()
    new, errors = 0, []
    import errorlog
    for cfg in configs:
        mailer = get_mailer(cfg)
        try:
            with errorlog.scope(mail_account=cfg["email"]):          # journal d'erreurs : boîte relevée
                new += _poll_one(mailer, cfg["account_id"], cfg["email"], cfg.get("signature") or "",
                                 _seen_by_account.setdefault(cfg["account_id"], set()))
            accounts.mark_polled(cfg["account_id"])
        except MailError as e:                                # une boîte en panne n'empêche pas de relever les autres
            accounts.mark_polled(cfg["account_id"], str(e))
            errors.append(e)
        finally:
            if hasattr(mailer, "close"):
                mailer.close()
    if errors and len(errors) == len(configs):
        raise errors[0]
    return new


_seen_by_account: dict[str, set] = {}


def _poll_one(mailer, account_id, own_email: str, signature: str, seen: set) -> int:
    from outreach import mailbox
    try:
        own = accounts_own() | {own_email.lower()} if own_email else accounts_own()
        days = mailbox.window(account_id, own_email)
    except Exception:
        logger.exception("Boîte mail : état du relevé illisible, fenêtre habituelle")
        own, days = {own_email.lower()} if own_email else set(), mailbox.WINDOW_DAYS
    try:
        mails = mailer.fetch_inbound(days=days, seen=seen)
    except MailError as e:
        logger.warning(str(e))
        raise
    new = 0
    for m in mails:
        sender = (m.get("from_email") or "").lower()
        if sender and sender == own_email.lower():
            continue                                          # nos propres envois (visibles dans « Envoyés »)
        try:
            mailbox.store(m, account_id, own)                 # tout email reçu, quel que soit son type
        except Exception:
            logger.exception(f"Email {m.get('message_id')} non enregistré dans la boîte mail")
        if not mailbox.recent(m) or (sender in own and sender != own_email.lower()):
            continue                                          # historique, ou email d'une de nos autres boîtes
        try:
            new += bool(process_inbound(m, own_email or "", signature))
        except Exception:
            logger.exception(f"Réponse {m.get('message_id')} non traitée : nouvel essai au prochain passage")
            if m.get("key"):
                seen.discard(m["key"])           # marqué « vu » seulement une fois traité
            continue
        try:
            mailbox.link(m, account_id)
        except Exception:
            logger.exception(f"Email {m.get('message_id')} non lié à sa conversation")
    try:
        mailbox.after_poll(days, len(mails), account_id, own_email)
    except Exception:
        logger.exception("Boîte mail : fin de l'historique non enregistrée")
    if new:
        logger.info(f"{new} nouvelle(s) réponse(s)" + (f" ({own_email})" if account_id else ""))
    return new


def accounts_own() -> set[str]:
    from outreach import accounts
    return accounts.own_addresses()

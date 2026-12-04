"""Journal d'erreurs du CRM (table error_log, page « Journal d'erreurs ») : masquage des secrets, empreinte qui regroupe
les répétitions, catégorie déduite du module, écriture en base et purge.

Fichier identique dans api/ et worker/ (comme vault.py et unipile.py) : un test vérifie que les deux copies sont les
mêmes. Aucune dépendance à la base : les fonctions d'écriture reçoivent un curseur psycopg2.

- Robot : DbHandler, installé au démarrage (worker/main.py), écrit les enregistrements WARNING et plus. Il ne fait
  jamais planter le robot : file en mémoire bornée si la base est injoignable, nouvel essai une minute plus tard,
  aucun log émis pendant l'écriture (pas de récursion).
- API : erreurs 500 et webhooks refusés (api/routers/logs.py).

Chaque occurrence est gardée en détail (table error_log_events, les 20 dernières par erreur) avec :
- le contexte du moment : celui passé au log (extra=ctx(...)) et celui de la portée en cours (with scope(...) :
  tâche du robot, fiche, boîte mail, compte, recherche) ;
- ce que le robot faisait juste avant (« fil d'Ariane » : derniers messages du même fil d'exécution) ;
- la réponse du service externe quand l'exception en porte une (code HTTP, adresse, début de la réponse, code SMTP) ;
- l'environnement : service, version déployée, machine, temps depuis le démarrage.
Les occurrences par jour sont comptées dans error_log_days (graphique des 14 derniers jours).
"""
import contextlib
import contextvars
import hashlib
import json
import logging
import os
import platform
import re
import socket
import sysconfig
import threading
import time
import traceback
from collections import deque
from datetime import datetime, timezone

MAX_MESSAGE = 500
MAX_DETAIL = 6000
KEEP_DAYS = 30            # au-delà : supprimé (une erreur non résolue vue il y a moins de 90 jours est gardée)
KEEP_OPEN_DAYS = 90
MAX_ROWS = 5000           # plafond de lignes (les plus anciennes partent d'abord, résolues en premier)
MAX_EVENTS = 20           # occurrences détaillées gardées par erreur
MAX_EVENT_DETAIL = 3000
MAX_CRUMBS = 12           # messages gardés « juste avant l'erreur »

CATEGORIES = {
    "email": "Emails", "dm": "DM Instagram", "linkedin": "LinkedIn", "whatsapp": "WhatsApp",
    "unipile": "Messageries (Unipile)", "recherche": "Recherches", "enrichissement": "Enrichissement", "ia": "IA",
    "contrats": "Contrats", "formulaires": "Formulaires", "webhook": "Webhooks", "base": "Base de données",
    "api": "API", "systeme": "Robot",
}

# Tâches du robot (fonctions de worker/scheduler.py et jobs lancés à la main) : libellé et catégorie
JOBS = {
    "_tick": ("Lancements à la main et recherches", "systeme"), "tick": ("Lancements à la main et recherches", "systeme"),
    "_outbox": ("File d'envoi", "email"), "outbox": ("File d'envoi", "email"),
    "_contract_mails": ("Emails de contrat", "contrats"), "contract_mails": ("Emails de contrat", "contrats"),
    "_heartbeat": ("Battement de cœur", "systeme"), "heartbeat": ("Battement de cœur", "systeme"),
    "_score_all": ("Calcul des scores", "enrichissement"), "score_all": ("Calcul des scores", "enrichissement"),
    "_poll_replies": ("Lecture des réponses", "email"), "poll_replies": ("Lecture des réponses", "email"),
    "_enrich_websites": ("Analyse des sites", "enrichissement"), "enrich_websites": ("Analyse des sites", "enrichissement"),
    "_send_sequences_on_time": ("Envois et relances", "email"), "_send_sequences": ("Envois et relances", "email"),
    "send_sequences": ("Envois et relances", "email"),
    "_reply_reminders": ("Rappels de réponse", "email"), "reply_reminders": ("Rappels de réponse", "email"),
    "_recurring": ("Recherches récurrentes", "recherche"), "recurring_searches": ("Recherches récurrentes", "recherche"),
    "_analyse": ("Analyse IA des prospects", "ia"), "analyse_ia": ("Analyse IA des prospects", "ia"),
    "_suggest_replies": ("Suggestions de réponse", "ia"), "suggest_replies": ("Suggestions de réponse", "ia"),
    "_unipile_events": ("Événements Unipile", "webhook"), "unipile_events": ("Événements Unipile", "webhook"),
    "_unipile_poll": ("Relevé Unipile", "unipile"), "unipile_poll": ("Relevé Unipile", "unipile"),
    "_unipile_sends": ("Envois LinkedIn, Instagram, WhatsApp", "unipile"),
    "unipile_sends": ("Envois LinkedIn, Instagram, WhatsApp", "unipile"),
}

# Module (nom du logger) → catégorie ; le premier préfixe qui correspond l'emporte
MODULES = [
    ("outreach.instagram_dm", "dm"), ("outreach.whatsapp", "whatsapp"), ("outreach.contract_mail", "contrats"),
    ("outreach.form_links", "formulaires"), ("outreach.suggest", "ia"), ("outreach.unipile", "unipile"),
    ("outreach.", "email"), ("sources.linkedin", "recherche"), ("sources.", "recherche"), ("searches", "recherche"),
    ("keywords", "recherche"), ("domains", "recherche"), ("enrichment.ai", "ia"), ("enrichment.", "enrichissement"),
    ("llm", "ia"), ("unipile", "unipile"), ("database", "base"), ("psycopg2", "base"), ("apscheduler", "systeme"),
    ("scheduler", "systeme"), ("fitted-worker", "systeme"), ("__main__", "systeme"), ("main", "systeme"),
]

# Messages d'APScheduler sans intérêt pour l'équipe (le robot rattrape tout seul)
IGNORED = re.compile(r"was missed by|skipped: maximum number of running instances|Run time of job", re.I)


# ── Masquage des secrets ──────────────────────────────────────────────────────

MASK = "[masqué]"
_SECRET_NAMES = (r"pass(?:word)?|passwd|pwd|mot[ _-]?de[ _-]?passe|secret|client[_-]?secret|token|access[_-]?token|"
                 r"refresh[_-]?token|id[_-]?token|api[_-]?key|apikey|api[_-]?token|x-api-key|unipile-auth|key|sig|"
                 r"signature|auth|credentials?|session(?:id)?|cookie|dsn")
_RULES = [
    # URL avec identifiants : scheme://utilisateur:motdepasse@hôte
    (re.compile(r"(\b[a-z][a-z0-9+.\-]*://)[^\s/:@'\"<>]+:[^\s/@'\"<>]*@", re.I), r"\1" + MASK + "@"),
    # En-tête Authorization (Bearer, Basic, Token…) et « Bearer xxx » seul
    (re.compile(r"(\bauthorization\b[\"']?\s*[:=]\s*[\"']?)(?:(?:bearer|basic|token|apikey)\s+)?[^\s\"',;}]+", re.I),
     r"\1" + MASK),
    (re.compile(r"\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{8,}", re.I), r"\1 " + MASK),
    # "nom": "valeur entre guillemets" (JSON, dictionnaires Python)
    (re.compile(r"((?<![A-Za-z0-9])(?:" + _SECRET_NAMES + r")[\"']?\s*(?:=|:)\s*)([\"'])(?!\[masqué\])[^\"']*\2", re.I),
     r"\1\2" + MASK + r"\2"),
    # nom=valeur, nom: valeur (paramètres d'URL, en-têtes, texte)
    (re.compile(r"((?<![A-Za-z0-9])(?:" + _SECRET_NAMES + r")[\"']?\s*(?:=|:)\s*[\"']?)(?!\[masqué\])([^\s\"'&,;}\]]+)", re.I),
     r"\1" + MASK),
]
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
# Longue suite qui ressemble à une clé : au moins 24 caractères, des lettres et des chiffres mêlés (pas un UUID)
_TOKEN = re.compile(r"(?<![A-Za-z0-9_\-./])(?=[A-Za-z0-9_\-.]*\d)(?=[A-Za-z0-9_\-.]*[A-Za-z])[A-Za-z0-9_\-.]{24,}(?![A-Za-z0-9_\-])")


def _mask_token(m: re.Match) -> str:
    s = m.group(0)
    if _UUID.fullmatch(s) or s.count(".") >= 2 and not re.search(r"[A-Za-z0-9_\-]{20,}", s):
        return s                                     # UUID, nom de domaine ou de module : gardé
    if "/" in s or s.startswith(("http", "www.")):
        return s
    return MASK


def redact(text) -> str:
    """Masque mots de passe, clés, jetons, en-têtes d'autorisation et identifiants dans une URL."""
    if text is None:
        return ""
    s = str(text)
    for rx, repl in _RULES:
        s = rx.sub(repl, s)
    return _TOKEN.sub(_mask_token, s)


def redact_obj(obj):
    """Contexte (dict, liste) : les valeurs des clés au nom sensible sont masquées, les textes passent par redact()."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            k = str(k)
            out[k] = MASK if v not in (None, "", False) and _is_secret_name(k) else redact_obj(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v) for v in obj]
    if isinstance(obj, (int, float, bool)) or obj is None:
        return obj
    return redact(obj)


def _is_secret_name(name: str) -> bool:
    n = name.lower()
    if n in ("key", "event_key", "fingerprint", "kind", "job", "keys"):
        return False
    return bool(re.search(r"pass|secret|token|api[_-]?key|apikey|authorization|cookie|credential|signature|dsn", n)) \
        or n.endswith("_key")


# ── Empreinte et catégorie ────────────────────────────────────────────────────

def normalize(message: str) -> str:
    """Message sans chiffres ni identifiants : les répétitions d'une même erreur ont la même empreinte."""
    s = (message or "").lower()
    s = _UUID.sub("#", s)
    s = re.sub(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", "@", s)                 # adresses email
    s = re.sub(r"https?://\S+", "url", s)
    s = re.sub(r"@[\w.]+", "@", s)                                        # @compte
    s = re.sub(r"\b[0-9a-f]{8,}\b", "#", s)
    s = re.sub(r"\d+([.,]\d+)?", "#", s)
    s = re.sub(r"\[masqué\]", "#", s)
    return re.sub(r"\s+", " ", s).strip()[:300]


def fingerprint(source: str, category: str, message: str, exc_type: str = "") -> str:
    base = f"{source}|{category}|{normalize(message)}|{exc_type}"
    return hashlib.sha1(base.encode()).hexdigest()[:20]


def category_for(logger_name: str, message: str = "", exc: BaseException | None = None) -> str:
    """Catégorie déduite du module, affinée par le message (LinkedIn, WhatsApp…) et le type d'exception."""
    name, msg = logger_name or "", (message or "").lower()
    if exc is not None and type(exc).__module__.split(".")[0] == "psycopg2":
        return "base"
    m = re.search(r"job manuel (\w+)", msg) or re.search(r'job "(\w+)', message or "", re.I)
    if m and m.group(1) in JOBS:
        return JOBS[m.group(1)][1]
    cat = next((c for prefix, c in MODULES if name == prefix or name.startswith(prefix)), "systeme")
    if cat == "unipile":
        if msg.startswith("événement unipile"):
            return "webhook"
        for word, c in (("linkedin", "linkedin"), ("whatsapp", "whatsapp"), ("instagram", "dm")):
            if word in msg:
                return c
    if cat == "email" and (msg.startswith("dm ") or "instagram" in msg):
        return "dm"
    return cat


def _job_message(message: str) -> str | None:
    """« Job "_poll_replies (trigger: …)" raised an exception » → message en français."""
    m = re.match(r'Job "(\w+)', message or "")
    if not m:
        return None
    label = JOBS.get(m.group(1), (m.group(1), ""))[0]
    if "raised an exception" in message:
        return f"La tâche « {label} » a planté"
    return f"Tâche « {label} » : {message}"


# ── Construction d'une entrée ─────────────────────────────────────────────────

def make_entry(source: str, level: str, category: str, message: str, detail: str | None = None,
               context: dict | None = None, exc_type: str = "", base_message: str | None = None,
               location: str | None = None, breadcrumbs: list | None = None, http: dict | None = None,
               env: dict | None = None) -> dict:
    """Entrée prête à écrire : textes masqués et tronqués, empreinte calculée sur le message sans les détails."""
    level = "error" if level == "error" else "warning"
    category = category if category in CATEGORIES else "systeme"
    message = redact(message).strip()[:MAX_MESSAGE] or "Erreur sans message"
    detail = redact(detail)[-MAX_DETAIL:] if detail else None
    ctx = redact_obj(context or {})
    if http:
        ctx["http"] = redact_obj(http)
    return {"source": source, "level": level, "category": category, "message": message, "detail": detail,
            "context": ctx, "fingerprint": fingerprint(source, category, redact(base_message or message), exc_type),
            "exc_type": exc_type or None, "location": redact(location)[:200] if location else None,
            "breadcrumbs": redact_obj(breadcrumbs or []), "env": env if env is not None else environment(source)}


def entry_from_record(record: logging.LogRecord, source: str = "robot") -> dict | None:
    """Enregistrement de log → entrée du journal (None : message ignoré)."""
    base = record.getMessage()
    if record.name.startswith("apscheduler") and IGNORED.search(base):
        return None
    exc = record.exc_info[1] if record.exc_info and record.exc_info[1] else None
    if exc is not None and record.name.startswith("apscheduler") and getattr(exc, "_fitted_logged", False):
        return None                                  # déjà enregistrée par la tâche elle-même (avec son contexte)
    ctx = {**current_scope(), **dict(getattr(record, "ctx", None) or {})}
    category = ctx.pop("category", None) or category_for(record.name, base, exc)
    message = _job_message(base) if record.name.startswith("apscheduler") else None
    message = message or base
    detail = None
    if exc is not None:
        short = str(exc).strip().splitlines()[0][:300] if str(exc).strip() else type(exc).__name__
        if short and short not in message:
            message = f"{message} : {short}"
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    elif record.stack_info:
        detail = record.stack_info
    ctx.update({"logger": record.name, "where": f"{record.module}.{record.funcName}:{record.lineno}"})
    return make_entry(source, "error" if record.levelno >= logging.ERROR else "warning", category, message, detail, ctx,
                      exc_type=type(exc).__name__ if exc is not None else "", base_message=_job_message(base) or base,
                      location=location(exc, record), breadcrumbs=breadcrumbs(), http=http_info(exc))


def ctx(**kw) -> dict:
    """extra=errorlog.ctx(prospect_kind="brand", prospect_id=…) : contexte ajouté à l'entrée du journal."""
    return {"ctx": _clean(kw)}


# ── Portée, fil d'Ariane, environnement ───────────────────────────────────────

_scope: contextvars.ContextVar = contextvars.ContextVar("errorlog_scope", default={})
_crumbs = threading.local()


def _clean(kw: dict) -> dict:
    return {k: (str(v) if not isinstance(v, (int, float, bool, str)) else v) for k, v in kw.items() if v is not None}


@contextlib.contextmanager
def scope(**kw):
    """with errorlog.scope(job="poll_replies", mail_account="a@b.fr") : tout ce qui est loggé dedans porte ce contexte."""
    token = _scope.set({**_scope.get(), **_clean(kw)})
    try:
        yield
    finally:
        _scope.reset(token)


def current_scope() -> dict:
    return dict(_scope.get())


def breadcrumbs() -> list[dict]:
    """Derniers messages du fil d'exécution en cours (le plus ancien d'abord)."""
    q = getattr(_crumbs, "q", None)
    return list(q) if q else []


def reset_breadcrumbs():
    """Début d'une tâche : le fil d'Ariane repart de zéro (les fils du robot servent à plusieurs tâches)."""
    _crumbs.q = deque(maxlen=MAX_CRUMBS)


def add_breadcrumb(record: logging.LogRecord):
    q = getattr(_crumbs, "q", None)
    if q is None:
        q = _crumbs.q = deque(maxlen=MAX_CRUMBS)
    try:
        msg = record.getMessage()
    except Exception:
        return
    q.append({"at": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="seconds"),
              "level": record.levelname.lower(), "logger": record.name, "message": redact(msg)[:300]})


_STARTED = time.time()
_ENV = {
    "service": os.environ.get("RAILWAY_SERVICE_NAME") or None,
    "version": (os.environ.get("RAILWAY_GIT_COMMIT_SHA") or "")[:7] or None,
    "branch": os.environ.get("RAILWAY_GIT_BRANCH") or None,
    "deployment": (os.environ.get("RAILWAY_DEPLOYMENT_ID") or "")[:8] or None,
    "region": os.environ.get("RAILWAY_REPLICA_REGION") or None,
    "python": platform.python_version(),
}


def environment(source: str) -> dict:
    """Où tournait le code : service, version déployée (commit), machine, temps écoulé depuis le démarrage."""
    try:
        host = socket.gethostname()
    except Exception:
        host = None
    env = {**_ENV, "service": _ENV["service"] or ("worker" if source == "robot" else "api"), "host": host,
           "uptime_s": int(time.time() - _STARTED)}
    return {k: v for k, v in env.items() if v is not None}


# ── Exception : emplacement, lignes de la trace, réponse du service ───────────

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB_DIRS = tuple({os.path.abspath(p) for p in (sysconfig.get_paths().get("stdlib"), sysconfig.get_paths().get("purelib"),
                                                sysconfig.get_paths().get("platlib")) if p})


def is_app_file(path: str) -> bool:
    """Fichier du CRM (et pas d'une bibliothèque ni de Python)."""
    p = os.path.abspath(path or "")
    return bool(path) and not path.startswith("<") and "site-packages" not in p and "dist-packages" not in p \
        and not p.startswith(_LIB_DIRS)


def short_path(path: str) -> str:
    p = os.path.abspath(path or "")
    if p.startswith(_HERE + os.sep):
        return os.path.relpath(p, _HERE)
    m = re.search(r"(?:site|dist)-packages/(.+)$", p)
    if m:
        return m.group(1)
    parts = p.split(os.sep)
    return "/".join(parts[-2:]) if len(parts) > 1 else p


def location(exc: BaseException | None = None, record: logging.LogRecord | None = None) -> str | None:
    """« outreach/mailer.py:212 · compose » : dernière ligne du code du CRM dans la trace (sinon l'endroit du log)."""
    try:
        return _location(exc, record)
    except Exception:
        return None


def _location(exc, record):
    if exc is not None and exc.__traceback__ is not None:
        frames = traceback.extract_tb(exc.__traceback__)
        app = [f for f in frames if is_app_file(f.filename)] or list(frames)
        if app:
            f = app[-1]
            return f"{short_path(f.filename)}:{f.lineno} · {f.name}"
    if record is not None:
        return f"{short_path(record.pathname)}:{record.lineno} · {record.funcName}"
    return None


def _chain(exc: BaseException | None):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def http_info(exc: BaseException | None) -> dict | None:
    """Réponse du service externe portée par l'exception (httpx, requests, smtplib) : de quoi comprendre sans
    relancer. Adresse et contenu masqués. Ne lève jamais (httpx lève si .request n'est pas renseigné)."""
    try:
        return _http_info(exc)
    except Exception:
        return None


def _attr(obj, name):
    try:
        return getattr(obj, name, None)
    except Exception:
        return None


def _http_info(exc: BaseException | None) -> dict | None:
    for e in _chain(exc):
        resp, req = _attr(e, "response"), _attr(e, "request")
        status = getattr(resp, "status_code", None)
        if resp is not None and isinstance(status, int):
            req = req if req is not None else _attr(resp, "request")
            out = {"status": status, "reason": getattr(resp, "reason_phrase", None) or getattr(resp, "reason", None)}
            try:
                out["method"] = getattr(req, "method", None)
                out["url"] = redact(str(getattr(req, "url", "") or "")) or None
            except Exception:
                pass
            try:
                body = resp.text
            except Exception:
                body = None
            if body:
                out["body"] = redact(re.sub(r"\s+", " ", body))[:600]
            return {k: v for k, v in out.items() if v not in (None, "")}
        code = getattr(e, "smtp_code", None)
        if isinstance(code, int):
            err = getattr(e, "smtp_error", b"")
            err = err.decode("utf-8", "replace") if isinstance(err, bytes) else str(err or "")
            return {"smtp_code": code, "body": redact(err)[:600]}
        if req is not None and _attr(req, "url") is not None:                  # délai dépassé, connexion refusée…
            return {k: v for k, v in {"method": _attr(req, "method"), "url": redact(str(req.url))}.items() if v}
    return None


# ── Écriture et purge ─────────────────────────────────────────────────────────

UPSERT = """
INSERT INTO error_log (source, level, category, message, detail, context, fingerprint, exc_type, location, version,
                       first_version)
VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
ON CONFLICT (fingerprint) DO UPDATE SET
  count = error_log.count + 1, last_seen = NOW(), message = EXCLUDED.message,
  detail = COALESCE(EXCLUDED.detail, error_log.detail), context = EXCLUDED.context,
  level = CASE WHEN error_log.level = 'error' THEN 'error' ELSE EXCLUDED.level END,
  exc_type = COALESCE(EXCLUDED.exc_type, error_log.exc_type), location = COALESCE(EXCLUDED.location, error_log.location),
  version = COALESCE(EXCLUDED.version, error_log.version), resolved_at = NULL
RETURNING id"""

EVENT = """
INSERT INTO error_log_events (log_id, message, context, breadcrumbs, http, env, detail)
VALUES (%s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb, %s)"""

DAY = """
INSERT INTO error_log_days (log_id, day, n) VALUES (%s, (NOW() AT TIME ZONE 'Europe/Paris')::date, 1)
ON CONFLICT (log_id, day) DO UPDATE SET n = error_log_days.n + 1"""

TRIM = """
DELETE FROM error_log_events WHERE log_id = %s AND id NOT IN
  (SELECT id FROM error_log_events WHERE log_id = %s ORDER BY at DESC, id DESC LIMIT %s)"""


def _json(v) -> str:
    return json.dumps(v, default=str, ensure_ascii=False)


def write(cur, entry: dict):
    """Ajoute l'entrée, ou incrémente celle qui a la même empreinte (et la rouvre si elle était résolue) ; garde le
    détail de l'occurrence (contexte, fil d'Ariane, réponse du service, environnement) et la compte dans sa journée."""
    env = entry.get("env") or {}
    ctx = dict(entry["context"])
    http = ctx.pop("http", None)
    cur.execute(UPSERT, [entry["source"], entry["level"], entry["category"], entry["message"], entry["detail"],
                         _json(entry["context"]), entry["fingerprint"], entry.get("exc_type"),
                         entry.get("location"), env.get("version"), env.get("version")])
    row = cur.fetchone()
    log_id = (row["id"] if isinstance(row, dict) else row[0]) if row else None
    if log_id is not None:
        detail = entry["detail"][-MAX_EVENT_DETAIL:] if entry.get("detail") else None
        cur.execute(EVENT, [log_id, entry["message"], _json(ctx), _json(entry.get("breadcrumbs") or []),
                            _json(http) if http else None, _json(env), detail])
        cur.execute(DAY, [log_id])
        cur.execute(TRIM, [log_id, log_id, MAX_EVENTS])
    return log_id


def purge(cur, keep_days: int = KEEP_DAYS, keep_open_days: int = KEEP_OPEN_DAYS, max_rows: int = MAX_ROWS) -> int:
    """Supprime les entrées de plus de 30 jours (une erreur non résolue récente reste), puis plafonne le nombre de lignes."""
    cur.execute("DELETE FROM error_log WHERE last_seen < NOW() - %s * interval '1 day' "
                "AND (resolved_at IS NOT NULL OR last_seen < NOW() - %s * interval '1 day')", [keep_days, keep_open_days])
    n = cur.rowcount
    cur.execute("DELETE FROM error_log WHERE id IN (SELECT id FROM error_log ORDER BY (resolved_at IS NULL) DESC, last_seen DESC "
                "OFFSET %s)", [max_rows])
    n += cur.rowcount
    cur.execute("DELETE FROM error_log_events WHERE at < NOW() - %s * interval '1 day'", [keep_open_days])
    cur.execute("DELETE FROM error_log_days WHERE day < CURRENT_DATE - %s", [keep_open_days])
    return n


class DbHandler(logging.Handler):
    """Écrit les WARNING et plus dans error_log. connect() renvoie une connexion psycopg2 neuve.

    Avec level=logging.INFO (le robot), les messages INFO ne sont pas écrits : ils forment le fil d'Ariane joint à
    l'erreur suivante du même fil d'exécution (« ce que faisait le robot juste avant »).

    - jamais d'exception vers l'appelant (le robot continue quoi qu'il arrive) ;
    - base injoignable : les entrées attendent dans une file bornée (les plus anciennes tombent), nouvel essai après
      retry_after secondes ;
    - rien de ce qui est loggé pendant l'écriture n'est repris (pas de récursion)."""

    def __init__(self, connect, source: str = "robot", level=logging.WARNING, maxlen: int = 500, retry_after: float = 60):
        super().__init__(level)
        self.connect, self.source, self.retry_after = connect, source, retry_after
        self.queue: deque = deque(maxlen=maxlen)
        self.down_until = 0.0
        self.last_error: str | None = None
        self._qlock = threading.Lock()
        self._wlock = threading.Lock()
        self._local = threading.local()

    def emit(self, record: logging.LogRecord):
        if getattr(self._local, "busy", False) or record.name.startswith("errorlog"):
            return
        if record.levelno < logging.WARNING:
            add_breadcrumb(record)
            return
        try:
            entry = entry_from_record(record, self.source)
        except Exception:
            return
        finally:
            add_breadcrumb(record)
        if entry is None:
            return
        with self._qlock:
            self.queue.append(entry)
        self.drain()

    def drain(self, force: bool = False) -> int:
        """Écrit ce qui attend. Renvoie le nombre d'entrées écrites."""
        if not self.queue or (not force and time.time() < self.down_until):
            return 0
        if not self._wlock.acquire(blocking=False):            # un autre fil écrit déjà : il videra la file
            return 0
        self._local.busy = True
        written = 0
        try:
            while True:
                with self._qlock:
                    batch = list(self.queue)[:50]
                if not batch:
                    break
                conn = self.connect()
                try:
                    with conn.cursor() as cur:
                        for e in batch:
                            write(cur, e)
                    conn.commit()
                finally:
                    try:
                        conn.close()
                    except Exception:
                        pass
                with self._qlock:
                    for _ in range(min(len(batch), len(self.queue))):
                        self.queue.popleft()
                written += len(batch)
            self.down_until, self.last_error = 0.0, None
        except Exception as e:                                   # base injoignable : on garde la file, on réessaiera
            self.down_until = time.time() + self.retry_after
            self.last_error = f"{type(e).__name__}: {redact(e)}"[:300]
        finally:
            self._local.busy = False
            self._wlock.release()
        return written

    def flush(self):
        try:
            self.drain()
        except Exception:
            pass

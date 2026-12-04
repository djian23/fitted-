"""Journal d'erreurs (page « Journal d'erreurs », /logs) : erreurs du robot et de l'API rassemblées, et alertes en cours
lues dans les tables existantes (tâches en échec, envois en erreur, pauses, robot hors ligne) sans les recopier.

- error_log : une ligne par empreinte (errorlog.py, identique dans api/ et worker/), secrets masqués avant écriture ;
- record() : écriture côté API (erreurs 500, webhooks refusés), ne lève jamais ;
- ErrorCapture : middleware ASGI qui enregistre une exception non gérée (route, méthode, jamais le corps ni les
  paramètres) puis la relance : la réponse reste celle d'avant (500 « Internal Server Error »).
"""
import csv
import io
import json
import re
import time
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

import errorlog
from db import count, cursor, execute, fetchall, fetchone, get_setting, is_demo

router = APIRouter()

WORKER_ONLINE_SECONDS = 180            # même seuil que Réglages (api/routers/settings.py)
PERIODS = {"24h": 1, "7j": 7, "30j": 30}
PARIS = ZoneInfo("Europe/Paris")
_purged_at = 0.0


# ── Écriture côté API ─────────────────────────────────────────────────────────

def record(level: str, category: str, message: str, detail: str | None = None, context: dict | None = None,
           base_message: str | None = None, exc_type: str = "", location: str | None = None,
           http: dict | None = None) -> None:
    """Ajoute (ou incrémente) une entrée du journal. Ne lève jamais : une base indisponible ne change pas la réponse."""
    global _purged_at
    try:
        entry = errorlog.make_entry("api", level, category, message, detail, context, exc_type=exc_type,
                                    base_message=base_message, location=location, http=http)
        with cursor() as cur:
            errorlog.write(cur, entry)
            if time.time() - _purged_at > 3600:
                errorlog.purge(cur)
                _purged_at = time.time()
    except Exception:
        pass


ROUTE_CATEGORIES = [("/api/contracts", "contrats"), ("/api/sign", "contrats"), ("/api/forms", "formulaires"),
                    ("/api/f/", "formulaires"), ("/api/searches", "recherche"), ("/api/unipile", "unipile"),
                    ("/api/mailbox", "email"), ("/api/settings/mail", "email"), ("/api/conversations", "email"),
                    ("/api/sequences", "email"), ("/api/matching", "api")]


def route_category(path: str) -> str:
    return next((c for prefix, c in ROUTE_CATEGORIES if path.startswith(prefix)), "api")


def _client(ua: str) -> str | None:
    """« Chrome · Android » : navigateur et système, sans le reste de l'en-tête User-Agent."""
    if not ua:
        return None
    browser = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("CriOS", "Chrome"),
                                   ("Chrome/", "Chrome"), ("Safari/", "Safari"), ("curl/", "curl"),
                                   ("python", "Python"), ("testclient", "Test")) if k.lower() in ua.lower()), None)
    system = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Mac OS", "Mac"),
                                  ("Windows", "Windows"), ("Linux", "Linux")) if k in ua), None)
    return " · ".join(x for x in (browser, system) if x) or ua[:60]


def _headers(scope: dict) -> dict:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}


def record_exception(scope: dict, exc: BaseException) -> None:
    """Erreur 500 : route, adresse appelée, noms des paramètres (jamais leurs valeurs ni le corps), durée, appareil."""
    try:
        route = scope.get("route")
        path = getattr(route, "path", None) or scope.get("path") or "?"     # modèle de route : /api/brands/{prospect_id}
        method = scope.get("method", "?")
        short = (str(exc).strip().splitlines() or [""])[0][:200]
        base = f"Erreur serveur sur {method} {path}"
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        h = _headers(scope)
        query = scope.get("query_string") or b""
        params = sorted({kv.split("=")[0] for kv in query.decode("latin-1").split("&") if kv})
        started = scope.get("fitted_started")
        ctx = {"route": path, "method": method, "path": scope.get("path"),
               "params": params or None, "path_params": sorted((scope.get("path_params") or {}).keys()) or None,
               "duration_ms": round((time.monotonic() - started) * 1000) if started else None,
               "client": _client(h.get("user-agent", "")), "page": _page(h.get("referer")),
               "request_id": scope.get("fitted_request_id"), "demo": True if is_demo() else None}
        record("error", route_category(path), f"{base} : {type(exc).__name__}{f' ({short})' if short else ''}", detail,
               {k: v for k, v in ctx.items() if v is not None}, base_message=base, exc_type=type(exc).__name__,
               location=errorlog.location(exc), http=errorlog.http_info(exc))
    except Exception:
        pass


def _page(referer: str | None) -> str | None:
    """Page du CRM d'où venait l'action (chemin seul, sans l'adresse du site ni les paramètres)."""
    if not referer:
        return None
    m = re.match(r"https?://[^/]+(/[^?#]*)", referer)
    return m.group(1)[:120] if m else None


class ErrorCapture:
    """Exception non gérée → journal d'erreurs, puis relancée telle quelle (la réponse 500 ne change pas)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        scope["fitted_started"] = time.monotonic()
        scope["fitted_request_id"] = uuid4().hex[:8]
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            record_exception(scope, exc)
            raise


# ── « Que faire ? » ───────────────────────────────────────────────────────────

S = {"mail": ("Ouvrir Réglages → Boîte mail", "/settings#mail"),
     "dm": ("Ouvrir Réglages → Messageries", "/settings#messageries"),
     "tools": ("Ouvrir Réglages → Outils de recherche", "/settings#outils"),
     "auto": ("Ouvrir Réglages → Automatisations", "/settings#automatisations"),
     "search": ("Ouvrir les recherches", "/search"),
     "inbox": ("Ouvrir l'inbox", "/inbox"),
     "contracts": ("Ouvrir les contrats", "/contracts"),
     "forms": ("Ouvrir les formulaires", "/forms")}

# (catégories concernées ou None pour toutes, motif cherché dans le message et le détail,
#  ce qui s'est passé, conséquence, que faire, réglage à ouvrir)
ADVICE = [
    (("webhook",), r"secret|refusé|invalide",
     "Un appel est arrivé sur l'adresse de webhook Unipile du CRM sans le bon secret : le CRM l'a refusé.",
     "Si l'appel venait bien d'Unipile, ses nouveaux messages ou changements de compte n'arrivent plus en direct. Le "
     "robot les rattrape quand même en interrogeant Unipile toutes les 10 minutes.",
     "Réenregistre les clés Unipile dans Réglages → Messageries : le CRM recrée ses webhooks avec le bon secret. Si les "
     "appels viennent d'ailleurs, ce n'est pas grave : ils sont refusés.", "dm"),
    (None, r"mot de passe d.application|application-specific password|5\.7\.9|534[ -]5|webloginrequired",
     "Gmail a refusé la connexion avec le mot de passe habituel du compte : il exige un mot de passe d'application.",
     "Aucun email ne part de cette boîte et ses réponses ne sont plus relevées. Les envois prévus attendent, rien n'est perdu.",
     "Crée un « mot de passe d'application » (compte Google → Sécurité → Validation en deux étapes → Mots de passe des "
     "applications), puis reconnecte la boîte avec ce code de 16 lettres. Le plus simple reste « Connecter Gmail ».", "mail"),
    (("email",), r"invalid_grant|token has been expired or revoked|révoqu|déconnect|reconnect",
     "Google a retiré l'accès du CRM à la boîte mail (mot de passe changé, accès révoqué ou connexion expirée).",
     "La boîte n'envoie plus et ses réponses ne sont plus relevées. Les envois prévus attendent, rien n'est perdu.",
     "Reconnecte la boîte : les envois reprennent tout seuls ensuite.", "mail"),
    (("email",), r"identifiants refusés|authentication failed|auth|535|username and password not accepted|login",
     "Le serveur mail a refusé l'identifiant ou le mot de passe de la boîte.",
     "Les envois de cette boîte sont en pause et ses réponses ne sont plus relevées. Les emails prévus attendent.",
     "Vérifie l'adresse et le mot de passe puis reconnecte la boîte. Avec Gmail, il faut un mot de passe d'application "
     "(ou « Connecter Gmail »).", "mail"),
    (("email",), r"spf|dkim|dmarc|blocked|bloqu|spam|5\.7\.1|550 5\.7",
     "Le serveur du destinataire (ou celui d'envoi) a rejeté des emails comme indésirables.",
     "Les envois de la boîte sont suspendus 24 h par précaution, pour protéger la réputation du domaine.",
     "Vérifie les enregistrements SPF, DKIM et DMARC du domaine d'envoi (un test sur mail-tester.com aide), baisse la "
     "limite d'envois par jour et évite les liens raccourcis. Les envois reprennent tout seuls après la pause.", "mail"),
    (("email",), r"quota|limit|421|452|4\.5\.3|too many|rate",
     "La boîte a atteint la limite d'envoi fixée par son fournisseur (Gmail, Outlook…).",
     "Les envois de cette boîte attendent la fin de la pause. Les autres boîtes continuent.",
     "Rien à faire : les envois reprennent tout seuls après la pause. Si ça revient souvent, baisse la limite par jour "
     "de la boîte.", "mail"),
    (("email",), r"trois adresses refusées|rebond|adresse (inconnue|rejetée|invalide)|user unknown|550|5\.1\.1|no such user",
     "Le serveur du destinataire a répondu que l'adresse n'existe pas.",
     "Ce prospect ne recevra pas l'email : il est mis dans la liste d'exclusion et ses relances s'arrêtent. Après trois "
     "refus d'affilée, la boîte est mise en pause 1 h par précaution.",
     "Rien à faire pour ce prospect. Si plusieurs adresses sont refusées d'affilée, vérifie la qualité de la dernière "
     "recherche.", "search"),
    (("email",), r"codec|encode|unicode|non ascii|retour à la ligne|mal formée",
     "L'email n'a pas pu être préparé : l'adresse ou le nom du destinataire contient un caractère que l'envoi n'accepte "
     "pas (accent dans l'adresse, retour à la ligne dans le nom).",
     "Cet email n'est pas parti. Les autres envois continuent normalement.",
     "Ouvre la fiche concernée (lien dans Contexte), corrige l'adresse ou le nom, puis relance l'étape.", None),
    (("email",), r"serveur d.envoi impossible|smtp.*(bloqu|refus)|railway bloque",
     "Le CRM n'arrive pas à joindre le serveur d'envoi SMTP : Railway bloque ces connexions hors offre Pro.",
     "Aucun email ne part par cette boîte tant qu'elle passe par SMTP.",
     "Connecte plutôt la boîte avec « Connecter Gmail » (pas de SMTP).", "mail"),
    (("email",), r"imap|lecture de la boîte|relevé",
     "La lecture des emails reçus s'est arrêtée en cours de route.",
     "Les réponses arrivées depuis ne sont pas encore dans l'inbox ; les envois ne sont pas touchés. Le robot reprend là "
     "où il s'est arrêté au prochain passage (toutes les 10 minutes).",
     "Si ça dure, vérifie que l'accès IMAP est activé (Gmail → Paramètres → Transfert et POP/IMAP) et que la boîte est "
     "toujours connectée.", "mail"),
    (("unipile", "linkedin", "whatsapp", "dm", "webhook"), r"reconnect|credentials|disconnected|permissions|stopped",
     "Le compte connecté par Unipile n'est plus utilisable : mot de passe changé, session expirée ou vérification demandée "
     "par le réseau.",
     "Les messages de ce compte sont en pause et ses nouvelles réponses n'arrivent plus. Les autres comptes continuent.",
     "Ouvre Réglages → Messageries et clique sur « Reconnecter » : ses envois reprennent ensuite.", "dm"),
    (("dm",), r"challenge|checkpoint|login_required|vérification|feedback_required|spam",
     "Instagram a demandé une vérification au compte d'envoi (activité jugée inhabituelle).",
     "Les DM Instagram sont en pause quelques heures pour protéger le compte. Les messages prévus attendent.",
     "Ouvre l'appli Instagram avec ce compte, valide la vérification, puis laisse la pause se terminer : les DM "
     "reprennent tout seuls.", "dm"),
    (None, r"apify|budgeterror|plafond (journalier|de dépense)",
     "Le plafond de dépense Apify du jour est atteint (ou le crédit Apify est épuisé).",
     "Les recherches TikTok sont arrêtées jusqu'à demain. Les autres sources continuent.",
     "Attends demain, ou augmente le plafond dans Réglages → Outils de recherche (et vérifie le crédit sur Apify).", "tools"),
    (("ia",), r"quota|429|rate|limit|too many",
     "Le fournisseur d'IA gratuite a refusé la demande : quota atteint.",
     "Aucune : le robot passe tout seul au fournisseur suivant. Les analyses peuvent juste prendre un peu plus de temps.",
     "Rien à faire. Si tous les fournisseurs sont en pause, ajoute la clé d'un autre fournisseur dans Réglages → Outils "
     "de recherche.", "tools"),
    (None, r"clé .*(refusée|invalide)|invalid api key|api key not valid|unauthorized|\b401\b|\b403\b|forbidden|invalid token",
     "Le service externe a refusé la clé d'accès enregistrée dans le CRM.",
     "Tout ce qui passe par ce service est arrêté (recherches, enrichissement ou analyses selon le service).",
     "Vérifie la clé (copiée sans espace, compte actif, crédit restant) ou régénère-la chez le fournisseur, puis "
     "enregistre-la à nouveau dans les réglages.", "tools"),
    (("recherche", "enrichissement"), r"quota|429|crédit|credit|payment|402|limit",
     "L'outil de recherche a refusé la demande : quota du jour ou crédit épuisé.",
     "La recherche en cours s'est arrêtée là : les prospects déjà trouvés sont gardés.",
     "Attends demain ou recharge le compte chez le fournisseur (HikerAPI, Outscraper, Apify), puis relance la recherche.",
     "tools"),
    (None, r"interrompu par un redémarrage",
     "Le robot a redémarré pendant la tâche (nouveau déploiement ou manque de mémoire).",
     "La tâche ne s'est pas terminée. Les tâches programmées repartent toutes seules ; une tâche lancée à la main, non.",
     "Relance-la dans Réglages → Automatisations. Si ça se répète, regarde la mémoire du service worker sur Railway.",
     "auto"),
    (("base",), r".",
     "La base de données n'a pas répondu à temps (redémarrage, saturation ou coupure réseau).",
     "Ce que faisait le robot à ce moment n'a pas abouti ; il réessaie au passage suivant.",
     "Vérifie que le service Postgres tourne sur Railway et qu'il reste de la place. Si ça ne s'est produit qu'une fois, "
     "marque l'erreur comme résolue.", None),
    (None, r"timeout|timed out|injoignable|connecterror|connection (reset|refused|aborted)|temporarily|503|502|504",
     "Le service externe n'a pas répondu à temps ou a coupé la connexion.",
     "L'action a été reportée, rien n'est perdu : le robot réessaie tout seul.",
     "Rien à faire en général. Si l'erreur revient pendant plus d'une journée, vérifie l'état du service ou ta connexion.",
     None),
]
DEFAULT_ADVICE = {
    "email": ("Un envoi ou une lecture d'email a échoué.", "Les envois ratés sont réessayés automatiquement.",
              "Vérifie que la boîte mail est connectée et pas en pause.", "mail"),
    "dm": ("Un DM Instagram n'a pas pu être envoyé ou lu.", "Le DM concerné est reporté ; les autres continuent.",
           "Vérifie l'état du compte Instagram dans Réglages → Messageries.", "dm"),
    "linkedin": ("Une action LinkedIn (invitation, message, lecture) a échoué.", "L'action concernée est reportée.",
                 "Vérifie l'état du compte LinkedIn dans Réglages → Messageries.", "dm"),
    "whatsapp": ("Un message WhatsApp n'a pas pu être envoyé ou lu.", "Le message concerné est reporté.",
                 "Vérifie l'état du compte WhatsApp dans Réglages → Messageries.", "dm"),
    "unipile": ("Un échange avec Unipile (LinkedIn, Instagram, WhatsApp) a échoué.", "L'action concernée est reportée.",
                "Vérifie les clés Unipile et l'état des comptes dans Réglages → Messageries.", "dm"),
    "recherche": ("Une recherche de prospects a rencontré un problème.",
                  "La recherche s'est arrêtée là ; les prospects déjà trouvés sont gardés.",
                  "Vérifie les clés des outils de recherche, puis relance la recherche.", "search"),
    "enrichissement": ("L'analyse automatique des fiches (site, Instagram, liens) a rencontré un problème.",
                       "Quelques fiches restent moins complètes pour l'instant.",
                       "Rien d'urgent : l'analyse reprendra au prochain passage du robot.", None),
    "ia": ("Une analyse par l'IA a échoué.", "Le robot change de fournisseur d'IA tout seul.",
           "Rien d'urgent. Vérifie les clés si ça dure.", "tools"),
    "contrats": ("Un email de contrat (envoi, rappel, code de signature) n'est pas parti.",
                 "Le signataire n'a pas reçu ce message ; le robot réessaie.",
                 "Vérifie que la boîte mail est connectée : les emails de contrat partent par elle.", "contracts"),
    "formulaires": ("Un lien de formulaire n'a pas pu être créé ou lu.",
                    "Le message part sans le lien personnel, ou le formulaire n'est pas rattaché.",
                    "Ouvre le formulaire concerné et vérifie qu'il est publié.", "forms"),
    "webhook": ("Un événement reçu d'un service externe n'a pas pu être traité.",
                "L'événement est gardé et rattrapé par l'interrogation régulière.",
                "Vérifie la configuration des webhooks dans Réglages → Messageries.", "dm"),
    "api": ("Le CRM a planté en répondant à une action dans l'interface (bug du CRM).",
            "L'action demandée n'a pas abouti : tu as vu un message d'erreur à l'écran. Le reste du CRM fonctionne.",
            "Copie le rapport complet (bouton en haut) et envoie-le à la personne qui maintient le CRM.", None),
    "systeme": ("Le robot a rencontré un problème inattendu.",
                "La tâche concernée s'est arrêtée ; elle repartira au prochain passage.",
                "Si ça se répète, copie le rapport complet et envoie-le à la personne qui maintient le CRM.", None),
}


def explain(entry: dict) -> dict:
    """Ce qui s'est passé, conséquence, que faire (en français) et réglage à ouvrir, selon la catégorie et le texte."""
    cat = entry.get("category") or "systeme"
    text = f"{entry.get('message') or ''}\n{(entry.get('detail') or '')[-1500:]}".lower()
    for cats, pattern, what, impact, tip, where in ADVICE:
        if (cats is None or cat in cats) and re.search(pattern, text):
            return {"what": what, "impact": impact, "fix": tip, "action": _action(where)}
    what, impact, tip, where = DEFAULT_ADVICE.get(cat, DEFAULT_ADVICE["systeme"])
    return {"what": what, "impact": impact, "fix": tip, "action": _action(where)}


def advice(entry: dict) -> dict:
    """Conseil seul (texte et réglage), pour les écrans qui n'affichent que « Que faire ? »."""
    e = explain(entry)
    return {"text": e["fix"], "action": e["action"]}


def _action(where):
    return {"label": S[where][0], "to": S[where][1]} if where else None


# ── Robot et alertes en cours ─────────────────────────────────────────────────

def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def worker_state() -> dict:
    """Robot en ligne (battement de cœur de moins de 3 minutes), vu pour la dernière fois, dernière tâche."""
    if is_demo():
        import demo
        now = datetime.now(timezone.utc)
        w = demo.settings()["worker"]
        return {"online": True, "seen_at": w["seen_at"], "offline_since": None,
                "last_job": {"id": "poll_replies", "label": "Lecture des réponses", "ok": True,
                             "at": (now - timedelta(minutes=3)).isoformat()}}
    w, _ = get_setting("worker_status")
    seen = w.get("seen_at")
    online = bool(seen) and (datetime.now(timezone.utc) - datetime.fromisoformat(seen)).total_seconds() < WORKER_ONLINE_SECONDS
    last = w.get("last_job")
    manual = fetchone("SELECT job, status, finished_at FROM job_requests WHERE finished_at IS NOT NULL "
                      "ORDER BY finished_at DESC LIMIT 1")
    if manual and (not last or _iso(manual["finished_at"]) > (last.get("at") or "")):
        last = {"id": manual["job"], "label": errorlog.JOBS.get(manual["job"], (manual["job"],))[0],
                "at": _iso(manual["finished_at"]), "ok": manual["status"] == "done", "manual": True}
    return {"online": online, "seen_at": seen, "offline_since": None if online else seen, "last_job": last}


def alerts(worker: dict | None = None) -> list[dict]:
    """Alertes en cours, lues dans les tables existantes (rien n'est recopié dans error_log)."""
    now = datetime.now(timezone.utc)
    out = []

    def add(key, level, category, title, message, action=None, since=None, until=None, items=None):
        out.append({"key": key, "level": level, "category": category, "title": title, "message": message,
                    "action": _action(action), "since": _iso(since), "until": _iso(until), "items": items or []})

    w = worker or worker_state()
    if not w["online"]:
        add("worker", "error", "systeme", "Le robot est hors ligne",
            "Plus rien ne part : ni recherches, ni emails, ni lecture des réponses. Vérifie le service worker sur Railway "
            "(onglet Deployments) et relance-le si besoin." if w.get("seen_at") else
            "Le robot ne s'est encore jamais signalé. Vérifie que le service worker est déployé sur Railway, avec les "
            "mêmes variables DATABASE_URL et SECRETS_KEY que l'API.", since=w.get("seen_at"))

    # Boîtes mail en pause (une par boîte), ou l'ancienne boîte unique
    rows = fetchall("SELECT id, email, health, last_poll_error, last_poll_at, active, disconnected_at FROM mail_accounts "
                    "ORDER BY is_default DESC, created_at")
    nowiso = now.isoformat()
    for r in rows:
        h = r["health"] or {}
        if (h.get("paused_until") or "") > nowiso:
            add(f"mail:{r['id']}", "error", "email", f"Envois d'emails en pause depuis {r['email']}",
                f"{h.get('message') or h.get('state') or 'Pause.'} Les envois reprennent tout seuls à la fin de la pause.",
                "mail", since=h.get("at"), until=h["paused_until"])
        if r["active"] and not r["disconnected_at"] and r["last_poll_error"]:
            add(f"poll:{r['id']}", "warning", "email", f"Lecture des réponses en erreur pour {r['email']}",
                r["last_poll_error"], "mail", since=r["last_poll_at"])
    if not rows:
        h, _ = get_setting("mail_health")
        if (h.get("paused_until") or "") > nowiso:
            add("mail", "error", "email", "Envois d'emails en pause",
                f"{h.get('message') or h.get('state')} Les envois reprennent tout seuls à la fin de la pause.", "mail",
                since=h.get("at"), until=h["paused_until"])

    h, _ = get_setting("dm_health")
    if (h.get("paused_until") or "") > nowiso:
        add("dm", "warning", "dm", "DM Instagram en pause", f"{h.get('message') or 'Pause.'} Les DM reprennent tout "
            "seuls à la fin de la pause.", "dm", since=h.get("at"), until=h["paused_until"])

    try:
        from routers.unipile import alerts as unipile_alerts
        for a in unipile_alerts():
            cat = {"LINKEDIN": "linkedin", "WHATSAPP": "whatsapp", "INSTAGRAM": "dm"}.get(a.get("provider"), "unipile")
            reconnect = a["state"] == "reconnect"
            add(f"unipile:{a.get('provider')}:{a.get('name')}", "error" if reconnect else "warning", cat,
                f"{'Compte à reconnecter' if reconnect else 'Compte en pause'} : {a.get('name') or a.get('provider')}",
                a["message"], "dm", until=a.get("until"))
    except Exception:
        pass

    try:
        from routers.settings import tiktok_block
        t = tiktok_block()
        if t["daily_budget_usd"] > 0 and t["spent_today_usd"] >= t["daily_budget_usd"]:
            add("apify", "warning", "recherche", "Plafond Apify du jour atteint",
                f"{t['spent_today_usd']:.2f} $ dépensés sur {t['daily_budget_usd']:.2f} $ : les recherches TikTok "
                "reprennent demain, ou dès que tu augmentes le plafond.", "tools")
    except Exception:
        pass

    llm, _ = get_setting("llm_state")
    if (llm.get("paused_until") or "") > nowiso:
        add("llm", "warning", "ia", "IA gratuite en pause", f"Tous les fournisseurs ont atteint leur quota : l'analyse "
            f"reprend toute seule. {llm.get('last_error') or ''}".strip(), "tools", until=llm["paused_until"])

    for j in fetchall("""SELECT * FROM (SELECT DISTINCT ON (job) job, status, error, finished_at FROM job_requests
                         ORDER BY job, requested_at DESC) t
                         WHERE status = 'failed' AND finished_at > NOW() - interval '7 days' ORDER BY finished_at DESC"""):
        label = errorlog.JOBS.get(j["job"], (j["job"],))[0]
        add(f"job:{j['job']}", "error", errorlog.JOBS.get(j["job"], ("", "systeme"))[1], f"Tâche « {label} » en échec",
            j["error"] or "Erreur inconnue", "auto", since=j["finished_at"])

    searches = fetchall("SELECT id, target, domaine, error, finished_at FROM searches WHERE status = 'failed' "
                        "AND COALESCE(finished_at, created_at) > NOW() - interval '7 days' ORDER BY finished_at DESC NULLS LAST LIMIT 5")
    if searches:
        add("searches", "warning", "recherche", f"{len(searches)} recherche{'s' if len(searches) > 1 else ''} en échec cette semaine",
            searches[0]["error"] or "Erreur inconnue", "search", since=searches[0]["finished_at"],
            items=[{"label": f"{'Marques' if s['target'] == 'brand' else 'Créateurs'} · {s['domaine']}", "error": s["error"],
                    "at": _iso(s["finished_at"]), "to": "/search"} for s in searches])

    msgs = fetchall("""
        SELECT m.id, m.type, m.status, m.error, m.to_email, COALESCE(m.sent_at, m.created_at) AS at, m.brand_id, m.creator_id,
               b.nom AS brand_nom, COALESCE('@' || c.instagram_handle, '@' || c.tiktok_handle) AS creator_nom
        FROM messages m LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id
        WHERE m.direction = 'outbound' AND (m.status IN ('failed', 'bounced', 'error') OR (m.status = 'queued' AND m.error IS NOT NULL))
          AND COALESCE(m.sent_at, m.created_at) > NOW() - interval '7 days'
        ORDER BY at DESC LIMIT 50""")
    if msgs:
        bounced = sum(m["status"] == "bounced" for m in msgs)
        failed = len(msgs) - bounced
        parts = ([f"{failed} envoi{'s' if failed > 1 else ''} raté{'s' if failed > 1 else ''}"] if failed else []) + \
                ([f"{bounced} rebond{'s' if bounced > 1 else ''}"] if bounced else [])
        add("messages", "warning", "email", f"Envois en erreur cette semaine : {' et '.join(parts)}",
            "Un rebond (adresse inexistante) arrête les relances du prospect, rien à faire. Un envoi raté est réessayé, "
            "sinon ouvre la fiche pour vérifier l'adresse.", "inbox", since=msgs[0]["at"],
            items=[{"label": m["brand_nom"] or m["creator_nom"] or m["to_email"] or "Message",
                    "error": ("Rebond : " if m["status"] == "bounced" else "") + (m["error"] or m["status"]),
                    "at": _iso(m["at"]), "kind": "brand" if m["brand_id"] else "creator" if m["creator_id"] else None,
                    "id": str(m["brand_id"] or m["creator_id"]) if (m["brand_id"] or m["creator_id"]) else None,
                    "channel": m["type"]} for m in msgs[:8]])

    ev = fetchone("SELECT COUNT(*) AS n, MAX(processed_at) AS at, (ARRAY_AGG(error ORDER BY processed_at DESC))[1] AS error "
                  "FROM unipile_events WHERE status = 'failed' AND processed_at > NOW() - interval '24 hours'")
    if ev and ev["n"]:
        add("unipile_events", "warning", "webhook", f"{ev['n']} événement{'s' if ev['n'] > 1 else ''} Unipile non traité{'s' if ev['n'] > 1 else ''} (24 h)",
            ev["error"] or "Erreur inconnue", "dm", since=ev["at"])

    rank = {"error": 0, "warning": 1}
    return sorted(out, key=lambda a: rank[a["level"]])


# ── Liste, filtres, compteurs ─────────────────────────────────────────────────

def _where(source=None, level=None, category=None, status="open", period=None, q=None, skip=()):
    conds, params = [], []
    if source and "source" not in skip:
        conds.append("source = %s"); params.append(source)
    if level and "level" not in skip:
        conds.append("level = %s"); params.append(level)
    if category and "category" not in skip:
        conds.append("category = %s"); params.append(category)
    if status == "open":
        conds.append("resolved_at IS NULL")
    elif status == "resolved":
        conds.append("resolved_at IS NOT NULL")
    if period in PERIODS:
        conds.append("last_seen >= NOW() - %s * interval '1 day'"); params.append(PERIODS[period])
    if q:
        conds.append("(message ILIKE %s OR detail ILIKE %s OR context::text ILIKE %s)")
        like = f"%{q.strip()}%"
        params += [like, like, like]
    return ("WHERE " + " AND ".join(conds)) if conds else "", params


def _row(r: dict, full: bool = False, subject: str | None = None) -> dict:
    out = {k: r.get(k) for k in ("id", "source", "level", "category", "message", "count", "first_seen", "last_seen",
                                 "resolved_at", "context", "exc_type", "location", "version", "first_version")}
    out["category_label"] = errorlog.CATEGORIES.get(r["category"], r["category"])
    out["subject"] = subject
    if full:
        out["detail"] = r["detail"]
        out["advice"] = advice(r)
        out["explain"] = explain(r)
    return out


def _uuid(v) -> str | None:
    try:
        return str(UUID(str(v)))
    except (ValueError, TypeError):
        return None


def _names(contexts: list[dict]) -> dict:
    """Noms des fiches citées dans les contextes : {(kind, id): « Maison Alba » ou « @lea »} en deux requêtes."""
    ids = {"brand": set(), "creator": set()}
    for c in contexts:
        if c.get("prospect_kind") in ids and _uuid(c.get("prospect_id")):
            ids[c["prospect_kind"]].add(_uuid(c["prospect_id"]))
    out = {}
    if ids["brand"]:
        for b in fetchall("SELECT id, nom FROM brands WHERE id = ANY(%s::uuid[])", [list(ids["brand"])]):
            out[("brand", str(b["id"]))] = b["nom"]
    if ids["creator"]:
        for c in fetchall("SELECT id, instagram_handle, tiktok_handle FROM creators WHERE id = ANY(%s::uuid[])",
                          [list(ids["creator"])]):
            out[("creator", str(c["id"]))] = "@" + (c["instagram_handle"] or c["tiktok_handle"] or "?")
    return out


def subject(ctx: dict, names: dict) -> str | None:
    """Ce qui est concerné, en quelques mots : fiche, boîte mail, compte, recherche, page ou tâche."""
    ctx = ctx or {}
    parts = []
    name = names.get((ctx.get("prospect_kind"), _uuid(ctx.get("prospect_id")) or ""))
    if name:
        parts.append(name)
    if ctx.get("mail_account"):
        parts.append(ctx["mail_account"])
    if ctx.get("account_name") or ctx.get("unipile_account"):
        prov = {"LINKEDIN": "LinkedIn", "INSTAGRAM": "Instagram", "WHATSAPP": "WhatsApp"}.get(ctx.get("provider"), "")
        parts.append(" ".join(x for x in (f"Compte {prov}".strip(), ctx.get("account_name") or ctx["unipile_account"]) if x))
    if ctx.get("search_id") and not parts:
        parts.append(f"Recherche {ctx.get('target') == 'creator' and 'créateurs' or 'marques'}"
                     f"{' · ' + ctx['domaine'] if ctx.get('domaine') else ''}")
    if ctx.get("route") and not parts:
        parts.append(f"{ctx.get('method', '')} {ctx['route']}".strip())
    if ctx.get("job") and not parts:
        parts.append(f"Tâche « {errorlog.JOBS.get(ctx['job'], (ctx['job'],))[0]} »")
    return " · ".join(parts) or None


Source = Optional[Literal["robot", "api"]]
Level = Optional[Literal["error", "warning"]]
Status = Literal["open", "resolved", "all"]
Period = Literal["24h", "7j", "30j", "all"]


@router.get("")
def list_logs(source: Source = None, level: Level = None, category: Optional[str] = None, status: Status = "open",
              period: Period = "7j", q: Optional[str] = Query(None, max_length=200), page: int = Query(1, ge=1),
              limit: int = Query(30, ge=1, le=100)):
    f = dict(source=source, level=level, category=category, status=status, period=period, q=q)
    where, params = _where(**f)
    total = count(f"SELECT COUNT(*) FROM error_log {where}", params)
    rows = fetchall(f"SELECT * FROM error_log {where} ORDER BY last_seen DESC LIMIT %s OFFSET %s",
                    params + [limit, (page - 1) * limit])
    counts = {}
    for dim in ("category", "level", "source"):
        w, p = _where(**f, skip=(dim,))
        counts[dim] = {r["k"]: r["n"] for r in fetchall(f"SELECT {dim} AS k, COUNT(*) AS n FROM error_log {w} GROUP BY {dim}", p)}
    names = _names([r["context"] or {} for r in rows])
    today = {str(r["log_id"]): r["n"] for r in fetchall(
        "SELECT log_id, n FROM error_log_days WHERE day = (NOW() AT TIME ZONE 'Europe/Paris')::date AND log_id = ANY(%s::uuid[])",
        [[str(r["id"]) for r in rows]])} if rows else {}
    data = []
    for r in rows:
        d = _row(r, subject=subject(r["context"], names))
        d["today"] = today.get(str(r["id"]), 0)
        data.append(d)
    return {"data": data, "total": total, "page": page, "pages": max(1, -(-total // limit)),
            "counts": counts, "categories": errorlog.CATEGORIES}


@router.get("/summary")
def summary():
    """Pour le menu : erreurs non résolues des dernières 24 h ; état du robot."""
    row = fetchone("SELECT COUNT(*) FILTER (WHERE level = 'error') AS errors, COUNT(*) FILTER (WHERE level = 'warning') AS warnings "
                   "FROM error_log WHERE resolved_at IS NULL AND last_seen >= NOW() - interval '24 hours'")
    w = worker_state()
    return {"unresolved_24h": row["errors"], "warnings_24h": row["warnings"], "worker": w,
            "last_activity": w.get("seen_at")}


@router.get("/alerts")
def current_alerts():
    w = worker_state()
    return {"worker": w, "alerts": alerts(w)}


@router.get("/export")
def export(source: Source = None, level: Level = None, category: Optional[str] = None, status: Status = "all",
           period: Period = "30j", q: Optional[str] = Query(None, max_length=200)):
    where, params = _where(source=source, level=level, category=category, status=status, period=period, q=q)
    rows = fetchall(f"SELECT * FROM error_log {where} ORDER BY last_seen DESC LIMIT 5000", params)
    buf = io.StringIO()
    out = csv.writer(buf, delimiter=";")
    out.writerow(["Dernière fois", "Première fois", "Occurrences", "Niveau", "Catégorie", "Source", "Message",
                  "Concerné", "Ce qui s'est passé", "Que faire", "Emplacement", "Type d'erreur", "Version",
                  "Résolue le", "Contexte", "Détail technique"])
    names = _names([r["context"] or {} for r in rows])
    for r in rows:
        e = explain(r)
        out.writerow([_iso(r["last_seen"]), _iso(r["first_seen"]), r["count"],
                      "Erreur" if r["level"] == "error" else "Avertissement",
                      errorlog.CATEGORIES.get(r["category"], r["category"]), "Robot" if r["source"] == "robot" else "API",
                      r["message"], subject(r["context"], names) or "", e["what"], e["fix"], r.get("location") or "",
                      r.get("exc_type") or "", r.get("version") or "",
                      _iso(r["resolved_at"]) or "", json.dumps(r["context"], ensure_ascii=False, default=str),
                      (r["detail"] or "")[-2000:]])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="journal-erreurs-fitted.csv"'})


class ResolveAll(BaseModel):
    source: Source = None
    level: Level = None
    category: Optional[str] = None
    period: Period = "all"
    q: Optional[str] = None


@router.post("/resolve-all")
def resolve_all(body: ResolveAll):
    where, params = _where(**body.model_dump(), status="open")
    n = count(f"WITH r AS (UPDATE error_log SET resolved_at = NOW() {where} RETURNING 1) SELECT COUNT(*) FROM r", params)
    return {"resolved": n}


def _get(log_id: UUID) -> dict:
    r = fetchone("SELECT * FROM error_log WHERE id = %s", [str(log_id)])
    if not r:
        raise HTTPException(404, "Entrée introuvable")
    return r


def _links(ctx: dict) -> list[dict]:
    """Liens du contexte : fiche prospect, séquence, recherche, boîte mail, compte Unipile, tâche."""
    links = []
    kind, pid = ctx.get("prospect_kind"), ctx.get("prospect_id")
    if kind in ("brand", "creator") and pid:
        try:
            p = fetchone(f"SELECT * FROM {'brands' if kind == 'brand' else 'creators'} WHERE id = %s", [str(UUID(str(pid)))])
        except ValueError:
            p = None
        if p:
            name = p.get("nom") if kind == "brand" else ("@" + (p.get("instagram_handle") or p.get("tiktok_handle") or "?"))
            links.append({"type": "prospect", "kind": kind, "id": str(p["id"]), "label": f"Fiche {name}"})
    if ctx.get("sequence_id"):
        try:
            s = fetchone("SELECT id, nom FROM sequences WHERE id = %s", [str(UUID(str(ctx["sequence_id"])))])
        except ValueError:
            s = None
        if s:
            links.append({"type": "link", "to": f"/sequences?edit={s['id']}", "label": f"Séquence « {s['nom']} »"})
    if ctx.get("search_id"):
        links.append({"type": "link", "to": "/search", "label": "Recherches"})
    if ctx.get("mail_account") or ctx.get("mail_account_id"):
        email = ctx.get("mail_account")
        if not email and ctx.get("mail_account_id"):
            try:
                email = (fetchone("SELECT email FROM mail_accounts WHERE id = %s", [str(UUID(str(ctx["mail_account_id"])))])
                         or {}).get("email")
            except ValueError:
                email = None
        links.append({"type": "link", "to": "/settings#mail", "label": f"Boîte {email}" if email else "Boîtes mail"})
    if ctx.get("unipile_account"):
        links.append({"type": "link", "to": "/settings#messageries",
                      "label": f"Compte {ctx.get('account_name') or ctx['unipile_account']}"})
    if ctx.get("job"):
        links.append({"type": "link", "to": "/settings#automatisations",
                      "label": f"Tâche « {errorlog.JOBS.get(ctx['job'], (ctx['job'],))[0]} »"})
    if ctx.get("contract_id"):
        links.append({"type": "link", "to": "/contracts", "label": "Contrats"})
    return links


_FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+), in ([^\n]+)\n(?:[ \t]{4,}(\S[^\n]*)\n)?', re.M)


def _frame_path(path: str) -> tuple[str, bool]:
    """Chemin lisible et « code du CRM ? » (sinon bibliothèque ou Python)."""
    m = re.search(r"(?:site|dist)-packages/(.+)$", path)
    if m:
        return m.group(1), False
    if re.search(r"/lib/python3\.\d+/", path) or path.startswith("<"):
        return re.sub(r"^.*/lib/python3\.\d+/", "", path), False
    for root in ("/app/", "/api/", "/worker/"):
        if root in path:
            return path.rsplit(root, 1)[1], True
    return "/".join(path.split("/")[-2:]), True


def frames(detail: str | None) -> list[dict]:
    """Lignes de la trace, de l'appel le plus ancien au plus récent ; app=True pour le code du CRM."""
    out = []
    for m in _FRAME.finditer(detail or ""):
        file, app = _frame_path(m.group(1))
        out.append({"file": file, "line": int(m.group(2)), "fn": m.group(3).strip(), "code": (m.group(4) or "").strip(),
                    "app": app})
    return out


def exceptions(detail: str | None) -> list[str]:
    """Exceptions de la trace (« KeyError: 'score' »), la cause d'abord quand il y en a plusieurs."""
    out = []
    for line in (detail or "").splitlines():
        if line and not line[0].isspace() and not line.startswith(("Traceback", "During handling", "The above exception",
                                                                    "Stack (most recent")) and ":" in line[:120]:
            out.append(line.strip()[:400])
    return out


def _days(log_id) -> list[dict]:
    rows = {r["day"].isoformat(): r["n"] for r in fetchall(
        "SELECT day, n FROM error_log_days WHERE log_id = %s AND day > (NOW() AT TIME ZONE 'Europe/Paris')::date - 14",
        [str(log_id)])}
    today = datetime.now(timezone.utc).astimezone(PARIS).date()
    return [{"day": d.isoformat(), "n": rows.get(d.isoformat(), 0)}
            for d in (today - timedelta(days=i) for i in range(13, -1, -1))]


def _related(r: dict) -> list[dict]:
    """Autres erreurs non résolues sur la même fiche, la même boîte ou le même compte (7 derniers jours)."""
    ctx = r["context"] or {}
    keys = [(k, ctx[k]) for k in ("prospect_id", "mail_account", "unipile_account", "search_id") if ctx.get(k)]
    if not keys:
        return []
    cond = " OR ".join("context->>%s = %s" for _ in keys)
    rows = fetchall(f"SELECT id, level, category, message, count, last_seen FROM error_log WHERE id <> %s AND resolved_at IS NULL "
                    f"AND last_seen >= NOW() - interval '7 days' AND ({cond}) ORDER BY last_seen DESC LIMIT 5",
                    [str(r["id"]), *[x for kv in keys for x in kv]])
    return [{**x, "category_label": errorlog.CATEGORIES.get(x["category"], x["category"])} for x in rows]


@router.get("/{log_id}")
def detail(log_id: UUID):
    """Tout ce qu'on sait d'une erreur : en clair (ce qui s'est passé, conséquence, que faire), où dans le code, la
    réponse du service, le contexte, ce que faisait le robot juste avant, chaque occurrence récente, l'environnement."""
    r = _get(log_id)
    events = fetchall("SELECT id, at, message, context, breadcrumbs, http, env, detail FROM error_log_events "
                      "WHERE log_id = %s ORDER BY at DESC, id DESC LIMIT %s", [str(log_id), errorlog.MAX_EVENTS])
    ctx = r["context"] or {}
    names = _names([ctx, *[e["context"] or {} for e in events]])
    last = events[0] if events else {}
    days = _days(log_id)
    span = max(1.0, ((r["last_seen"] - r["first_seen"]).total_seconds()) / 86400)
    trace = r["detail"]
    return {**_row(r, full=True, subject=subject(ctx, names)), "links": _links(ctx),
            "frames": frames(trace), "exceptions": exceptions(trace),
            "http": (last.get("http") if last else None) or ctx.get("http"),
            "breadcrumbs": last.get("breadcrumbs") or [], "env": last.get("env") or {},
            "days": days, "today": days[-1]["n"], "per_day": round(r["count"] / span, 1) if r["count"] > 1 else None,
            "events": [{"id": e["id"], "at": e["at"], "message": e["message"], "context": e["context"] or {},
                        "subject": subject(e["context"] or {}, names), "http": e["http"], "env": e["env"] or {},
                        "breadcrumbs": e["breadcrumbs"] or [], "has_detail": bool(e["detail"])} for e in events],
            "related": _related(r)}


@router.get("/{log_id}/events/{event_id}")
def event_detail(log_id: UUID, event_id: int):
    """Trace d'une occurrence précise (elle peut différer de la dernière)."""
    e = fetchone("SELECT * FROM error_log_events WHERE id = %s AND log_id = %s", [event_id, str(log_id)])
    if not e:
        raise HTTPException(404, "Occurrence introuvable")
    return {**e, "frames": frames(e["detail"]), "exceptions": exceptions(e["detail"])}


@router.post("/{log_id}/resolve")
def resolve(log_id: UUID):
    _get(log_id)
    return _row(execute("UPDATE error_log SET resolved_at = COALESCE(resolved_at, NOW()) WHERE id = %s RETURNING *",
                        [str(log_id)]))


@router.post("/{log_id}/reopen")
def reopen(log_id: UUID):
    _get(log_id)
    return _row(execute("UPDATE error_log SET resolved_at = NULL WHERE id = %s RETURNING *", [str(log_id)]))

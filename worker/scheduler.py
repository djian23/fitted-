import logging
import os
from datetime import datetime, timezone

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

JOB_LABELS = {
    "enrich_websites": "Analyse des sites",
    "score_all": "Calcul des scores",
    "send_sequences": "Envois et relances",
    "poll_replies": "Lecture des réponses",
    "recurring_searches": "Recherches récurrentes",
    "analyse_ia": "Analyse IA des prospects",
}


def create_scheduler() -> BlockingScheduler:
    s = BlockingScheduler(timezone="Europe/Paris", job_defaults={"coalesce": True, "max_instances": 1})
    jobs = [
        ("tick",               _tick,                   dict(trigger="interval", seconds=10)),
        ("outbox",             _outbox,                 dict(trigger="interval", seconds=15)),
        ("contract_mails",     _contract_mails,         dict(trigger="interval", seconds=15)),
        ("heartbeat",          _heartbeat,              dict(trigger="interval", minutes=1, next_run_time=datetime.now(timezone.utc))),
        ("score_all",          _score_all,              dict(trigger="interval", minutes=5)),
        ("poll_replies",       _poll_replies,           dict(trigger="interval", minutes=10)),
        ("enrich_websites",    _enrich_websites,        dict(trigger="interval", minutes=30)),
        ("send_sequences",     _send_sequences_on_time, dict(trigger=CronTrigger(day_of_week="mon-fri", hour="9-17", minute="*/15"))),
        ("reply_reminders",    _reply_reminders,        dict(trigger="interval", minutes=15)),
        ("recurring_searches", _recurring,              dict(trigger=CronTrigger(hour=2, minute=30))),
        ("analyse_ia",         _analyse,                dict(trigger="interval", minutes=20)),
        # Unipile (LinkedIn, Instagram, WhatsApp) : envois espacés au hasard, jamais à heure fixe (jitter)
        ("unipile_events",     _unipile_events,         dict(trigger="interval", seconds=15)),
        ("unipile_poll",       _unipile_poll,           dict(trigger="interval", minutes=10, jitter=240)),
        ("unipile_sends",      _unipile_sends,          dict(trigger="interval", minutes=6, jitter=200)),
    ]
    for job_id, fn, opts in jobs:
        s.add_job(_job(job_id, fn), id=job_id, name=fn.__name__, **opts)
    s.add_listener(_job_event, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    return s


def _job(job_id: str, fn):
    """Tâche programmée : contexte « tâche » pour tout ce qu'elle logge, fil d'Ariane remis à zéro, et en cas de plantage
    une seule entrée au journal, avec la tâche, sa durée et ce qu'elle faisait juste avant (APScheduler ne la
    réenregistre pas : l'exception est marquée)."""
    def run():
        import time
        import errorlog
        label, category = errorlog.JOBS.get(job_id, (job_id, "systeme"))
        errorlog.reset_breadcrumbs()
        started = time.monotonic()
        with errorlog.scope(job=job_id, job_started=datetime.now(timezone.utc).isoformat(timespec="seconds")):
            try:
                return fn()
            except Exception as e:
                logger.exception(f"La tâche « {label} » a planté",
                                 extra=errorlog.ctx(category=category, duration_s=round(time.monotonic() - started, 1)))
                try:
                    e._fitted_logged = True
                except Exception:
                    pass
                raise
    run.__name__ = fn.__name__
    run.__wrapped__ = fn
    return run


# Dernière tâche « visible » terminée (journal d'erreurs : « dernière tâche du robot ») ; les tâches qui tournent
# toutes les quelques secondes ne comptent pas.
QUIET_JOBS = {"tick", "outbox", "contract_mails", "heartbeat", "unipile_events"}
_last_job: dict | None = None


def _job_event(event):
    global _last_job
    if event.job_id in QUIET_JOBS:
        return
    from errorlog import JOBS
    _last_job = {"id": event.job_id, "label": JOBS.get(event.job_id, (event.job_id,))[0],
                 "at": datetime.now(timezone.utc).isoformat(), "ok": event.exception is None}


def _enrich_websites():
    from enrichment.website import enrich_brands
    from enrichment.scoring import score_all
    from enrichment.profiles import enrich_brand_instagram, enrich_creator_links
    done = enrich_brands(limit=40)
    done += enrich_brand_instagram(limit=20)
    done += enrich_creator_links(limit=40)
    if done:
        score_all()


def _analyse():
    """Avis de l'IA (modèles gratuits, avec rotation) puis recalcul des scores."""
    from enrichment.ai import analyse
    from enrichment.scoring import score_all
    if analyse():
        score_all()


def _score_all():
    from enrichment.scoring import score_all
    score_all()


def _send_sequences():
    from outreach.sequences import auto_enroll, process_sequences
    from outreach import unipile_send
    auto_enroll()
    process_sequences()
    unipile_send.process(budget=1)       # lancement à la main : un envoi par compte au plus, heures ouvrées seulement


def _unipile_sends():
    """LinkedIn, Instagram et WhatsApp par Unipile : quelques envois par compte, jours ouvrés 9 h - 18 h (Paris)."""
    from outreach import unipile_send
    if unipile_send.configured():
        unipile_send.process()


def _unipile_events():
    """Événements reçus par le webhook Unipile (messages, invitations acceptées, état des comptes)."""
    from outreach import unipile_inbox
    unipile_inbox.process_events()


def _unipile_poll():
    """Repli du webhook : messages récents, état des comptes, relations LinkedIn de temps en temps."""
    from outreach import unipile_inbox
    unipile_inbox.poll()


def _send_sequences_on_time():
    """Créneau automatique : seulement un jour ouvré, hors jours fériés français (le lancement à la main reste possible)."""
    from calendar_fr import is_office_time
    if not is_office_time():
        logger.info("Jour férié ou hors heures de bureau (Paris) : pas d'envoi de séquence")
        return
    _send_sequences()


def _reply_reminders():
    """Réponse positive sans réponse depuis 2 heures ouvrées : tâche « Répondre aujourd'hui »."""
    from outreach.followups import reply_reminders
    reply_reminders()


def _suggest_replies():
    """« Suggérer une réponse » demandé depuis la boîte de réception (IA gratuite)."""
    from outreach.suggest import suggest_replies
    suggest_replies()


def _poll_replies():
    from outreach.replies import poll_replies
    poll_replies()


def _recurring():
    from searches import requeue_recurring
    requeue_recurring()


def _outbox():
    from outreach.sequences import send_queued
    send_queued()
    from outreach import unipile_send               # réponses LinkedIn / Instagram / WhatsApp écrites dans l'inbox
    unipile_send.send_queued()


def _contract_mails():
    """Emails de contrat (invitation, code de signature, document signé) : hors séquences."""
    from outreach.contract_mail import send_contract_mails
    send_contract_mails()


def _heartbeat():
    """Dit au dashboard que le worker tourne, quelles clés il voit et comment il répartit l'IA gratuite."""
    from database import get_key, set_setting
    import llm
    import vault
    from outreach.mailer import load_config
    llm_keys = {k for p in llm.PROVIDERS.values() for k in (p.key, *p.extra_keys) if k}
    try:
        llm_info = llm.describe()
    except Exception:
        logger.exception("État de l'IA illisible")
        llm_info = {}
    set_setting("worker_status", {
        "seen_at": datetime.now(timezone.utc).isoformat(),
        "secrets_key": vault.available(),
        "mail": bool(load_config()),
        "keys": {k: bool(get_key(k)) for k in
                 ("hiker_api_key", "apify_api_token", "outscraper_api_key", "meta_access_token", "instagram_username",
                  *sorted(llm_keys))},
        "llm": llm_info,
        "last_job": _last_job,
    }, {})
    _error_log_upkeep()


_purged_at = 0.0


def _error_log_upkeep():
    """Journal d'erreurs : réécrit ce qui attendait (base revenue) et purge une fois par heure."""
    global _purged_at
    import time
    import errorlog
    from database import cursor
    for h in logging.getLogger().handlers:
        if isinstance(h, errorlog.DbHandler):
            h.drain(force=True)
    if time.time() - _purged_at > 3600:
        try:
            with cursor() as cur:
                errorlog.purge(cur)
            _purged_at = time.time()
        except Exception as e:
            logger.info(f"Purge du journal d'erreurs reportée : {e}")


MANUAL_JOBS = {
    "enrich_websites": _enrich_websites,
    "score_all": _score_all,
    "send_sequences": _send_sequences,
    "poll_replies": _poll_replies,
    "recurring_searches": _recurring,
    "analyse_ia": _analyse,
    "suggest_replies": _suggest_replies,
}


def fail_interrupted_jobs():
    from database import execute
    from searches import fail_interrupted
    execute("UPDATE job_requests SET status = 'failed', error = 'Interrompu par un redémarrage du worker', "
            "finished_at = NOW() WHERE status = 'running'")
    fail_interrupted()


def _tick():
    """Toutes les 10 s : lance les jobs demandés à la main, puis les recherches en attente."""
    import time
    import errorlog
    from database import execute
    from searches import run_pending
    while True:
        req = execute("""
            UPDATE job_requests SET status = 'running', started_at = NOW()
            WHERE id = (SELECT id FROM job_requests WHERE status = 'pending'
                        ORDER BY requested_at LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, job""")
        if not req:
            break
        logger.info(f"Lancement manuel : {req['job']}")
        errorlog.reset_breadcrumbs()
        started = time.monotonic()
        try:
            job = MANUAL_JOBS.get(req["job"])
            if job is None:
                raise ValueError("Job inconnu")
            with errorlog.scope(job=req["job"], manual=True):
                job()
            execute("UPDATE job_requests SET status = 'done', finished_at = NOW() WHERE id = %s", [req["id"]])
        except Exception as e:
            logger.exception(f"Job manuel {req['job']} en échec",
                             extra=errorlog.ctx(job=req["job"], manual=True, duration_s=round(time.monotonic() - started, 1)))
            execute("UPDATE job_requests SET status = 'failed', error = %s, finished_at = NOW() WHERE id = %s",
                    [str(e)[:500], req["id"]])
    run_pending()

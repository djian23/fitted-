import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def create_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone="Europe/Paris")

    scheduler.add_job(_scrape_brands,    CronTrigger(hour=2, minute=0), id="scrape_brands",    replace_existing=True)
    scheduler.add_job(_scrape_creators,  CronTrigger(hour=3, minute=0), id="scrape_creators",  replace_existing=True)
    scheduler.add_job(_enrich_websites,  CronTrigger(hour=4, minute=0), id="enrich_websites",  replace_existing=True)
    scheduler.add_job(_score_all,        CronTrigger(hour=5, minute=0), id="score_all",        replace_existing=True)
    scheduler.add_job(_send_sequences,   CronTrigger(hour=9, minute=0), id="send_sequences",   replace_existing=True)
    scheduler.add_job(_poll_replies,     "interval", minutes=15,        id="poll_replies",     replace_existing=True)
    scheduler.add_job(_reset_dm_counter, CronTrigger(hour=0, minute=0), id="reset_dm_counter", replace_existing=True)
    scheduler.add_job(_run_requested_jobs, "interval", minutes=1,       id="job_requests",     replace_existing=True)

    return scheduler


def _scrape_brands():
    from scrapers.brands_datagouv import scrape_new_companies
    from scrapers.brands_adlibrary import scrape_ad_library
    from scrapers.brands_gmaps import scrape_google_maps
    scrape_new_companies(max_per_naf=50)
    scrape_ad_library(max_per_term=100)
    scrape_google_maps(max_per_query=20)


def _scrape_creators():
    from scrapers.creators_hiker import scrape_hashtag_creators
    scrape_hashtag_creators(max_per_hashtag=50)


def _enrich_websites():
    from enrichment.website import enrich_brands_websites
    enrich_brands_websites(limit=100)


def _score_all():
    from enrichment.scoring import score_brands, score_creators
    score_brands(limit=200)
    score_creators(limit=200)


def _send_sequences():
    from outreach.sequences import process_sequences
    process_sequences()


def _poll_replies():
    from outreach.reply_detector import poll_replies
    poll_replies()


def _reset_dm_counter():
    from outreach.instagram_dm import reset_daily_counter
    reset_daily_counter()


MANUAL_JOBS = {
    "scrape_brands":   _scrape_brands,
    "scrape_creators": _scrape_creators,
    "enrich_websites": _enrich_websites,
    "score_all":       _score_all,
    "send_sequences":  _send_sequences,
    "poll_replies":    _poll_replies,
}


def fail_interrupted_jobs():
    from database import execute
    execute(
        "UPDATE job_requests SET status = 'failed', error = 'Interrompu par un redémarrage du worker', "
        "finished_at = NOW() WHERE status = 'running'"
    )


def _run_requested_jobs():
    from database import execute
    while True:
        req = execute("""
            UPDATE job_requests SET status = 'running', started_at = NOW()
            WHERE id = (
                SELECT id FROM job_requests WHERE status = 'pending'
                ORDER BY requested_at LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            RETURNING id, job
        """)
        if not req:
            return
        logger.info(f"Lancement manuel : {req['job']}")
        try:
            MANUAL_JOBS[req["job"]]()
            execute("UPDATE job_requests SET status = 'done', finished_at = NOW() WHERE id = %s", [req["id"]])
        except Exception as e:
            logger.exception(f"Job manuel {req['job']} en échec")
            execute(
                "UPDATE job_requests SET status = 'failed', error = %s, finished_at = NOW() WHERE id = %s",
                [str(e)[:500], req["id"]],
            )

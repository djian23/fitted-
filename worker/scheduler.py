import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

def create_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone="Europe/Paris")

    # Scraping marques — chaque nuit à 2h
    scheduler.add_job(
        _scrape_brands,
        CronTrigger(hour=2, minute=0),
        id="scrape_brands",
        replace_existing=True,
    )

    # Scraping créateurs — chaque nuit à 3h
    scheduler.add_job(
        _scrape_creators,
        CronTrigger(hour=3, minute=0),
        id="scrape_creators",
        replace_existing=True,
    )

    # Enrichissement sites web — chaque nuit à 4h
    scheduler.add_job(
        _enrich_websites,
        CronTrigger(hour=4, minute=0),
        id="enrich_websites",
        replace_existing=True,
    )

    # Scoring — chaque nuit à 5h
    scheduler.add_job(
        _score_all,
        CronTrigger(hour=5, minute=0),
        id="score_all",
        replace_existing=True,
    )

    # Envoi séquences — chaque matin à 9h
    scheduler.add_job(
        _send_sequences,
        CronTrigger(hour=9, minute=0),
        id="send_sequences",
        replace_existing=True,
    )

    # Détection réponses — toutes les 15 min
    scheduler.add_job(
        _poll_replies,
        "interval",
        minutes=15,
        id="poll_replies",
        replace_existing=True,
    )

    # Reset compteur DMs à minuit
    scheduler.add_job(
        _reset_dm_counter,
        CronTrigger(hour=0, minute=0),
        id="reset_dm_counter",
        replace_existing=True,
    )

    return scheduler

def _scrape_brands():
    try:
        from scrapers.brands_datagouv import scrape_new_companies
        from scrapers.brands_adlibrary import scrape_ad_library
        from scrapers.brands_gmaps import scrape_google_maps
        scrape_new_companies(max_per_naf=50)
        scrape_ad_library(max_per_term=100)
        scrape_google_maps(max_per_query=20)
    except Exception as e:
        logger.error(f"scrape_brands: {e}")

def _scrape_creators():
    try:
        from scrapers.creators_hiker import scrape_hashtag_creators
        scrape_hashtag_creators(max_per_hashtag=50)
    except Exception as e:
        logger.error(f"scrape_creators: {e}")

def _enrich_websites():
    try:
        from enrichment.website import enrich_brands_websites
        enrich_brands_websites(limit=100)
    except Exception as e:
        logger.error(f"enrich_websites: {e}")

def _score_all():
    try:
        from enrichment.scoring import score_brands, score_creators
        score_brands(limit=200)
        score_creators(limit=200)
    except Exception as e:
        logger.error(f"score_all: {e}")

def _send_sequences():
    try:
        from outreach.sequences import process_sequences
        process_sequences()
    except Exception as e:
        logger.error(f"send_sequences: {e}")

def _poll_replies():
    try:
        from outreach.reply_detector import poll_replies
        poll_replies()
    except Exception as e:
        logger.error(f"poll_replies: {e}")

def _reset_dm_counter():
    try:
        from outreach.instagram_dm import reset_daily_counter
        reset_daily_counter()
    except Exception as e:
        logger.error(f"reset_dm_counter: {e}")

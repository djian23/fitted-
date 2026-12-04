import logging
import signal
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logger = logging.getLogger("fitted-worker")

from scheduler import create_scheduler, fail_interrupted_jobs


def install_error_log() -> logging.Handler | None:
    """Erreurs et avertissements du robot → table error_log (page « Journal d'erreurs » du CRM)."""
    try:
        import psycopg2
        import errorlog
        from config import DATABASE_URL
        # INFO : les messages ordinaires ne sont pas écrits, ils servent de « juste avant l'erreur »
        handler = errorlog.DbHandler(lambda: psycopg2.connect(DATABASE_URL, connect_timeout=5), level=logging.INFO)
        logging.getLogger().addHandler(handler)
        return handler
    except Exception as e:                       # le journal ne doit jamais empêcher le robot de démarrer
        logger.info(f"Journal d'erreurs indisponible : {e}")
        return None


def main():
    logger.info("Fitted Worker démarrage")
    install_error_log()
    try:
        fail_interrupted_jobs()
    except Exception as e:
        logger.warning(f"Nettoyage des jobs interrompus impossible : {e}")
    scheduler = create_scheduler()

    def shutdown(sig, frame):
        logger.info("Arrêt du worker...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    logger.info("Jobs programmés :")
    for job in scheduler.get_jobs():  # noqa
        logger.info(f"  - {job.id}: {job.trigger}")

    scheduler.start()

if __name__ == "__main__":
    main()

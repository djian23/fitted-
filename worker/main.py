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

def main():
    logger.info("Fitted Worker démarrage")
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

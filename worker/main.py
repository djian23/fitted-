import logging
import signal
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("fitted-worker")

from scheduler import create_scheduler

def main():
    logger.info("Fitted Worker démarrage")
    scheduler = create_scheduler()

    def shutdown(sig, frame):
        logger.info("Arrêt du worker...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    logger.info("Jobs programmés :")
    for job in scheduler.get_jobs():
        logger.info(f"  - {job.id}: {job.next_run_time}")

    scheduler.start()

if __name__ == "__main__":
    main()

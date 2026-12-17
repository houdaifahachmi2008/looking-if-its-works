"""Background worker: python -m app.worker"""
import logging
import time

from .services.pipeline import claim_next, execute

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("autocheck.worker")


def main(poll_seconds: float = 1.5) -> None:
    log.info("worker started")
    while True:
        job = claim_next()
        if job is None:
            time.sleep(poll_seconds)
            continue
        log.info("processing %s", job)
        execute(job)


if __name__ == "__main__":
    main()

"""Background worker: python -m app.worker

Run several workers for throughput: jobs are claimed with SELECT ... FOR UPDATE SKIP LOCKED.
The loop survives transient errors (database restarts, network blips) with exponential backoff (AUD-14)
and stops cleanly on SIGTERM/SIGINT after the current job."""
import logging
import signal
import time

from .config import get_settings, validate_production
from .services.pipeline import claim_next, execute

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("autocheck.worker")
_stop = {"flag": False}


def _request_stop(signum, frame):  # pragma: no cover - signal handler
    log.info("signal %s received, finishing current job", signum)
    _stop["flag"] = True


def main(poll_seconds: float = 1.5, max_backoff: float = 60.0) -> None:
    log.info("worker started")
    backoff = poll_seconds
    while not _stop["flag"]:
        try:
            job = claim_next()
        except Exception:
            log.exception("could not claim a job; retrying in %.1fs", backoff)
            time.sleep(backoff)
            backoff = min(max_backoff, max(backoff * 2, 1.0))
            continue
        backoff = poll_seconds
        if job is None:
            time.sleep(poll_seconds)
            continue
        log.info("processing %s", job)
        try:
            execute(job)  # execute() records job failures itself; this guards against infrastructure errors
        except Exception:
            log.exception("job %s crashed; it will be requeued by the maintenance task", job)
    log.info("worker stopped")


if __name__ == "__main__":
    validate_production(get_settings())
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    main()

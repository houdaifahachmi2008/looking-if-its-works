"""Background worker: python -m app.worker

Run several workers for throughput: jobs are claimed with SELECT ... FOR UPDATE SKIP LOCKED.
The loop survives transient errors (database restarts, network blips) with exponential backoff (AUD-14)
and stops cleanly on SIGTERM/SIGINT after the current job."""
import logging
import signal
import time

from .config import get_settings, validate_production
from .monitoring import capture_exception, init_monitoring
from .services.pipeline import claim_next, execute

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("autocheck.worker")
_stop = {"flag": False}


def _request_stop(signum, frame):  # pragma: no cover - signal handler
    log.info("signal %s received, finishing current job", signum)
    _stop["flag"] = True


def _maybe_run_maintenance(state: dict) -> None:
    interval = get_settings().maintenance_interval_seconds
    if interval <= 0 or time.monotonic() - state.get("last", -1e9) < interval:
        return
    state["last"] = time.monotonic()
    from .maintenance import run_periodic
    try:
        result = run_periodic()
        if result and (result["requeued"] or result["alerts"]):
            log.info("maintenance: %s", result)
    except Exception as e:
        log.exception("periodic maintenance failed")
        capture_exception(e, component="worker", task="maintenance")


def main(poll_seconds: float = 1.5, max_backoff: float = 60.0) -> None:
    log.info("worker started")
    backoff = poll_seconds
    maintenance_state: dict = {}
    while not _stop["flag"]:
        _maybe_run_maintenance(maintenance_state)
        try:
            job = claim_next()
        except Exception as e:
            log.exception("could not claim a job; retrying in %.1fs", backoff)
            capture_exception(e, component="worker", task="claim")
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
        except Exception as e:
            log.exception("job %s crashed; it will be requeued by the maintenance task", job)
            capture_exception(e, component="worker", task="execute")
    log.info("worker stopped")


if __name__ == "__main__":
    validate_production(get_settings())
    init_monitoring("worker")
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    main()

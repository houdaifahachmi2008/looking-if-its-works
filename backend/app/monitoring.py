"""Error monitoring (Sentry) and operational alerting.

Error reporting
- Enabled only when SENTRY_DSN is set. API, worker and maintenance call `init_monitoring(component)`.
- Privacy: dealership documents and customer data must never reach the error tracker. We therefore
  disable all automatic data collection we do not need (user info, cookies, headers, request bodies,
  query strings, stack-frame local variables, database query parameters, gen-AI prompts/outputs), disable
  the Anthropic integration entirely (it would record prompts = document text), and run a final
  `before_send` scrubber that removes request data and masks e-mail addresses / long digit runs in messages.

Alerting
- `run_alert_checks()` (called periodically by the worker, at most one runner at a time) raises an alert when
  * documents wait in the queue longer than ALERT_QUEUE_MINUTES (worker down or overloaded),
  * more than ALERT_FAILED_JOBS_PER_HOUR processing jobs failed in the last hour,
  * more than ALERT_ERRORS_PER_15MIN errors were recorded in the last 15 minutes.
- Each alert goes to Sentry (level "error", tag alert=<key>, so a Sentry alert rule can notify on-call) and by
  e-mail to ALERT_EMAILS. The same alert is repeated at most once per ALERT_COOLDOWN_MINUTES (tracked in the
  audit log, so it works across several worker processes).
- A dead worker cannot alert about itself: an external uptime monitor must poll `GET /api/health/queue`,
  which returns 503 when the oldest queued job is older than ALERT_QUEUE_MINUTES.
"""
import logging
import re
from datetime import datetime, timedelta, timezone

from .config import get_settings

log = logging.getLogger("autocheck.monitoring")
_state = {"enabled": False}

_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DIGITS_RX = re.compile(r"\b(?:\d[\s./-]?){9,}\b")  # phone / IBAN / national register numbers


def _mask(text):
    if not isinstance(text, str):
        return text
    return _DIGITS_RX.sub("[number]", _EMAIL_RX.sub("[email]", text))


def scrub_event(event: dict, hint=None) -> dict:
    """Last line of defence before an event leaves the server."""
    req = event.get("request")
    if isinstance(req, dict):
        event["request"] = {k: req[k] for k in ("method", "url") if k in req}
        if "url" in event["request"]:
            event["request"]["url"] = event["request"]["url"].split("?")[0]
    event.pop("user", None)
    event.pop("extra", None)
    if "message" in event:
        event["message"] = _mask(event["message"])
    log_entry = event.get("logentry")
    if isinstance(log_entry, dict):
        for k in ("message", "formatted"):
            if k in log_entry:
                log_entry[k] = _mask(log_entry[k])
        log_entry.pop("params", None)
    for exc in (event.get("exception") or {}).get("values", []) or []:
        exc["value"] = _mask(exc.get("value"))
        for frame in ((exc.get("stacktrace") or {}).get("frames") or []):
            for k in ("vars", "pre_context", "context_line", "post_context"):  # source lines may hold data
                frame.pop(k, None)
    for crumb in (event.get("breadcrumbs") or {}).get("values", []) or []:
        crumb["message"] = _mask(crumb.get("message"))
        crumb.pop("data", None)
    return event


def init_monitoring(component: str) -> bool:
    """Initialise Sentry for this process. Returns True when error reporting is active."""
    s = get_settings()
    if not s.sentry_dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.anthropic import AnthropicIntegration

    off = {"mode": "off"}
    sentry_sdk.init(
        dsn=s.sentry_dsn,
        environment=s.sentry_environment or s.environment,
        release=s.release or None,
        server_name=component,  # "api" | "worker" | "maintenance" (no host names)
        sample_rate=1.0,
        traces_sample_rate=s.sentry_traces_sample_rate,
        max_request_body_size="never",
        disabled_integrations=[AnthropicIntegration],
        data_collection={
            "user_info": False, "cookies": off, "http_headers": {"request": off}, "http_bodies": [],
            "url_query_params": off, "gen_ai": {"inputs": False, "outputs": False}, "database_query_data": False,
            "stack_frame_variables": False, "frame_context_lines": 0,
        },
        before_send=scrub_event,
        before_breadcrumb=lambda crumb, hint: {**crumb, "message": _mask(crumb.get("message")), "data": {}},
    )
    sentry_sdk.set_tag("component", component)
    _state["enabled"] = True
    log.info("error monitoring enabled (component=%s)", component)
    return True


def capture_message(message: str, level: str = "error", **tags) -> None:
    if not _state["enabled"]:
        return
    import sentry_sdk
    with sentry_sdk.new_scope() as scope:
        for k, v in tags.items():
            if v is not None:
                scope.set_tag(k, str(v))
        sentry_sdk.capture_message(message, level=level)


def capture_exception(exc: BaseException, **tags) -> None:
    if not _state["enabled"]:
        return
    import sentry_sdk
    with sentry_sdk.new_scope() as scope:
        for k, v in tags.items():
            if v is not None:
                scope.set_tag(k, str(v))
        sentry_sdk.capture_exception(exc)


# ------------------------------------------------------------------ alerting
def oldest_queued_job_age_minutes(db) -> float | None:
    from sqlalchemy import func, select
    from .models import AIAnalysis
    oldest = db.scalar(select(func.min(AIAnalysis.created_at)).where(AIAnalysis.status == "queued"))
    if not oldest:
        return None
    return (datetime.now(timezone.utc) - oldest).total_seconds() / 60


def _alert_recently_sent(db, key: str, cooldown_minutes: int) -> bool:
    from sqlalchemy import func, select
    from .models import AuditLog
    since = datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)
    return bool(db.scalar(select(func.count(AuditLog.id)).where(
        AuditLog.action == "alert.sent", AuditLog.entity_id == key, AuditLog.created_at >= since)))


def send_alert(db, key: str, message: str) -> bool:
    """Send an alert unless the same alert was sent within the cooldown. Returns True if sent."""
    from .models import AuditLog
    from .services import email as mailer
    s = get_settings()
    if _alert_recently_sent(db, key, s.alert_cooldown_minutes):
        return False
    log.error("ALERT %s: %s", key, message)
    capture_message(f"[alert] {message}", level="error", alert=key)
    for to in [e.strip() for e in s.alert_emails.split(",") if e.strip()]:
        try:
            mailer.send(to, "ops_alert", "en", key=key, message=message, environment=s.environment)
        except Exception:  # alerting must never crash the worker
            log.exception("could not e-mail alert to %s", to)
    db.add(AuditLog(organisation_id=None, action="alert.sent", entity_type="alert", entity_id=key,
                    details={"message": message}))
    db.commit()
    return True


def run_alert_checks(db) -> list[str]:
    """Evaluate alert conditions. `db` must be a system (RLS-bypass) session. Returns the keys alerted."""
    from sqlalchemy import func, select
    from .models import AIAnalysis, ErrorLog
    s = get_settings()
    now = datetime.now(timezone.utc)
    sent = []
    age = oldest_queued_job_age_minutes(db)
    if age is not None and age > s.alert_queue_minutes:
        if send_alert(db, "queue_stalled", f"Oldest queued processing job is {age:.0f} min old "
                                           f"(threshold {s.alert_queue_minutes} min). Is the worker running?"):
            sent.append("queue_stalled")
    failed = db.scalar(select(func.count(AIAnalysis.id)).where(
        AIAnalysis.status == "failed", AIAnalysis.finished_at >= now - timedelta(hours=1))) or 0
    if failed > s.alert_failed_jobs_per_hour:
        if send_alert(db, "jobs_failing", f"{failed} processing jobs failed in the last hour "
                                          f"(threshold {s.alert_failed_jobs_per_hour})."):
            sent.append("jobs_failing")
    errors = db.scalar(select(func.count(ErrorLog.id)).where(ErrorLog.created_at >= now - timedelta(minutes=15))) or 0
    if errors > s.alert_errors_per_15min:
        if send_alert(db, "error_spike", f"{errors} errors recorded in the last 15 minutes "
                                         f"(threshold {s.alert_errors_per_15min})."):
            sent.append("error_spike")
    return sent

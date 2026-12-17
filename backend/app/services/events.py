"""Audit log, notifications, usage records, error log."""
import logging

from sqlalchemy.orm import Session

from ..models import AuditLog, ErrorLog, Notification, UsageRecord

log = logging.getLogger("autocheck")


def audit(db: Session, org_id, user_id, action: str, entity_type: str | None = None, entity_id=None,
          vehicle_id=None, details: dict | None = None, ip: str | None = None) -> None:
    db.add(AuditLog(organisation_id=org_id, user_id=user_id, action=action, entity_type=entity_type,
                    entity_id=str(entity_id) if entity_id else None, vehicle_id=vehicle_id,
                    details=details or {}, ip_address=ip))


def notify(db: Session, org_id, kind: str, params: dict, link: str | None = None, user_id=None) -> None:
    db.add(Notification(organisation_id=org_id, user_id=user_id, kind=kind, params=params, link=link))


def usage(db: Session, org_id, metric: str, quantity: int = 1, meta: dict | None = None) -> None:
    db.add(UsageRecord(organisation_id=org_id, metric=metric, quantity=quantity, meta=meta or {}))


def record_error(source: str, message: str, org_id=None, details: dict | None = None, report: bool = True) -> None:
    """Store an error in error_logs (admin panel) and report it to Sentry when configured."""
    from ..db import system_session
    from ..monitoring import capture_message
    if report:
        capture_message(f"[{source}] {message[:500]}", level="error", source=source, organisation=org_id)
    try:
        with system_session() as db:
            db.add(ErrorLog(source=source, message=message[:4000], organisation_id=org_id, details=details or {}))
            db.commit()
    except Exception:  # never let error logging break the caller
        log.exception("failed to record error")

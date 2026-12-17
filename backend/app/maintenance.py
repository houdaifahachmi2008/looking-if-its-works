"""Scheduled maintenance (run daily, e.g. via cron / a scheduled job):
    python -m app.maintenance
- re-queues jobs stuck in 'running' (worker crash) up to 3 attempts, then marks them failed
- applies the document retention policy: files of vehicles sold longer than DOCUMENT_RETENTION_DAYS_AFTER_SALE ago
  are deleted from storage (rows are kept with deleted_at, audit trail preserved)
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .config import get_settings
from .db import system_session
from .models import AIAnalysis, AuditLog, Vehicle, VehicleDocument
from .services.storage import get_storage

log = logging.getLogger("autocheck.maintenance")


def requeue_stale_jobs(minutes: int = 15) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    n = 0
    with system_session() as db:
        for a in db.scalars(select(AIAnalysis).where(AIAnalysis.status == "running", AIAnalysis.started_at < cutoff)).all():
            if a.attempts >= 3:
                a.status, a.error = "failed", "stale_job_max_attempts"
            else:
                a.status = "queued"
            n += 1
        db.commit()
    return n


def apply_retention() -> int:
    days = get_settings().document_retention_days_after_sale
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    storage, n = get_storage(), 0
    with system_session() as db:
        q = (select(VehicleDocument).join(Vehicle, Vehicle.id == VehicleDocument.vehicle_id)
             .where(Vehicle.sold_at.is_not(None), Vehicle.sold_at < cutoff, VehicleDocument.deleted_at.is_(None)))
        for d in db.scalars(q).all():
            storage.delete(d.storage_key)
            d.deleted_at, d.extracted_text = datetime.now(timezone.utc), None
            db.add(AuditLog(organisation_id=d.organisation_id, action="retention.document_purged", entity_type="document",
                            entity_id=str(d.id), vehicle_id=d.vehicle_id, details={"retention_days": days}))
            n += 1
        db.commit()
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    log.info("requeued stale jobs: %s", requeue_stale_jobs())
    log.info("documents purged by retention policy: %s", apply_retention())

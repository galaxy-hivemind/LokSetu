"""Background job that runs the proactive SLA and recurrence scans."""

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.db import SessionLocal
from app.sla import scan_recurrence, scan_sla

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def run_scans() -> dict:
    with SessionLocal() as db:
        sla = scan_sla(db)
        recurrence = scan_recurrence(db)
        db.commit()
        summary = {
            "evaluated": sla.evaluated,
            "sla_alerts": len(sla.alerts),
            "recurrence_alerts": len(recurrence),
        }
    if summary["sla_alerts"] or summary["recurrence_alerts"]:
        log.info("Proactive scan: %s", summary)
    return summary


def _safe_run() -> None:
    try:
        run_scans()
    except Exception:  # a failed scan must never kill the scheduler thread
        log.exception("Proactive scan failed")


def start_scheduler() -> None:
    global _scheduler
    minutes = get_settings().sla_scan_minutes
    if minutes <= 0 or _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(_safe_run, "interval", minutes=minutes, id="proactive_scan", coalesce=True)
    _scheduler.start()
    log.info("Proactive SLA scan every %d minute(s)", minutes)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None

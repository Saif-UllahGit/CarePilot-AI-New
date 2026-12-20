"""Background scheduler service built on APScheduler (with graceful fallback)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.scheduler")

try:
    from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore
    from apscheduler.triggers.cron import CronTrigger  # type: ignore
    from apscheduler.triggers.interval import IntervalTrigger  # type: ignore

    _HAS_APSCHEDULER = True
except ImportError:
    BackgroundScheduler = None  # type: ignore
    CronTrigger = None  # type: ignore
    IntervalTrigger = None  # type: ignore
    _HAS_APSCHEDULER = False


class SchedulerService:
    """Manages recurring medication reminder checks and overdue grace-period scans."""

    def __init__(self) -> None:
        self.enabled = get_env("SCHEDULER_ENABLED", "true").lower() in {"1", "true", "yes"}
        self.check_interval_seconds = int(
            get_env("SCHEDULER_CHECK_INTERVAL_SECONDS", "60") or 60
        )
        self._scheduler: Any = None
        self._jobs_registry: Dict[str, Dict[str, Any]] = {}
        self.last_run_at: Optional[str] = None
        if _HAS_APSCHEDULER and self.enabled:
            self._scheduler = BackgroundScheduler(daemon=True)

    def is_apscheduler_installed(self) -> bool:
        return _HAS_APSCHEDULER

    def is_running(self) -> bool:
        if self._scheduler is None:
            return False
        return bool(getattr(self._scheduler, "running", False))

    def start(self) -> bool:
        """Start the APScheduler background thread if available and enabled."""
        if not self.enabled or not _HAS_APSCHEDULER or self._scheduler is None:
            return False
        if not self._scheduler.running:
            self._scheduler.start()
            logger.info("APScheduler background scheduler started.")
        return True

    def stop(self) -> None:
        """Stop the scheduler cleanly."""
        if self._scheduler is not None and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("APScheduler background scheduler stopped.")

    def register_overdue_check(
        self,
        callback: Callable[[], Any],
        interval_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Schedule periodic overdue unconfirmed dose checks."""
        interval = interval_seconds or self.check_interval_seconds
        job_id = "overdue_unconfirmed_check"

        def _wrapped() -> None:
            self.last_run_at = datetime.now().isoformat(timespec="seconds")
            try:
                callback()
            except Exception as exc:
                logger.exception("Scheduled overdue check failed: %s", exc)

        self._jobs_registry[job_id] = {
            "id": job_id,
            "type": "interval",
            "interval_seconds": interval,
            "description": "Scan for unconfirmed doses past grace period",
        }

        if self._scheduler is not None and _HAS_APSCHEDULER:
            self._scheduler.add_job(
                _wrapped,
                trigger=IntervalTrigger(seconds=interval),
                id=job_id,
                replace_existing=True,
            )
            return {"ok": True, "mode": "apscheduler", "job_id": job_id}

        return {
            "ok": True,
            "mode": "manual_poll_fallback",
            "job_id": job_id,
            "note": (
                "APScheduler is not installed; overdue checks execute on dashboard refresh "
                "or manual trigger. Install `APScheduler` for background scheduling."
            ),
        }

    def schedule_daily_reminder(
        self,
        schedule_id: int,
        hhmm: str,
        callback: Callable[[int], Any],
        description: str = "",
    ) -> Dict[str, Any]:
        """Register a cron job for a verified daily medication schedule."""
        try:
            hour, minute = map(int, hhmm.strip().split(":"))
        except ValueError:
            return {"ok": False, "error": f"Invalid HH:MM time: {hhmm}"}

        job_id = f"med_reminder_{schedule_id}"
        self._jobs_registry[job_id] = {
            "id": job_id,
            "schedule_id": schedule_id,
            "type": "cron",
            "time": hhmm,
            "description": description or f"Reminder #{schedule_id} at {hhmm}",
        }

        if self._scheduler is not None and _HAS_APSCHEDULER:
            self._scheduler.add_job(
                callback,
                trigger=CronTrigger(hour=hour, minute=minute),
                args=[schedule_id],
                id=job_id,
                replace_existing=True,
            )
            return {"ok": True, "mode": "apscheduler", "job_id": job_id}

        return {"ok": True, "mode": "registered_only", "job_id": job_id}

    def remove_job(self, job_id: str) -> bool:
        removed = self._jobs_registry.pop(job_id, None) is not None
        if self._scheduler is not None and _HAS_APSCHEDULER:
            try:
                self._scheduler.remove_job(job_id)
                return True
            except Exception:
                pass
        return removed

    def list_jobs(self) -> List[Dict[str, Any]]:
        """Return currently registered jobs."""
        return list(self._jobs_registry.values())

    def get_status(self) -> Dict[str, Any]:
        """Return scheduler health and runtime mode."""
        return {
            "enabled": self.enabled,
            "apscheduler_installed": _HAS_APSCHEDULER,
            "running": self.is_running(),
            "mode": "apscheduler" if self.is_running() else "manual_poll_fallback",
            "job_count": len(self._jobs_registry),
            "last_run_at": self.last_run_at,
        }

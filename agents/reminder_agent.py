"""Agent 3: Medicine Reminder Agent.

Responsibilities:
- Create reminders ONLY for verified medicines and verified prescriptions.
- Schedule recurring daily reminders via APScheduler (when available).
- Track statuses: taken, skipped, unconfirmed.
- Support manual and voice confirmations.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from agents.translation_agent import UrduTranslationAgent
from database.db import DatabaseManager
from services.scheduler_service import SchedulerService
from utils.helpers import format_time_12h, today_iso
from utils.logger import get_logger
from utils.validators import can_activate_schedule, validate_grace_period, validate_time_hhmm

logger = get_logger("agents.reminder")


class MedicineReminderAgent:
    """Manages medication reminder schedules, statuses, and confirmation history."""

    def __init__(
        self,
        db: DatabaseManager,
        scheduler_service: Optional[SchedulerService] = None,
        translation_agent: Optional[UrduTranslationAgent] = None,
    ) -> None:
        self.db = db
        self.scheduler = scheduler_service or SchedulerService()
        self.translation_agent = translation_agent or UrduTranslationAgent()

    def create_reminder(
        self,
        patient_id: int,
        medicine_id: int,
        scheduled_time: str,
        days_of_week: str = "daily",
        dose_label: str = "",
        grace_period_minutes: int = 30,
    ) -> Dict[str, Any]:
        """Create a recurring reminder for a verified medicine."""
        ok_time, time_or_err = validate_time_hhmm(scheduled_time)
        if not ok_time:
            return {"ok": False, "error": time_or_err}

        ok_grace, grace_val, grace_err = validate_grace_period(grace_period_minutes)
        if not ok_grace:
            return {"ok": False, "error": grace_err}

        med = self.db.get_medicine_by_id(medicine_id, patient_id=patient_id)
        if not med:
            return {"ok": False, "error": "Medicine not found for this patient."}

        rx_verified: Optional[bool] = None
        if med.get("prescription_id"):
            rx = self.db.get_prescription_by_id(med["prescription_id"], patient_id=patient_id)
            rx_verified = bool(rx and rx.get("status") == "verified")

        if not can_activate_schedule(rx_verified, bool(med.get("is_verified"))):
            return {
                "ok": False,
                "error": (
                    "Safety gate: reminders cannot be activated until the medicine "
                    "and its prescription have been verified."
                ),
            }

        msgs = self.translation_agent.generate_reminder_message(
            medicine_name=med["name"],
            dosage=med.get("dosage", ""),
            scheduled_time=time_or_err,
            dose_label=dose_label,
            timing_notes=med.get("timing_notes", ""),
        )

        schedule_id = self.db.create_schedule(
            patient_id=patient_id,
            medicine_id=medicine_id,
            scheduled_time=time_or_err,
            days_of_week=days_of_week,
            dose_label=dose_label,
            reminder_message_ur=msgs["reminder_message_ur"],
            reminder_message_roman=msgs["reminder_message_roman"],
            grace_period_minutes=grace_val,
        )
        self.db.ensure_daily_confirmations(patient_id, today_iso())

        sched_info = self.scheduler.schedule_daily_reminder(
            schedule_id=schedule_id,
            hhmm=time_or_err,
            callback=lambda sid: logger.info("Scheduled reminder fired for schedule #%s", sid),
            description=f"{med['name']} {med.get('dosage', '')} @ {time_or_err}",
        )

        return {
            "ok": True,
            "schedule_id": schedule_id,
            "scheduled_time": time_or_err,
            "reminder_message_ur": msgs["reminder_message_ur"],
            "reminder_message_roman": msgs["reminder_message_roman"],
            "scheduler": sched_info,
        }

    def get_today_reminders(
        self, patient_id: int, target_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Return all scheduled reminders for the given date with statuses."""
        date_str = target_date or today_iso()
        items = self.db.get_schedule_with_status_for_date(patient_id, date_str)
        for item in items:
            item["time_display"] = format_time_12h(item["scheduled_time"])
        return items

    def get_upcoming_reminders(
        self, patient_id: int, now_dt: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Return today's unconfirmed reminders whose time is upcoming or recently due."""
        ref = now_dt or datetime.now()
        current_hhmm = ref.strftime("%H:%M")
        today_items = self.get_today_reminders(patient_id, ref.date().isoformat())
        upcoming = [
            item
            for item in today_items
            if item["status"] == "unconfirmed" and item["scheduled_time"] >= current_hhmm
        ]
        return upcoming

    def get_next_reminder(
        self, patient_id: int, now_dt: Optional[datetime] = None
    ) -> Optional[Dict[str, Any]]:
        """Return the next upcoming unconfirmed dose today, if any."""
        upcoming = self.get_upcoming_reminders(patient_id, now_dt=now_dt)
        if upcoming:
            return upcoming[0]
        # Otherwise check any remaining unconfirmed dose today
        ref = now_dt or datetime.now()
        today_items = self.get_today_reminders(patient_id, ref.date().isoformat())
        pending = [i for i in today_items if i["status"] == "unconfirmed"]
        return pending[0] if pending else None

    def confirm_dose(
        self,
        patient_id: int,
        schedule_id: int,
        status: str,
        method: str = "manual",
        scheduled_date: Optional[str] = None,
        voice_transcript: str = "",
        notes: str = "",
    ) -> Dict[str, Any]:
        """Update status (taken/skipped/unconfirmed) for a scheduled dose."""
        if status not in {"taken", "skipped", "unconfirmed"}:
            return {"ok": False, "error": f"Invalid status '{status}'."}

        try:
            conf_id = self.db.upsert_confirmation(
                schedule_id=schedule_id,
                patient_id=patient_id,
                status=status,
                scheduled_date=scheduled_date or today_iso(),
                confirmation_method=method,
                voice_transcript=voice_transcript,
                notes=notes,
            )
            return {
                "ok": True,
                "confirmation_id": conf_id,
                "schedule_id": schedule_id,
                "status": status,
                "method": method,
            }
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def get_reminder_history(
        self, patient_id: int, start_date: str, end_date: str
    ) -> List[Dict[str, Any]]:
        return self.db.get_confirmations_in_range(patient_id, start_date, end_date)

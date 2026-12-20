"""Agent 6: Family Alert Agent.

Safety & Privacy Rules:
- Missing confirmation MUST be labelled UNCONFIRMED (never treated as proof medicine wasn't taken).
- Restricts access strictly to authorized family accounts.
- Supports in-app alerts and optional SMTP email notifications.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from database.db import DatabaseManager
from services.notification_service import NotificationService
from utils.logger import get_logger

logger = get_logger("agents.family_alert")


class FamilyAlertAgent:
    """Monitors overdue unconfirmed doses and notifies authorized family caregivers."""

    def __init__(
        self,
        db: DatabaseManager,
        notification_service: Optional[NotificationService] = None,
    ) -> None:
        self.db = db
        self.notifications = notification_service or NotificationService()

    def authorize_family_member(
        self,
        patient_id: int,
        family_name: str,
        family_email: str,
        relationship: str = "Family Member",
        can_view_schedule: bool = True,
        can_view_reports: bool = True,
        receive_alerts: bool = True,
    ) -> Dict[str, Any]:
        """Add or update an authorized caregiver for a patient."""
        fm_id = self.db.add_family_member(
            patient_id=patient_id,
            family_name=family_name,
            family_email=family_email,
            relationship=relationship,
            can_view_schedule=can_view_schedule,
            can_view_reports=can_view_reports,
            receive_alerts=receive_alerts,
        )
        return {"ok": True, "family_member_id": fm_id}

    def check_and_send_overdue_alerts(
        self,
        patient_id: Optional[int] = None,
        now_dt: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Scan UNCONFIRMED overdue doses and alert authorized caregivers once per dose."""
        overdue_list = self.db.get_overdue_unconfirmed(patient_id=patient_id, now_dt=now_dt)
        alerts_created: List[Dict[str, Any]] = []

        for dose in overdue_list:
            pid = dose["patient_id"]
            conf_id = dose["confirmation_id"]
            family_members = [
                fm
                for fm in self.db.get_family_members_for_patient(pid, active_only=True)
                if bool(fm.get("receive_alerts"))
            ]

            title = f"UNCONFIRMED Dose: {dose['medicine_name']} {dose.get('medicine_dosage', '')}".strip()
            message = (
                f"Scheduled dose of {dose['medicine_name']} {dose.get('medicine_dosage', '')} "
                f"at {dose['scheduled_time']} for {dose['patient_name']} remains UNCONFIRMED "
                f"({dose.get('elapsed_minutes', 0)} minutes past scheduled time). "
                "Important: UNCONFIRMED does NOT prove the medicine was missed. "
                "Please check in kindly with the patient."
            )

            patient_prefs = self.db.get_user_by_id(pid) or {}
            use_in_app = bool(patient_prefs.get("in_app_notifications", 1))
            use_email = bool(patient_prefs.get("email_notifications", 1))

            # Always record a patient/in-app alert if none exists yet for this dose
            if not family_members:
                if not use_in_app:
                    continue
                if self.db.alert_exists_for_confirmation(conf_id, family_member_id=None):
                    continue
                alert_id = self.db.create_alert(
                    patient_id=pid,
                    schedule_id=dose["schedule_id"],
                    confirmation_id=conf_id,
                    family_member_id=None,
                    alert_type="unconfirmed_dose",
                    severity="medium",
                    title=title,
                    message=message,
                    channel="in_app",
                    delivery_status="sent",
                )
                alerts_created.append({"alert_id": alert_id, "recipient": "in_app_only", "delivery_status": "sent"})
                continue

            for fm in family_members:
                if self.db.alert_exists_for_confirmation(conf_id, family_member_id=fm["id"]):
                    continue

                if not use_in_app and not use_email:
                    continue

                delivery_status = "sent"
                channel = "in_app" if use_in_app else "email"

                if use_email and fm.get("family_email"):
                    email_res = self.notifications.send_email(
                        to_email=fm["family_email"],
                        subject=f"[Sehat Saathi AI] {title}",
                        body_text=message,
                    )
                    channel = "both" if use_in_app else "email"
                    delivery_status = email_res.get("delivery_status", "logged_only")

                alert_id = self.db.create_alert(
                    patient_id=pid,
                    schedule_id=dose["schedule_id"],
                    confirmation_id=conf_id,
                    family_member_id=fm["id"],
                    alert_type="unconfirmed_dose",
                    severity="medium",
                    title=title,
                    message=message,
                    channel=channel,
                    delivery_status=delivery_status,
                )
                alerts_created.append(
                    {
                        "alert_id": alert_id,
                        "recipient": fm["family_name"],
                        "delivery_status": delivery_status,
                        "channel": channel,
                    }
                )

        return {
            "ok": True,
            "overdue_checked": len(overdue_list),
            "alerts_created": len(alerts_created),
            "details": alerts_created,
        }

    def get_family_patient_overview(
        self, family_user_id: int, patient_id: int
    ) -> Dict[str, Any]:
        """Privacy-checked view of a patient's medication status for an authorized caregiver."""
        if not self.db.is_family_authorized(family_user_id, patient_id):
            return {
                "ok": False,
                "error": "Access denied: you are not authorized to view this patient's records.",
            }

        can_view_sched = self.db.is_family_authorized(
            family_user_id, patient_id, permission="can_view_schedule"
        )
        can_view_reports = self.db.is_family_authorized(
            family_user_id, patient_id, permission="can_view_reports"
        )
        patient = self.db.get_user_by_id(patient_id)
        alerts = self.db.get_alerts_for_patient(patient_id, limit=30)
        today_schedule = (
            self.db.get_schedule_with_status_for_date(patient_id) if can_view_sched else []
        )

        counts = (
            {"taken": 0, "skipped": 0, "unconfirmed": 0}
            if can_view_sched
            else None
        )
        if counts is not None:
            for row in today_schedule:
                st = row.get("status", "unconfirmed")
                counts[st] = counts.get(st, 0) + 1

        return {
            "ok": True,
            "patient": {
                "id": patient["id"],
                "full_name": patient["full_name"],
                "preferred_language": patient["preferred_language"],
            }
            if patient
            else {},
            "permissions": {
                "can_view_schedule": can_view_sched,
                "can_view_reports": can_view_reports,
            },
            "today_counts": counts,
            "today_schedule": today_schedule,
            "alerts": alerts,
        }

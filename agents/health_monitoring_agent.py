"""Agent 7: Health Monitoring Agent.

Responsibilities:
- Maintain medication adherence history.
- Generate daily and weekly adherence reports.
- Provide trend breakdowns for charts & CSV export.
- NEVER makes clinical diagnoses or treatment recommendations.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from database.db import DatabaseManager
from utils.helpers import rows_to_csv, today_iso, week_date_range


class HealthMonitoringAgent:
    """Computes daily & weekly adherence metrics and saves report snapshots."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def generate_daily_report(
        self,
        patient_id: int,
        target_date: Optional[str] = None,
        save_snapshot: bool = True,
    ) -> Dict[str, Any]:
        """Generate a daily adherence report for target_date."""
        date_str = target_date or today_iso()
        records = self.db.get_schedule_with_status_for_date(patient_id, date_str)
        summary = self._compute_metrics(records)

        text = (
            f"Daily medication log for {date_str}: "
            f"{summary['taken_count']} taken, {summary['skipped_count']} skipped, "
            f"{summary['unconfirmed_count']} unconfirmed out of {summary['total_doses']} scheduled doses "
            f"({summary['adherence_rate']}% confirmed taken). "
            "Note: Unconfirmed entries do not confirm whether a dose was missed."
        )

        report_id = None
        if save_snapshot:
            report_id = self.db.save_report(
                patient_id=patient_id,
                report_type="daily",
                period_start=date_str,
                period_end=date_str,
                total_doses=summary["total_doses"],
                taken_count=summary["taken_count"],
                skipped_count=summary["skipped_count"],
                unconfirmed_count=summary["unconfirmed_count"],
                adherence_rate=summary["adherence_rate"],
                summary_text=text,
            )

        return {
            "ok": True,
            "report_id": report_id,
            "report_type": "daily",
            "period_start": date_str,
            "period_end": date_str,
            **summary,
            "summary_text": text,
            "records": records,
            "disclaimer": "Tracking summary only — not a clinical diagnosis or treatment recommendation.",
        }

    def generate_weekly_report(
        self,
        patient_id: int,
        end_date: Optional[str] = None,
        save_snapshot: bool = True,
    ) -> Dict[str, Any]:
        """Generate a 7-day adherence report with daily trend breakdown."""
        anchor = date.fromisoformat(end_date) if end_date else date.today()
        start_str = (anchor - timedelta(days=6)).isoformat()
        end_str = anchor.isoformat()

        # Ensure today's slot exists if anchor is today
        if anchor == date.today():
            self.db.ensure_daily_confirmations(patient_id, end_str)

        records = self.db.get_confirmations_in_range(patient_id, start_str, end_str)
        summary = self._compute_metrics(records)

        # Build per-day trend series for charts
        daily_map: Dict[str, Dict[str, Any]] = {
            d: {"date": d, "taken": 0, "skipped": 0, "unconfirmed": 0, "total": 0}
            for d in week_date_range(anchor, days=7)
        }
        for rec in records:
            d = rec.get("scheduled_date")
            if d not in daily_map:
                continue
            status = rec.get("status", "unconfirmed")
            daily_map[d][status] = daily_map[d].get(status, 0) + 1
            daily_map[d]["total"] += 1

        daily_trend: List[Dict[str, Any]] = list(daily_map.values())
        for item in daily_trend:
            item["adherence_rate"] = (
                round((item["taken"] / item["total"]) * 100.0, 1) if item["total"] > 0 else 0.0
            )

        text = (
            f"Weekly medication summary ({start_str} to {end_str}): "
            f"{summary['taken_count']} taken, {summary['skipped_count']} skipped, "
            f"{summary['unconfirmed_count']} unconfirmed out of {summary['total_doses']} doses "
            f"({summary['adherence_rate']}% confirmed taken). "
            "Share this log with your doctor or pharmacist during routine checkups if helpful."
        )

        report_id = None
        if save_snapshot:
            report_id = self.db.save_report(
                patient_id=patient_id,
                report_type="weekly",
                period_start=start_str,
                period_end=end_str,
                total_doses=summary["total_doses"],
                taken_count=summary["taken_count"],
                skipped_count=summary["skipped_count"],
                unconfirmed_count=summary["unconfirmed_count"],
                adherence_rate=summary["adherence_rate"],
                summary_text=text,
            )

        return {
            "ok": True,
            "report_id": report_id,
            "report_type": "weekly",
            "period_start": start_str,
            "period_end": end_str,
            **summary,
            "daily_trend": daily_trend,
            "records": records,
            "summary_text": text,
            "disclaimer": "Tracking summary only — not a clinical diagnosis or treatment recommendation.",
        }

    def export_history_csv(self, patient_id: int, start_date: str, end_date: str) -> str:
        """Export confirmation history as CSV string."""
        records = self.db.get_confirmations_in_range(patient_id, start_date, end_date)
        return rows_to_csv(
            records,
            fieldnames=[
                "scheduled_date",
                "scheduled_time",
                "medicine_name",
                "medicine_dosage",
                "status",
                "confirmation_method",
                "confirmed_at",
                "notes",
            ],
        )

    @staticmethod
    def _compute_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
        total = len(records)
        taken = sum(1 for r in records if r.get("status") == "taken")
        skipped = sum(1 for r in records if r.get("status") == "skipped")
        unconfirmed = sum(1 for r in records if r.get("status") == "unconfirmed")
        rate = round((taken / total) * 100.0, 2) if total > 0 else 0.0
        return {
            "total_doses": total,
            "taken_count": taken,
            "skipped_count": skipped,
            "unconfirmed_count": unconfirmed,
            "adherence_rate": rate,
        }

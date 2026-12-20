"""Main Coordinator orchestrating all seven agents and services for Sehat Saathi AI.

Design principle:
- Uses ordinary Python logic for routing, database operations, validation, scheduling,
  and notifications. Does NOT force every operation through an LLM.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from agents.family_alert_agent import FamilyAlertAgent
from agents.health_monitoring_agent import HealthMonitoringAgent
from agents.medicine_safety_agent import MedicineSafetyAgent
from agents.prescription_agent import PrescriptionProcessingAgent
from agents.reminder_agent import MedicineReminderAgent
from agents.translation_agent import UrduTranslationAgent
from agents.voice_assistant_agent import PatientVoiceAssistantAgent
from database.db import DatabaseManager
from services.groq_service import GroqService
from services.gemini_vision_service import GeminiVisionService
from services.medicine_database_service import MedicineDatabaseService
from services.notification_service import NotificationService
from services.ocr_service import OCRService
from services.scheduler_service import SchedulerService
from services.speech_service import SpeechService
from services.tts_service import TTSService
from utils.logger import get_logger

logger = get_logger("agents.coordinator")


class MainCoordinator:
    """Central router managing all 7 independent agents with consistent error handling."""

    def __init__(
        self,
        db: Optional[DatabaseManager] = None,
        groq_service: Optional[GroqService] = None,
        ocr_service: Optional[OCRService] = None,
        speech_service: Optional[SpeechService] = None,
        tts_service: Optional[TTSService] = None,
        scheduler_service: Optional[SchedulerService] = None,
        notification_service: Optional[NotificationService] = None,
        medicine_db_service: Optional[MedicineDatabaseService] = None,
        gemini_service: Optional[GeminiVisionService] = None,
    ) -> None:
        self.db = db or DatabaseManager()
        self.groq = groq_service or GroqService()
        self.gemini = gemini_service or GeminiVisionService()
        self.ocr = ocr_service or OCRService()
        self.speech = speech_service or SpeechService(groq_service=self.groq)
        self.tts = tts_service or TTSService()
        self.scheduler = scheduler_service or SchedulerService()
        self.notifications = notification_service or NotificationService()
        self.medicine_db = medicine_db_service or MedicineDatabaseService()

        # Instantiate all 7 independent agents
        self.prescription_agent = PrescriptionProcessingAgent(
            db=self.db, ocr_service=self.ocr, groq_service=self.groq,
            gemini_service=self.gemini,
        )
        self.translation_agent = UrduTranslationAgent(groq_service=self.groq)
        self.reminder_agent = MedicineReminderAgent(
            db=self.db,
            scheduler_service=self.scheduler,
            translation_agent=self.translation_agent,
        )
        self.voice_agent = PatientVoiceAssistantAgent(
            reminder_agent=self.reminder_agent,
            speech_service=self.speech,
            tts_service=self.tts,
            groq_service=self.groq,
        )
        self.safety_agent = MedicineSafetyAgent(
            db=self.db, medicine_db_service=self.medicine_db
        )
        self.family_alert_agent = FamilyAlertAgent(
            db=self.db, notification_service=self.notifications
        )
        self.monitoring_agent = HealthMonitoringAgent(db=self.db)

    def start_background_scheduler(self) -> Dict[str, Any]:
        """Register periodic overdue unconfirmed check and start APScheduler if available."""
        reg = self.scheduler.register_overdue_check(
            callback=lambda: self.family_alert_agent.check_and_send_overdue_alerts()
        )
        started = self.scheduler.start()
        return {"started": started, "registration": reg, "status": self.scheduler.get_status()}

    def handle_request(self, action: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Unified dispatcher routing frontend requests to the appropriate agent(s)."""
        data = payload or {}
        try:
            if action == "process_prescription":
                return self.prescription_agent.process_prescription(
                    patient_id=int(data["patient_id"]),
                    image_filename=data["image_filename"],
                    image_path=Path(data["image_path"]),
                    manual_raw_text=data.get("manual_raw_text", ""),
                    doctor_name=data.get("doctor_name", ""),
                    prescription_date=data.get("prescription_date", ""),
                )

            if action == "verify_and_translate_prescription":
                return self.verify_and_translate_workflow(
                    prescription_id=int(data["prescription_id"]),
                    patient_id=int(data["patient_id"]),
                    verified_by_user_id=int(data["verified_by_user_id"]),
                    edited_medicines=data["edited_medicines"],
                    verification_notes=data.get("verification_notes", ""),
                )

            if action == "translate_medicine":
                return self.translation_agent.translate_instruction(
                    medicine_name=data["medicine_name"],
                    dosage=data.get("dosage", ""),
                    frequency=data.get("frequency", ""),
                    timing_notes=data.get("timing_notes", ""),
                )

            if action == "create_reminder":
                return self.reminder_agent.create_reminder(
                    patient_id=int(data["patient_id"]),
                    medicine_id=int(data["medicine_id"]),
                    scheduled_time=data["scheduled_time"],
                    days_of_week=data.get("days_of_week", "daily"),
                    dose_label=data.get("dose_label", ""),
                    grace_period_minutes=int(data.get("grace_period_minutes", 30)),
                )

            if action == "confirm_dose":
                return self.reminder_agent.confirm_dose(
                    patient_id=int(data["patient_id"]),
                    schedule_id=int(data["schedule_id"]),
                    status=data["status"],
                    method=data.get("method", "manual"),
                    scheduled_date=data.get("scheduled_date"),
                    voice_transcript=data.get("voice_transcript", ""),
                    notes=data.get("notes", ""),
                )

            if action == "voice_audio":
                return self.voice_agent.handle_audio_input(
                    patient_id=int(data["patient_id"]),
                    audio_bytes=data["audio_bytes"],
                    filename=data.get("filename", "voice.wav"),
                    language=data.get("language", "ur-PK"),
                    generate_audio_reply=bool(data.get("generate_audio_reply", True)),
                    target_schedule_id=data.get("target_schedule_id"),
                )

            if action == "voice_text":
                return self.voice_agent.handle_text_input(
                    patient_id=int(data["patient_id"]),
                    text=data["text"],
                    input_source=data.get("input_source", "text"),
                    confidence=float(data.get("confidence", 1.0)),
                    generate_audio_reply=bool(data.get("generate_audio_reply", False)),
                    target_schedule_id=data.get("target_schedule_id"),
                    now_dt=data.get("now_dt"),
                )

            if action == "safety_check":
                return self.safety_agent.run_safety_check(patient_id=int(data["patient_id"]))

            if action == "check_overdue_alerts":
                return self.family_alert_agent.check_and_send_overdue_alerts(
                    patient_id=data.get("patient_id"),
                    now_dt=data.get("now_dt"),
                )

            if action == "family_overview":
                return self.family_alert_agent.get_family_patient_overview(
                    family_user_id=int(data["family_user_id"]),
                    patient_id=int(data["patient_id"]),
                )

            if action == "daily_report":
                return self.monitoring_agent.generate_daily_report(
                    patient_id=int(data["patient_id"]),
                    target_date=data.get("target_date"),
                    save_snapshot=bool(data.get("save_snapshot", True)),
                )

            if action == "weekly_report":
                return self.monitoring_agent.generate_weekly_report(
                    patient_id=int(data["patient_id"]),
                    end_date=data.get("end_date"),
                    save_snapshot=bool(data.get("save_snapshot", True)),
                )

            return {"ok": False, "error": f"Unknown coordinator action: '{action}'"}
        except KeyError as exc:
            logger.error("Coordinator missing field %s for action %s", exc, action)
            return {"ok": False, "error": f"Missing required parameter: {exc}"}
        except Exception as exc:
            logger.exception("Coordinator error executing action '%s'", action)
            return {"ok": False, "error": f"Unexpected error in '{action}': {exc}"}

    def verify_and_translate_workflow(
        self,
        prescription_id: int,
        patient_id: int,
        verified_by_user_id: int,
        edited_medicines: List[Dict[str, Any]],
        verification_notes: str = "",
    ) -> Dict[str, Any]:
        """Coordinated workflow: verify prescription -> translate to Urdu -> run safety check."""
        verify_res = self.prescription_agent.verify_prescription(
            prescription_id=prescription_id,
            patient_id=patient_id,
            verified_by_user_id=verified_by_user_id,
            edited_medicines=edited_medicines,
            verification_notes=verification_notes,
        )
        if not verify_res["ok"]:
            return verify_res

        translations: List[Dict[str, Any]] = []
        for med_id in verify_res["verified_medicine_ids"]:
            med = self.db.get_medicine_by_id(med_id, patient_id=patient_id)
            if not med:
                continue
            tr = self.translation_agent.translate_instruction(
                medicine_name=med["name"],
                dosage=med.get("dosage", ""),
                frequency=med.get("frequency", ""),
                timing_notes=med.get("timing_notes", ""),
            )
            if tr["ok"]:
                self.db.update_medicine(
                    med_id,
                    patient_id=patient_id,
                    instructions_ur=tr["instructions_ur"],
                    instructions_roman=tr["instructions_roman"],
                )
            translations.append({"medicine_id": med_id, **tr})

        safety_res = self.safety_agent.run_safety_check(patient_id=patient_id)
        if safety_res.get("duplicates") or safety_res.get("potential_interactions"):
            self.db.create_alert(
                patient_id=patient_id,
                alert_type="safety_warning",
                severity="high",
                title="Safety Review Recommended After Prescription Verification",
                message=(
                    f"Detected {len(safety_res.get('duplicates', []))} possible duplicate(s) and "
                    f"{len(safety_res.get('potential_interactions', []))} label-referenced interaction(s). "
                    "Please review with your doctor or pharmacist."
                ),
                channel="in_app",
                delivery_status="sent",
            )

        return {
            "ok": True,
            "verification": verify_res,
            "translations": translations,
            "safety": safety_res,
        }

    def get_system_status(self) -> Dict[str, Any]:
        """Return safe status overview of all external services (no secrets exposed)."""
        return {
            "groq_configured": self.groq.is_available(),
            "gemini_vision_configured": self.gemini.is_available(),
            "ocr_available": self.ocr.is_available(),
            "speech": self.speech.get_capabilities(),
            "tts_available": self.tts.is_available(),
            "scheduler": self.scheduler.get_status(),
            "notifications": self.notifications.get_status(),
            "openfda_enabled": self.medicine_db.enabled,
            "database_tables": self.db.get_table_counts(),
        }

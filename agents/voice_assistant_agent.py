"""Agent 4: Patient Voice Assistant Agent.

Supports Urdu and Roman Urdu interactions:
- "Dawa le li" / "دوا لے لی" -> confirm taken (only when confidence is sufficient!)
- "Abhi nahi li" / "ابھی نہیں لی" -> keep unconfirmed or ask about skip
- "Dawa ka time kya hai?" / "دوا کا وقت کیا ہے؟" -> list today's schedule
- "Meri agli dawa kab hai?" / "میری اگلی دوا کب ہے؟" -> report next upcoming dose

Safety Rule:
- NEVER automatically mark medication as taken when speech recognition is uncertain.
  Always ask the patient for explicit confirmation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from agents.reminder_agent import MedicineReminderAgent
from services.groq_service import GroqService
from services.speech_service import SpeechService
from services.tts_service import TTSService
from utils.helpers import format_time_12h
from utils.logger import get_logger

logger = get_logger("agents.voice")

_CONFIDENCE_THRESHOLD = 0.60


class PatientVoiceAssistantAgent:
    """Processes Urdu/Roman Urdu voice or text interactions safely."""

    def __init__(
        self,
        reminder_agent: MedicineReminderAgent,
        speech_service: Optional[SpeechService] = None,
        tts_service: Optional[TTSService] = None,
        groq_service: Optional[GroqService] = None,
    ) -> None:
        self.reminder_agent = reminder_agent
        self.speech_service = speech_service or SpeechService()
        self.tts_service = tts_service or TTSService()
        self.groq_service = groq_service or GroqService()

    def handle_audio_input(
        self,
        patient_id: int,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: str = "ur-PK",
        generate_audio_reply: bool = True,
        target_schedule_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Transcribe audio, enforce uncertainty safety guard, then process intent."""
        stt = self.speech_service.transcribe_audio_bytes(
            audio_bytes=audio_bytes, filename=filename, language=language
        )
        if not stt["ok"] or not stt["text"]:
            reply_ur = (
                "معاف کیجیے، آپ کی آواز واضح طور پر سنائی نہیں دی۔ "
                "براہِ کرم دوبارہ بولیں یا نیچے دستی طور پر پیغام لکھیں۔"
            )
            reply_roman = (
                "Maaf kijiye, aap ki awaaz wazeh sunai nahi di. "
                "Barah-e-karam dobara bolein ya neeche dasti tor par likhein."
            )
            audio_out = self.tts_service.synthesize(reply_ur) if generate_audio_reply else {}
            return {
                "ok": False,
                "intent": "recognition_failed",
                "transcript": "",
                "confidence": 0.0,
                "action_taken": "none",
                "needs_confirmation": True,
                "response_ur": reply_ur,
                "response_roman": reply_roman,
                "audio_bytes": audio_out.get("audio_bytes", b""),
                "error": stt.get("error", "Speech recognition failed."),
                "needs_manual_fallback": True,
            }

        return self.handle_text_input(
            patient_id=patient_id,
            text=stt["text"],
            input_source="voice",
            confidence=float(stt.get("confidence", 0.0)),
            generate_audio_reply=generate_audio_reply,
            target_schedule_id=target_schedule_id,
        )

    def handle_text_input(
        self,
        patient_id: int,
        text: str,
        input_source: str = "text",
        confidence: float = 1.0,
        generate_audio_reply: bool = False,
        target_schedule_id: Optional[int] = None,
        now_dt: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Classify Urdu/Roman Urdu medication request and respond safely."""
        cleaned = (text or "").strip()
        if not cleaned:
            return {
                "ok": False,
                "intent": "empty",
                "transcript": "",
                "confidence": 0.0,
                "action_taken": "none",
                "needs_confirmation": False,
                "response_ur": "براہِ کرم اپنا پیغام بولیں یا لکھیں۔",
                "response_roman": "Barah-e-karam apna paigham bolein ya likhein.",
                "audio_bytes": b"",
            }

        intent = self.detect_intent(cleaned)
        action_taken = "none"
        needs_confirmation = False
        pending_schedule_id: Optional[int] = None
        response_ur = ""
        response_roman = ""

        # SAFETY CHECK: If voice recognition confidence is low, DO NOT mark taken automatically!
        if intent == "confirm_taken" and input_source == "voice" and confidence < _CONFIDENCE_THRESHOLD:
            needs_confirmation = True
            next_due = self._resolve_target_schedule(patient_id, target_schedule_id, now_dt)
            med_label = (
                f"{next_due['medicine_name']} {next_due.get('medicine_dosage', '')}"
                if next_due
                else "اپنی دوا"
            )
            pending_schedule_id = next_due["schedule_id"] if next_due else None
            response_ur = (
                f"آپ کی آواز کی تصدیق مکمل واضح نہیں ہے۔ کیا آپ نے {med_label} لے لی ہے؟ "
                "براہِ کرم بٹن دبا کر یا دوبارہ واضح طور پر تصدیق کریں۔"
            )
            response_roman = (
                f"Aap ki awaaz wazeh nahi thi. Kya aap ne {med_label} le li hai? "
                "Barah-e-karam button daba kar ya dobara wazeh tasdeeq karein."
            )

        elif intent == "confirm_taken":
            target = self._resolve_target_schedule(patient_id, target_schedule_id, now_dt)
            if target:
                res = self.reminder_agent.confirm_dose(
                    patient_id=patient_id,
                    schedule_id=target["schedule_id"],
                    status="taken",
                    method="voice" if input_source == "voice" else "manual",
                    voice_transcript=cleaned if input_source == "voice" else "",
                )
                if res["ok"]:
                    action_taken = f"marked_taken:{target['schedule_id']}"
                    response_ur = (
                        f"بہت اچھا! {target['medicine_name']} {target.get('medicine_dosage', '')} "
                        f"({target['scheduled_time']}) کو 'لے لی گئی' کے طور پر محفوظ کر دیا گیا ہے۔"
                    )
                    response_roman = (
                        f"Bohat acha! {target['medicine_name']} {target.get('medicine_dosage', '')} "
                        f"({target['scheduled_time']}) ko 'le li gayi' mark kar diya gaya hai."
                    )
                else:
                    response_ur = "معاف کیجیے، تصدیق محفوظ نہیں ہو سکی۔ براہِ کرم دوبارہ کوشش کریں۔"
                    response_roman = "Maaf kijiye, tasdeeq mehfooz nahi ho saki. Dobara koshish karein."
            else:
                response_ur = "آج کے لیے کوئی غیر تصدیق شدہ دوا باقی نہیں ہے۔"
                response_roman = "Aaj ke liye koi ghair tasdeeq shuda dawa baaqi nahi hai."

        elif intent == "not_taken":
            target = self._resolve_target_schedule(patient_id, target_schedule_id, now_dt)
            med_txt = (
                f"{target['medicine_name']} {target.get('medicine_dosage', '')} ({target['scheduled_time']})"
                if target
                else "دوا"
            )
            action_taken = "kept_unconfirmed"
            needs_confirmation = bool(target)
            pending_schedule_id = target["schedule_id"] if target else None
            response_ur = (
                f"ٹھیک ہے، {med_txt} ابھی تک 'غیر تصدیق شدہ' رکھی گئی ہے۔ "
                "جب آپ دوا لے لیں تو ضرور تصدیق کریں، یا اگر چھوڑ دی ہو تو وجہ بتائیں۔"
            )
            response_roman = (
                f"Theek hai, {med_txt} abhi tak 'unconfirmed' rakhi gayi hai. "
                "Jab aap dawa le lein to zaroor tasdeeq karein."
            )

        elif intent == "ask_next_dose":
            nxt = self.reminder_agent.get_next_reminder(patient_id, now_dt=now_dt)
            if nxt:
                t12 = format_time_12h(nxt["scheduled_time"])
                response_ur = (
                    f"آپ کی اگلی دوا {nxt['medicine_name']} {nxt.get('medicine_dosage', '')} "
                    f"وقت {t12} ({nxt['scheduled_time']}) پر مقرر ہے۔"
                )
                response_roman = (
                    f"Aap ki agli dawa {nxt['medicine_name']} {nxt.get('medicine_dosage', '')} "
                    f"waqt {t12} ({nxt['scheduled_time']}) par hai."
                )
            else:
                response_ur = "آج کے لیے آپ کی کوئی اور دوا باقی نہیں ہے۔"
                response_roman = "Aaj ke liye aap ki koi aur dawa baaqi nahi hai."

        elif intent == "ask_schedule":
            items = self.reminder_agent.get_today_reminders(
                patient_id, (now_dt.date().isoformat() if now_dt else None)
            )
            if items:
                lines_ur: List[str] = []
                lines_ro: List[str] = []
                for it in items:
                    st_ur = {"taken": "لے لی", "skipped": "چھوڑ دی", "unconfirmed": "باقی ہے"}.get(it["status"], it["status"])
                    lines_ur.append(f"• {it['scheduled_time']} - {it['medicine_name']} {it.get('medicine_dosage', '')} ({st_ur})")
                    lines_ro.append(f"• {it['scheduled_time']} - {it['medicine_name']} {it.get('medicine_dosage', '')} ({it['status']})")
                response_ur = "آج کی دواؤں کا وقت:\n" + "\n".join(lines_ur)
                response_roman = "Aaj ki dawaon ka waqt:\n" + "\n".join(lines_ro)
            else:
                response_ur = "آج کے لیے کوئی تصدیق شدہ دوا شیڈول میں موجود نہیں ہے۔"
                response_roman = "Aaj ke liye koi tasdeeq shuda dawa schedule mein nahi hai."

        else:
            response_ur = (
                "میں دوا یاد دہانی میں مدد کر سکتا ہوں۔ آپ یہ کہہ یا لکھ سکتے ہیں:\n"
                "• 'دوا لے لی' (Dawa le li)\n"
                "• 'ابھی نہیں لی' (Abhi nahi li)\n"
                "• 'دوا کا وقت کیا ہے؟' (Dawa ka time kya hai?)\n"
                "• 'میری اگلی دوا کب ہے؟' (Meri agli dawa kab hai?)"
            )
            response_roman = (
                "Main dawa yaad-dehani mein madad kar sakta hoon. Aap keh ya likh sakte hain: "
                "'Dawa le li', 'Abhi nahi li', 'Dawa ka time kya hai?', ya 'Meri agli dawa kab hai?'"
            )

        audio_bytes = b""
        if generate_audio_reply and response_ur:
            tts = self.tts_service.synthesize(response_ur, language="ur")
            if tts.get("ok"):
                audio_bytes = tts.get("audio_bytes", b"")

        return {
            "ok": True,
            "intent": intent,
            "transcript": cleaned,
            "confidence": round(float(confidence), 2),
            "action_taken": action_taken,
            "needs_confirmation": needs_confirmation,
            "pending_schedule_id": pending_schedule_id,
            "response_ur": response_ur,
            "response_roman": response_roman,
            "audio_bytes": audio_bytes,
            "needs_manual_fallback": False,
        }

    def detect_intent(self, text: str) -> str:
        """Recognize Urdu & Roman Urdu medication commands using rules (+ optional Groq)."""
        low = " ".join((text or "").lower().split())

        # Negative phrases MUST be checked before positive phrases ("nahi li" contains "li"!)
        negative_markers = [
            "abhi nahi li", "nahi li", "nahin li", "na li", "not taken", "didn't take",
            "did not take", "ابھی نہیں لی", "نہیں لی", "نہ لی", "بعد میں لوں", "baad mein",
        ]
        if any(m in low for m in negative_markers):
            return "not_taken"

        next_markers = [
            "agli dawa", "next dose", "next medicine", "kab hai", "اگلی دوا",
            "اگلی خوراک", "کب لینی ہے", "next dawa",
        ]
        if any(m in low for m in next_markers):
            return "ask_next_dose"

        schedule_markers = [
            "dawa ka time", "time kya hai", "waqt kya hai", "schedule", "aaj ki dawa",
            "دوا کا وقت", "دوا کا ٹائم", "آج کی دوا", "ٹائم کیا ہے", "وقت کیا ہے",
        ]
        if any(m in low for m in schedule_markers):
            return "ask_schedule"

        taken_markers = [
            "dawa le li", "dawai le li", "goli le li", "goli kha li", "kha li",
            "le li hai", "le li", "i took", "taken", "دوا لے لی", "دوائی لے لی",
            "گولی لے لی", "گولی کھا لی", "لے لی ہے", "لے لی",
        ]
        if any(m in low for m in taken_markers):
            return "confirm_taken"

        # Optional Groq fallback for varied phrasing
        if self.groq_service.is_available():
            res = self.groq_service.chat_json(
                system_prompt=(
                    "Classify the user's Urdu/Roman Urdu/English medication message into ONE intent: "
                    "confirm_taken, not_taken, ask_next_dose, ask_schedule, or unknown. "
                    "Return JSON: {\"intent\": \"...\"}."
                ),
                user_prompt=text,
            )
            if res["ok"] and isinstance(res.get("data"), dict):
                candidate = str(res["data"].get("intent", "")).strip()
                if candidate in {"confirm_taken", "not_taken", "ask_next_dose", "ask_schedule"}:
                    return candidate

        return "unknown"

    def _resolve_target_schedule(
        self,
        patient_id: int,
        target_schedule_id: Optional[int],
        now_dt: Optional[datetime],
    ) -> Optional[Dict[str, Any]]:
        if target_schedule_id:
            sched = self.reminder_agent.db.get_schedule_by_id(target_schedule_id, patient_id=patient_id)
            if sched:
                sched.setdefault("schedule_id", sched["id"])
                return sched
        date_str = now_dt.date().isoformat() if now_dt else None
        today_items = self.reminder_agent.get_today_reminders(patient_id, date_str)
        unconfirmed = [i for i in today_items if i["status"] == "unconfirmed"]
        if not unconfirmed:
            return None
        # Prefer the earliest unconfirmed dose that is due or closest to current time
        ref = now_dt or datetime.now()
        current_hhmm = ref.strftime("%H:%M")
        due_now = [i for i in unconfirmed if i["scheduled_time"] <= current_hhmm]
        return due_now[-1] if due_now else unconfirmed[0]

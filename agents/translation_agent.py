"""Agent 2: Urdu Translation Agent.

Safety Rule:
- Preserves the EXACT original verified medicine name and dosage.
- Never modifies the verified prescription instructions during translation.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from services.groq_service import GroqService
from utils.helpers import time_period_urdu
from utils.logger import get_logger

logger = get_logger("agents.translation")

_FREQ_URDU_MAP = {
    "once daily": ("دن میں ایک بار", "din mein aik baar"),
    "once at night": ("روزانہ رات کو ایک بار", "rozana raat ko aik baar"),
    "twice daily": ("دن میں دو بار", "din mein do baar"),
    "three times daily": ("دن میں تین بار", "din mein teen baar"),
    "four times daily": ("دن میں چار بار", "din mein chaar baar"),
    "as needed": ("ضرورت کے وقت", "zaroorat ke waqt"),
    "weekly": ("ہفتے میں ایک بار", "hafte mein aik baar"),
}

_TIMING_URDU_MAP = [
    ("after breakfast", "ناشتے کے بعد", "nashte ke baad"),
    ("after dinner", "رات کے کھانے کے بعد", "raat ke khane ke baad"),
    ("after meal", "کھانے کے بعد", "khane ke baad"),
    ("after food", "کھانے کے بعد", "khane ke baad"),
    ("before meal", "کھانے سے پہلے", "khane se pehle"),
    ("before food", "کھانے سے پہلے", "khane se pehle"),
    ("empty stomach", "خالی پیٹ", "khaali pait"),
    ("morning", "صبح", "subah"),
    ("afternoon", "دوپہر", "dopahar"),
    ("evening", "شام", "shaam"),
    ("night", "رات", "raat"),
    ("bedtime", "سونے سے پہلے", "sone se pehle"),
    ("fever", "بخار ہونے پر", "bukhaar hone par"),
]


class UrduTranslationAgent:
    """Translates verified medication instructions into simple Urdu and Roman Urdu."""

    def __init__(self, groq_service: Optional[GroqService] = None) -> None:
        self.groq_service = groq_service or GroqService()

    def translate_instruction(
        self,
        medicine_name: str,
        dosage: str,
        frequency: str,
        timing_notes: str = "",
        use_llm: bool = True,
    ) -> Dict[str, Any]:
        """Translate verified medicine instruction while strictly preserving name and dosage."""
        med_name = (medicine_name or "").strip()
        med_dosage = (dosage or "").strip()
        med_freq = (frequency or "").strip()
        med_timing = (timing_notes or "").strip()

        if not med_name:
            return {
                "ok": False,
                "error": "Medicine name is required for translation.",
                "instructions_ur": "",
                "instructions_roman": "",
                "source": "validation",
            }

        # Try Groq LLM first for natural phrasing, then verify preservation of name & dosage
        if use_llm and self.groq_service.is_available():
            llm_res = self._translate_with_groq(med_name, med_dosage, med_freq, med_timing)
            if llm_res["ok"]:
                return llm_res

        return self._translate_deterministic(med_name, med_dosage, med_freq, med_timing)

    def _translate_with_groq(
        self, name: str, dosage: str, frequency: str, timing_notes: str
    ) -> Dict[str, Any]:
        system_prompt = (
            "You are a careful Urdu medical translator for elderly patients. "
            "Translate the verified medication instruction into simple, respectful Urdu "
            "and Roman Urdu. CRITICAL RULES:\n"
            "1. Keep the EXACT medicine name and dosage string unchanged (in English characters).\n"
            "2. Do NOT add, remove, or change any dosage, frequency, or timing instruction.\n"
            "3. Do NOT give extra medical advice or diagnosis.\n"
            "Return JSON with keys: instructions_ur, instructions_roman."
        )
        user_prompt = (
            f"Medicine Name (preserve exactly): {name}\n"
            f"Dosage (preserve exactly): {dosage}\n"
            f"Frequency: {frequency}\n"
            f"Timing Notes: {timing_notes or 'Not specified'}"
        )
        res = self.groq_service.chat_json(system_prompt=system_prompt, user_prompt=user_prompt)
        if not res["ok"] or not isinstance(res.get("data"), dict):
            return {"ok": False}

        ur_text = str(res["data"].get("instructions_ur", "")).strip()
        roman_text = str(res["data"].get("instructions_roman", "")).strip()

        # Safety verification: exact medicine name and dosage must be preserved verbatim
        def _preserves(text: str) -> bool:
            if not text:
                return False
            if name.lower() not in text.lower():
                return False
            if dosage and dosage.lower() not in text.lower():
                return False
            return True

        if not (_preserves(ur_text) and _preserves(roman_text)):
            logger.warning("LLM translation dropped exact name/dosage; using deterministic fallback.")
            return {"ok": False}

        return {
            "ok": True,
            "medicine_name": name,
            "dosage": dosage,
            "instructions_ur": ur_text,
            "instructions_roman": roman_text,
            "source": res["source"],
        }

    def _translate_deterministic(
        self, name: str, dosage: str, frequency: str, timing_notes: str
    ) -> Dict[str, Any]:
        freq_key = frequency.lower().strip()
        freq_ur, freq_roman = _FREQ_URDU_MAP.get(
            freq_key, (frequency or "مقررہ وقت پر", frequency or "muqarrar waqt par")
        )

        timing_lower = timing_notes.lower()
        timing_ur_parts = []
        timing_roman_parts = []
        for phrase, ur_val, roman_val in _TIMING_URDU_MAP:
            if phrase in timing_lower and ur_val not in timing_ur_parts:
                timing_ur_parts.append(ur_val)
                timing_roman_parts.append(roman_val)

        timing_ur = "، ".join(timing_ur_parts) if timing_ur_parts else (timing_notes if timing_notes else "")
        timing_roman = ", ".join(timing_roman_parts) if timing_roman_parts else (timing_notes if timing_notes else "")

        dosage_part = f" {dosage}" if dosage else ""
        if timing_ur:
            ur_sentence = f"براہِ کرم {name}{dosage_part} کی مقررہ خوراک {freq_ur}، {timing_ur} لیں۔"
            roman_sentence = f"Barah-e-karam {name}{dosage_part} ki muqarrar khuraak {freq_roman}, {timing_roman} lein."
        else:
            ur_sentence = f"براہِ کرم {name}{dosage_part} کی مقررہ خوراک {freq_ur} لیں۔"
            roman_sentence = f"Barah-e-karam {name}{dosage_part} ki muqarrar khuraak {freq_roman} lein."

        return {
            "ok": True,
            "medicine_name": name,
            "dosage": dosage,
            "instructions_ur": ur_sentence,
            "instructions_roman": roman_sentence,
            "source": "deterministic_template",
        }

    def generate_reminder_message(
        self,
        medicine_name: str,
        dosage: str,
        scheduled_time: str,
        dose_label: str = "",
        timing_notes: str = "",
    ) -> Dict[str, str]:
        """Generate simple, friendly Urdu and Roman Urdu reminder text for a scheduled dose."""
        period = time_period_urdu(scheduled_time)
        dose_txt = f" ({dose_label})" if dose_label else ""
        dosage_txt = f" {dosage}" if dosage else ""

        timing_ur = ""
        timing_roman = ""
        timing_lower = (timing_notes or "").lower()
        for phrase, ur_val, roman_val in _TIMING_URDU_MAP:
            if phrase in timing_lower:
                timing_ur = f" {ur_val}"
                timing_roman = f" {roman_val}"
                break

        ur_msg = (
            f"{period['ur']} کا وقت ({scheduled_time}) ہو گیا ہے۔ "
            f"براہِ کرم{timing_ur} {medicine_name}{dosage_txt}{dose_txt} لیں "
            f"اور دوا لینے کے بعد تصدیق کریں۔"
        )
        roman_msg = (
            f"{period['roman'].capitalize()} ka waqt ({scheduled_time}) ho gaya hai. "
            f"Barah-e-karam{timing_roman} {medicine_name}{dosage_txt}{dose_txt} lein "
            f"aur dawa lene ke baad tasdeeq karein."
        )
        return {
            "reminder_message_ur": ur_msg,
            "reminder_message_roman": roman_msg,
        }

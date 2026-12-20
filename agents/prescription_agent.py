"""Agent 1: Gemini Vision-first Prescription Processing Agent.

Safety rules:
- Gemini analyzes the original image; OCR is only a fallback.
- Missing or unclear values stay blank; the model must not guess.
- Every extracted medicine remains pending human verification.
- Reminders cannot be activated until the existing verification workflow succeeds.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from database.db import DatabaseManager
from services.gemini_vision_service import GeminiVisionService
from services.groq_service import GroqService
from services.ocr_service import OCRService
from utils.logger import get_logger
from utils.validators import validate_medicine_entry

logger = get_logger("agents.prescription")


class PrescriptionProcessingAgent:
    """Analyzes prescription images with Gemini Vision and falls back to OCR."""

    def __init__(
        self,
        db: DatabaseManager,
        ocr_service: Optional[OCRService] = None,
        groq_service: Optional[GroqService] = None,
        gemini_service: Optional[GeminiVisionService] = None,
    ) -> None:
        self.db = db
        self.ocr_service = ocr_service or OCRService()
        self.groq_service = groq_service or GroqService()
        self.gemini_service = gemini_service or GeminiVisionService()

    def process_prescription(
        self,
        patient_id: int,
        image_filename: str,
        image_path: str | Path,
        manual_raw_text: str = "",
        doctor_name: str = "",
        prescription_date: str = "",
    ) -> Dict[str, Any]:
        """Analyze the original image with Gemini first, then fall back to OCR."""
        image_path = Path(image_path)
        candidates: List[Dict[str, Any]] = []
        warnings: List[str] = []
        combined_text = ""
        engine_used = "none"
        base_confidence = 0.0
        low_conf_words: List[str] = []

        # Primary path: send the original prescription image to Gemini Vision.
        if self.gemini_service.is_available():
            vision_result = self.gemini_service.analyze_prescription_image(
                image_path, additional_text=manual_raw_text or ""
            )
            if vision_result.get("ok"):
                data = vision_result.get("data") or {}
                combined_text = str(vision_result.get("raw_text") or "").strip()
                candidates = self._normalize_vision_candidates(data.get("medicines", []))
                engine_used = vision_result.get("source", "gemini_vision")
                confidences = [c["confidence"] for c in candidates]
                base_confidence = round(sum(confidences) / len(confidences), 1) if confidences else 0.0
                if not candidates:
                    warnings.append(
                        "Gemini could not confidently identify medicine entries. "
                        "Please enter them manually and verify with a pharmacist/doctor."
                    )
            else:
                warnings.append(
                    "Gemini Vision analysis failed; OCR fallback was used. "
                    + str(vision_result.get("error") or "")
                )
                logger.warning("Gemini unavailable for this image: %s", vision_result.get("error"))
        else:
            warnings.append(
                "Gemini Vision is not configured. OCR fallback was used. "
                "Add GEMINI_API_KEY to enable direct AI image analysis."
            )

        # Fallback path: Tesseract OCR + existing cautious parser.
        if engine_used == "none" or (engine_used.startswith("gemini_vision") and not candidates):
            ocr_result = self.ocr_service.extract_text(image_path)
            low_conf_words = ocr_result.get("low_confidence_words", []) or []
            ocr_text = (manual_raw_text or "").strip() or str(ocr_result.get("text") or "").strip()
            if ocr_text:
                combined_text = ocr_text
                engine_used = "manual_text+ocr_fallback" if manual_raw_text.strip() else ocr_result.get("engine", "ocr_fallback")
                base_confidence = 80.0 if manual_raw_text.strip() else float(ocr_result.get("confidence", 0.0))
                candidates = self.extract_candidates_from_text(
                    raw_text=combined_text,
                    base_confidence=base_confidence,
                    low_conf_words=low_conf_words,
                )
            if ocr_result.get("warning"):
                warnings.append(str(ocr_result["warning"]))
            if not ocr_text and manual_raw_text.strip():
                combined_text = manual_raw_text.strip()
                engine_used = "manual_text"
                base_confidence = 80.0
                candidates = self.extract_candidates_from_text(combined_text, base_confidence)

        if not combined_text and candidates:
            combined_text = "\n".join(c.get("raw_line", "") for c in candidates if c.get("raw_line"))

        # All AI/OCR suggestions remain unverified. Never auto-create reminders.
        rx_id = self.db.create_prescription(
            patient_id=patient_id,
            image_filename=image_filename,
            image_path=str(image_path),
            raw_ocr_text=combined_text,
            ocr_engine=engine_used,
            ocr_confidence=base_confidence,
            doctor_name=doctor_name,
            prescription_date=prescription_date,
            status="pending_verification",
        )

        saved_medicines: List[Dict[str, Any]] = []
        for cand in candidates:
            cand["needs_review"] = True
            med_id = self.db.create_medicine(
                patient_id=patient_id,
                prescription_id=rx_id,
                name=cand["name"],
                dosage=cand["dosage"],
                frequency=cand["frequency"],
                timing_notes=cand["timing_notes"],
                instructions_en=cand["raw_line"],
                confidence=cand["confidence"],
                needs_review=True,
                is_verified=False,
                is_active=False,
            )
            cand["id"] = med_id
            saved_medicines.append(cand)

        if not saved_medicines:
            warnings.append(
                "No candidate medicines could be extracted. Add medicine details manually "
                "and verify them before activating reminders."
            )
        warnings.append(
            "Human verification is mandatory. AI/OCR suggestions cannot activate reminders "
            "until the patient/caregiver checks and confirms every field."
        )

        return {
            "ok": True,
            "prescription_id": rx_id,
            "status": "pending_verification",
            "raw_ocr_text": combined_text,
            "ocr_engine": engine_used,
            "analyzer": engine_used,
            "ocr_confidence": base_confidence,
            "candidates": saved_medicines,
            "warnings": warnings,
        }

    @staticmethod
    def _normalize_vision_candidates(items: Any) -> List[Dict[str, Any]]:
        """Normalize Gemini JSON without filling in absent medical details."""
        if not isinstance(items, list):
            return []
        results: List[Dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            dosage = str(item.get("dosage") or "").strip()
            frequency = str(item.get("frequency") or "").strip()
            timing = str(item.get("timing_notes") or item.get("timing") or "").strip()
            raw_line = str(item.get("raw_line") or name).strip()
            uncertain = item.get("uncertain_fields") or []
            if not isinstance(uncertain, list):
                uncertain = []
            uncertain = [str(x) for x in uncertain]
            for field, value in (
                ("dosage", dosage), ("frequency", frequency), ("timing_notes", timing)
            ):
                if not value and field not in uncertain:
                    uncertain.append(field)
            try:
                confidence = float(item.get("confidence", 50))
            except (TypeError, ValueError):
                confidence = 50.0
            confidence = round(max(0.0, min(95.0, confidence)), 1)
            results.append({
                "name": name[:120],
                "dosage": dosage,
                "frequency": frequency,
                "timing_notes": timing,
                "raw_line": raw_line[:500],
                "confidence": confidence,
                "uncertain_fields": uncertain,
                "needs_review": True,
            })
        return results

    def extract_candidates_from_text(
        self,
        raw_text: str,
        base_confidence: float = 0.0,
        low_conf_words: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Legacy OCR/manual-text fallback parser."""
        cleaned_text = (raw_text or "").strip()
        if not cleaned_text:
            return []
        if self.groq_service.is_available():
            llm_candidates = self._extract_with_groq(cleaned_text, base_confidence)
            if llm_candidates:
                return llm_candidates
        return self._extract_with_rules(cleaned_text, base_confidence, low_conf_words or [])

    def _extract_with_groq(self, raw_text: str, base_confidence: float) -> List[Dict[str, Any]]:
        system_prompt = (
            "You are a careful prescription text parser. Extract ONLY information explicitly "
            "present in the text. NEVER invent or guess a medicine name, dosage, frequency, "
            "or timing. Missing or unclear fields must be empty strings and listed in "
            "uncertain_fields. Return JSON with key medicines; each item has name, dosage, "
            "frequency, timing_notes, raw_line, uncertain_fields."
        )
        res = self.groq_service.chat_json(system_prompt=system_prompt, user_prompt=raw_text)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return []
        items = res["data"].get("medicines")
        if not isinstance(items, list):
            return []
        results: List[Dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            dosage = str(item.get("dosage", "")).strip()
            frequency = str(item.get("frequency", "")).strip()
            timing = str(item.get("timing_notes", "")).strip()
            uncertain = list(item.get("uncertain_fields") or [])
            for field, value in (("dosage", dosage), ("frequency", frequency), ("timing_notes", timing)):
                if not value and field not in uncertain:
                    uncertain.append(field)
            results.append({
                "name": name, "dosage": dosage, "frequency": frequency,
                "timing_notes": timing, "raw_line": str(item.get("raw_line") or name),
                "confidence": max(10.0, min(90.0, base_confidence - 10.0 * len(uncertain))),
                "uncertain_fields": uncertain, "needs_review": True,
            })
        return results

    def _extract_with_rules(
        self, raw_text: str, base_confidence: float, low_conf_words: List[str]
    ) -> List[Dict[str, Any]]:
        """Simple line parser used only when Gemini and Groq text parsing are unavailable."""
        strength_re = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))\b", re.I)
        freq_patterns = [
            (r"\b(once\s+(?:a\s+)?daily|od|q\.?d\.?)\b", "Once daily"),
            (r"\b(twice\s+(?:a\s+)?daily|bd|bid|two\s+times)\b", "Twice daily"),
            (r"\b(thrice\s+(?:a\s+)?daily|tds|tid|three\s+times)\b", "Three times daily"),
            (r"\b(four\s+times|qid)\b", "Four times daily"),
            (r"\b(as\s+needed|prn|when\s+needed)\b", "As needed"),
        ]
        results: List[Dict[str, Any]] = []
        for line in raw_text.splitlines():
            line = line.strip()
            if len(line) < 3 or line.lower().startswith(("dr.", "doctor", "patient", "clinic", "hospital")):
                continue
            stripped = re.sub(r"^\d+[\.\)\-]\s*", "", line).strip()
            match = strength_re.search(stripped)
            dosage = match.group(1).strip() if match else ""
            frequency = next((label for pattern, label in freq_patterns if re.search(pattern, stripped, re.I)), "")
            timing = ""
            if re.search(r"\b(after meal|after food|pc)\b", stripped, re.I):
                timing = "After meal"
            elif re.search(r"\b(before meal|before food|empty stomach|ac)\b", stripped, re.I):
                timing = "Before meal"
            name_part = stripped[:match.start()].strip() if match else re.split(r"\s[-–]\s", stripped, maxsplit=1)[0].strip()
            name_part = re.sub(r"^(?:tab|tablet|cap|capsule|syp|syrup|inj|injection)\.?\s+", "", name_part, flags=re.I).strip(" ,;:-")
            if not name_part or not (match or frequency or re.match(r"^\d+[\.\)]", line) or re.match(r"^(tab|cap|syp)\b", stripped, re.I)):
                continue
            uncertain = [f for f, v in (("dosage", dosage), ("frequency", frequency), ("timing_notes", timing)) if not v]
            results.append({
                "name": name_part[:80], "dosage": dosage, "frequency": frequency,
                "timing_notes": timing, "raw_line": line, "confidence": max(15.0, min(80.0, base_confidence - 12 * len(uncertain))),
                "uncertain_fields": uncertain, "needs_review": True,
            })
        return results

    def verify_prescription(
        self,
        prescription_id: int,
        patient_id: int,
        verified_by_user_id: int,
        edited_medicines: List[Dict[str, Any]],
        verification_notes: str = "",
    ) -> Dict[str, Any]:
        """Validate human-reviewed medicines and mark prescription as verified."""
        rx = self.db.get_prescription_by_id(prescription_id, patient_id=patient_id)
        if not rx:
            return {"ok": False, "error": "Prescription not found."}

        if not edited_medicines:
            return {
                "ok": False,
                "error": "At least one verified medicine is required to verify a prescription.",
            }

        all_errors: List[str] = []
        for idx, med in enumerate(edited_medicines, start=1):
            valid, errs = validate_medicine_entry(med)
            if not valid:
                all_errors.extend([f"Medicine #{idx}: {e}" for e in errs])
        if all_errors:
            return {"ok": False, "error": "Validation failed.", "details": all_errors}

        verified_ids: List[int] = []
        for med in edited_medicines:
            med_id = med.get("id")
            instructions_en = (
                med.get("instructions_en")
                or f"Take {med['name']} {med['dosage']}, {med['frequency']}"
                + (f" ({med.get('timing_notes', '').strip()})" if med.get("timing_notes", "").strip() else "")
                + "."
            )
            if med_id and self.db.get_medicine_by_id(int(med_id), patient_id=patient_id):
                self.db.update_medicine(
                    int(med_id),
                    patient_id=patient_id,
                    name=med["name"],
                    dosage=med["dosage"],
                    frequency=med["frequency"],
                    timing_notes=med.get("timing_notes", ""),
                    instructions_en=instructions_en,
                    needs_review=False,
                    is_verified=True,
                    is_active=True,
                )
                verified_ids.append(int(med_id))
            else:
                new_id = self.db.create_medicine(
                    patient_id=patient_id,
                    prescription_id=prescription_id,
                    name=med["name"],
                    dosage=med["dosage"],
                    frequency=med["frequency"],
                    timing_notes=med.get("timing_notes", ""),
                    instructions_en=instructions_en,
                    confidence=100.0,
                    needs_review=False,
                    is_verified=True,
                    is_active=True,
                )
                verified_ids.append(new_id)

        self.db.update_prescription_status(
            prescription_id=prescription_id,
            patient_id=patient_id,
            status="verified",
            verified_by_user_id=verified_by_user_id,
            verification_notes=verification_notes,
        )
        logger.info("Prescription #%s verified for patient #%s", prescription_id, patient_id)
        return {
            "ok": True,
            "prescription_id": prescription_id,
            "status": "verified",
            "verified_medicine_ids": verified_ids,
        }

"""Gemini Vision service for direct prescription-image understanding.

Gemini is the primary analyzer. OCR is retained as a fallback in PrescriptionProcessingAgent.
The service never treats model output as verified medical instructions.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.gemini_vision")

try:
    from google import genai
    from google.genai import types
    _HAS_GEMINI_SDK = True
except ImportError:
    genai = None
    types = None
    _HAS_GEMINI_SDK = False


class GeminiVisionService:
    """Analyze prescription images with Gemini multimodal input and JSON output."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = (api_key if api_key is not None else self._read_api_key()).strip()
        self.model = (model or get_env("GEMINI_MODEL", "gemini-3.8-flash")).strip()
        self._client: Any = None
        if self.is_available():
            try:
                self._client = genai.Client(api_key=self.api_key)
            except Exception as exc:
                logger.warning("Gemini client initialization failed: %s", exc)
                self._client = None

    @staticmethod
    def _read_api_key() -> str:
        """Read from environment/.env first, then Streamlit secrets if available."""
        key = get_env("GEMINI_API_KEY") or get_env("GOOGLE_API_KEY")
        if key:
            return key
        try:
            import streamlit as st
            return str(st.secrets.get("GEMINI_API_KEY", st.secrets.get("GOOGLE_API_KEY", ""))).strip()
        except Exception:
            return ""

    def is_available(self) -> bool:
        return bool(_HAS_GEMINI_SDK and self.api_key)

    def analyze_prescription_image(
        self, image_path: str | Path, additional_text: str = ""
    ) -> Dict[str, Any]:
        """Send the original image to Gemini and return cautious structured candidates."""
        path = Path(image_path)
        if not path.is_file():
            return {"ok": False, "error": "Prescription image was not found.", "data": None}
        if not self.is_available() or self._client is None:
            return {
                "ok": False,
                "error": "Gemini is unavailable. Install google-genai and configure GEMINI_API_KEY.",
                "data": None,
            }

        mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        if mime_type not in {"image/jpeg", "image/png", "image/webp", "image/bmp"}:
            return {"ok": False, "error": f"Unsupported image type: {mime_type}", "data": None}

        prompt = """
You are a careful multimodal prescription-reading assistant. Inspect the attached
prescription image itself. Read printed and handwritten content, understand layout,
and identify each medicine entry. Use the optional typed text only as supporting
context, never as proof that a medicine is present in the image.

Rules:
- Transcribe only what is visibly supported by the image.
- Do not infer, autocomplete, or guess medicine names, strengths, dosage, frequency,
  route, duration, or timing.
- If any value is unclear, return an empty string for that field and include the
  field name in uncertain_fields. Do not guess from common medical practice.
- Keep the original wording in raw_line. Separate medicine entries carefully.
- Ignore patient/doctor names, addresses, phone numbers, diagnoses and general notes
  unless needed to identify a medicine instruction.
- Confidence is an approximate reading-confidence percentage, not medical certainty.
- Every medicine must have needs_review=true because a human must verify it.
- If no medicine can be read reliably, return an empty medicines list and explain why.
- Never provide medical advice, diagnosis, drug substitutions, or treatment changes.

Return one JSON object with these keys:
{
  "transcribed_text": "brief transcription of readable prescription text",
  "medicines": [
    {
      "name": "visible medicine name or empty string",
      "dosage": "visible strength/dose or empty string",
      "frequency": "visible frequency or empty string",
      "timing_notes": "visible timing or empty string",
      "raw_line": "original visible line",
      "confidence": 0,
      "uncertain_fields": [],
      "needs_review": true
    }
  ],
  "analysis_note": "brief note about unreadable areas, if any"
}
"""
        if additional_text.strip():
            prompt += "\nAdditional user-provided transcription/context (may contain errors):\n" + additional_text.strip()

        try:
            image_bytes = path.read_bytes()
            image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            response = self._client.models.generate_content(
                model=self.model,
                contents=[image_part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                    max_output_tokens=4096,
                ),
            )
            raw = (getattr(response, "text", None) or "").strip()
            if not raw:
                raise ValueError("Gemini returned an empty response.")
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I).strip()
            parsed = json.loads(cleaned)
            if not isinstance(parsed, dict) or not isinstance(parsed.get("medicines"), list):
                raise ValueError("Gemini response did not contain a medicines list.")

            return {
                "ok": True,
                "data": parsed,
                "raw_text": str(parsed.get("transcribed_text") or ""),
                "source": f"gemini_vision:{self.model}",
                "error": None,
            }
        except Exception as exc:
            logger.exception("Gemini prescription image analysis failed")
            return {"ok": False, "error": str(exc), "data": None}

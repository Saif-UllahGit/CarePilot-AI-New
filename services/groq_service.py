"""Groq API service wrapper with graceful fallback when API key is unavailable."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.groq")

try:
    from groq import Groq  # type: ignore

    _HAS_GROQ_SDK = True
except ImportError:
    Groq = None  # type: ignore
    _HAS_GROQ_SDK = False


class GroqService:
    """Thin wrapper over the Groq SDK with strict availability checks and error handling."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = (api_key if api_key is not None else get_env("GROQ_API_KEY")).strip()
        self.model = (model or get_env("GROQ_MODEL", "llama-3.3-70b-versatile")).strip()
        self._client: Any = None
        if self.is_available():
            try:
                self._client = Groq(api_key=self.api_key)
            except Exception as exc:
                logger.warning("Failed to initialize Groq client: %s", exc)
                self._client = None

    def is_available(self) -> bool:
        """Return True if the Groq SDK is installed and an API key is configured."""
        return bool(_HAS_GROQ_SDK and self.api_key)

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> Dict[str, Any]:
        """Send a chat completion request to Groq. Never raises on API errors."""
        if not self.is_available() or self._client is None:
            return {
                "ok": False,
                "content": "",
                "source": "unavailable",
                "error": "GROQ_API_KEY is not configured or groq package is unavailable.",
            }

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            return {
                "ok": True,
                "content": content.strip(),
                "source": f"groq:{self.model}",
                "error": None,
            }
        except Exception as exc:
            logger.error("Groq API call failed: %s", exc)
            return {
                "ok": False,
                "content": "",
                "source": "groq_error",
                "error": str(exc),
            }

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1000,
    ) -> Dict[str, Any]:
        """Request a JSON response from Groq and parse it safely."""
        result = self.chat(
            system_prompt=system_prompt + "\nRespond with valid JSON only. No markdown fences.",
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if not result["ok"]:
            return {"ok": False, "data": None, "source": result["source"], "error": result["error"]}

        raw = result["content"]
        # Strip accidental ```json ... ``` wrappers if present
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
        try:
            parsed = json.loads(cleaned)
            return {"ok": True, "data": parsed, "source": result["source"], "error": None}
        except json.JSONDecodeError as exc:
            logger.warning("Groq returned non-JSON content: %s", exc)
            return {
                "ok": False,
                "data": None,
                "source": "groq_parse_error",
                "error": f"Failed to parse JSON response: {exc}",
            }

    def transcribe_audio(self, audio_bytes: bytes, filename: str = "audio.wav", language: str = "ur") -> Dict[str, Any]:
        """Transcribe audio using Groq Whisper API if configured."""
        if not self.is_available() or self._client is None:
            return {
                "ok": False,
                "text": "",
                "error": "Groq API key not configured for Whisper transcription.",
            }
        try:
            transcription = self._client.audio.transcriptions.create(
                file=(filename, audio_bytes),
                model="whisper-large-v3-turbo",
                language=language,
                response_format="json",
            )
            text = getattr(transcription, "text", "") or ""
            return {"ok": True, "text": text.strip(), "error": None}
        except Exception as exc:
            logger.error("Groq Whisper transcription failed: %s", exc)
            return {"ok": False, "text": "", "error": str(exc)}

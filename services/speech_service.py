"""Speech-to-Text service supporting Urdu/Roman Urdu with uncertainty handling."""

from __future__ import annotations

import io
from typing import Any, Dict, Optional

from services.groq_service import GroqService
from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.speech")

try:
    import speech_recognition as sr  # type: ignore

    _HAS_SR = True
except ImportError:
    sr = None  # type: ignore
    _HAS_SR = False


class SpeechService:
    """Converts audio bytes to text using Groq Whisper or SpeechRecognition (Google free API)."""

    def __init__(
        self,
        provider: Optional[str] = None,
        language: Optional[str] = None,
        groq_service: Optional[GroqService] = None,
    ) -> None:
        self.provider = (provider or get_env("STT_PROVIDER", "google_free")).lower()
        self.language = (language or get_env("STT_LANGUAGE", "ur-PK")).strip()
        self.groq_service = groq_service or GroqService()

    def get_capabilities(self) -> Dict[str, Any]:
        """Report which speech-to-text providers are currently usable."""
        return {
            "provider": self.provider,
            "speech_recognition_installed": _HAS_SR,
            "groq_whisper_available": self.groq_service.is_available(),
            "language": self.language,
        }

    def transcribe_audio_bytes(
        self,
        audio_bytes: bytes,
        filename: str = "voice.wav",
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Transcribe WAV/audio bytes into text.

        Returns:
            dict with keys: ok, text, confidence, provider, error, needs_manual_fallback
        """
        if not audio_bytes:
            return {
                "ok": False,
                "text": "",
                "confidence": 0.0,
                "provider": "none",
                "error": "No audio data received.",
                "needs_manual_fallback": True,
            }

        lang = language or self.language
        short_lang = lang.split("-")[0]

        # 1. Prefer Groq Whisper if explicitly selected or configured and SpeechRecognition absent
        if (self.provider == "groq_whisper" or (not _HAS_SR and self.groq_service.is_available())):
            res = self.groq_service.transcribe_audio(
                audio_bytes=audio_bytes, filename=filename, language=short_lang
            )
            if res["ok"] and res["text"]:
                return {
                    "ok": True,
                    "text": res["text"],
                    "confidence": 0.85,  # Whisper API doesn't emit word-level probability here
                    "provider": "groq_whisper",
                    "error": None,
                    "needs_manual_fallback": False,
                }
            return {
                "ok": False,
                "text": "",
                "confidence": 0.0,
                "provider": "groq_whisper",
                "error": res.get("error") or "Voice recognition failed.",
                "needs_manual_fallback": True,
            }

        # 2. Free Google Web Speech via SpeechRecognition (requires internet & WAV/AIFF/FLAC)
        if _HAS_SR:
            recognizer = sr.Recognizer()
            try:
                with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
                    audio_data = recognizer.record(source)
                result = recognizer.recognize_google(
                    audio_data, language=lang, show_all=True
                )
                if not result or "alternative" not in result:
                    return {
                        "ok": False,
                        "text": "",
                        "confidence": 0.0,
                        "provider": "google_free",
                        "error": "Could not understand the audio clearly.",
                        "needs_manual_fallback": True,
                    }
                best = result["alternative"][0]
                transcript = str(best.get("transcript", "")).strip()
                confidence = float(best.get("confidence", 0.65))
                return {
                    "ok": bool(transcript),
                    "text": transcript,
                    "confidence": round(confidence, 2),
                    "provider": "google_free",
                    "error": None if transcript else "Empty transcript returned.",
                    "needs_manual_fallback": not bool(transcript),
                }
            except sr.UnknownValueError:
                return {
                    "ok": False,
                    "text": "",
                    "confidence": 0.0,
                    "provider": "google_free",
                    "error": "Audio could not be understood. Please speak clearly or type your message.",
                    "needs_manual_fallback": True,
                }
            except sr.RequestError as exc:
                logger.warning("SpeechRecognition network error: %s", exc)
                return {
                    "ok": False,
                    "text": "",
                    "confidence": 0.0,
                    "provider": "google_free",
                    "error": f"Speech service unavailable ({exc}). Please use text input instead.",
                    "needs_manual_fallback": True,
                }
            except Exception as exc:
                logger.warning("Audio decoding error: %s", exc)
                return {
                    "ok": False,
                    "text": "",
                    "confidence": 0.0,
                    "provider": "google_free",
                    "error": f"Could not read audio format ({exc}). Please upload WAV or use text input.",
                    "needs_manual_fallback": True,
                }

        return {
            "ok": False,
            "text": "",
            "confidence": 0.0,
            "provider": "unavailable",
            "error": (
                "No Speech-to-Text package is currently installed. "
                "Install SpeechRecognition or configure GROQ_API_KEY, or use manual text input."
            ),
            "needs_manual_fallback": True,
        }

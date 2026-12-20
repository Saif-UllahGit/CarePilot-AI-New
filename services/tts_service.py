"""Text-to-Speech service generating Urdu audio output via gTTS (with safe fallback)."""

from __future__ import annotations

import io
from typing import Any, Dict, Optional

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.tts")

try:
    from gtts import gTTS  # type: ignore

    _HAS_GTTS = True
except ImportError:
    gTTS = None  # type: ignore
    _HAS_GTTS = False


class TTSService:
    """Generates spoken audio (MP3 bytes) for Urdu/English reminder text."""

    def __init__(self, provider: Optional[str] = None, language: Optional[str] = None) -> None:
        self.provider = (provider or get_env("TTS_PROVIDER", "gtts")).lower()
        self.language = (language or get_env("TTS_LANGUAGE", "ur")).strip()

    def is_available(self) -> bool:
        """Return True if gTTS is installed and TTS is enabled."""
        return bool(_HAS_GTTS and self.provider != "disabled")

    def synthesize(self, text: str, language: Optional[str] = None) -> Dict[str, Any]:
        """Convert text into MP3 audio bytes.

        Returns dict: {ok, audio_bytes, mime_type, provider, error}
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return {
                "ok": False,
                "audio_bytes": b"",
                "mime_type": "audio/mp3",
                "provider": "none",
                "error": "No text provided for speech synthesis.",
            }

        if self.provider == "disabled":
            return {
                "ok": False,
                "audio_bytes": b"",
                "mime_type": "audio/mp3",
                "provider": "disabled",
                "error": "Text-to-Speech is disabled in configuration.",
            }

        if not _HAS_GTTS:
            return {
                "ok": False,
                "audio_bytes": b"",
                "mime_type": "audio/mp3",
                "provider": "unavailable",
                "error": (
                    "gTTS package is not installed. Run `pip install gTTS` "
                    "to enable Urdu voice playback."
                ),
            }

        lang = (language or self.language or "ur").split("-")[0]
        try:
            tts = gTTS(text=cleaned, lang=lang, slow=False)
            buffer = io.BytesIO()
            tts.write_to_fp(buffer)
            audio_bytes = buffer.getvalue()
            return {
                "ok": True,
                "audio_bytes": audio_bytes,
                "mime_type": "audio/mp3",
                "provider": "gtts",
                "error": None,
            }
        except Exception as exc:
            logger.warning("gTTS synthesis failed: %s", exc)
            return {
                "ok": False,
                "audio_bytes": b"",
                "mime_type": "audio/mp3",
                "provider": "gtts",
                "error": f"Audio generation failed (check internet connection): {exc}",
            }

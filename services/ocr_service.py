"""OCR Service supporting Tesseract OCR (with preprocessing and confidence scores)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageFilter, ImageOps

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.ocr")

try:
    import pytesseract  # type: ignore

    _HAS_PYTESSERACT = True
except ImportError:
    pytesseract = None  # type: ignore
    _HAS_PYTESSERACT = False

_WINDOWS_TESSERACT_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


class OCRService:
    """Performs OCR on prescription images with confidence reporting and graceful fallback."""

    def __init__(self, tesseract_cmd: Optional[str] = None) -> None:
        self.engine = get_env("OCR_ENGINE", "tesseract").lower()
        self.min_confidence = float(get_env("OCR_MIN_CONFIDENCE", "60") or 60)
        self.tesseract_cmd = self._resolve_tesseract_cmd(tesseract_cmd)
        if _HAS_PYTESSERACT and self.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd

    @staticmethod
    def _resolve_tesseract_cmd(explicit_cmd: Optional[str]) -> Optional[str]:
        if explicit_cmd and Path(explicit_cmd).exists():
            return explicit_cmd
        env_cmd = get_env("TESSERACT_CMD")
        if env_cmd and Path(env_cmd).exists():
            return env_cmd
        found = shutil.which("tesseract")
        if found:
            return found
        for candidate in _WINDOWS_TESSERACT_CANDIDATES:
            if Path(candidate).exists():
                return candidate
        return None

    def is_available(self) -> bool:
        """Return True when pytesseract and the Tesseract OCR binary are both usable."""
        return bool(_HAS_PYTESSERACT and self.tesseract_cmd)

    @staticmethod
    def preprocess_image(image_path: str | Path) -> Image.Image:
        """Convert to grayscale, boost contrast, and lightly sharpen for clearer OCR."""
        img = Image.open(image_path)
        gray = ImageOps.grayscale(img)
        enhanced = ImageOps.autocontrast(gray)
        sharpened = enhanced.filter(ImageFilter.SHARPEN)
        return sharpened

    def extract_text(self, image_path: str | Path) -> Dict[str, Any]:
        """Extract raw text and average confidence from a prescription image.

        Returns a structured dict with:
          ok, text, confidence, low_confidence_words, engine, warning, error
        """
        path = Path(image_path)
        if not path.exists():
            return {
                "ok": False,
                "text": "",
                "confidence": 0.0,
                "low_confidence_words": [],
                "engine": "none",
                "warning": "",
                "error": f"Image file not found: {path.name}",
            }

        if not self.is_available():
            logger.warning("Tesseract OCR binary not found on this machine.")
            return {
                "ok": False,
                "text": "",
                "confidence": 0.0,
                "low_confidence_words": [],
                "engine": "unavailable",
                "warning": (
                    "Tesseract OCR engine is not installed or TESSERACT_CMD is not configured. "
                    "Please install Tesseract OCR (free, open-source) or enter/paste the "
                    "prescription text manually below for structured extraction and verification."
                ),
                "error": "Tesseract binary unavailable",
            }

        try:
            processed = self.preprocess_image(path)
            data = pytesseract.image_to_data(
                processed, output_type=pytesseract.Output.DICT, config="--psm 6"
            )
            lines: Dict[tuple, List[str]] = {}
            confidences: List[float] = []
            low_conf_words: List[str] = []

            n_items = len(data.get("text", []))
            for i in range(n_items):
                word = str(data["text"][i] or "").strip()
                if not word:
                    continue
                try:
                    conf = float(data["conf"][i])
                except (ValueError, TypeError):
                    conf = -1.0

                key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                lines.setdefault(key, []).append(word)

                if conf >= 0:
                    confidences.append(conf)
                    if conf < self.min_confidence:
                        low_conf_words.append(word)

            raw_text = "\n".join(" ".join(words) for words in lines.values()).strip()
            avg_conf = round(sum(confidences) / len(confidences), 1) if confidences else 0.0

            warning = ""
            if not raw_text:
                warning = (
                    "OCR could not read clear text from this image. "
                    "Please enter the medicine details manually and verify with a pharmacist/doctor."
                )
            elif avg_conf < self.min_confidence:
                warning = (
                    f"Low OCR confidence ({avg_conf}%). Handwritten or blurry prescriptions "
                    "require careful manual verification."
                )

            return {
                "ok": bool(raw_text),
                "text": raw_text,
                "confidence": avg_conf,
                "low_confidence_words": low_conf_words[:25],
                "engine": "tesseract",
                "warning": warning,
                "error": None if raw_text else "No readable text detected.",
            }
        except Exception as exc:
            logger.exception("OCR extraction failed for %s", path.name)
            return {
                "ok": False,
                "text": "",
                "confidence": 0.0,
                "low_confidence_words": [],
                "engine": "tesseract",
                "warning": "OCR failed while processing the image. You can enter the details manually.",
                "error": str(exc),
            }

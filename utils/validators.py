"""Input validation utilities for Sehat Saathi AI."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
TIME_24H_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
PHONE_RE = re.compile(r"^\+?[0-9\-\s]{7,20}$")

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

# Magic byte signatures for common image formats
_IMAGE_SIGNATURES = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".bmp": (b"BM",),
    ".webp": (b"RIFF",),
}


def validate_email(email: str) -> Tuple[bool, str]:
    """Validate an email address format."""
    value = (email or "").strip().lower()
    if not value:
        return False, "Email address is required."
    if not EMAIL_RE.match(value):
        return False, "Please enter a valid email address."
    return True, value


def validate_password(password: str) -> Tuple[bool, str]:
    """Validate minimum password strength requirements."""
    if not password:
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must contain at least one letter and one number."
    return True, ""


def validate_full_name(name: str) -> Tuple[bool, str]:
    """Validate a user's full name."""
    cleaned = " ".join((name or "").split())
    if len(cleaned) < 2:
        return False, "Full name must be at least 2 characters."
    if len(cleaned) > 100:
        return False, "Full name must be under 100 characters."
    return True, cleaned


def validate_phone(phone: str, required: bool = False) -> Tuple[bool, str]:
    """Validate optional/required phone number."""
    cleaned = (phone or "").strip()
    if not cleaned:
        return (False, "Phone number is required.") if required else (True, "")
    if not PHONE_RE.match(cleaned):
        return False, "Please enter a valid phone number."
    return True, cleaned


def validate_time_hhmm(time_str: str) -> Tuple[bool, str]:
    """Validate a 24-hour HH:MM time string."""
    cleaned = (time_str or "").strip()
    if not TIME_24H_RE.match(cleaned):
        return False, "Time must be in 24-hour HH:MM format (e.g., 08:00, 21:30)."
    return True, cleaned


def validate_date_iso(date_str: str) -> Tuple[bool, str]:
    """Validate an ISO YYYY-MM-DD date string."""
    cleaned = (date_str or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
        return True, cleaned
    except ValueError:
        return False, "Date must be in YYYY-MM-DD format."


def validate_uploaded_image(
    filename: str, content_bytes: bytes, max_bytes: int = MAX_UPLOAD_SIZE_BYTES
) -> Tuple[bool, str]:
    """Validate uploaded prescription image extension, size, and magic header."""
    if not filename:
        return False, "No file selected."
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed_list = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        return False, f"Unsupported file type '{ext}'. Allowed: {allowed_list}"
    if not content_bytes:
        return False, "Uploaded file is empty."
    if len(content_bytes) > max_bytes:
        mb = max_bytes / (1024 * 1024)
        return False, f"File exceeds maximum allowed size of {mb:.1f} MB."

    signatures = _IMAGE_SIGNATURES.get(ext, ())
    if signatures and not any(content_bytes.startswith(sig) for sig in signatures):
        return False, "File content does not match a valid image header."

    if ext == ".webp" and (len(content_bytes) < 12 or content_bytes[8:12] != b"WEBP"):
        return False, "File content is not a valid WebP image."

    return True, ""


def validate_medicine_entry(entry: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate a medicine record before verification/activation."""
    errors: List[str] = []
    name = str(entry.get("name", "")).strip()
    dosage = str(entry.get("dosage", "")).strip()
    frequency = str(entry.get("frequency", "")).strip()

    if not name or len(name) < 2:
        errors.append("Medicine name is required and must be at least 2 characters.")
    if not dosage:
        errors.append("Verified dosage/strength is required (e.g., '500 mg' or '1 tablet').")
    if not frequency:
        errors.append("Frequency is required (e.g., 'Twice daily').")

    return len(errors) == 0, errors


def validate_grace_period(minutes: Any) -> Tuple[bool, int, str]:
    """Validate reminder grace period in minutes (5 to 240)."""
    try:
        value = int(minutes)
    except (TypeError, ValueError):
        return False, 30, "Grace period must be a whole number of minutes."
    if value < 5 or value > 240:
        return False, 30, "Grace period must be between 5 and 240 minutes."
    return True, value, ""


def validate_role(role: str) -> Tuple[bool, str]:
    """Validate allowed user role values."""
    normalized = (role or "").strip().lower()
    if normalized not in {"patient", "family"}:
        return False, "Role must be either 'patient' or 'family'."
    return True, normalized


def can_activate_schedule(prescription_verified: Optional[bool], medicine_verified: bool) -> bool:
    """Enforce medical safety gate: schedules can only activate for verified medicines."""
    if prescription_verified is False:
        return False
    return bool(medicine_verified)

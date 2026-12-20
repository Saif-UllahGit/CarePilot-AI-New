"""Security utilities: password hashing, RBAC, and safe file handling."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

try:
    import bcrypt  # type: ignore

    _HAS_BCRYPT = True
except ImportError:
    _HAS_BCRYPT = False

_PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Hash a plaintext password securely using bcrypt (preferred) or PBKDF2-SHA256."""
    if not password or not isinstance(password, str):
        raise ValueError("Password must be a non-empty string.")

    if _HAS_BCRYPT:
        salt = bcrypt.gensalt(rounds=12)
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
        return f"bcrypt${hashed.decode('utf-8')}"

    salt_bytes = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt_bytes, _PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_bytes.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored hash using constant-time compare."""
    if not password or not stored_hash:
        return False

    try:
        if stored_hash.startswith("bcrypt$"):
            if not _HAS_BCRYPT:
                return False
            raw_hash = stored_hash[len("bcrypt$") :].encode("utf-8")
            return bcrypt.checkpw(password.encode("utf-8"), raw_hash)

        if stored_hash.startswith("pbkdf2_sha256$"):
            parts = stored_hash.split("$")
            if len(parts) != 4:
                return False
            iterations = int(parts[1])
            salt_bytes = bytes.fromhex(parts[2])
            expected_digest = bytes.fromhex(parts[3])
            actual_digest = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt_bytes, iterations
            )
            return hmac.compare_digest(actual_digest, expected_digest)

        return False
    except (ValueError, TypeError):
        return False


def generate_safe_filename(original_name: str, allowed_extensions: Iterable[str]) -> str:
    """Generate a non-predictable, traversal-safe filename keeping a validated extension."""
    cleaned = Path(original_name).name
    ext = Path(cleaned).suffix.lower()
    allowed = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in allowed_extensions}
    if ext not in allowed:
        raise ValueError(f"File extension '{ext}' is not permitted.")
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(cleaned).stem)[:32].strip("_") or "rx"
    return f"{stem}_{uuid.uuid4().hex[:12]}{ext}"


def has_role(user: Optional[Dict[str, Any]], allowed_roles: Iterable[str]) -> bool:
    """Return True if the authenticated user holds one of the allowed roles."""
    if not user:
        return False
    return user.get("role") in set(allowed_roles)


def mask_email(email: str) -> str:
    """Mask an email address for safe display in logs or summaries."""
    if not email or "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[:2] + "*" * min(len(local) - 2, 5)
    return f"{masked_local}@{domain}"


def sanitize_text_for_log(text: str, max_len: int = 160) -> str:
    """Strip newlines and truncate text before writing to logs."""
    if not text:
        return ""
    cleaned = " ".join(str(text).split())
    if len(cleaned) > max_len:
        return cleaned[:max_len] + "..."
    return cleaned


def is_safe_path(base_dir: Path, candidate_path: Path) -> bool:
    """Ensure candidate_path resolves inside base_dir (prevents path traversal)."""
    try:
        base_resolved = base_dir.resolve()
        candidate_resolved = candidate_path.resolve()
        return candidate_resolved == base_resolved or base_resolved in candidate_resolved.parents
    except OSError:
        return False

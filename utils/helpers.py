"""Shared helpers, configuration loading, and localization labels."""

from __future__ import annotations

import csv
import html
import io
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_env(key: str, default: str = "") -> str:
    """Read an environment variable with a default fallback."""
    return os.getenv(key, default).strip()


def get_database_path() -> Path:
    """Return the configured SQLite database file path."""
    raw = get_env("DATABASE_PATH", "database/sehat_saathi.db")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_upload_dir() -> Path:
    """Return the configured prescription upload directory."""
    raw = get_env("UPLOAD_DIR", "uploads")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def today_iso() -> str:
    """Return today's date as YYYY-MM-DD."""
    return date.today().isoformat()


def now_iso() -> str:
    """Return current local timestamp as ISO string (seconds precision)."""
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def format_time_12h(hhmm: str) -> str:
    """Convert 'HH:MM' into friendly 12-hour format like '08:00 AM'."""
    try:
        dt = datetime.strptime(hhmm.strip(), "%H:%M")
        return dt.strftime("%I:%M %p")
    except (ValueError, AttributeError):
        return str(hhmm)


def time_period_urdu(hhmm: str) -> Dict[str, str]:
    """Return Urdu and Roman Urdu time-of-day wording for a 24-hour HH:MM time."""
    try:
        hour = int(hhmm.split(":")[0])
    except (ValueError, IndexError, AttributeError):
        return {"en": "scheduled time", "ur": "مقررہ وقت", "roman": "muqarrar waqt"}

    if 5 <= hour < 12:
        return {"en": "morning", "ur": "صبح", "roman": "subah"}
    if 12 <= hour < 17:
        return {"en": "afternoon", "ur": "دوپہر", "roman": "dopahar"}
    if 17 <= hour < 21:
        return {"en": "evening", "ur": "شام", "roman": "shaam"}
    return {"en": "night", "ur": "رات", "roman": "raat"}


def parse_days_of_week(days_str: str) -> List[int]:
    """Parse comma-separated weekday integers (0=Mon..6=Sun) or 'daily'."""
    cleaned = (days_str or "daily").strip().lower()
    if cleaned in {"daily", "all", "*"}:
        return [0, 1, 2, 3, 4, 5, 6]
    mapping = {
        "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6
    }
    days: List[int] = []
    for token in cleaned.split(","):
        tok = token.strip()
        if tok.isdigit() and 0 <= int(tok) <= 6:
            days.append(int(tok))
        elif tok[:3] in mapping:
            days.append(mapping[tok[:3]])
    return sorted(set(days)) if days else [0, 1, 2, 3, 4, 5, 6]


def is_scheduled_for_date(days_str: str, target_date: date) -> bool:
    """Return True if a schedule runs on target_date."""
    return target_date.weekday() in parse_days_of_week(days_str)


def week_date_range(end_date: Optional[date] = None, days: int = 7) -> List[str]:
    """Return ISO date strings ending at end_date (inclusive)."""
    anchor = end_date or date.today()
    return [(anchor - timedelta(days=offset)).isoformat() for offset in range(days - 1, -1, -1)]


def rows_to_csv(rows: List[Dict[str, Any]], fieldnames: Optional[List[str]] = None) -> str:
    """Convert a list of dictionaries to a UTF-8 CSV string."""
    if not rows and not fieldnames:
        return ""
    keys = fieldnames or list(rows[0].keys())
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=keys, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return output.getvalue()


STATUS_LABELS: Dict[str, Dict[str, str]] = {
    "taken": {
        "en": "Taken",
        "ur": "لے لی گئی",
        "roman": "Le li gayi",
        "color": "#15803d",
        "bg": "#dcfce7",
    },
    "skipped": {
        "en": "Skipped",
        "ur": "چھوڑ دی گئی",
        "roman": "Chhor di gayi",
        "color": "#b45309",
        "bg": "#fef3c7",
    },
    "unconfirmed": {
        "en": "Unconfirmed",
        "ur": "غیر تصدیق شدہ",
        "roman": "Ghair tasdeeq shuda",
        "color": "#1d4ed8",
        "bg": "#dbeafe",
    },
}


MEDICAL_DISCLAIMER = (
    "Sehat Saathi AI is a medication assistance and monitoring tool only. "
    "It is NOT a doctor replacement, does NOT diagnose conditions, and does NOT "
    "prescribe or change medications. Always verify prescription details with a "
    "qualified doctor or pharmacist."
)

MEDICAL_DISCLAIMER_UR = (
    "صحت ساتھی اے آئی صرف دوا یاد دہانی اور نگرانی کا نظام ہے۔ یہ ڈاکٹر کا متبادل نہیں ہے "
    "اور نہ ہی تشخیص یا دوا تجویز کرتا ہے۔ براہِ کرم ہر نسخہ اپنے ڈاکٹر یا فارماسسٹ سے تصدیق کریں۔"
)


_LTR_SEGMENT_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9\s\.\-\+\/%:,()]*[A-Za-z0-9\)%]|[A-Za-z0-9]+)")


def format_urdu_bidi_html(text: str) -> str:
    """Escape HTML, preserve newlines, and isolate LTR segments inside RTL Urdu text."""
    raw = str(text or "")
    parts: List[str] = []
    last_end = 0
    for match in _LTR_SEGMENT_RE.finditer(raw):
        if match.start() > last_end:
            parts.append(html.escape(raw[last_end : match.start()]).replace("\n", "<br/>"))
        parts.append(f'<bdi dir="ltr">{html.escape(match.group(0))}</bdi>')
        last_end = match.end()
    if last_end < len(raw):
        parts.append(html.escape(raw[last_end:]).replace("\n", "<br/>"))
    return "".join(parts)

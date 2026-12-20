"""SQLite Database Manager with parameterized CRUD operations for Sehat Saathi AI."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from utils.helpers import get_database_path, is_scheduled_for_date, now_iso, today_iso
from utils.logger import get_logger

logger = get_logger("database.db")

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


class DatabaseManager:
    """Manages SQLite connections, schema initialization, and CRUD across all 8 tables."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else get_database_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_database()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection with foreign keys enabled and dict-like rows."""
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_database(self) -> None:
        """Create tables and indexes defined in schema.sql if not already present."""
        schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connection() as conn:
            conn.executescript(schema_sql)

    @staticmethod
    def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        return dict(row) if row is not None else None

    @staticmethod
    def _rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # 1. USERS CRUD
    # ------------------------------------------------------------------
    def create_user(
        self,
        full_name: str,
        email: str,
        password_hash: str,
        role: str,
        phone: str = "",
        preferred_language: str = "ur",
        grace_period_minutes: int = 30,
    ) -> int:
        email_norm = email.strip().lower()
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (
                    full_name, email, password_hash, role, phone,
                    preferred_language, grace_period_minutes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    full_name.strip(),
                    email_norm,
                    password_hash,
                    role.strip().lower(),
                    phone.strip(),
                    preferred_language,
                    int(grace_period_minutes),
                ),
            )
            user_id = int(cur.lastrowid)
            # Automatically link any pending family invitations matching this email
            if role.strip().lower() == "family":
                conn.execute(
                    """
                    UPDATE family_members
                    SET family_user_id = ?
                    WHERE lower(family_email) = ? AND family_user_id IS NULL
                    """,
                    (user_id, email_norm),
                )
            return user_id

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            row = conn.execute(
                """
                SELECT id, full_name, email, role, phone, preferred_language,
                       grace_period_minutes, email_notifications, in_app_notifications,
                       is_active, created_at, updated_at
                FROM users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def get_user_by_email(self, email: str, include_password: bool = False) -> Optional[Dict[str, Any]]:
        cols = (
            "*"
            if include_password
            else """id, full_name, email, role, phone, preferred_language,
                    grace_period_minutes, email_notifications, in_app_notifications,
                    is_active, created_at, updated_at"""
        )
        with self._connection() as conn:
            row = conn.execute(
                f"SELECT {cols} FROM users WHERE lower(email) = ?",
                (email.strip().lower(),),
            ).fetchone()
            return self._row_to_dict(row)

    def update_user_settings(
        self,
        user_id: int,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
        preferred_language: Optional[str] = None,
        grace_period_minutes: Optional[int] = None,
        email_notifications: Optional[bool] = None,
        in_app_notifications: Optional[bool] = None,
    ) -> bool:
        updates: List[str] = []
        params: List[Any] = []
        if full_name is not None:
            updates.append("full_name = ?")
            params.append(full_name.strip())
        if phone is not None:
            updates.append("phone = ?")
            params.append(phone.strip())
        if preferred_language is not None:
            updates.append("preferred_language = ?")
            params.append(preferred_language)
        if grace_period_minutes is not None:
            updates.append("grace_period_minutes = ?")
            params.append(int(grace_period_minutes))
        if email_notifications is not None:
            updates.append("email_notifications = ?")
            params.append(1 if email_notifications else 0)
        if in_app_notifications is not None:
            updates.append("in_app_notifications = ?")
            params.append(1 if in_app_notifications else 0)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(now_iso())
        params.append(user_id)

        with self._connection() as conn:
            cur = conn.execute(
                f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )
            return cur.rowcount > 0

    def update_user_password(self, user_id: int, new_password_hash: str) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (new_password_hash, now_iso(), user_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 2. FAMILY MEMBERS CRUD & AUTHORIZATION
    # ------------------------------------------------------------------
    def add_family_member(
        self,
        patient_id: int,
        family_name: str,
        family_email: str,
        relationship: str = "Family Member",
        can_view_schedule: bool = True,
        can_view_reports: bool = True,
        receive_alerts: bool = True,
    ) -> int:
        email_norm = family_email.strip().lower()
        existing_user = self.get_user_by_email(email_norm)
        family_user_id = (
            existing_user["id"]
            if existing_user and existing_user["role"] == "family"
            else None
        )
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO family_members (
                    patient_id, family_user_id, family_name, family_email,
                    relationship, can_view_schedule, can_view_reports,
                    receive_alerts, authorization_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active')
                ON CONFLICT(patient_id, family_email) DO UPDATE SET
                    family_name = excluded.family_name,
                    family_user_id = COALESCE(excluded.family_user_id, family_members.family_user_id),
                    relationship = excluded.relationship,
                    can_view_schedule = excluded.can_view_schedule,
                    can_view_reports = excluded.can_view_reports,
                    receive_alerts = excluded.receive_alerts,
                    authorization_status = 'active'
                """,
                (
                    patient_id,
                    family_user_id,
                    family_name.strip(),
                    email_norm,
                    relationship.strip(),
                    1 if can_view_schedule else 0,
                    1 if can_view_reports else 0,
                    1 if receive_alerts else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_family_members_for_patient(
        self, patient_id: int, active_only: bool = False
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM family_members WHERE patient_id = ?"
        params: List[Any] = [patient_id]
        if active_only:
            sql += " AND authorization_status = 'active'"
        sql += " ORDER BY created_at DESC"
        with self._connection() as conn:
            return self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

    def get_authorized_patients_for_family(self, family_user_id: int) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            user = conn.execute(
                "SELECT email FROM users WHERE id = ?", (family_user_id,)
            ).fetchone()
            if not user:
                return []
            email_norm = user["email"].lower()
            rows = conn.execute(
                """
                SELECT u.id AS patient_id, u.full_name, u.email, u.phone,
                       u.preferred_language, u.grace_period_minutes,
                       fm.id AS link_id, fm.relationship, fm.can_view_schedule,
                       fm.can_view_reports, fm.receive_alerts, fm.authorization_status
                FROM family_members fm
                JOIN users u ON u.id = fm.patient_id
                WHERE (fm.family_user_id = ? OR lower(fm.family_email) = ?)
                  AND fm.authorization_status = 'active'
                ORDER BY u.full_name ASC
                """,
                (family_user_id, email_norm),
            ).fetchall()
            return self._rows_to_list(rows)

    def is_family_authorized(
        self,
        family_user_id: int,
        patient_id: int,
        permission: Optional[str] = None,
    ) -> bool:
        """Check whether a family account has active permission for a patient."""
        patients = self.get_authorized_patients_for_family(family_user_id)
        for p in patients:
            if p["patient_id"] == patient_id:
                if permission is None:
                    return True
                return bool(p.get(permission, 0))
        return False

    def revoke_family_member(self, patient_id: int, family_member_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                """
                UPDATE family_members
                SET authorization_status = 'revoked'
                WHERE id = ? AND patient_id = ?
                """,
                (family_member_id, patient_id),
            )
            return cur.rowcount > 0

    def delete_family_member(self, patient_id: int, family_member_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                "DELETE FROM family_members WHERE id = ? AND patient_id = ?",
                (family_member_id, patient_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 3. PRESCRIPTIONS CRUD
    # ------------------------------------------------------------------
    def create_prescription(
        self,
        patient_id: int,
        image_filename: str,
        image_path: str,
        raw_ocr_text: str = "",
        ocr_engine: str = "tesseract",
        ocr_confidence: float = 0.0,
        doctor_name: str = "",
        prescription_date: str = "",
        status: str = "pending_verification",
    ) -> int:
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO prescriptions (
                    patient_id, image_filename, image_path, raw_ocr_text,
                    ocr_engine, ocr_confidence, doctor_name, prescription_date, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    image_filename,
                    image_path,
                    raw_ocr_text,
                    ocr_engine,
                    float(ocr_confidence),
                    doctor_name.strip(),
                    prescription_date.strip(),
                    status,
                ),
            )
            return int(cur.lastrowid)

    def get_prescription_by_id(
        self, prescription_id: int, patient_id: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        sql = "SELECT * FROM prescriptions WHERE id = ?"
        params: List[Any] = [prescription_id]
        if patient_id is not None:
            sql += " AND patient_id = ?"
            params.append(patient_id)
        with self._connection() as conn:
            return self._row_to_dict(conn.execute(sql, tuple(params)).fetchone())

    def get_prescriptions_for_patient(self, patient_id: int) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY created_at DESC",
                (patient_id,),
            ).fetchall()
            return self._rows_to_list(rows)

    def update_prescription_status(
        self,
        prescription_id: int,
        patient_id: int,
        status: str,
        verified_by_user_id: Optional[int] = None,
        verification_notes: str = "",
    ) -> bool:
        verified_at = now_iso() if status == "verified" else None
        with self._connection() as conn:
            cur = conn.execute(
                """
                UPDATE prescriptions
                SET status = ?, verified_by_user_id = ?, verified_at = ?, verification_notes = ?
                WHERE id = ? AND patient_id = ?
                """,
                (
                    status,
                    verified_by_user_id,
                    verified_at,
                    verification_notes.strip(),
                    prescription_id,
                    patient_id,
                ),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 4. MEDICINES CRUD
    # ------------------------------------------------------------------
    def create_medicine(
        self,
        patient_id: int,
        name: str,
        dosage: str = "",
        frequency: str = "",
        timing_notes: str = "",
        instructions_en: str = "",
        instructions_ur: str = "",
        instructions_roman: str = "",
        prescription_id: Optional[int] = None,
        confidence: float = 0.0,
        needs_review: bool = True,
        is_verified: bool = False,
        is_active: bool = True,
    ) -> int:
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO medicines (
                    patient_id, prescription_id, name, dosage, frequency,
                    timing_notes, instructions_en, instructions_ur, instructions_roman,
                    confidence, needs_review, is_verified, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    prescription_id,
                    name.strip(),
                    dosage.strip(),
                    frequency.strip(),
                    timing_notes.strip(),
                    instructions_en.strip(),
                    instructions_ur.strip(),
                    instructions_roman.strip(),
                    float(confidence),
                    1 if needs_review else 0,
                    1 if is_verified else 0,
                    1 if is_active else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_medicine_by_id(
        self, medicine_id: int, patient_id: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        sql = "SELECT * FROM medicines WHERE id = ?"
        params: List[Any] = [medicine_id]
        if patient_id is not None:
            sql += " AND patient_id = ?"
            params.append(patient_id)
        with self._connection() as conn:
            return self._row_to_dict(conn.execute(sql, tuple(params)).fetchone())

    def get_medicines_for_patient(
        self,
        patient_id: int,
        active_only: bool = False,
        verified_only: bool = False,
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM medicines WHERE patient_id = ?"
        params: List[Any] = [patient_id]
        if active_only:
            sql += " AND is_active = 1"
        if verified_only:
            sql += " AND is_verified = 1"
        sql += " ORDER BY created_at DESC, id DESC"
        with self._connection() as conn:
            return self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

    def get_medicines_for_prescription(self, prescription_id: int) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM medicines WHERE prescription_id = ? ORDER BY id ASC",
                (prescription_id,),
            ).fetchall()
            return self._rows_to_list(rows)

    def update_medicine(
        self,
        medicine_id: int,
        patient_id: int,
        **fields: Any,
    ) -> bool:
        allowed = {
            "name",
            "dosage",
            "frequency",
            "timing_notes",
            "instructions_en",
            "instructions_ur",
            "instructions_roman",
            "confidence",
            "needs_review",
            "is_verified",
            "is_active",
        }
        updates: List[str] = []
        params: List[Any] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            updates.append(f"{k} = ?")
            if k in {"needs_review", "is_verified", "is_active"}:
                params.append(1 if v else 0)
            elif k == "confidence":
                params.append(float(v))
            else:
                params.append(str(v).strip())
        if not updates:
            return False
        params.extend([medicine_id, patient_id])
        with self._connection() as conn:
            cur = conn.execute(
                f"UPDATE medicines SET {', '.join(updates)} WHERE id = ? AND patient_id = ?",
                tuple(params),
            )
            return cur.rowcount > 0

    def delete_medicine(self, medicine_id: int, patient_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                "DELETE FROM medicines WHERE id = ? AND patient_id = ?",
                (medicine_id, patient_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 5. SCHEDULES CRUD
    # ------------------------------------------------------------------
    def create_schedule(
        self,
        patient_id: int,
        medicine_id: int,
        scheduled_time: str,
        days_of_week: str = "daily",
        dose_label: str = "",
        reminder_message_ur: str = "",
        reminder_message_roman: str = "",
        grace_period_minutes: int = 30,
        is_active: bool = True,
    ) -> int:
        # Enforce verification safety gate at database level as well.
        med = self.get_medicine_by_id(medicine_id, patient_id=patient_id)
        if not med:
            raise ValueError("Medicine not found for this patient.")
        if not bool(med.get("is_verified")):
            raise ValueError(
                "Cannot activate a reminder schedule for an unverified medicine."
            )
        if med.get("prescription_id"):
            rx = self.get_prescription_by_id(med["prescription_id"], patient_id=patient_id)
            if rx and rx.get("status") != "verified":
                raise ValueError(
                    "Prescription must be verified before activating medication schedules."
                )

        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO schedules (
                    patient_id, medicine_id, scheduled_time, days_of_week,
                    dose_label, reminder_message_ur, reminder_message_roman,
                    grace_period_minutes, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    medicine_id,
                    scheduled_time.strip(),
                    days_of_week.strip(),
                    dose_label.strip(),
                    reminder_message_ur.strip(),
                    reminder_message_roman.strip(),
                    int(grace_period_minutes),
                    1 if is_active else 0,
                ),
            )
            return int(cur.lastrowid)

    def get_schedule_by_id(
        self, schedule_id: int, patient_id: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        sql = """
            SELECT s.*, m.name AS medicine_name, m.dosage AS medicine_dosage,
                   m.frequency AS medicine_frequency, m.timing_notes,
                   m.instructions_en, m.instructions_ur, m.instructions_roman,
                   m.is_verified AS medicine_verified
            FROM schedules s
            JOIN medicines m ON m.id = s.medicine_id
            WHERE s.id = ?
        """
        params: List[Any] = [schedule_id]
        if patient_id is not None:
            sql += " AND s.patient_id = ?"
            params.append(patient_id)
        with self._connection() as conn:
            return self._row_to_dict(conn.execute(sql, tuple(params)).fetchone())

    def get_schedules_for_patient(
        self, patient_id: int, active_only: bool = True
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT s.*, m.name AS medicine_name, m.dosage AS medicine_dosage,
                   m.frequency AS medicine_frequency, m.timing_notes,
                   m.instructions_en, m.instructions_ur, m.instructions_roman,
                   m.is_verified AS medicine_verified
            FROM schedules s
            JOIN medicines m ON m.id = s.medicine_id
            WHERE s.patient_id = ?
        """
        params: List[Any] = [patient_id]
        if active_only:
            sql += " AND s.is_active = 1 AND m.is_active = 1"
        sql += " ORDER BY s.scheduled_time ASC, m.name ASC"
        with self._connection() as conn:
            return self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

    def get_all_active_schedules(self) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT s.*, m.name AS medicine_name, m.dosage AS medicine_dosage,
                       u.full_name AS patient_name, u.preferred_language
                FROM schedules s
                JOIN medicines m ON m.id = s.medicine_id
                JOIN users u ON u.id = s.patient_id
                WHERE s.is_active = 1 AND m.is_active = 1 AND m.is_verified = 1
                ORDER BY s.scheduled_time ASC
                """
            ).fetchall()
            return self._rows_to_list(rows)

    def update_schedule(self, schedule_id: int, patient_id: int, **fields: Any) -> bool:
        allowed = {
            "scheduled_time",
            "days_of_week",
            "dose_label",
            "reminder_message_ur",
            "reminder_message_roman",
            "grace_period_minutes",
            "is_active",
        }
        updates: List[str] = []
        params: List[Any] = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            updates.append(f"{k} = ?")
            if k == "is_active":
                params.append(1 if v else 0)
            elif k == "grace_period_minutes":
                params.append(int(v))
            else:
                params.append(str(v).strip())
        if not updates:
            return False
        params.extend([schedule_id, patient_id])
        with self._connection() as conn:
            cur = conn.execute(
                f"UPDATE schedules SET {', '.join(updates)} WHERE id = ? AND patient_id = ?",
                tuple(params),
            )
            return cur.rowcount > 0

    def delete_schedule(self, schedule_id: int, patient_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                "DELETE FROM schedules WHERE id = ? AND patient_id = ?",
                (schedule_id, patient_id),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # 6. CONFIRMATIONS CRUD
    # ------------------------------------------------------------------
    def ensure_daily_confirmations(
        self, patient_id: int, target_date: Optional[str] = None
    ) -> int:
        """Create 'unconfirmed' confirmation slots for all active schedules on target_date."""
        date_str = target_date or today_iso()
        target_dt = date.fromisoformat(date_str)
        schedules = self.get_schedules_for_patient(patient_id, active_only=True)
        created = 0
        with self._connection() as conn:
            for sched in schedules:
                if not is_scheduled_for_date(sched["days_of_week"], target_dt):
                    continue
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO confirmations (
                        schedule_id, patient_id, scheduled_date, scheduled_time,
                        status, confirmation_method
                    ) VALUES (?, ?, ?, ?, 'unconfirmed', 'system')
                    """,
                    (sched["id"], patient_id, date_str, sched["scheduled_time"]),
                )
                created += cur.rowcount
        return created

    def upsert_confirmation(
        self,
        schedule_id: int,
        patient_id: int,
        status: str,
        scheduled_date: Optional[str] = None,
        confirmation_method: str = "manual",
        voice_transcript: str = "",
        notes: str = "",
    ) -> int:
        if status not in {"taken", "skipped", "unconfirmed"}:
            raise ValueError(f"Invalid confirmation status: {status}")
        sched = self.get_schedule_by_id(schedule_id, patient_id=patient_id)
        if not sched:
            raise ValueError("Schedule not found for this patient.")

        date_str = scheduled_date or today_iso()
        confirmed_at = now_iso() if status in {"taken", "skipped"} else None

        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO confirmations (
                    schedule_id, patient_id, scheduled_date, scheduled_time,
                    status, confirmation_method, voice_transcript, notes, confirmed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(schedule_id, scheduled_date) DO UPDATE SET
                    status = excluded.status,
                    confirmation_method = excluded.confirmation_method,
                    voice_transcript = excluded.voice_transcript,
                    notes = excluded.notes,
                    confirmed_at = excluded.confirmed_at
                """,
                (
                    schedule_id,
                    patient_id,
                    date_str,
                    sched["scheduled_time"],
                    status,
                    confirmation_method,
                    voice_transcript.strip(),
                    notes.strip(),
                    confirmed_at,
                ),
            )
            row = conn.execute(
                "SELECT id FROM confirmations WHERE schedule_id = ? AND scheduled_date = ?",
                (schedule_id, date_str),
            ).fetchone()
            return int(row["id"])

    def get_schedule_with_status_for_date(
        self, patient_id: int, target_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Return scheduled doses for a given date with their confirmation status."""
        date_str = target_date or today_iso()
        self.ensure_daily_confirmations(patient_id, date_str)
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT c.id AS confirmation_id, c.schedule_id, c.scheduled_date,
                       c.scheduled_time, c.status, c.confirmation_method,
                       c.voice_transcript, c.notes, c.confirmed_at,
                       s.dose_label, s.grace_period_minutes, s.days_of_week,
                       s.reminder_message_ur, s.reminder_message_roman,
                       m.id AS medicine_id, m.name AS medicine_name,
                       m.dosage AS medicine_dosage, m.frequency AS medicine_frequency,
                       m.timing_notes, m.instructions_en, m.instructions_ur,
                       m.instructions_roman
                FROM confirmations c
                JOIN schedules s ON s.id = c.schedule_id
                JOIN medicines m ON m.id = s.medicine_id
                WHERE c.patient_id = ? AND c.scheduled_date = ?
                ORDER BY c.scheduled_time ASC, m.name ASC
                """,
                (patient_id, date_str),
            ).fetchall()
            return self._rows_to_list(rows)

    def get_confirmations_in_range(
        self, patient_id: int, start_date: str, end_date: str
    ) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT c.*, s.dose_label, m.name AS medicine_name,
                       m.dosage AS medicine_dosage, m.frequency AS medicine_frequency
                FROM confirmations c
                JOIN schedules s ON s.id = c.schedule_id
                JOIN medicines m ON m.id = s.medicine_id
                WHERE c.patient_id = ? AND c.scheduled_date BETWEEN ? AND ?
                ORDER BY c.scheduled_date DESC, c.scheduled_time ASC
                """,
                (patient_id, start_date, end_date),
            ).fetchall()
            return self._rows_to_list(rows)

    def get_overdue_unconfirmed(
        self,
        patient_id: Optional[int] = None,
        now_dt: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Find today's doses still marked UNCONFIRMED past their grace period."""
        ref = now_dt or datetime.now()
        date_str = ref.date().isoformat()
        if patient_id is not None:
            self.ensure_daily_confirmations(patient_id, date_str)
        sql = """
            SELECT c.id AS confirmation_id, c.schedule_id, c.patient_id,
                   c.scheduled_date, c.scheduled_time, c.status,
                   s.grace_period_minutes, s.dose_label,
                   m.name AS medicine_name, m.dosage AS medicine_dosage,
                   u.full_name AS patient_name, u.grace_period_minutes AS user_grace_minutes
            FROM confirmations c
            JOIN schedules s ON s.id = c.schedule_id
            JOIN medicines m ON m.id = s.medicine_id
            JOIN users u ON u.id = c.patient_id
            WHERE c.scheduled_date = ? AND c.status = 'unconfirmed'
              AND s.is_active = 1 AND m.is_active = 1
        """
        params: List[Any] = [date_str]
        if patient_id is not None:
            sql += " AND c.patient_id = ?"
            params.append(patient_id)

        with self._connection() as conn:
            rows = self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

        overdue: List[Dict[str, Any]] = []
        for row in rows:
            try:
                hour, minute = map(int, row["scheduled_time"].split(":"))
                sched_dt = ref.replace(hour=hour, minute=minute, second=0, microsecond=0)
            except (ValueError, TypeError):
                continue
            grace = int(row.get("grace_period_minutes") or row.get("user_grace_minutes") or 30)
            elapsed_minutes = (ref - sched_dt).total_seconds() / 60.0
            if elapsed_minutes >= grace:
                row["elapsed_minutes"] = int(elapsed_minutes)
                overdue.append(row)
        return overdue

    # ------------------------------------------------------------------
    # 7. ALERTS CRUD
    # ------------------------------------------------------------------
    def create_alert(
        self,
        patient_id: int,
        title: str,
        message: str,
        alert_type: str = "unconfirmed_dose",
        severity: str = "medium",
        schedule_id: Optional[int] = None,
        confirmation_id: Optional[int] = None,
        family_member_id: Optional[int] = None,
        channel: str = "in_app",
        delivery_status: str = "sent",
    ) -> int:
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO alerts (
                    patient_id, schedule_id, confirmation_id, family_member_id,
                    alert_type, severity, title, message, channel, delivery_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    schedule_id,
                    confirmation_id,
                    family_member_id,
                    alert_type,
                    severity,
                    title.strip(),
                    message.strip(),
                    channel,
                    delivery_status,
                ),
            )
            return int(cur.lastrowid)

    def alert_exists_for_confirmation(
        self, confirmation_id: int, family_member_id: Optional[int] = None
    ) -> bool:
        sql = "SELECT 1 FROM alerts WHERE confirmation_id = ? AND alert_type = 'unconfirmed_dose'"
        params: List[Any] = [confirmation_id]
        if family_member_id is not None:
            sql += " AND family_member_id = ?"
            params.append(family_member_id)
        with self._connection() as conn:
            return conn.execute(sql, tuple(params)).fetchone() is not None

    def get_alerts_for_patient(
        self,
        patient_id: int,
        unread_only: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT a.*, fm.family_name, fm.family_email
            FROM alerts a
            LEFT JOIN family_members fm ON fm.id = a.family_member_id
            WHERE a.patient_id = ?
        """
        params: List[Any] = [patient_id]
        if unread_only:
            sql += " AND a.is_read = 0"
        sql += " ORDER BY a.created_at DESC, a.id DESC LIMIT ?"
        params.append(int(limit))
        with self._connection() as conn:
            return self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

    def mark_alert_read(self, alert_id: int, patient_id: int) -> bool:
        with self._connection() as conn:
            cur = conn.execute(
                "UPDATE alerts SET is_read = 1 WHERE id = ? AND patient_id = ?",
                (alert_id, patient_id),
            )
            return cur.rowcount > 0

    def mark_all_alerts_read(self, patient_id: int) -> int:
        with self._connection() as conn:
            cur = conn.execute(
                "UPDATE alerts SET is_read = 1 WHERE patient_id = ? AND is_read = 0",
                (patient_id,),
            )
            return cur.rowcount

    # ------------------------------------------------------------------
    # 8. REPORTS CRUD
    # ------------------------------------------------------------------
    def save_report(
        self,
        patient_id: int,
        report_type: str,
        period_start: str,
        period_end: str,
        total_doses: int,
        taken_count: int,
        skipped_count: int,
        unconfirmed_count: int,
        adherence_rate: float,
        summary_text: str = "",
    ) -> int:
        with self._connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports (
                    patient_id, report_type, period_start, period_end,
                    total_doses, taken_count, skipped_count, unconfirmed_count,
                    adherence_rate, summary_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    report_type,
                    period_start,
                    period_end,
                    int(total_doses),
                    int(taken_count),
                    int(skipped_count),
                    int(unconfirmed_count),
                    round(float(adherence_rate), 2),
                    summary_text.strip(),
                ),
            )
            return int(cur.lastrowid)

    def get_reports_for_patient(
        self, patient_id: int, report_type: Optional[str] = None, limit: int = 20
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM reports WHERE patient_id = ?"
        params: List[Any] = [patient_id]
        if report_type:
            sql += " AND report_type = ?"
            params.append(report_type)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(int(limit))
        with self._connection() as conn:
            return self._rows_to_list(conn.execute(sql, tuple(params)).fetchall())

    def get_table_counts(self) -> Dict[str, int]:
        """Return row counts for all 8 core tables (diagnostics helper)."""
        tables = [
            "users",
            "family_members",
            "prescriptions",
            "medicines",
            "schedules",
            "confirmations",
            "alerts",
            "reports",
        ]
        counts: Dict[str, int] = {}
        with self._connection() as conn:
            for tbl in tables:
                row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()
                counts[tbl] = int(row["cnt"])
        return counts

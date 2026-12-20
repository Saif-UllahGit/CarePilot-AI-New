-- =====================================================================
-- Sehat Saathi AI - SQLite Database Schema
-- 8 core tables with primary keys, foreign keys, constraints & indexes
-- =====================================================================

PRAGMA foreign_keys = ON;

-- 1. Users (patients and authorized family members/caregivers)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('patient', 'family')),
    phone TEXT DEFAULT '',
    preferred_language TEXT NOT NULL DEFAULT 'ur' CHECK (preferred_language IN ('en', 'ur', 'roman')),
    grace_period_minutes INTEGER NOT NULL DEFAULT 30 CHECK (grace_period_minutes BETWEEN 5 AND 240),
    email_notifications INTEGER NOT NULL DEFAULT 1 CHECK (email_notifications IN (0, 1)),
    in_app_notifications INTEGER NOT NULL DEFAULT 1 CHECK (in_app_notifications IN (0, 1)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Family Members (authorized links between patients and family accounts)
CREATE TABLE IF NOT EXISTS family_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    family_user_id INTEGER,
    family_name TEXT NOT NULL,
    family_email TEXT NOT NULL,
    relationship TEXT NOT NULL DEFAULT 'Family Member',
    can_view_schedule INTEGER NOT NULL DEFAULT 1 CHECK (can_view_schedule IN (0, 1)),
    can_view_reports INTEGER NOT NULL DEFAULT 1 CHECK (can_view_reports IN (0, 1)),
    receive_alerts INTEGER NOT NULL DEFAULT 1 CHECK (receive_alerts IN (0, 1)),
    authorization_status TEXT NOT NULL DEFAULT 'active' CHECK (authorization_status IN ('active', 'revoked', 'pending')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (patient_id, family_email),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (family_user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- 3. Prescriptions (uploaded images, OCR text, verification gate)
CREATE TABLE IF NOT EXISTS prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    image_filename TEXT NOT NULL,
    image_path TEXT NOT NULL,
    raw_ocr_text TEXT DEFAULT '',
    ocr_engine TEXT DEFAULT 'tesseract',
    ocr_confidence REAL DEFAULT 0.0,
    doctor_name TEXT DEFAULT '',
    prescription_date TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_verification'
        CHECK (status IN ('pending_verification', 'verified', 'rejected')),
    verified_by_user_id INTEGER,
    verified_at TEXT,
    verification_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (verified_by_user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- 4. Medicines (extracted from prescriptions or manually added & verified)
CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    prescription_id INTEGER,
    name TEXT NOT NULL,
    dosage TEXT DEFAULT '',
    frequency TEXT DEFAULT '',
    timing_notes TEXT DEFAULT '',
    instructions_en TEXT DEFAULT '',
    instructions_ur TEXT DEFAULT '',
    instructions_roman TEXT DEFAULT '',
    confidence REAL DEFAULT 0.0,
    needs_review INTEGER NOT NULL DEFAULT 1 CHECK (needs_review IN (0, 1)),
    is_verified INTEGER NOT NULL DEFAULT 0 CHECK (is_verified IN (0, 1)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE SET NULL
);

-- 5. Schedules (recurring reminder times for verified medicines)
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    medicine_id INTEGER NOT NULL,
    scheduled_time TEXT NOT NULL, -- 24h HH:MM
    days_of_week TEXT NOT NULL DEFAULT 'daily',
    dose_label TEXT DEFAULT '',
    reminder_message_ur TEXT DEFAULT '',
    reminder_message_roman TEXT DEFAULT '',
    grace_period_minutes INTEGER NOT NULL DEFAULT 30 CHECK (grace_period_minutes BETWEEN 5 AND 240),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
);

-- 6. Confirmations (per-date medication status tracking)
CREATE TABLE IF NOT EXISTS confirmations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    schedule_id INTEGER NOT NULL,
    patient_id INTEGER NOT NULL,
    scheduled_date TEXT NOT NULL, -- YYYY-MM-DD
    scheduled_time TEXT NOT NULL, -- HH:MM snapshot
    status TEXT NOT NULL DEFAULT 'unconfirmed'
        CHECK (status IN ('taken', 'skipped', 'unconfirmed')),
    confirmation_method TEXT DEFAULT 'system'
        CHECK (confirmation_method IN ('manual', 'voice', 'family_note', 'system')),
    voice_transcript TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    confirmed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (schedule_id, scheduled_date),
    FOREIGN KEY (schedule_id) REFERENCES schedules(id) ON DELETE CASCADE,
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE
);

-- 7. Alerts (unconfirmed dose alerts & notifications to authorized family members)
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    schedule_id INTEGER,
    confirmation_id INTEGER,
    family_member_id INTEGER,
    alert_type TEXT NOT NULL DEFAULT 'unconfirmed_dose'
        CHECK (alert_type IN ('unconfirmed_dose', 'safety_warning', 'system_notice')),
    severity TEXT NOT NULL DEFAULT 'medium'
        CHECK (severity IN ('low', 'medium', 'high')),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'in_app'
        CHECK (channel IN ('in_app', 'email', 'both')),
    delivery_status TEXT NOT NULL DEFAULT 'sent'
        CHECK (delivery_status IN ('pending', 'sent', 'failed', 'logged_only')),
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (schedule_id) REFERENCES schedules(id) ON DELETE SET NULL,
    FOREIGN KEY (confirmation_id) REFERENCES confirmations(id) ON DELETE SET NULL,
    FOREIGN KEY (family_member_id) REFERENCES family_members(id) ON DELETE SET NULL
);

-- 8. Reports (stored daily and weekly adherence snapshots)
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL,
    report_type TEXT NOT NULL CHECK (report_type IN ('daily', 'weekly')),
    period_start TEXT NOT NULL, -- YYYY-MM-DD
    period_end TEXT NOT NULL,   -- YYYY-MM-DD
    total_doses INTEGER NOT NULL DEFAULT 0,
    taken_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    unconfirmed_count INTEGER NOT NULL DEFAULT 0,
    adherence_rate REAL NOT NULL DEFAULT 0.0,
    summary_text TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE
);

-- Indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_family_patient ON family_members(patient_id);
CREATE INDEX IF NOT EXISTS idx_family_user ON family_members(family_user_id);
CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions(patient_id);
CREATE INDEX IF NOT EXISTS idx_medicines_patient ON medicines(patient_id);
CREATE INDEX IF NOT EXISTS idx_medicines_prescription ON medicines(prescription_id);
CREATE INDEX IF NOT EXISTS idx_schedules_patient ON schedules(patient_id);
CREATE INDEX IF NOT EXISTS idx_schedules_medicine ON schedules(medicine_id);
CREATE INDEX IF NOT EXISTS idx_confirmations_patient_date ON confirmations(patient_id, scheduled_date);
CREATE INDEX IF NOT EXISTS idx_confirmations_status ON confirmations(status);
CREATE INDEX IF NOT EXISTS idx_alerts_patient ON alerts(patient_id, is_read);
CREATE INDEX IF NOT EXISTS idx_reports_patient_type ON reports(patient_id, report_type);

"""Seed synthetic demo data for Sehat Saathi AI (NO real patient data)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict

from database.db import DatabaseManager
from utils.security import hash_password


def seed_demo_data(db: DatabaseManager) -> Dict[str, str]:
    """Populate database with synthetic demo accounts and records if empty.

    Returns a dictionary of demo credentials for easy local testing.
    """
    existing = db.get_user_by_email("patient@example.com")
    if existing:
        return {
            "patient_email": "patient@example.com",
            "patient_password": "DemoUser123",
            "family_email": "family@example.com",
            "family_password": "DemoUser123",
        }

    # 1. Demo Patient & Authorized Family Member (synthetic data only)
    patient_id = db.create_user(
        full_name="Abdul Rahman (Demo Patient)",
        email="patient@example.com",
        password_hash=hash_password("DemoUser123"),
        role="patient",
        phone="+92-300-0000101",
        preferred_language="ur",
        grace_period_minutes=30,
    )
    family_user_id = db.create_user(
        full_name="Ayesha Rahman (Demo Caregiver)",
        email="family@example.com",
        password_hash=hash_password("DemoUser123"),
        role="family",
        phone="+92-300-0000102",
        preferred_language="ur",
        grace_period_minutes=30,
    )

    # 2. Authorize Family Member
    fm_id = db.add_family_member(
        patient_id=patient_id,
        family_name="Ayesha Rahman (Demo Caregiver)",
        family_email="family@example.com",
        relationship="Daughter",
        can_view_schedule=True,
        can_view_reports=True,
        receive_alerts=True,
    )
    _ = family_user_id

    # 3. Sample Verified Prescription
    rx_id = db.create_prescription(
        patient_id=patient_id,
        image_filename="demo_prescription_placeholder.png",
        image_path="uploads/demo_prescription_placeholder.png",
        raw_ocr_text=(
            "DEMO SAMPLE ONLY - NOT A REAL PRESCRIPTION\n"
            "1. Metformin 500 mg - 1 tablet twice daily after meal\n"
            "2. Amlodipine 5 mg - 1 tablet once daily morning\n"
            "3. Paracetamol 500 mg - 1 tablet as needed for fever"
        ),
        ocr_engine="demo_seed",
        ocr_confidence=94.0,
        doctor_name="Dr. Sample Physician (Demo)",
        prescription_date=(date.today() - timedelta(days=7)).isoformat(),
        status="verified",
    )
    db.update_prescription_status(
        rx_id,
        patient_id,
        status="verified",
        verified_by_user_id=patient_id,
        verification_notes="Synthetic demo prescription pre-verified for testing.",
    )

    # 4. Medicines linked to verified prescription
    med1 = db.create_medicine(
        patient_id=patient_id,
        prescription_id=rx_id,
        name="Metformin",
        dosage="500 mg",
        frequency="Twice daily",
        timing_notes="After meal (breakfast & dinner)",
        instructions_en="Take Metformin 500 mg, 1 tablet twice daily after meals.",
        instructions_ur="Metformin 500 mg کی 1 گولی دن میں دو بار کھانے کے بعد لیں۔",
        instructions_roman="Metformin 500 mg ki 1 goli din mein do baar khane ke baad lein.",
        confidence=96.0,
        needs_review=False,
        is_verified=True,
        is_active=True,
    )
    med2 = db.create_medicine(
        patient_id=patient_id,
        prescription_id=rx_id,
        name="Amlodipine",
        dosage="5 mg",
        frequency="Once daily",
        timing_notes="Morning",
        instructions_en="Take Amlodipine 5 mg, 1 tablet once daily in the morning.",
        instructions_ur="Amlodipine 5 mg کی 1 گولی روزانہ صبح لیں۔",
        instructions_roman="Amlodipine 5 mg ki 1 goli rozana subah lein.",
        confidence=93.0,
        needs_review=False,
        is_verified=True,
        is_active=True,
    )

    # 5. Active Schedules
    s1 = db.create_schedule(
        patient_id=patient_id,
        medicine_id=med1,
        scheduled_time="08:00",
        days_of_week="daily",
        dose_label="1 tablet after breakfast",
        reminder_message_ur="صبح کا وقت ہو گیا ہے۔ براہِ کرم ناشتے کے بعد Metformin 500 mg کی 1 گولی لیں۔",
        reminder_message_roman="Subah ka waqt ho gaya hai. Nashte ke baad Metformin 500 mg ki 1 goli lein.",
        grace_period_minutes=30,
    )
    s2 = db.create_schedule(
        patient_id=patient_id,
        medicine_id=med2,
        scheduled_time="09:00",
        days_of_week="daily",
        dose_label="1 tablet in the morning",
        reminder_message_ur="صبح کا وقت ہو گیا ہے۔ براہِ کرم Amlodipine 5 mg کی 1 گولی لیں۔",
        reminder_message_roman="Subah ka waqt ho gaya hai. Amlodipine 5 mg ki 1 goli lein.",
        grace_period_minutes=30,
    )
    s3 = db.create_schedule(
        patient_id=patient_id,
        medicine_id=med1,
        scheduled_time="20:00",
        days_of_week="daily",
        dose_label="1 tablet after dinner",
        reminder_message_ur="رات کا وقت ہو گیا ہے۔ براہِ کرم رات کے کھانے کے بعد Metformin 500 mg کی 1 گولی لیں۔",
        reminder_message_roman="Raat ka waqt ho gaya hai. Khane ke baad Metformin 500 mg ki 1 goli lein.",
        grace_period_minutes=30,
    )

    # 6. Historical confirmations for the last 6 days + today
    for days_ago in range(6, 0, -1):
        d = (date.today() - timedelta(days=days_ago)).isoformat()
        db.upsert_confirmation(
            s1, patient_id, "taken", scheduled_date=d, confirmation_method="voice",
            voice_transcript="Dawa le li"
        )
        db.upsert_confirmation(
            s2, patient_id, "taken" if days_ago % 3 != 0 else "unconfirmed",
            scheduled_date=d,
            confirmation_method="manual" if days_ago % 3 != 0 else "system",
        )
        db.upsert_confirmation(
            s3, patient_id, "taken" if days_ago != 2 else "skipped",
            scheduled_date=d,
            confirmation_method="manual",
            notes="Away from home (demo)" if days_ago == 2 else "",
        )

    # Today's initial slots
    today = date.today().isoformat()
    db.upsert_confirmation(
        s1, patient_id, "taken", scheduled_date=today,
        confirmation_method="voice", voice_transcript="Dawa le li",
    )
    db.ensure_daily_confirmations(patient_id, today)

    # 7. Sample Alert
    db.create_alert(
        patient_id=patient_id,
        schedule_id=s2,
        family_member_id=fm_id,
        alert_type="unconfirmed_dose",
        severity="medium",
        title="UNCONFIRMED Dose: Amlodipine 5 mg",
        message=(
            "The scheduled dose of Amlodipine 5 mg (09:00) for Abdul Rahman (Demo Patient) "
            "remains UNCONFIRMED past the grace period. Note: Unconfirmed does not necessarily "
            "mean the medicine was not taken. Please check in kindly."
        ),
        channel="in_app",
        delivery_status="sent",
    )

    # 8. Sample Weekly Report
    start_d = (date.today() - timedelta(days=6)).isoformat()
    db.save_report(
        patient_id=patient_id,
        report_type="weekly",
        period_start=start_d,
        period_end=today,
        total_doses=21,
        taken_count=16,
        skipped_count=1,
        unconfirmed_count=4,
        adherence_rate=76.19,
        summary_text="Synthetic demo weekly summary generated on first launch.",
    )

    return {
        "patient_email": "patient@example.com",
        "patient_password": "DemoUser123",
        "family_email": "family@example.com",
        "family_password": "DemoUser123",
    }


if __name__ == "__main__":
    manager = DatabaseManager()
    creds = seed_demo_data(manager)
    print("Seeded demo data successfully. Counts:", manager.get_table_counts())
    print("Demo accounts:", creds)

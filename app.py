"""Sehat Saathi AI - Main Streamlit Application Entry Point."""

from __future__ import annotations

import streamlit as st

from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_stat_card,
)

st.set_page_config(
    page_title="Sehat Saathi AI - Urdu Medication Assistant",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_theme()
coordinator = get_coordinator()
user = render_sidebar()

st.markdown(
    """
    <div class="hero-card">
        <h1>💊 Sehat Saathi AI</h1>
        <p style="font-size:1.05rem; margin-top:0.35rem;">
            Multi-Agent Urdu Voice-Based Medication Assistance &amp; Patient Monitoring System
        </p>
        <p class="urdu-text" style="margin-top:0.5rem; font-size:1.1rem;">
            بزرگوں اور مریضوں کے لیے آسان اردو میں دوا یاد دہانی اور خاندانی نگرانی کا نظام
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

if user:
    st.success(f"Welcome back, **{user['full_name']}**! Use the quick links below or the sidebar to navigate.")
else:
    st.info(
        "Welcome! Sign in or register on the **Login** page to begin. "
        "Synthetic demo accounts are preloaded for immediate exploration."
    )

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.page_link("pages/1_Login.py", label="Login & Registration", icon="🔐")
with col2:
    st.page_link("pages/2_Patient_Dashboard.py", label="Patient Dashboard", icon="🏠")
with col3:
    st.page_link("pages/3_Upload_Prescription.py", label="Upload Prescription", icon="📄")
with col4:
    st.page_link("pages/5_Voice_Assistant.py", label="Urdu Voice Assistant", icon="🎙️")

col5, col6, col7, col8 = st.columns(4)
with col5:
    st.page_link("pages/4_Medicine_Schedule.py", label="Medicine Schedule", icon="⏰")
with col6:
    st.page_link("pages/6_Family_Dashboard.py", label="Family Dashboard", icon="👨‍👩‍👧")
with col7:
    st.page_link("pages/7_Health_Reports.py", label="Health Reports", icon="📊")
with col8:
    st.page_link("pages/8_Settings.py", label="Settings", icon="⚙️")

st.divider()
st.subheader("Seven Modular AI Agents")

agents_info = [
    ("1. Prescription Processing Agent", "Extracts candidate medicines from images/text and flags uncertain fields for mandatory verification."),
    ("2. Urdu Translation Agent", "Translates verified instructions into simple Urdu and Roman Urdu while keeping names/dosages exact."),
    ("3. Medicine Reminder Agent", "Manages verified recurring schedules, Taken/Skipped/Unconfirmed states, and APScheduler jobs."),
    ("4. Patient Voice Assistant Agent", "Understands Urdu/Roman Urdu phrases with text fallback and uncertainty confirmation."),
    ("5. Medicine Safety Agent", "Detects duplicates locally and queries openFDA drug labels without fabricating interactions."),
    ("6. Family Alert Agent", "Sends privacy-controlled in-app/SMTP alerts for overdue UNCONFIRMED doses."),
    ("7. Health Monitoring Agent", "Generates daily & weekly adherence reports, trend charts, and CSV exports."),
]

left_col, right_col = st.columns(2)
for idx, (title, desc) in enumerate(agents_info):
    target_col = left_col if idx % 2 == 0 else right_col
    with target_col:
        st.markdown(f"<div class='med-card'><strong>{title}</strong><br/><span style='color:#334155;font-size:0.92rem;'>{desc}</span></div>", unsafe_allow_html=True)

st.divider()
st.subheader("System & Integration Status")
sys_status = coordinator.get_system_status()
c1, c2, c3, c4 = st.columns(4)
with c1:
    render_stat_card("Database Tables", "8 Ready", "#0f766e")
with c2:
    render_stat_card("OCR (Tesseract)", "Ready" if sys_status["ocr_available"] else "Manual Fallback", "#0369a1" if sys_status["ocr_available"] else "#b45309")
with c3:
    render_stat_card("Groq LLM API", "Connected" if sys_status["groq_configured"] else "Fallback Mode", "#15803d" if sys_status["groq_configured"] else "#475569")
with c4:
    render_stat_card("Scheduler", sys_status["scheduler"]["mode"].replace("_", " ").title(), "#0f766e")

with st.expander("Service Details & Demo Accounts (Synthetic Data Only)"):
    st.json(
        {
            "groq_configured": sys_status["groq_configured"],
            "ocr_available": sys_status["ocr_available"],
            "tts_available": sys_status["tts_available"],
            "speech": sys_status["speech"],
            "notifications": sys_status["notifications"],
            "openfda_enabled": sys_status["openfda_enabled"],
            "database_row_counts": sys_status["database_tables"],
        }
    )
    st.markdown(
        """
        **Synthetic Demo Credentials (for local testing only):**
        - **Patient:** `patient@example.com` / `DemoUser123`
        - **Family Caregiver:** `family@example.com` / `DemoUser123`
        """
    )

render_disclaimer_footer()

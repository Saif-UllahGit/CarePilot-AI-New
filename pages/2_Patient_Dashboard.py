"""Page 2: Patient Dashboard."""

from __future__ import annotations

import html

import streamlit as st

from utils.helpers import today_iso
from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_stat_card,
    render_status_pill,
    render_urdu_block,
    require_login,
)

st.set_page_config(page_title="Patient Dashboard - Sehat Saathi AI", page_icon="🏠", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login(allowed_roles=["patient"])
patient_id = user["id"]

st.markdown(
    f"""
    <div class="hero-card">
        <h2>🏠 Welcome, {html.escape(user['full_name'])}</h2>
        <p class="urdu-text" style="font-size:1.1rem;">خوش آمدید! آج ({today_iso()}) کی دواؤں کا خلاصہ</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Quick action buttons
q1, q2, q3, q4 = st.columns(4)
with q1:
    st.page_link("pages/3_Upload_Prescription.py", label="Upload Prescription", icon="📄")
with q2:
    st.page_link("pages/5_Voice_Assistant.py", label="Urdu Voice Assistant", icon="🎙️")
with q3:
    st.page_link("pages/4_Medicine_Schedule.py", label="Manage Schedule", icon="⏰")
with q4:
    if st.button("Check Overdue Alerts", width="stretch"):
        res = coordinator.handle_request("check_overdue_alerts", {"patient_id": patient_id})
        if res["ok"]:
            st.toast(f"Checked {res['overdue_checked']} overdue dose(s); {res['alerts_created']} new alert(s).")
        else:
            st.error(res.get("error", "Alert check failed."))

today_items = coordinator.reminder_agent.get_today_reminders(patient_id)
taken_list = [i for i in today_items if i["status"] == "taken"]
skipped_list = [i for i in today_items if i["status"] == "skipped"]
unconfirmed_list = [i for i in today_items if i["status"] == "unconfirmed"]

m1, m2, m3, m4 = st.columns(4)
with m1:
    render_stat_card("Total Scheduled Today", len(today_items), "#0f766e")
with m2:
    render_stat_card("Taken (لے لی گئی)", len(taken_list), "#15803d")
with m3:
    render_stat_card("Skipped (چھوڑ دی گئی)", len(skipped_list), "#b45309")
with m4:
    render_stat_card("Unconfirmed (غیر تصدیق شدہ)", len(unconfirmed_list), "#1d4ed8")

upcoming = coordinator.reminder_agent.get_upcoming_reminders(patient_id)
if upcoming:
    nxt = upcoming[0]
    st.info(
        f"**Next Upcoming Dose:** {nxt['medicine_name']} {nxt.get('medicine_dosage', '')} "
        f"at **{nxt['time_display']}** ({nxt['scheduled_time']})"
    )

st.subheader("Today's Medication Schedule")
if not today_items:
    st.warning(
        "No verified reminders scheduled for today. Upload and verify a prescription or "
        "add a verified medicine schedule."
    )
else:
    for item in today_items:
        with st.container(border=True):
            c_info, c_status = st.columns([5, 2])
            with c_info:
                st.markdown(
                    f"**{item['time_display']}** (`{item['scheduled_time']}`) — "
                    f"**{item['medicine_name']} {item.get('medicine_dosage', '')}**"
                )
                if item.get("dose_label"):
                    st.caption(item["dose_label"])
            with c_status:
                st.markdown(render_status_pill(item["status"]), unsafe_allow_html=True)
                if item.get("confirmed_at"):
                    st.caption(f"At: {item['confirmed_at']} ({item.get('confirmation_method', '')})")
            if item.get("reminder_message_ur"):
                render_urdu_block(item["reminder_message_ur"], font_size="1rem")
            if item.get("reminder_message_roman"):
                st.caption(item["reminder_message_roman"])
            b1, b2, b3, _spacer = st.columns([1.4, 1.4, 1.4, 2.8])
            if b1.button("Taken", key=f"dash_taken_{item['schedule_id']}", type="primary", width="stretch"):
                coordinator.handle_request(
                    "confirm_dose",
                    {"patient_id": patient_id, "schedule_id": item["schedule_id"], "status": "taken", "method": "manual"},
                )
                st.rerun()
            if b2.button("Skip", key=f"dash_skip_{item['schedule_id']}", width="stretch"):
                coordinator.handle_request(
                    "confirm_dose",
                    {"patient_id": patient_id, "schedule_id": item["schedule_id"], "status": "skipped", "method": "manual"},
                )
                st.rerun()
            if b3.button("Listen", key=f"dash_tts_{item['schedule_id']}", width="stretch"):
                txt = item.get("reminder_message_ur") or item.get("medicine_name", "")
                tts = coordinator.tts.synthesize(txt, language="ur")
                if tts["ok"]:
                    st.audio(tts["audio_bytes"], format="audio/mp3")
                else:
                    st.warning(tts.get("error", "TTS unavailable."))

st.divider()
pending_rxs = [
    rx for rx in coordinator.db.get_prescriptions_for_patient(patient_id)
    if rx["status"] == "pending_verification"
]
if pending_rxs:
    st.warning(
        f"You have **{len(pending_rxs)}** prescription(s) awaiting manual verification. "
        "Reminders will NOT activate until verified."
    )
    st.page_link("pages/3_Upload_Prescription.py", label="Review Pending Prescriptions", icon="📝")

unread_alerts = coordinator.db.get_alerts_for_patient(patient_id, unread_only=True, limit=5)
if unread_alerts:
    st.subheader("Recent In-App Alerts")
    for al in unread_alerts:
        st.warning(f"**{al['title']}** — {al['message']}")

render_disclaimer_footer()

"""Page 6: Family / Caregiver Dashboard (Privacy-Controlled Monitoring & Alerts)."""

from __future__ import annotations

import streamlit as st

from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_stat_card,
    render_status_pill,
    require_login,
)

st.set_page_config(page_title="Family Dashboard - Sehat Saathi AI", page_icon="👨‍👩‍👧", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login(allowed_roles=["family", "patient"])

st.markdown(
    """
    <div class="hero-card">
        <h2>👨‍👩‍👧 Family &amp; Caregiver Dashboard</h2>
        <p class="urdu-text" style="font-size:1.05rem;">خاندانی اراکین کے لیے مریض کی دواؤں کی محفوظ نگرانی اور الرٹس</p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.info(
    "**Important Interpretation:** Missing confirmations are labelled **UNCONFIRMED**. "
    "UNCONFIRMED does **not** automatically prove that the patient did not take their medicine."
)

if user["role"] == "patient":
    patient_id = user["id"]
    st.caption("Showing your own family alert feed and authorized caregivers. Manage access in **Settings**.")
    family_list = coordinator.db.get_family_members_for_patient(patient_id, active_only=True)
    st.subheader("Authorized Family Members")
    if family_list:
        for fm in family_list:
            st.write(
                f"• **{fm['family_name']}** ({fm['relationship']}) — `{fm['family_email']}` | "
                f"Schedule: `{bool(fm['can_view_schedule'])}` | Reports: `{bool(fm['can_view_reports'])}` | Alerts: `{bool(fm['receive_alerts'])}`"
            )
    else:
        st.warning("No family members authorized yet. Add one in Settings.")

    if st.button("Scan Overdue Unconfirmed Doses Now", type="primary"):
        res = coordinator.handle_request("check_overdue_alerts", {"patient_id": patient_id})
        st.success(f"Scanned {res.get('overdue_checked', 0)} overdue dose(s). Created {res.get('alerts_created', 0)} new alert(s).")

    st.subheader("Alert History")
    alerts = coordinator.db.get_alerts_for_patient(patient_id, limit=50)
    if alerts:
        for al in alerts:
            col1, col2 = st.columns([5, 1])
            with col1:
                prefix = "🔴" if not al["is_read"] else "✅"
                st.markdown(f"**{prefix} {al['title']}** (`{al['channel']}` · `{al['delivery_status']}` · `{al['created_at']}`)")
                st.caption(al["message"])
            with col2:
                if not al["is_read"] and st.button("Mark Read", key=f"read_al_{al['id']}"):
                    coordinator.db.mark_alert_read(al["id"], patient_id)
                    st.rerun()
    else:
        st.info("No alerts recorded yet.")
    render_disclaimer_footer()
    st.stop()

# Family role view: strictly restricted to authorized patients
authorized_patients = coordinator.db.get_authorized_patients_for_family(user["id"])
if not authorized_patients:
    st.warning(
        "No patient has authorized your account yet. Ask the patient to add your email "
        f"(`{user['email']}`) inside their **Settings → Family Access Management**."
    )
    render_disclaimer_footer()
    st.stop()

p_map = {p["patient_id"]: f"{p['full_name']} ({p['relationship']})" for p in authorized_patients}
selected_patient_id = st.selectbox(
    "Select Authorized Patient",
    options=list(p_map.keys()),
    format_func=lambda k: p_map[k],
)

if st.button("Check for Overdue UNCONFIRMED Doses", type="primary"):
    res = coordinator.handle_request("check_overdue_alerts", {"patient_id": selected_patient_id})
    if res["ok"]:
        st.toast(f"Checked {res['overdue_checked']} overdue dose(s); {res['alerts_created']} new alert(s).")

overview = coordinator.handle_request(
    "family_overview",
    {"family_user_id": user["id"], "patient_id": selected_patient_id},
)
if not overview["ok"]:
    st.error(overview.get("error", "Access denied."))
    render_disclaimer_footer()
    st.stop()

counts = overview["today_counts"]
c1, c2, c3 = st.columns(3)
if counts is not None:
    with c1:
        render_stat_card("Confirmed Taken Today", counts.get("taken", 0), "#15803d")
    with c2:
        render_stat_card("Skipped Today", counts.get("skipped", 0), "#b45309")
    with c3:
        render_stat_card("UNCONFIRMED Today", counts.get("unconfirmed", 0), "#1d4ed8")
else:
    with c1:
        render_stat_card("Confirmed Taken Today", "Hidden", "#64748b")
    with c2:
        render_stat_card("Skipped Today", "Hidden", "#64748b")
    with c3:
        render_stat_card("UNCONFIRMED Today", "Hidden", "#64748b")

if overview["permissions"]["can_view_reports"]:
    st.page_link("pages/7_Health_Reports.py", label="Open Patient Adherence Reports", icon="📊")

if overview["permissions"]["can_view_schedule"]:
    st.subheader("Today's Medication Status")
    schedule = overview["today_schedule"]
    if schedule:
        for row in schedule:
            with st.container(border=True):
                a, b = st.columns([4, 2])
                a.markdown(f"**{row['scheduled_time']}** — **{row['medicine_name']} {row.get('medicine_dosage', '')}**")
                if row.get("confirmed_at"):
                    a.caption(f"Confirmed at {row['confirmed_at']} via {row.get('confirmation_method', '')}")
                b.markdown(render_status_pill(row["status"]), unsafe_allow_html=True)
    else:
        st.info("No scheduled doses for today.")
else:
    st.warning("Schedule view permission is not enabled for your account.")

st.subheader("Alerts & Notification History")
alerts = overview["alerts"]
if alerts:
    if st.button("Mark All Alerts as Read"):
        coordinator.db.mark_all_alerts_read(selected_patient_id)
        st.rerun()
    for al in alerts:
        with st.container(border=True):
            al_col1, al_col2 = st.columns([5, 1])
            status_tag = "UNREAD" if not al["is_read"] else "READ"
            recipient = f" · To: {al['family_name']}" if al.get("family_name") else ""
            al_col1.markdown(
                f"**[{status_tag}] {al['title']}** — `{al['severity'].upper()}` · "
                f"`{al['delivery_status']}`{recipient} · {al['created_at']}"
            )
            al_col1.write(al["message"])
            if not al["is_read"] and al_col2.button("Mark Read", key=f"fam_read_{al['id']}", width="stretch"):
                coordinator.db.mark_alert_read(al["id"], selected_patient_id)
                st.rerun()
else:
    st.success("No unconfirmed medication alerts right now.")

render_disclaimer_footer()

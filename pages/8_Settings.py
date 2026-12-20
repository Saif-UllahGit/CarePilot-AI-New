"""Page 8: Settings, Language, Notifications, Family Access & Account Security."""

from __future__ import annotations

import streamlit as st

from utils.security import hash_password, verify_password
from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    require_login,
    set_current_user,
)
from utils.validators import (
    validate_email,
    validate_full_name,
    validate_grace_period,
    validate_password,
    validate_phone,
)

st.set_page_config(page_title="Settings - Sehat Saathi AI", page_icon="⚙️", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login()

st.markdown(
    """
    <div class="hero-card">
        <h2>⚙️ Settings &amp; Privacy Controls</h2>
        <p class="urdu-text" style="font-size:1.05rem;">زبان، نوٹیفکیشن، خاندانی رسائی اور اکاؤنٹ کی ترتیبات</p>
    </div>
    """,
    unsafe_allow_html=True,
)

tabs = ["Preferences & Notifications", "Account Security", "System Diagnostics"]
if user["role"] == "patient":
    tabs.insert(1, "Family Access Management")

tab_objs = st.tabs(tabs)

with tab_objs[0]:
    fresh = coordinator.db.get_user_by_id(user["id"]) or user
    with st.form("prefs_form"):
        full_name = st.text_input("Full Name", value=fresh.get("full_name", ""))
        phone = st.text_input("Phone", value=fresh.get("phone", ""))
        lang = st.selectbox(
            "Preferred Language",
            options=["ur", "roman", "en"],
            index=["ur", "roman", "en"].index(fresh.get("preferred_language", "ur")),
            format_func=lambda c: {"ur": "Urdu (اردو)", "roman": "Roman Urdu", "en": "English"}[c],
        )
        grace = st.number_input(
            "Default Reminder Grace Period (minutes)",
            min_value=5,
            max_value=240,
            value=int(fresh.get("grace_period_minutes", 30)),
        )
        in_app_notif = st.checkbox("Enable In-App Notifications", value=bool(fresh.get("in_app_notifications", 1)))
        email_notif = st.checkbox("Enable SMTP Email Notifications (requires SMTP in .env)", value=bool(fresh.get("email_notifications", 1)))
        save_prefs = st.form_submit_button("Save Preferences", type="primary")
        if save_prefs:
            ok_name, clean_name = validate_full_name(full_name)
            ok_phone, clean_phone = validate_phone(phone, required=False)
            ok_grace, clean_grace, grace_err = validate_grace_period(grace)
            if not ok_name:
                st.error(clean_name)
            elif not ok_phone:
                st.error(clean_phone)
            elif not ok_grace:
                st.error(grace_err)
            else:
                coordinator.db.update_user_settings(
                    user_id=user["id"],
                    full_name=clean_name,
                    phone=clean_phone,
                    preferred_language=lang,
                    grace_period_minutes=clean_grace,
                    in_app_notifications=in_app_notif,
                    email_notifications=email_notif,
                )
                updated = coordinator.db.get_user_by_id(user["id"])
                if updated:
                    set_current_user(updated)
                st.success("Preferences updated successfully!")
                st.rerun()

next_idx = 1
if user["role"] == "patient":
    with tab_objs[1]:
        st.subheader("Authorize Family Member / Caregiver")
        with st.form("add_family_form"):
            f_name = st.text_input("Caregiver Name", placeholder="e.g., Ayesha Rahman")
            f_email = st.text_input("Caregiver Email", placeholder="family@example.com")
            f_rel = st.text_input("Relationship", value="Daughter")
            p_sched = st.checkbox("Allow viewing medication schedule", value=True)
            p_rep = st.checkbox("Allow viewing adherence reports", value=True)
            p_alert = st.checkbox("Receive UNCONFIRMED dose alerts", value=True)
            add_fam = st.form_submit_button("Authorize Family Member", type="primary")
            if add_fam:
                ok_n, clean_n = validate_full_name(f_name)
                ok_e, clean_e = validate_email(f_email)
                if not ok_n:
                    st.error(clean_n)
                elif not ok_e:
                    st.error(clean_e)
                else:
                    coordinator.family_alert_agent.authorize_family_member(
                        patient_id=user["id"],
                        family_name=clean_n,
                        family_email=clean_e,
                        relationship=f_rel.strip() or "Family Member",
                        can_view_schedule=p_sched,
                        can_view_reports=p_rep,
                        receive_alerts=p_alert,
                    )
                    st.success(f"Authorized **{clean_n}** ({clean_e}).")
                    st.rerun()

        st.divider()
        st.subheader("Existing Family Access Links")
        members = coordinator.db.get_family_members_for_patient(user["id"], active_only=False)
        if not members:
            st.info("No family members added yet.")
        else:
            for fm in members:
                c1, c2 = st.columns([5, 1])
                c1.write(
                    f"• **{fm['family_name']}** ({fm['relationship']}) — `{fm['family_email']}` | "
                    f"Status: `{fm['authorization_status']}` | "
                    f"Schedule: `{bool(fm['can_view_schedule'])}`, Reports: `{bool(fm['can_view_reports'])}`, Alerts: `{bool(fm['receive_alerts'])}`"
                )
                if fm["authorization_status"] == "active":
                    if c2.button("Revoke", key=f"rev_fm_{fm['id']}", width="stretch"):
                        coordinator.db.revoke_family_member(user["id"], fm["id"])
                        st.rerun()
                else:
                    if c2.button("Delete", key=f"del_fm_{fm['id']}", width="stretch"):
                        coordinator.db.delete_family_member(user["id"], fm["id"])
                        st.rerun()
    next_idx = 2

with tab_objs[next_idx]:
    st.subheader("Change Password")
    with st.form("change_pw_form"):
        cur_pw = st.text_input("Current Password", type="password")
        new_pw = st.text_input("New Password (min 8 chars, letters + numbers)", type="password")
        confirm_pw = st.text_input("Confirm New Password", type="password")
        pw_btn = st.form_submit_button("Update Password", type="primary")
        if pw_btn:
            rec = coordinator.db.get_user_by_email(user["email"], include_password=True)
            ok_pw, pw_err = validate_password(new_pw)
            if not rec or not verify_password(cur_pw, rec["password_hash"]):
                st.error("Current password is incorrect.")
            elif not ok_pw:
                st.error(pw_err)
            elif new_pw != confirm_pw:
                st.error("New passwords do not match.")
            else:
                coordinator.db.update_user_password(user["id"], hash_password(new_pw))
                st.success("Password updated securely.")

with tab_objs[next_idx + 1]:
    st.subheader("Service & Database Health Diagnostics")
    diag = coordinator.get_system_status()
    d1, d2, d3 = st.columns(3)
    d1.metric("Groq LLM API", "Configured" if diag["groq_configured"] else "Fallback Mode")
    d2.metric("Tesseract OCR", "Ready" if diag["ocr_available"] else "Manual Fallback")
    d3.metric("Urdu TTS (gTTS)", "Ready" if diag["tts_available"] else "Not Installed")
    st.json(diag)
    st.info(
        "Note on Deployment & Reminders: Streamlit Community Cloud sleeps inactive apps. "
        "For reliable 24/7 production medication reminders, deploy an always-on scheduler worker "
        "service (e.g., container/VM with APScheduler/Celery + monitoring)."
    )

render_disclaimer_footer()

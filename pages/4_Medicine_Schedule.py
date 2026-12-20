"""Page 4: Medicine Schedule Management & Medicine Safety Checks."""

from __future__ import annotations

import streamlit as st

from utils.helpers import format_time_12h
from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_status_pill,
    render_urdu_block,
    require_login,
)
from utils.validators import validate_medicine_entry

st.set_page_config(page_title="Medicine Schedule - Sehat Saathi AI", page_icon="⏰", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login(allowed_roles=["patient"])
patient_id = user["id"]

st.markdown(
    """
    <div class="hero-card">
        <h2>⏰ Medicine Schedule &amp; Safety Review</h2>
        <p class="urdu-text" style="font-size:1.05rem;">دواؤں کا شیڈول، یاد دہانیاں اور حفاظتی جائزہ</p>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_today, tab_add_sched, tab_add_med, tab_safety = st.tabs(
    ["Today & Active Schedules", "Create Reminder", "Add Verified Medicine", "Safety Check (Agent 5)"]
)

with tab_today:
    today_items = coordinator.reminder_agent.get_today_reminders(patient_id)
    if today_items:
        st.subheader("Today's Doses")
        for item in today_items:
            with st.container(border=True):
                c1, c2 = st.columns([5, 2])
                with c1:
                    st.markdown(
                        f"**{format_time_12h(item['scheduled_time'])}** (`{item['scheduled_time']}`) — "
                        f"**{item['medicine_name']} {item.get('medicine_dosage', '')}**"
                    )
                    st.caption(f"Frequency: {item.get('medicine_frequency', '')} | {item.get('dose_label', '')}")
                with c2:
                    st.markdown(render_status_pill(item["status"]), unsafe_allow_html=True)
                if item.get("reminder_message_ur"):
                    render_urdu_block(item["reminder_message_ur"], font_size="0.98rem")
                b1, b2, b3, b4, _spacer = st.columns([1.2, 1.2, 1.2, 1.2, 2.2])
                if b1.button("Taken", key=f"sch_t_{item['schedule_id']}", type="primary", width="stretch"):
                    coordinator.handle_request("confirm_dose", {"patient_id": patient_id, "schedule_id": item["schedule_id"], "status": "taken", "method": "manual"})
                    st.rerun()
                if b2.button("Skip", key=f"sch_s_{item['schedule_id']}", width="stretch"):
                    coordinator.handle_request("confirm_dose", {"patient_id": patient_id, "schedule_id": item["schedule_id"], "status": "skipped", "method": "manual"})
                    st.rerun()
                if b3.button("Reset", key=f"sch_u_{item['schedule_id']}", width="stretch"):
                    coordinator.handle_request("confirm_dose", {"patient_id": patient_id, "schedule_id": item["schedule_id"], "status": "unconfirmed", "method": "manual"})
                    st.rerun()
                if b4.button("Listen", key=f"sch_tts_{item['schedule_id']}", width="stretch"):
                    txt = item.get("reminder_message_ur") or item.get("medicine_name", "")
                    tts = coordinator.tts.synthesize(txt, language="ur")
                    if tts["ok"]:
                        st.audio(tts["audio_bytes"], format="audio/mp3")
                    else:
                        st.warning(tts.get("error", "TTS unavailable."))
    else:
        st.info("No scheduled doses for today yet.")

    st.divider()
    st.subheader("All Recurring Schedules")
    all_scheds = coordinator.db.get_schedules_for_patient(patient_id, active_only=False)
    for sc in all_scheds:
        col_a, col_b, col_c = st.columns([4, 1, 1])
        state_badge = "Active" if sc.get("is_active") else "Paused"
        col_a.write(
            f"• **{sc['medicine_name']} {sc.get('medicine_dosage', '')}** — "
            f"`{sc['scheduled_time']}` ({sc['days_of_week']}) | Grace: `{sc['grace_period_minutes']} min` | `{state_badge}`"
        )
        toggle_label = "Pause" if sc.get("is_active") else "Resume"
        if col_b.button(toggle_label, key=f"tog_sched_{sc['id']}", width="stretch"):
            coordinator.db.update_schedule(sc["id"], patient_id, is_active=not bool(sc.get("is_active")))
            st.rerun()
        if col_c.button("Remove", key=f"del_sched_{sc['id']}", width="stretch"):
            coordinator.db.delete_schedule(sc["id"], patient_id)
            st.rerun()

    st.divider()
    st.subheader("Verified Medicines & Urdu Instructions")
    v_meds = coordinator.db.get_medicines_for_patient(patient_id, active_only=True, verified_only=True)
    if v_meds:
        for vm in v_meds:
            with st.expander(f"{vm['name']} {vm.get('dosage', '')} — {vm.get('frequency', '')}"):
                if vm.get("instructions_ur"):
                    render_urdu_block(vm["instructions_ur"], font_size="1rem")
                if vm.get("instructions_roman"):
                    st.caption(vm["instructions_roman"])
                if vm.get("instructions_en"):
                    st.caption(f"EN: {vm['instructions_en']}")
    else:
        st.caption("No verified medicines stored yet.")

with tab_add_sched:
    verified_meds = coordinator.db.get_medicines_for_patient(patient_id, active_only=True, verified_only=True)
    if not verified_meds:
        st.warning("No verified medicines available yet. Verify a prescription or add a verified medicine first.")
    else:
        med_map = {m["id"]: f"{m['name']} {m.get('dosage', '')} ({m.get('frequency', '')})" for m in verified_meds}
        with st.form("create_schedule_form"):
            med_id = st.selectbox("Select Verified Medicine", options=list(med_map.keys()), format_func=lambda k: med_map[k])
            time_val = st.text_input("Scheduled Time (24h HH:MM)", value="08:00")
            days_choice = st.selectbox(
                "Days",
                options=["daily", "mon,wed,fri", "tue,thu,sat", "sat,sun"],
                format_func=lambda d: "Every Day (Daily)" if d == "daily" else d.upper(),
            )
            dose_label = st.text_input("Dose Label (optional)", placeholder="e.g., 1 tablet after breakfast")
            grace = st.number_input("Grace Period (minutes)", min_value=5, max_value=240, value=int(user.get("grace_period_minutes", 30)))
            create_btn = st.form_submit_button("Activate Reminder Schedule", type="primary")
            if create_btn:
                res = coordinator.handle_request(
                    "create_reminder",
                    {
                        "patient_id": patient_id,
                        "medicine_id": med_id,
                        "scheduled_time": time_val,
                        "days_of_week": days_choice,
                        "dose_label": dose_label,
                        "grace_period_minutes": int(grace),
                    },
                )
                if res["ok"]:
                    st.success(f"Reminder created for `{res['scheduled_time']}`!")
                    render_urdu_block(res["reminder_message_ur"], font_size="1.05rem")
                else:
                    st.error(res.get("error", "Could not create schedule."))

with tab_add_med:
    st.caption("Manually add a medicine you have verified directly from your doctor's prescription label.")
    with st.form("add_verified_med_form"):
        m_name = st.text_input("Medicine Name *", placeholder="e.g., Omeprazole")
        m_dosage = st.text_input("Dosage / Strength *", placeholder="e.g., 20 mg")
        m_freq = st.selectbox(
            "Frequency *",
            options=["Once daily", "Twice daily", "Three times daily", "Four times daily", "Once at night", "As needed"],
        )
        m_timing = st.text_input("Timing Notes", placeholder="e.g., Before breakfast")
        m_confirm = st.checkbox("I confirm this medicine name, dosage, and instruction matches my verified prescription.")
        add_btn = st.form_submit_button("Save Verified Medicine & Translate to Urdu", type="primary")
        if add_btn:
            valid, errs = validate_medicine_entry({"name": m_name, "dosage": m_dosage, "frequency": m_freq})
            if not m_confirm:
                st.error("Please confirm verification before adding this medicine.")
            elif not valid:
                for e in errs:
                    st.error(e)
            else:
                tr = coordinator.handle_request(
                    "translate_medicine",
                    {"medicine_name": m_name, "dosage": m_dosage, "frequency": m_freq, "timing_notes": m_timing},
                )
                med_id = coordinator.db.create_medicine(
                    patient_id=patient_id,
                    name=m_name,
                    dosage=m_dosage,
                    frequency=m_freq,
                    timing_notes=m_timing,
                    instructions_en=f"Take {m_name} {m_dosage}, {m_freq}" + (f" ({m_timing})" if m_timing else "") + ".",
                    instructions_ur=tr.get("instructions_ur", ""),
                    instructions_roman=tr.get("instructions_roman", ""),
                    confidence=100.0,
                    needs_review=False,
                    is_verified=True,
                    is_active=True,
                )
                st.success(f"Saved **{m_name} {m_dosage}** (#{med_id}).")
                if tr.get("instructions_ur"):
                    render_urdu_block(tr["instructions_ur"], font_size="1.05rem")
                dups = coordinator.medicine_db.check_duplicate_names(
                    [m["name"] for m in coordinator.db.get_medicines_for_patient(patient_id, active_only=True)]
                )
                for dup in dups:
                    st.warning(dup["warning"])

with tab_safety:
    st.markdown(
        "Run **Agent 5 (Medicine Safety Agent)** to check for duplicate medicines locally and "
        "query **openFDA** drug labels for official interaction text. "
        "If openFDA is unreachable or a local brand is absent, the system explicitly states "
        "that it **could not be verified**."
    )
    if st.button("Run Medicine Safety Check", type="primary"):
        with st.spinner("Checking duplicates and querying trusted openFDA drug labels..."):
            safety = coordinator.handle_request("safety_check", {"patient_id": patient_id})
        st.info(safety.get("disclaimer", ""))
        st.write(f"Medicines checked: **{safety.get('checked_count', 0)}**")

        if safety.get("duplicates"):
            st.subheader("Possible Duplicate Medicines")
            for dup in safety["duplicates"]:
                st.warning(dup["warning"])
        else:
            st.success("No exact/normalized duplicate medicine names detected.")

        if safety.get("potential_interactions"):
            st.subheader("Label-Referenced Interactions (Review with Doctor/Pharmacist)")
            for inter in safety["potential_interactions"]:
                st.error(f"**{inter['medicine_a']} ↔ {inter['medicine_b']}**: {inter['evidence_note']} (Source: {inter['source']})")

        st.subheader("Source Verification Details")
        for check in safety.get("label_checks", []):
            badge = "Verified via openFDA" if check.get("verified") else "Could Not Be Verified"
            with st.expander(f"{check['medicine_name']} — {badge}"):
                st.caption(f"Source: {check.get('source')}")
                st.write(check.get("note", ""))
                if check.get("drug_interactions_text"):
                    st.markdown("**Drug Interactions Excerpt (openFDA):**")
                    st.write(check["drug_interactions_text"])
                if check.get("warnings_text"):
                    st.markdown("**Warnings Excerpt (openFDA):**")
                    st.write(check["warnings_text"])

render_disclaimer_footer()

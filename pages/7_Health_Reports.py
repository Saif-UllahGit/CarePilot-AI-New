"""Page 7: Health Monitoring & Adherence Reports (Daily/Weekly, Charts & CSV Export)."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from utils.helpers import today_iso
from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_stat_card,
    require_login,
)

st.set_page_config(page_title="Health Reports - Sehat Saathi AI", page_icon="📊", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login(allowed_roles=["patient", "family"])

st.markdown(
    """
    <div class="hero-card">
        <h2>📊 Medication Adherence Reports</h2>
        <p class="urdu-text" style="font-size:1.05rem;">روزانہ اور ہفتہ وار دواؤں کی رپورٹس اور چارٹس</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Resolve target patient with strict privacy check for family accounts
if user["role"] == "patient":
    target_patient_id = user["id"]
    target_name = user["full_name"]
else:
    patients = [
        p for p in coordinator.db.get_authorized_patients_for_family(user["id"])
        if bool(p.get("can_view_reports"))
    ]
    if not patients:
        st.warning("No patient has granted you report-viewing permission yet.")
        render_disclaimer_footer()
        st.stop()
    p_map = {p["patient_id"]: p["full_name"] for p in patients}
    target_patient_id = st.selectbox("Select Authorized Patient", options=list(p_map.keys()), format_func=lambda k: p_map[k])
    target_name = p_map[target_patient_id]

st.caption(f"Viewing medication tracking reports for **{target_name}**. Tracking only — NOT a clinical diagnosis.")

tab_weekly, tab_daily, tab_history = st.tabs(["Weekly Report (7 Days)", "Daily Report", "History & CSV Export"])

with tab_weekly:
    end_d = st.date_input("Week Ending Date", value=date.today(), key="weekly_end")
    weekly = coordinator.handle_request(
        "weekly_report",
        {"patient_id": target_patient_id, "end_date": end_d.isoformat(), "save_snapshot": False},
    )
    if weekly["ok"]:
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            render_stat_card("Confirmed Adherence", f"{weekly['adherence_rate']}%", "#0f766e")
        with m2:
            render_stat_card("Taken", weekly["taken_count"], "#15803d")
        with m3:
            render_stat_card("Skipped", weekly["skipped_count"], "#b45309")
        with m4:
            render_stat_card("Unconfirmed", weekly["unconfirmed_count"], "#1d4ed8")

        st.info(weekly["summary_text"])

        trend_df = pd.DataFrame(weekly["daily_trend"])
        if not trend_df.empty:
            melted = trend_df.melt(
                id_vars=["date"],
                value_vars=["taken", "skipped", "unconfirmed"],
                var_name="Status",
                value_name="Doses",
            )
            fig = px.bar(
                melted,
                x="date",
                y="Doses",
                color="Status",
                title="7-Day Medication Status Breakdown",
                barmode="stack",
                color_discrete_map={"taken": "#16a34a", "skipped": "#d97706", "unconfirmed": "#2563eb"},
            )
            st.plotly_chart(fig, width="stretch")

            line_fig = px.line(
                trend_df,
                x="date",
                y="adherence_rate",
                markers=True,
                title="Daily Confirmed-Taken Rate (%)",
                range_y=[0, 105],
            )
            st.plotly_chart(line_fig, width="stretch")

        if st.button("Save Weekly Report Snapshot", type="primary"):
            saved = coordinator.handle_request(
                "weekly_report",
                {"patient_id": target_patient_id, "end_date": end_d.isoformat(), "save_snapshot": True},
            )
            st.success(f"Saved weekly report snapshot #{saved.get('report_id')}.")

with tab_daily:
    sel_date = st.date_input("Select Date", value=date.today(), key="daily_date")
    daily = coordinator.handle_request(
        "daily_report",
        {"patient_id": target_patient_id, "target_date": sel_date.isoformat(), "save_snapshot": False},
    )
    if daily["ok"]:
        d1, d2, d3, d4 = st.columns(4)
        with d1:
            render_stat_card("Total Doses", daily["total_doses"], "#0f766e")
        with d2:
            render_stat_card("Taken", daily["taken_count"], "#15803d")
        with d3:
            render_stat_card("Skipped", daily["skipped_count"], "#b45309")
        with d4:
            render_stat_card("Unconfirmed", daily["unconfirmed_count"], "#1d4ed8")
        st.info(daily["summary_text"])
        if daily["records"]:
            df_daily = pd.DataFrame(daily["records"])[
                ["scheduled_time", "medicine_name", "medicine_dosage", "status", "confirmation_method", "confirmed_at"]
            ].fillna("—")
            st.dataframe(df_daily, width="stretch", hide_index=True)
        if st.button("Save Daily Report Snapshot"):
            saved = coordinator.handle_request(
                "daily_report",
                {"patient_id": target_patient_id, "target_date": sel_date.isoformat(), "save_snapshot": True},
            )
            st.success(f"Saved daily report snapshot #{saved.get('report_id')}.")
    else:
        st.error(daily.get("error", "Could not generate daily report."))

with tab_history:
    c_start, c_end = st.columns(2)
    start_range = c_start.date_input("From Date", value=date.today() - timedelta(days=14))
    end_range = c_end.date_input("To Date", value=date.today())
    if start_range > end_range:
        st.error("'From Date' must be on or before 'To Date'.")
        history_rows = []
    else:
        history_rows = coordinator.db.get_confirmations_in_range(
            target_patient_id, start_range.isoformat(), end_range.isoformat()
        )
    if history_rows:
        df_hist = pd.DataFrame(history_rows)[
            ["scheduled_date", "scheduled_time", "medicine_name", "medicine_dosage", "status", "confirmation_method", "notes"]
        ].fillna("—")
        st.dataframe(df_hist, width="stretch", hide_index=True)
        csv_data = coordinator.monitoring_agent.export_history_csv(
            target_patient_id, start_range.isoformat(), end_range.isoformat()
        )
        st.download_button(
            "Download Medication History (CSV)",
            data=csv_data.encode("utf-8"),
            file_name=f"sehat_saathi_history_{today_iso()}.csv",
            mime="text/csv",
            type="primary",
        )
    else:
        st.info("No medication history records found in this date range.")

    st.subheader("Saved Report Snapshots")
    saved_reports = coordinator.db.get_reports_for_patient(target_patient_id, limit=15)
    if saved_reports:
        st.dataframe(
            pd.DataFrame(saved_reports)[
                ["id", "report_type", "period_start", "period_end", "total_doses", "taken_count", "skipped_count", "unconfirmed_count", "adherence_rate"]
            ],
            width="stretch",
            hide_index=True,
        )

render_disclaimer_footer()

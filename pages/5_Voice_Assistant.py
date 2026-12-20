"""Page 5: Urdu Voice Assistant (Voice Input + Speech-to-Text + Urdu TTS + Text Fallback)."""

from __future__ import annotations

import html

import streamlit as st

from utils.ui import (
    apply_theme,
    get_coordinator,
    render_disclaimer_footer,
    render_sidebar,
    render_urdu_block,
    require_login,
)

st.set_page_config(page_title="Urdu Voice Assistant - Sehat Saathi AI", page_icon="🎙️", layout="wide")
apply_theme()
coordinator = get_coordinator()
render_sidebar()
user = require_login(allowed_roles=["patient"])
patient_id = user["id"]

st.markdown(
    """
    <div class="hero-card">
        <h2>🎙️ Urdu Voice Assistant</h2>
        <p class="urdu-text" style="font-size:1.1rem;">اردو وائس اسسٹنٹ — بولیں یا لکھ کر دوا کی تصدیق کریں</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if "voice_history" not in st.session_state:
    st.session_state["voice_history"] = []

caps = coordinator.speech.get_capabilities()
col_info1, col_info2, col_info3 = st.columns(3)
col_info1.metric("STT (SpeechRecognition)", "Installed" if caps["speech_recognition_installed"] else "Fallback")
col_info2.metric("Groq Whisper STT", "Ready" if caps["groq_whisper_available"] else "Not Configured")
col_info3.metric("Urdu TTS (gTTS)", "Ready" if coordinator.tts.is_available() else "Not Installed")

# Allow targeting a specific dose optionally
today_items = coordinator.reminder_agent.get_today_reminders(patient_id)
sched_options = {0: "Auto-select current/next unconfirmed dose"}
for it in today_items:
    sched_options[it["schedule_id"]] = f"{it['scheduled_time']} — {it['medicine_name']} {it.get('medicine_dosage', '')} ({it['status']})"

target_choice = st.selectbox(
    "Target Medication (optional)",
    options=list(sched_options.keys()),
    format_func=lambda k: sched_options[k],
)
target_sched_id = None if target_choice == 0 else target_choice
speak_reply = st.checkbox("Generate Urdu audio reply (requires gTTS + internet)", value=coordinator.tts.is_available())

st.subheader("Option 1: Voice Input (Microphone or Audio File)")
audio_bytes = None
audio_filename = "voice.wav"

if hasattr(st, "audio_input"):
    mic_audio = st.audio_input("Record your Urdu/Roman Urdu message")
    if mic_audio is not None:
        audio_bytes = mic_audio.getvalue()
        audio_filename = "mic_recording.wav"
else:
    st.caption("Upgrade Streamlit >= 1.40 for live microphone recording, or upload a WAV audio file below.")

uploaded_audio = st.file_uploader("Or upload a recorded WAV audio file", type=["wav", "flac", "aiff"])
if uploaded_audio is not None:
    audio_bytes = uploaded_audio.getvalue()
    audio_filename = uploaded_audio.name

if audio_bytes is not None:
    if st.button("Process Voice Recording", type="primary"):
        with st.spinner("Transcribing audio and processing intent..."):
            res = coordinator.handle_request(
                "voice_audio",
                {
                    "patient_id": patient_id,
                    "audio_bytes": audio_bytes,
                    "filename": audio_filename,
                    "language": "ur-PK",
                    "generate_audio_reply": speak_reply,
                    "target_schedule_id": target_sched_id,
                },
            )
        st.session_state["voice_history"].insert(0, res)
        if res.get("needs_manual_fallback"):
            st.warning(res.get("error", "Speech recognition failed. Please use text input below."))
        elif str(res.get("action_taken", "")).startswith("marked_taken:"):
            st.rerun()

st.divider()
st.subheader("Option 2: Text Input Fallback (Urdu, Roman Urdu, or English)")

st.caption("Quick phrases:")
qp1, qp2, qp3, qp4 = st.columns(4)
quick_text = None
if qp1.button("Dawa le li (دوا لے لی)", width="stretch"):
    quick_text = "Dawa le li"
if qp2.button("Abhi nahi li (ابھی نہیں لی)", width="stretch"):
    quick_text = "Abhi nahi li"
if qp3.button("Dawa ka time kya hai?", width="stretch"):
    quick_text = "Dawa ka time kya hai?"
if qp4.button("Meri agli dawa kab hai?", width="stretch"):
    quick_text = "Meri agli dawa kab hai?"

with st.form("voice_text_form", clear_on_submit=True):
    typed_msg = st.text_input(
        "Type your message",
        placeholder="e.g., Dawa le li / ابھی نہیں لی / Meri agli dawa kab hai?",
    )
    send_txt = st.form_submit_button("Send Message", type="primary")

text_to_process = quick_text or (typed_msg.strip() if send_txt and typed_msg.strip() else None)
if text_to_process:
    res = coordinator.handle_request(
        "voice_text",
        {
            "patient_id": patient_id,
            "text": text_to_process,
            "input_source": "text",
            "confidence": 1.0,
            "generate_audio_reply": speak_reply,
            "target_schedule_id": target_sched_id,
        },
    )
    st.session_state["voice_history"].insert(0, res)
    if str(res.get("action_taken", "")).startswith("marked_taken:"):
        st.rerun()

if st.session_state["voice_history"]:
    st.divider()
    h1, h2 = st.columns([4, 1])
    h1.subheader("Assistant Conversation")
    if h2.button("Clear History", width="stretch"):
        st.session_state["voice_history"] = []
        st.rerun()
    for idx, entry in enumerate(st.session_state["voice_history"][:8]):
        with st.container(border=True):
            st.markdown(f"**You:** {entry.get('transcript') or '(audio unclear)'}  ·  `intent: {entry.get('intent')}`")
            render_urdu_block(entry.get("response_ur", ""), font_size="1.05rem", color="#0f766e")
            if entry.get("response_roman"):
                st.markdown(
                    f"<div style='color:#475569;font-size:0.88rem;white-space:pre-line;'>{html.escape(entry.get('response_roman', ''))}</div>",
                    unsafe_allow_html=True,
                )
            if entry.get("audio_bytes"):
                st.audio(entry["audio_bytes"], format="audio/mp3")
            if entry.get("needs_confirmation") and entry.get("pending_schedule_id"):
                st.warning("Confirmation required before changing medication status.")
                cb1, cb2, cb3 = st.columns(3)
                if cb1.button("Mark Taken (دوا لے لی)", key=f"voice_confirm_{idx}", type="primary", width="stretch"):
                    coordinator.handle_request(
                        "confirm_dose",
                        {
                            "patient_id": patient_id,
                            "schedule_id": entry["pending_schedule_id"],
                            "status": "taken",
                            "method": "manual",
                            "notes": "Confirmed after voice assistant prompt",
                        },
                    )
                    entry["needs_confirmation"] = False
                    entry["action_taken"] = f"marked_taken:{entry['pending_schedule_id']}"
                    st.success("Confirmed as Taken!")
                    st.rerun()
                if cb2.button("Mark Skipped (چھوڑ دی)", key=f"voice_skip_{idx}", width="stretch"):
                    coordinator.handle_request(
                        "confirm_dose",
                        {
                            "patient_id": patient_id,
                            "schedule_id": entry["pending_schedule_id"],
                            "status": "skipped",
                            "method": "manual",
                            "notes": "Marked skipped via voice assistant prompt",
                        },
                    )
                    entry["needs_confirmation"] = False
                    entry["action_taken"] = f"marked_skipped:{entry['pending_schedule_id']}"
                    st.rerun()
                if cb3.button("Keep Unconfirmed", key=f"voice_keep_{idx}", width="stretch"):
                    entry["needs_confirmation"] = False
                    entry["action_taken"] = "kept_unconfirmed"
                    st.rerun()

render_disclaimer_footer()

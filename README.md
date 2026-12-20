# Sehat Saathi AI (صحت ساتھی اے آئی)

**A Multi-Agent Urdu Voice-Based Medication Assistance and Patient Monitoring System**

Sehat Saathi AI helps elderly patients and caregivers manage daily medication routines with:
- Prescription image upload, OCR extraction, and **mandatory human verification** before reminders activate.
- Simple **Urdu and Roman Urdu** translations preserving exact verified medicine names and dosages.
- Recurring medication reminders with **Taken / Skipped / Unconfirmed** tracking.
- Urdu/Roman Urdu **voice assistant** with manual text fallback and uncertainty confirmation guards.
- Duplicate medicine detection and **openFDA** drug-label lookup (never fabricating interactions).
- Privacy-controlled **family/caregiver alerts** where missing confirmations are always labelled **UNCONFIRMED**.
- Daily and weekly adherence reports, interactive charts, and CSV exports.

> **Medical Safety Notice:** Sehat Saathi AI is a medication assistance and monitoring tool only. It is **NOT** a doctor replacement, does **NOT** diagnose conditions, and does **NOT** prescribe or recommend changing/stopping medication. Always verify prescriptions with a qualified doctor or pharmacist.

---

## Architecture Overview

Seven independent Python agents coordinated by `MainCoordinator` (`agents/coordinator.py`):

1. **Prescription Processing Agent** (`agents/prescription_agent.py`)
2. **Urdu Translation Agent** (`agents/translation_agent.py`)
3. **Medicine Reminder Agent** (`agents/reminder_agent.py`)
4. **Patient Voice Assistant Agent** (`agents/voice_assistant_agent.py`)
5. **Medicine Safety Agent** (`agents/medicine_safety_agent.py`)
6. **Family Alert Agent** (`agents/family_alert_agent.py`)
7. **Health Monitoring Agent** (`agents/health_monitoring_agent.py`)

Detailed diagrams and contracts are available in:
- [`docs/architecture.md`](docs/architecture.md)
- [`docs/database_design.md`](docs/database_design.md)
- [`docs/project_workflow.md`](docs/project_workflow.md)

---

## Project Structure

```text
sehat-saathi-ai/
├── app.py
├── pytest.ini
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── agents/
│   ├── __init__.py
│   ├── coordinator.py
│   ├── prescription_agent.py
│   ├── translation_agent.py
│   ├── reminder_agent.py
│   ├── voice_assistant_agent.py
│   ├── medicine_safety_agent.py
│   ├── family_alert_agent.py
│   └── health_monitoring_agent.py
├── services/
│   ├── __init__.py
│   ├── groq_service.py
│   ├── ocr_service.py
│   ├── speech_service.py
│   ├── tts_service.py
│   ├── scheduler_service.py
│   ├── notification_service.py
│   └── medicine_database_service.py
├── database/
│   ├── __init__.py
│   ├── db.py
│   ├── schema.sql
│   └── seed_data.py
├── pages/
│   ├── 1_Login.py
│   ├── 2_Patient_Dashboard.py
│   ├── 3_Upload_Prescription.py
│   ├── 4_Medicine_Schedule.py
│   ├── 5_Voice_Assistant.py
│   ├── 6_Family_Dashboard.py
│   ├── 7_Health_Reports.py
│   └── 8_Settings.py
├── utils/
│   ├── __init__.py
│   ├── security.py
│   ├── validators.py
│   ├── helpers.py
│   ├── logger.py
│   └── ui.py
├── uploads/
│   └── .gitkeep
├── tests/
│   ├── test_prescription.py
│   ├── test_translation.py
│   ├── test_reminders.py
│   ├── test_voice.py
│   ├── test_safety.py
│   ├── test_notifications.py
│   └── test_integration.py
└── docs/
    ├── architecture.md
    ├── database_design.md
    ├── project_workflow.md
    └── FINAL_PROJECT_AUDIT.md
```

---

## Local Setup Instructions

### 1. Create and Activate a Virtual Environment

```powershell
cd sehat-saathi-ai
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

*(Optional OS binary for real OCR)*: Install **Tesseract OCR** (free & open-source). On Windows, download the UB Mannheim installer and set `TESSERACT_CMD` in `.env` if not added to `PATH`, e.g.:
```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` (never commit `.env`!):

```powershell
Copy-Item .env.example .env
```

### 4. Initialize Database & Synthetic Demo Data

The Streamlit app auto-initializes the SQLite database and seeds synthetic demo data on first run. You can also run it directly:

```powershell
python -m database.seed_data
```

**Synthetic Demo Accounts (NO real patient data):**
- **Patient:** `patient@example.com` / `DemoUser123`
- **Family Caregiver:** `family@example.com` / `DemoUser123`

### 5. Run the Application

```powershell
streamlit run app.py
```

### 6. Run Automated Tests

Using `pytest` (when installed):
```powershell
pytest -v
```

Or using Python's built-in `unittest` runner:
```powershell
python -m unittest discover -s tests -v
```

---

## External Services Setup & Limits

| Service | Purpose | Account / Key Required? | Free Tier / Cost & Limits | Fallback When Unavailable |
|---|---|---|---|---|
| **Tesseract OCR** | Prescription image OCR | No (local OS binary) | Free & open-source | Manual prescription text paste/entry |
| **Groq API** | LLM Urdu phrasing, structured parsing, Whisper STT | Yes (`GROQ_API_KEY` at https://console.groq.com) | Free tier available with rate limits; paid tiers for higher volume (verify current Groq pricing) | Deterministic rule-based parsing & Urdu templates |
| **Groq Whisper STT** | High-accuracy Urdu speech-to-text | Yes (`GROQ_API_KEY`, set `STT_PROVIDER=groq_whisper`) | Uses Groq audio transcription quota/rate limits | Google Web Speech fallback or manual text input |
| **SpeechRecognition (Google Web Speech)** | Free audio-to-text | No (internet required) | Unofficial free endpoint with strict rate/length limits; **not guaranteed for production** | Groq Whisper or manual text input |
| **gTTS** | Urdu MP3 text-to-speech | No (internet required) | Free library using Google Translate TTS endpoint; rate-limited | Written Urdu/Roman Urdu responses |
| **openFDA Drug Labeling API** | Trusted drug label warnings & interaction text | Optional (`OPENFDA_API_KEY` free at https://open.fda.gov/apis/) | 240 req/min & 1,000 req/day/IP without key; 240 req/min & 120,000 req/day with free key | Explicitly shows "could not be verified" |
| **Gmail SMTP Email** | Caregiver email alerts | Yes (2FA + 16-char App Password) | Free personal Gmail limits (~500 emails/day; ~100/day via some SMTP clients) | In-app alerts always stored locally in SQLite |
| **APScheduler** | Background reminder scheduling | No | Free & open-source (in-process thread only; stops when app stops) | Manual/refresh overdue scan fallback |

### Quick Setup Notes for Each External Service

- **Groq API & Whisper STT:** Sign in at `https://console.groq.com`, create an API key, and set `GROQ_API_KEY=...` in `.env`. To prefer Whisper for Urdu voice notes, set `STT_PROVIDER=groq_whisper`.
- **Tesseract OCR (Windows):** Install Tesseract OCR (UB Mannheim build). If `tesseract` is not in `PATH`, set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` in `.env`.
- **Urdu Text-to-Speech (gTTS):** Installed via `requirements.txt` (`gTTS`). Requires active internet access when clicking **Listen** or generating spoken replies. Set `TTS_PROVIDER=disabled` for strictly offline mode.
- **openFDA Medicine Info:** Works automatically when online (`OPENFDA_ENABLED=true`). Optionally register a free key at `https://open.fda.gov/apis/authentication/` and set `OPENFDA_API_KEY=...` for higher daily quotas.
- **APScheduler & Persistent Reminders:** `APScheduler` runs automatically while the Streamlit process is running. For reliable 24/7 production medication reminders, deploy an **always-on worker** (see Deployment section below).

---

## Real Gmail SMTP Setup Guide (Family Email Alerts)

Sehat Saathi AI always saves alerts **in-app** in SQLite. To also deliver real **email alerts** to authorized family caregivers using Gmail:

### Step 1: Turn on 2-Step Verification
1. Open your Google Account: `https://myaccount.google.com/security`
2. Under **How you sign in to Google**, turn on **2-Step Verification** (required by Google before App Passwords are available).

### Step 2: Generate a Gmail App Password
1. Visit `https://myaccount.google.com/apppasswords` (or search "App passwords" in Google Account settings).
2. Enter an app name such as `Sehat Saathi AI`.
3. Click **Create** and copy the **16-character App Password**.
4. **Remove all spaces** from the 16-character password before putting it into `.env`.
5. **Security rule:** Never use your normal Gmail password, and never share or commit `.env` to GitHub or screenshots.

### Step 3: Configure `.env`

Copy `.env.example` to `.env` if you have not already done so, then fill in your details (TLS on port `587` is recommended):

```env
SMTP_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USERNAME=your.sender@gmail.com
SMTP_PASSWORD=your16charapppassword
SMTP_FROM_EMAIL=your.sender@gmail.com
SMTP_FROM_NAME=Sehat Saathi AI
```

*(Alternative — SSL on port `465`):* `NotificationService` automatically uses `smtplib.SMTP_SSL` when `SMTP_PORT=465` and `SMTP_USE_TLS=false`:
```env
SMTP_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USE_TLS=false
```

### Step 4: Verify Real Email Delivery Safely

Restart Streamlit so `.env` reloads, or run a one-off safe test **to your own email address** (does not print your password):

```powershell
python -c "from services.notification_service import NotificationService; n=NotificationService(); print('Configured:', n.is_smtp_configured()); print(n.send_email('your.test.recipient@gmail.com', 'Sehat Saathi AI SMTP Test', 'Test alert from Sehat Saathi AI.'))"
```

Expected output: `{'ok': True, 'delivery_status': 'sent', 'error': None}`.

### Step 5: Troubleshooting Common Gmail SMTP Errors
- **`Username and Password not accepted` (535):** Confirm 2-Step Verification is enabled, you used an **App Password** (not your login password), and all spaces were removed.
- **`STARTTLS extension not supported` or timeout:** Check that `SMTP_PORT=587` has `SMTP_USE_TLS=true`, or `SMTP_PORT=465` has `SMTP_USE_TLS=false`. Corporate/campus firewalls sometimes block outbound port 587/465.
- **Email lands in Spam:** Mark the first message as "Not spam" in the caregiver's inbox.
- **Limits & production note:** Personal Gmail accounts have daily sending caps and are suitable for demos/family prototypes. For production apps, use a dedicated transactional email provider (e.g., Resend, Brevo, Amazon SES, or Postmark) with proper SPF/DKIM/DMARC records.

---

## Known Limitations

- **OCR requires local Tesseract binary:** Without Tesseract installed, prescription image upload falls back cleanly to manual text paste/entry plus structured extraction & human verification.
- **No live real-world credentials included:** `.env` is intentionally absent from the repository; Groq LLM/Whisper and Gmail SMTP run in safe fallback/in-app modes until you supply credentials in `.env`.
- **In-process scheduler:** `APScheduler` stops whenever the Python/Streamlit process stops or sleeps.
- **Upstream Python 3.13 warnings:** `SpeechRecognition 3.18` emits a harmless `DeprecationWarning` for `aifc` on Python 3.13 (handled via `standard-aifc`). Also note `gTTS 2.5.4` pins `click<8.2`, which may conflict with `huggingface-hub` if installed in the same global environment — using a dedicated virtual environment (`.venv`) avoids this.
- **Shared alert read flag:** Marking an alert as read in the Family Dashboard updates `alerts.is_read` on the shared patient alert record rather than per-caregiver.
- **Browser audio & microphone permissions:** Live recording with `st.audio_input` requires browser microphone permission and HTTPS (or `localhost`).

---

## Deployment Notes & Production Caveat

You can deploy the UI to **Streamlit Community Cloud** for demos and testing:
1. Push repository to GitHub (**ensure `.env` and `database/*.db` are NOT committed**).
2. Connect the repo in Streamlit Community Cloud with main file `app.py`.
3. Add secrets (`GROQ_API_KEY`, optional `SMTP_*`) via Streamlit Secrets Manager.

> **Important Limitation:** Streamlit Community Cloud sleeps inactive apps and resets ephemeral storage. **Do NOT rely on a sleeping Streamlit app for real-life medication reminders.** For production healthcare use, run an **always-on backend worker** (Docker/VM with persistent PostgreSQL/SQLite volume, APScheduler/Celery, TLS, backups, uptime monitoring, and proper email/SMS gateways).

---

## GitHub Backup Commands

```powershell
git init
git add .
git status   # verify .env and *.db are NOT staged!
git commit -m "Initial implementation of Sehat Saathi AI"
git branch -M main
git remote add origin https://github.com/<your-username>/sehat-saathi-ai.git
git push -u origin main
```

---

## Five-Member Team Module Ownership

| Member | Module Scope | Primary Files |
|---|---|---|
| **Member 1** – Lead & Integration | Main app, UI, Coordinator, Docs, Deployment | `app.py`, `utils/ui.py`, `agents/coordinator.py`, `README.md` |
| **Member 2** – Prescription & Translation | OCR, Extraction, Verification, Urdu Translation | `agents/prescription_agent.py`, `agents/translation_agent.py`, `services/ocr_service.py`, `pages/3_Upload_Prescription.py` |
| **Member 3** – Voice & Reminders | Voice Assistant, STT/TTS, Reminder Scheduling | `agents/voice_assistant_agent.py`, `agents/reminder_agent.py`, `services/speech_service.py`, `services/tts_service.py`, `services/scheduler_service.py`, `pages/4_Medicine_Schedule.py`, `pages/5_Voice_Assistant.py` |
| **Member 4** – Database & Safety | SQLite Schema, CRUD, Drug Safety Checks | `database/*`, `agents/medicine_safety_agent.py`, `services/medicine_database_service.py` |
| **Member 5** – Family Alerts & Reports | Caregiver Alerts, Notifications, Adherence Reports | `agents/family_alert_agent.py`, `agents/health_monitoring_agent.py`, `services/notification_service.py`, `pages/6_Family_Dashboard.py`, `pages/7_Health_Reports.py` |


## Gemini Vision Prescription Analysis

Prescription images are analyzed directly by Gemini Vision (primary analyzer). Tesseract OCR is retained as a fallback if Gemini is not configured or an image-analysis request fails. All extracted medicine details remain **pending human verification**; AI output never activates medicine reminders automatically.

### Configure Gemini

1. Create a Gemini API key in Google AI Studio.
2. Add the key to your local `.env` file (do not commit this file):

   ```env
   GEMINI_API_KEY=your_gemini_api_key
   GEMINI_MODEL=gemini-3.8-flash
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. For Streamlit Community Cloud, add `GEMINI_API_KEY` and optionally `GEMINI_MODEL` in the app's Secrets settings using TOML syntax:

   ```toml
   GEMINI_API_KEY = "your_gemini_api_key"
   GEMINI_MODEL = "gemini-3.8-flash"
   ```

Never commit API keys or paste them into source code. If Gemini is unavailable, the app falls back to the configured Tesseract OCR parser. Handwriting and low-quality images may still require manual correction. Always verify medicine names, strength, dosage, frequency, and timing against the original prescription with a qualified pharmacist or doctor before creating reminders.

# JobPilot — Step-by-Step User Guide

This guide walks you through setting up, customizing, and running **JobPilot** for your own job search.

---

## 1. First-Time Setup

Run the interactive setup wizard (or `setup.bat` on Windows):

```powershell
.\.venv\Scripts\python scripts\setup_user.py
```

The wizard creates four personal configuration files inside `data/master/` (all gitignored so they stay private on your computer) plus your local `.env` file:

| File | Purpose |
| :--- | :--- |
| `data/master/profile.yaml` | Your structured master resume (contact info, experience, bullets, skills, education, target titles). **Source of truth** for truthful resume tailoring. |
| `data/master/answers_bank.yaml` | Deterministic answers for screening questions (Current CTC, Expected CTC, Notice Period, Preferred Cities, Experience Years, Work Authorization). |
| `data/master/preferences.yaml` | Hard filters, scoring bonuses, and **excluded companies** (e.g., your current employer). |
| `data/master/target_companies.yaml` | Companies whose Greenhouse, Lever, or Ashby career boards you want to monitor directly. |
| `.env` | Optional free API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `ADZUNA_APP_ID`, etc.) and optional portal credentials. |

### Tip: Polish `data/master/profile.yaml` after setup
Auto-parsing a PDF/DOCX resume gets you 80–90% of the way there. Open `data/master/profile.yaml` in any text editor and double-check:
- Your work experience dates, titles, and quantified bullet points
- Your `bullet_bank` (extra strong achievements the tailor can pull from for specific roles)
- Your `companies_to_avoid` list (always add your current employer!)

---

## 2. Optional Free AI Keys (Zero Cost)

JobPilot works out of the box in **Zero-AI Mode** (deterministic keyword + semantic scoring and rule-based tailoring). If you want AI-powered resume tailoring, fit judging, and cover notes:

1. **Google Gemini (Recommended Free Tier):**
   - Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and create a free API key.
   - Paste it into `.env` as `GEMINI_API_KEY=your_key_here`.
2. **Groq (Optional Free Fallback):**
   - Go to [console.groq.com](https://console.groq.com) and create a free API key.
   - Paste it into `.env` as `GROQ_API_KEY=your_key_here`.
3. **Local Ollama (100% Offline):**
   - Install [Ollama](https://ollama.com), run `ollama pull llama3.2:3b`, and set `LLM_PROVIDER_ORDER=ollama,gemini,groq` in `.env`.

---

## 3. Using the Web Portal (`http://localhost:8000`)

Launch the portal by double-clicking **`start_portal.bat`** or running:

```powershell
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

Then open **http://localhost:8000**:

- **Dashboard (`/`)**: Overview of pipeline counts, response rate, top picks, follow-ups due, and live automation controls (Start / Stop / Live Log).
- **Jobs Top 50 (`/jobs`)**: Ranked jobs with fit scores. Click any job to inspect the JD, **Shortlist**, **Skip** (teaches the ranker what you dislike), **Tailor Resume**, or **Prepare Apply Assist**. You can also paste any job URL to ingest it immediately.
- **Resume Studio (`/studio`)**: Side-by-side comparison of your Master Resume vs. Tailored Resume, ATS compliance score, missing keywords, and one-click PDF/DOCX download.
- **Kanban Tracker (`/kanban`)**: Drag or update applications across *Prepared → Applied → Acknowledged → Screening → Interview → Offer / Rejected*.
- **Recruiter Inbox (`/inbox`)**: Classifies recruiter replies (interview requests, assessments, acknowledgements, rejections, offers) and generates polite follow-up drafts.
- **Analytics (`/analytics`) & Settings (`/settings`)**: Conversion rates by job source, API key status, CSV export, and SQLite backup.

---

## 4. Running Automation Workflows

### A. Public & ATS Job Boards (No Browser Login Needed)
Fetches jobs from Greenhouse, Lever, Ashby, Remotive, RemoteOK, and RSS feeds, ranks them, and tailors resumes for top matches:
```powershell
.\.venv\Scripts\python scripts\run_all.py --live
```

Or run each step individually:
```powershell
.\.venv\Scripts\python scripts\ingest.py
.\.venv\Scripts\python scripts\rank.py
.\.venv\Scripts\python scripts\tailor.py --limit 5
```

### B. LinkedIn, Naukri, IIMJobs, Wellfound & Gmail (Chrome Debug Mode)
1. Double-click **`launch_chrome_debug.bat`** (starts Chrome on `127.0.0.1:9222` with a separate `JobPilotChrome` profile).
2. Sign in manually to the job portals you want to use in that Chrome window.
3. Start automation either from the **Web Dashboard** or via CLI:
   ```powershell
   # Multi-portal orchestrator
   .\.venv\Scripts\python scripts\run_all_portals.py --channels ats_boards,direct_portals --max-jobs 20

   # LinkedIn feed & jobs
   .\.venv\Scripts\python scripts\linkedin_run.py --max-posts 15 --max-jobs 20

   # Naukri jobs
   .\.venv\Scripts\python scripts\naukri_run.py --max-jobs 20
   ```

---

## 5. Troubleshooting

- **`python` is not recognized:** Reinstall Python 3.11+ and check *"Add Python to PATH"*, or use `py -3 -m venv .venv`.
- **Playwright / Chrome connection refused on port 9222:** Make sure you launched Chrome using `launch_chrome_debug.bat` (not your normal Chrome shortcut) and keep at least one tab open.
- **PDF resume generation fails:** Run `.\.venv\Scripts\python -m playwright install chromium` so headless Chromium is available for HTML-to-PDF rendering.
- **Want to reset your database and start fresh?** Stop the portal, delete `data/jobpilot.db`, and restart — JobPilot recreates an empty database automatically.
- **Want to re-run setup?** Run `.\.venv\Scripts\python scripts\setup_user.py` at any time.

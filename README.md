# JobPilot — Personal AI Job Search, Truthful Resume Tailoring & Application Tracker

A **free, local-first, privacy-respecting** job search automation suite that helps you:
1. **Discover relevant jobs** matching your profile from direct company ATS boards (Greenhouse, Lever, Ashby), public APIs (Remotive, RemoteOK, Adzuna), RSS feeds, LinkedIn, Naukri, IIMJobs, Wellfound, and Gmail job alerts.
2. **Generate truthful, ATS-friendly tailored resumes (PDF & DOCX)** and custom cover notes for every shortlisted role — verified by a deterministic guardrail so it **never fabricates** employers, titles, dates, skills, or numbers.
3. **Assist with applications** via ATS form pre-fill, screening-question mapping (`answers_bank.yaml`), Gmail outreach drafts, and multi-portal workflows.
4. **Track everything in a local web dashboard** (`http://localhost:8000`) with a Top-50 Jobs queue, Resume Studio diff viewer, Kanban tracker, Recruiter Inbox classifier, and Analytics.

> **100% Private & Local:** Your resume, personal details, database (`data/jobpilot.db`), and API keys (`.env`) never leave your machine and are automatically excluded from Git.

---

## Quick Start (Under 5 Minutes)

### Prerequisites
- **Python 3.11+** ([python.org/downloads](https://www.python.org/downloads/) — check *"Add Python to PATH"* during install)
- **Google Chrome** (for browser-based portal assistance & PDF rendering)

### Option A — One-Click Windows Setup (Recommended)
1. Clone or download this repository:
   ```powershell
   git clone https://github.com/deathwalker741/JobPilot.git
   cd JobPilot
   ```
2. Double-click **`setup.bat`** (or run `.\setup.bat` in PowerShell).
   It automatically creates `.venv`, installs dependencies + Playwright Chromium, and launches the interactive **Setup Wizard** asking for:
   - Your name, email, phone, city, and LinkedIn URL
   - Path to your current resume (`.pdf` or `.docx`) to auto-parse into `data/master/profile.yaml`
   - Your target job titles, preferred locations, CTC, notice period, and companies to exclude (e.g., your current employer)
   - Optional free API keys (e.g., Gemini API key from Google AI Studio)
3. Double-click **`start_portal.bat`** to launch the web dashboard at **http://localhost:8000**.

### Option B — Manual Setup (Windows / macOS / Linux)
```bash
# 1. Create and activate virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 2. Install package and browser runtime
pip install -e ".[dev]"
playwright install chromium

# 3. Run the interactive onboarding wizard
python scripts/setup_user.py

# 4. Run the initial job pipeline
python scripts/run_all.py --live

# 5. Launch the web dashboard
uvicorn app.main:app --reload --port 8000
```

---

## Using Browser Automation (LinkedIn / Naukri / Gmail / ATS Portals)

Instead of storing passwords in code, JobPilot connects to a dedicated Chrome window where **you log in once manually**:

1. Run **`launch_chrome_debug.bat`** (opens Chrome on port `9222` using a separate profile folder at `%USERPROFILE%\JobPilotChrome`).
2. In that Chrome window, log in once to **LinkedIn**, **Gmail**, **Naukri**, **IIMJobs**, or **Wellfound** (whichever you use).
3. Your login sessions stay saved in your local Chrome profile. You can now trigger runs from the **Web Portal** (`http://localhost:8000`) or via CLI:
   ```powershell
   # Ingest, rank, and tailor top jobs:
   .\.venv\Scripts\python scripts\run_all.py --live

   # Run multi-portal orchestrator:
   .\.venv\Scripts\python scripts\run_all_portals.py --channels ats_boards,direct_portals --max-jobs 20

   # Run LinkedIn / Naukri workflows (requires Chrome debug window open):
   .\.venv\Scripts\python scripts\linkedin_run.py --max-posts 15 --max-jobs 20
   .\.venv\Scripts\python scripts\naukri_run.py --max-jobs 20
   ```

---

## Full Usage Guide

See **[USER_GUIDE.md](USER_GUIDE.md)** for a detailed walkthrough of:
- Editing your `profile.yaml`, `answers_bank.yaml`, `preferences.yaml`, and `target_companies.yaml`
- Getting free API keys (Google Gemini / Groq / Adzuna)
- Using the Web Dashboard (Jobs Top 50, Resume Studio, Kanban, Recruiter Inbox, Analytics)
- Zero-AI mode vs AI mode
- Troubleshooting common issues

---

## Run Tests

```powershell
.\.venv\Scripts\pytest -v
```

---

## Disclaimer & Best Practices
- Always review tailored resumes and applications before submitting.
- Add your current employer to `companies_to_avoid` during setup so you never accidentally apply there.
- Keep your `.env` file and `data/` folder private — never commit them to a public repository.

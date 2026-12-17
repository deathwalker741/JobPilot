# CLAUDE.md — JobPilot Ground Rules

## 1. Goal and non-negotiable principles

**Goal**: a personal, free-to-run tool that (1) collects the top 50 relevant jobs matching my resume from many sources, (2) generates a tailored, ATS-friendly resume and cover note for each, (3) helps me apply via portal, email or form, and (4) shows everything in a web portal: jobs, tailored resumes, application dates, status and recruiter responses.

**Principles the agent must follow**:
1. **Truthful tailoring only.** The tool may reorder, rephrase, emphasize and select from my real experience. It must never invent employers, titles, dates, degrees, skills or metrics. Every bullet in a tailored resume must trace back to a fact in my master profile. (No tool can make a resume "unrejectable"; the realistic aim is a resume that is accurate, keyword-aligned, ATS-parseable and relevant to each role.)
2. **Human in the loop for submission.** Automation prepares everything and pre-fills forms; I press the final Submit/Send. Fully automatic mass-applying gets accounts banned, produces low-quality applications and often violates platform terms. Auto-send is allowed only for email applications that I explicitly approved in the portal.
3. **Respect terms of service.** Do not scrape LinkedIn, Indeed or Naukri pages directly with bots or fake logins. Use official APIs, public job-board APIs, RSS feeds and parsing of the job-alert emails those platforms send me (Section 4).
4. **Free by default.** Every component must run at zero cost using free tiers or local models. Paid options may be listed as optional upgrades only.
5. **Privacy.** My resume and personal data stay local (SQLite and files on my machine). Secrets live in `.env`, never in git.
6. **Idempotent and resumable.** Every pipeline step can be re-run without duplicates and recovers from a crash.

---

## 2. Tech stack (all free)

| Layer | Choice | Why |
| :--- | :--- | :--- |
| **Language** | Python 3.11+ | Best ecosystem for scraping, NLP and automation |
| **Backend/API** | FastAPI | Fast, typed, auto docs |
| **Database** | SQLite via SQLModel | Zero setup, single file, easy backup |
| **Portal UI** | Jinja2 + HTMX + Tailwind (CDN) | No Node build step; simple for an agent to maintain. Optional upgrade: Next.js |
| **Scheduler** | APScheduler (in-process) or cron | Free, runs daily |
| **Job fetching** | `httpx`, `feedparser`, official/public APIs | Compliant and stable |
| **Browser automation** | Playwright (Python) | Free; form pre-fill and, where allowed, page extraction |
| **Embeddings** | `sentence-transformers` (e.g. `all-MiniLM-L6-v2`) running locally | Free, offline semantic matching |
| **LLM (reasoning, tailoring)** | Provider-agnostic wrapper. Default order: Ollama local model, Google Gemini free tier, Groq free tier, OpenRouter free models | Free; fall back automatically on rate limits |
| **Resume rendering** | Jinja2 + LaTeX (`tectonic`) or HTML to PDF via Playwright; DOCX via `python-docx` | Free, ATS-safe output |
| **Email** | Gmail API (OAuth, free) with IMAP as fallback | Send, draft, and read replies |
| **Calendar** | Google Calendar API (optional) | Follow-up reminders |
| **Notifications** | Telegram bot or email digest (free) | Daily summary |
| **Hosting** | Local machine; optional free tier on Render/Fly.io, or just `localhost` | Data stays private |

The LLM wrapper must expose one function, `llm(prompt, schema=None, task=...)`, so providers can be swapped in config without touching business logic. Use JSON-schema (Pydantic) validated outputs and retry on invalid JSON.

---

## 13. Ground rules for the coding agent

- Implement one phase at a time; write tests first or alongside; never skip acceptance checks.
- Never fabricate resume content; the guardrail validator is mandatory and must be covered by tests.
- Never auto-submit an application without my explicit per-application approval.
- Do not scrape sites that prohibit it; do not bypass logins, CAPTCHAs or rate limits; respect `robots.txt`.
- Keep secrets out of git; add `.gitignore` for `data/`, `.env`, `credentials.json`, `token.json`.
- Use type hints, small modules, structured logging, and a `README` with exact commands.
- When an external API or source changes, fail soft and report in the Runs page instead of crashing.
- Ask me before adding any paid service or new dependency that is heavy.
- After each phase, summarize what changed, how to run it, and what remains.


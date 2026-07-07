# Career Tracker

A job-application tracker with AI-powered resume tailoring. Track applications and
interview rounds, keep master resumes (PDF, DOCX, or LaTeX), tailor a resume to a job
description with an LLM, export the result to PDF, add interviews to your calendar, and
get emailed reminders 30 minutes before each interview.

Built with **FastAPI + PostgreSQL + SQLAlchemy + Jinja2**, with **Cerebras AI** for
resume analysis, **WeasyPrint / Tectonic** for PDF generation, and an **n8n** workflow
for scheduled reminder emails.

---

## Features

- **Applications & interviews** — track companies, roles, statuses, contacts, and
  multi-round interview details.
- **Job listings** — pull a community-maintained new-grad job list and mark roles as applied.
- **Master resumes** — upload multiple resumes at once (PDF / DOCX / `.tex`).
- **Tailor Resume** — analyze a resume against a job description (fit score, matched /
  missing keywords, suggestions), edit live with AI, and export to PDF.
  - Plain resumes export via **WeasyPrint** (keeps the detected font).
  - LaTeX resumes edit as `.tex` and compile via **Tectonic**.
- **Add to Calendar** — download an RFC 5545 `.ics` file with correct timezone handling.
- **Interview reminders** — an n8n workflow emails you ~30 min before each interview.

---

## Prerequisites

- **Docker Desktop** (runs Postgres and n8n)
- **Conda / Miniconda** (Python environment)
- **Git**

---

## Setup workflow (first-time)

### 1. Clone and enter the project
```bash
git clone https://github.com/<your-username>/career-tracker.git
cd career-tracker
```

### 2. Create the Python environment and install dependencies
```bash
conda create -n fastapi python=3.11 -y
conda activate fastapi
pip install -r requirements.txt
```

### 3. Install Tectonic (LaTeX engine — not a pip package)
```bash
conda install -c conda-forge tectonic -y
```
> Tectonic must be installed inside the `fastapi` conda env, and the app must be run
> with that env **activated** (so its libraries are on PATH).

### 4. Configure environment variables
```bash
cp .env.example .env
```
Then open `.env` and fill in:
- `CEREBRAS_API_KEY` — from https://cloud.cerebras.ai
- `GMAIL_ADDRESS` — the Gmail account that sends reminders
- `GMAIL_APP_PASSWORD` — a Google **App Password** (Google Account → Security → App passwords)

`DATABASE_URL` already matches `docker-compose.yml`; leave it as-is.

### 5. Start the database
```bash
docker compose up -d
```
This starts PostgreSQL in a container (`new-db-1`) on `localhost:5432`. Tables are
created automatically on first app startup.

---

## Running the app

```bash
conda activate fastapi
uvicorn main:app --reload
```
Open **http://127.0.0.1:8000**.

> First run: go to **Profile → Edit** and set your **timezone** — it's used for calendar
> events and reminder timing.

---

## Setting up interview reminders (n8n)

Reminders run **outside** the web app, in n8n, so they fire whether or not `uvicorn` is
running. Only requirement: the Postgres container must stay up.

### 1. Start n8n
```bash
docker run -it --rm --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n
```
Keep this terminal open. Open the editor at **http://localhost:5678**.

### 2. Import the workflow
In n8n: **Workflows → Import from File →** select `n8n/interview_reminder_workflow.json`.

### 3. Reconnect credentials (the JSON has none, by design)
The workflow references two credentials by name only — you must create them:

**Postgres account**
| Field | Value |
|---|---|
| Host | `host.docker.internal` |
| Database | `jobtrackerdb` |
| User | `jobtracker` |
| Password | `jobtracker123` |
| Port | `5432` |
| Ignore SSL Issues | **OFF** (default Postgres image has no SSL) |

**SMTP account**
| Field | Value |
|---|---|
| Host | `smtp.gmail.com` |
| Port | `587` |
| User | your `GMAIL_ADDRESS` |
| Password | your `GMAIL_APP_PASSWORD` |
| SSL/TLS | **OFF** (port 587 uses STARTTLS) |

### 4. Activate
Toggle the workflow **Active**. It now checks every 5 minutes and emails you when an
interview is 25–35 minutes away, marking it sent so you never get a duplicate.

### How the reminder workflow works
`Schedule Trigger (every 5 min)` → `Postgres: find rounds 25–35 min away, not yet
reminded` → `Send Email (SMTP)` → `Postgres: set reminder_sent = true`.

---

## Updating the n8n workflow in git

The workflow lives inside n8n, not as a tracked file. After editing it in the UI,
re-export and commit:
```bash
docker exec n8n n8n export:workflow --id=<workflow-id> --output=/home/node/reminder_workflow.json
docker cp n8n:/home/node/reminder_workflow.json ./n8n/interview_reminder_workflow.json
git add n8n/interview_reminder_workflow.json
git commit -m "Update n8n reminder workflow"
```

---

## Project structure

```
main.py               FastAPI routes (pages + actions)
models.py             SQLAlchemy tables
database.py           DB engine / session
ai.py                 Cerebras AI: fetch JD, analyze fit, apply suggestions
resume_parser.py      Extract text + detect fonts from PDF/DOCX
pdf_export.py         Plain-text resume -> PDF (WeasyPrint)
latex_export.py       LaTeX source -> PDF (Tectonic)
calendar_export.py    Interview round -> .ics (icalendar + zoneinfo)
send_reminders.py     Standalone reminder script (n8n is the primary mechanism)
scraper.py            Job-listing scraper
templates/            Jinja2 HTML
static/               CSS
n8n/                  Exported n8n workflow(s)
docker-compose.yml    PostgreSQL service
ARCHITECTURE.md       Deep-dive on how everything works
```

---

## Useful commands

```bash
# Refresh Postgres table stats
docker exec -it new-db-1 psql -U jobtracker -d jobtrackerdb -c "ANALYZE;"

# Check total database size
docker exec -it new-db-1 psql -U jobtracker -d jobtrackerdb \
  -c "SELECT pg_size_pretty(pg_database_size(current_database()));"

# Open a psql shell
docker exec -it new-db-1 psql -U jobtracker -d jobtrackerdb
```

---

## Notes

- **Secrets:** `.env` is git-ignored. Never commit real API keys or app passwords.
- **AI provider:** resume analysis uses Cerebras (`gpt-oss-120b`). Swapping providers
  only requires changing `ai.py`.
- **Reminders:** use **either** the n8n workflow **or** `send_reminders.py` (via Task
  Scheduler) — not both, or you'll get duplicate emails.

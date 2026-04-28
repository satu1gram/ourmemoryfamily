# Team Voice — complaint tracking for small teams

A confidential channel where team members file complaints (typed, uploaded
images, or pasted screenshots) and the team lead acknowledges and records the
action taken. Designed with HR-sensitive defaults: anonymous submissions, a
mandatory action log on every status change, and a trends dashboard so
recurring problems become visible.

## Stack

- Python 3 + Flask, SQLite, Jinja2 templates
- Vanilla JS for clipboard-paste screenshots
- Chart.js (CDN) for the trends dashboard
- No build step

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python seed.py                      # creates demo accounts (password: demo)
flask --app app run --debug
```

Then open <http://127.0.0.1:5000>.

Demo accounts created by `seed.py`:

| Role   | Email                | Password |
|--------|----------------------|----------|
| lead   | lead@example.com     | demo     |
| member | member@example.com   | demo     |

Set `SECRET_KEY` in the environment before running in any non-development
context.

## Features

- **Three input modes** for every complaint: typed text, image/screenshot
  upload, and paste-from-clipboard (Ctrl/Cmd+V on the submit page).
- **Anonymous submission** option — submitter ID is stored as `NULL`, the lead
  sees only "Anonymous". The submitter loses status visibility (documented
  trade-off).
- **Status workflow** `new → acknowledged → in_progress → resolved`. Every
  change requires the lead to write an action note, producing an audit log on
  the complaint detail page.
- **Trends dashboard** for the lead: counts by category, by severity, status
  mix over the last 90 days, and average hours from creation to acknowledgment
  / to resolution.
- **Two roles**: `member` (submit + view own non-anonymous complaints) and
  `lead` (see all, take action, view trends).

## Layout

```
app.py            Flask app + all routes
db.py             SQLite connection helper + schema bootstrapping
auth.py           login_required / role_required decorators
schema.sql        users, complaints, complaint_attachments, actions
seed.py           demo accounts
templates/        Jinja2 templates
static/style.css  hand-written CSS, no framework
uploads/          attachment storage (gitignored)
```

## Security notes

- Passwords hashed via `werkzeug.security`.
- Uploaded files are renamed to a UUID; original filenames are never trusted.
- MIME whitelist: `image/png`, `image/jpeg`, `image/webp`, `image/gif`.
- Per-file cap 5 MB, max 5 attachments per complaint.
- `/uploads/<filename>` checks that the requester is the lead or the original
  submitter before serving.
- Anonymous complaints set `submitter_id = NULL` so there is no PII to leak
  via a join.

## Out of scope (intentional)

Email/Slack notifications, OCR on screenshots, auto follow-up after
resolution, and a separate HR-consultant role. All can be added later without
schema changes.

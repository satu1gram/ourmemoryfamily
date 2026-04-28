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

## Test on your phone via Cloudflare Tunnel

`cloudflared` exposes the Flask dev server (running on your laptop) at a
public HTTPS URL so your phone can reach it from cellular or any Wi-Fi. No
Cloudflare account, no domain, and no code changes are needed.

### Step 1 — Install `cloudflared`

| OS              | Command                                                                 |
|-----------------|-------------------------------------------------------------------------|
| macOS (Homebrew)| `brew install cloudflared`                                              |
| Windows         | Download the `.msi` from <https://github.com/cloudflare/cloudflared/releases/latest> and run it |
| Linux (Debian / Ubuntu) | `curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o cloudflared.deb && sudo dpkg -i cloudflared.deb` |
| Linux (other)   | Download the matching binary from the releases page above and `chmod +x` it |

Verify it's on your PATH:

```bash
cloudflared --version
```

### Step 2 — Start the Flask app

In one terminal:

```bash
source .venv/bin/activate          # Windows: .venv\Scripts\activate
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
flask --app app run --port 5000
```

Leave it running. You should see `Running on http://127.0.0.1:5000`. You do
**not** need `--host 0.0.0.0` — the tunnel connects to localhost.

### Step 3 — Start the tunnel

In a **second** terminal:

```bash
cloudflared tunnel --url http://127.0.0.1:5000
```

After a few seconds you'll see a line like:

```
+--------------------------------------------------------------------------------------------+
|  Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):  |
|  https://random-words-1234.trycloudflare.com                                               |
+--------------------------------------------------------------------------------------------+
```

### Step 4 — Open it on your phone

Type or paste the `https://*.trycloudflare.com` URL into your phone's
browser. Sign in with one of the demo accounts from `seed.py`. The
paste-from-clipboard, file-upload, and screenshot-on-mobile flows all work
because the connection is HTTPS.

### Step 5 — Stop everything

Press **Ctrl+C** in the tunnel terminal, then in the Flask terminal. The
public URL dies the moment the tunnel exits.

### Important caveats while the tunnel is up

- **The URL is public.** Anyone who has it can reach your app. Don't share it
  outside the people testing, and don't paste real complaints in until
  you've replaced the demo passwords.
- **Change `seed.py` passwords** before doing anything beyond a quick demo —
  `demo` is in this README.
- **The URL changes every restart.** TryCloudflare gives you a random
  hostname per session. For a stable URL, see "Named tunnel" below.
- **Data still lives on your laptop.** `app.db` and `uploads/` are local
  files, so closing your laptop ends the test session.

### Optional — Named tunnel with a stable URL

If you have a domain on Cloudflare and want a URL like
`teamvoice.example.com` that survives restarts:

```bash
cloudflared tunnel login                          # opens browser, pick your zone
cloudflared tunnel create teamvoice               # writes a credentials JSON
cloudflared tunnel route dns teamvoice teamvoice.example.com
cloudflared tunnel --url http://127.0.0.1:5000 run teamvoice
```

This is still tied to your laptop being online. For real hosting, see the
"Out of scope" section.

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

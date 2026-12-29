# Inkwell

Built for the Ajaia Full Stack Product Engineer assignment. A lightweight collaborative document editor: create, format, import, and share documents.

- **Live app:** https://inkwell-vge7.onrender.com
- **Source:** https://github.com/RobinTheHooter/inkwell
- **Design:** an "ink & paper" look with Fraunces (headings) and Inter (UI) from Google Fonts, and lucide icons.
- **Stack:** FastAPI + SQLAlchemy + SQLite (backend), React + TypeScript + Tiptap (frontend), deployed as a single Render web service.

## Demo accounts

All accounts use the password **`demo1234`**. The login page also has one-click buttons for each.

| User | Email | Seeded access |
|---|---|---|
| Alice Chen | `alice@ajaia.test` | Owns "Welcome to Inkwell" |
| Bob Rivera | `bob@ajaia.test` | **Editor** on the welcome doc; owns "Bob's meeting notes" |
| Carol Okafor | `carol@ajaia.test` | **Viewer** on the welcome doc |

**A 2-minute review path:**

1. Sign in as Alice, create a blank document, rename it, and format it (headings, bold/italic/underline, lists).
2. Click **Share**, then add `bob@ajaia.test` as *Can edit* and `carol@ajaia.test` as *Can view*.
3. Sign out and sign in as Bob. The doc appears under **Shared with me** with a "Can edit" badge. Edit it.
4. Sign in as Carol. The doc opens read-only, with no toolbar and a "view-only" banner.
5. Go to **Import a file** and upload a `.md`, `.txt`, or `.docx` file. It becomes a new editable doc that you own.

## Features

| Area | What works |
|---|---|
| Documents | Create, rename (click the title), edit, delete (owner only), reopen. Autosaves 0.8 s after you stop typing, and Ctrl/Cmd+S saves immediately. A save-status indicator shows progress, and you get a warning before leaving with unsaved changes. |
| Rich text | Normal text and H1–H3, bold, italic, underline, strikethrough, bulleted and numbered lists, quotes, undo/redo, clear formatting. Markdown shortcuts work while typing (`# `, `- `, `1. `, `**bold**`). |
| File upload | **.txt, .md, .docx (max 2 MB)** each become a new document. Headings, emphasis, and lists are preserved. Images, tables, and fonts in .docx files are dropped. The supported types are listed in the UI. |
| Sharing | Each doc has one owner. The owner grants **Can edit** or **Can view** access by email, changes roles, and revokes access. The home page separates **My documents** from **Shared with me**. Owned docs are labelled "Private" or "Shared · N", and shared docs show their role. |
| Collaboration safety | Optimistic concurrency: a save based on a stale version is rejected (HTTP 409) rather than overwriting someone else's work. The user chooses **Load their version** or **Overwrite with mine**. An idle editor checks every 8 s and picks up collaborators' changes. |
| Export | **Export PDF** uses the browser's print dialog with a clean print stylesheet. |

## Run locally

Prerequisites: Python 3.11+ and Node 20+.

```bash
# 1. Backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
# 2. Frontend (in a second terminal; Vite proxies /api to port 8000)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The SQLite database is created and seeded automatically at `backend/data/ajaia.db`. Delete that file to reset.

**Production-style run (single server):** `cd frontend && npm run build`, then start uvicorn as above and open http://localhost:8000. FastAPI serves the built SPA.

> Windows note: if `pip install` or importing SQLAlchemy fails with "filename or extension is too long", your project path is very long. Create the virtualenv in a shorter path such as `C:\venvs\ajaia`.

## Tests

```bash
cd backend
pytest -q
```

There are 15 API tests covering auth, create/rename/edit/reopen with formatting preserved, HTML sanitization (XSS), validation errors, the full sharing/permission matrix (owner, editor, viewer, no access), revocation, stale-save conflict handling, and .md/.txt/.docx import including rejected files.

## Deploy (Render, free tier)

1. Push this folder to a GitHub repository.
2. In Render, choose **New → Blueprint**, select the repo, and Render picks up `render.yaml`.
3. Wait for the build (about 3–4 minutes). Render generates `SECRET_KEY` automatically.

The free tier has an **ephemeral disk**. The SQLite database resets to the seed data on every redeploy or restart, and the service sleeps after 15 minutes idle, so the first request takes about 30–60 s. That's fine for a review demo. For durable data, set `DATABASE_URL` to a Postgres URL (add `psycopg[binary]` to requirements) or attach a Render disk and point `DATABASE_URL` at it.

## Walkthrough video

`scripts/record_walkthrough.py` re-records the captioned walkthrough. It needs `pip install playwright imageio-ffmpeg`, `python -m playwright install ffmpeg`, Chrome, and a built frontend:

```bash
python scripts/record_walkthrough.py --out ../walkthrough
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///backend/data/ajaia.db` | Any SQLAlchemy URL |
| `SECRET_KEY` | dev value | Signs login tokens. **Set it in production.** |
| `DEMO_PASSWORD` | `demo1234` | Shared password for the seeded accounts |

## Project layout

```
backend/app/
  main.py         FastAPI app, startup seeding, SPA serving
  access.py       the single source of truth for owner/editor/viewer permissions
  content.py      HTML sanitizing + .txt/.md/.docx import
  routes/         auth + documents/sharing endpoints
  models.py       User, Document, DocumentShare
backend/tests/    pytest API tests
frontend/src/
  pages/DocPage.tsx   editor, autosave/conflict engine, polling
  components/         Toolbar, ShareDialog, TopBar
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for decisions and tradeoffs, and [AI_WORKFLOW.md](AI_WORKFLOW.md) for how AI tools were used.

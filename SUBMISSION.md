# Submission: Inkwell

| Item | Location |
|---|---|
| Live product URL | https://inkwell-vge7.onrender.com (free tier: first load after idle takes about 30–60 s) |
| Walkthrough video | [VIDEO_URL.txt](VIDEO_URL.txt) |
| Source code | `backend/` (FastAPI), `frontend/` (React + Tiptap) · also at https://github.com/RobinTheHooter/inkwell |
| Setup & run instructions | [README.md](README.md) |
| Architecture note | [ARCHITECTURE.md](ARCHITECTURE.md) |
| AI workflow note | [AI_WORKFLOW.md](AI_WORKFLOW.md) |
| Automated tests | `backend/tests/` (15 tests, `pytest -q`) |
| Deployment config | [render.yaml](render.yaml) |

## Test accounts

Password for all accounts: **`demo1234`** (one-click buttons on the login page)

- `alice@ajaia.test`: owns the welcome doc
- `bob@ajaia.test`: editor on the welcome doc
- `carol@ajaia.test`: viewer on the welcome doc

## Status

**Working end to end:** create, rename, edit, autosave, reopen; rich text (H1–H3, bold, italic, underline, strike, bulleted and numbered lists, quotes); .txt/.md/.docx import into new docs; owner/editor/viewer sharing with grant, change, and revoke; owned vs shared views; SQLite persistence; stale-save conflict detection and resolution; export to PDF via print.

**Incomplete or out of scope:** real-time co-editing, comments, version history, real authentication, images and tables in documents. The live demo's database resets to seed data on redeploy (Render free tier has an ephemeral disk).

**Next 2–4 hours:** version history with restore, Postgres + Alembic for durable demo data, WebSocket presence indicators, and a Playwright smoke test of the share flow.

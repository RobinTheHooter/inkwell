# Architecture note

## Shape

```
Browser (React + Tiptap SPA)
   │  JSON over /api, Bearer token
   ▼
FastAPI ── access.py (owner/editor/viewer) ── content.py (sanitize, import)
   │
SQLAlchemy ── SQLite (users, documents, document_shares)
```

The whole app runs as **one deployable unit**: FastAPI serves the API and the built React bundle. That gives one URL, no CORS, and one Render service, which is the simplest thing a reviewer can open and test.

## What I prioritized, and why

1. **A coherent core loop over feature count.** Create, write with formatting, rename, reopen, share, and import all work end to end and are tested. I left out features that would have made each of these shallower.
2. **Access control that's correct and centralized.** Every permission decision goes through `access.require_access(doc, user, minimum)` with an `owner > editor > viewer` ranking. Users without access get **404, not 403**, so document IDs don't leak. Only owners can share, revoke, or delete. Editors can edit and rename. Viewers are read-only, enforced on the server and reflected in the UI (no toolbar, read-only editor, banner).
3. **Not losing people's work.** Shared docs can be edited by more than one person, so silent last-write-wins overwrites were the biggest real risk. Each document has a `version`. Every save sends `base_version`, and a stale save returns **409** with the current document. The UI then offers *Load their version* or *Overwrite with mine*. The client sends one save at a time, merges edits typed while a save is in flight, retries transient failures, and warns before you leave with unsaved changes.
4. **Safe stored HTML.** Content is stored as HTML because it's portable, easy to import into, and easy to render for export. It's sanitized on the server with `nh3` against an allowlist that matches the toolbar exactly. That blocks stored XSS from a crafted API call or an imported file, and keeps imported content editable.

## Key decisions and tradeoffs

| Decision | Why | Cost |
|---|---|---|
| **Tiptap** (ProseMirror) editor | Mature, schema-based rich text. It produces clean HTML and has markdown input rules. | Larger JS bundle (~195 KB gzipped) |
| **HTML** as the storage format (vs. ProseMirror JSON) | Imports (md/docx produce HTML), sanitization, and export are all simpler | Less structured diffing. JSON would suit a future real-time CRDT. |
| **Optimistic locking + 8 s polling** instead of real-time co-editing | Prevents data loss with about 50 lines of code. Real-time needs WebSockets plus a CRDT (Yjs) and a stateful server. | Two people can't type in the same doc at the same moment. The second person resolves a conflict instead. |
| **Seeded users + shared demo password + signed tokens** (itsdangerous) | Sharing needs distinct identities. Real auth (passwords, OAuth, reset flows) would cost a lot of time and adds nothing to the review. | Not production auth. Tokens are stateless and can't be revoked before they expire (7 days). |
| **Share by email from a known-user directory** | The simplest model that makes owner, grantee, and role explicit | No invitations for people without accounts, no link sharing |
| **Upload = import into a new doc** (.txt/.md/.docx) | The most product-relevant upload for a docs tool, and it reuses the editor and sanitizer | No attachments or images. Complex Word layout (tables, images, fonts) is dropped. |
| **SQLite** | Zero setup, one file, fine at this scale. `DATABASE_URL` makes Postgres a config change. | Render's free disk is ephemeral, so data resets to the seed on redeploy (documented) |
| **`create_all` instead of migrations** | No schema history exists yet | Alembic would be the first thing to add before real use |

## Intentionally deprioritized

- Real-time co-editing and live cursors. Polling and conflict handling cover data safety.
- Comments, suggestion mode, and version history.
- Real authentication, invitations for non-users, link sharing, and organizations/teams.
- Images, tables, and attachments in documents.
- Frontend unit tests. Backend API tests cover the logic that matters most (permissions, persistence, import, conflicts). I checked the UI manually in a browser.

## What I'd build next (2–4 hours)

1. **Version history:** a `document_revisions` table written on each save (throttled), with a "restore" action. The `version` column already gives the hook.
2. **Postgres + Alembic migrations** so the live demo keeps data across deploys.
3. **Real-time presence:** a WebSocket channel per doc showing who's viewing. Later, Yjs for true co-editing.
4. **Playwright smoke test** of the share flow, plus Markdown/.docx export.

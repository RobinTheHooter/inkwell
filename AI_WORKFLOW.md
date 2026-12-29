# AI workflow note

> **Draft. Edit this so it's in your own words and reflects what *you* did.** Reviewers will ask about it in the walkthrough.

## Tools used

- **Claude Code (Claude desktop app)**: scaffolding, backend and frontend implementation, tests, docs, and driving a browser to check the UI.
- *(Add anything else you used, e.g. Copilot or ChatGPT.)*

## Where AI materially sped things up

- **Boilerplate across the stack:** SQLAlchemy models, Pydantic schemas, FastAPI routes, the typed fetch client, and Vite/TS config. That's hours of typing reduced to minutes.
- **Library glue I'd otherwise look up:** Tiptap v3's `useEditorState` toolbar pattern, `mammoth` for .docx → HTML, and `nh3` sanitizer options.
- **Test scaffolding:** including a helper that builds a minimal valid `.docx` in memory, so the import test needs no binary fixtures.
- **Browser checking:** AI-driven clicks through create → format → share → view-only → import → conflict flows on the local build.

## What I changed or rejected

- **Bug: opening a document saved it.** Tiptap's `setEditable()` fires an update event by default. That triggered an autosave on every open, bumped the version, set "last edited by" to the viewer, and would have given viewers a 403. I caught it while checking in the browser ("last edited by Alice" on a doc nobody had edited). Fixed with `setEditable(x, false)`, plus a guard that only saves when the HTML actually changed.
- **Bug: clicking into a document counted as an edit.** Tiptap v3's trailing-node plugin adds an empty paragraph after a final list on the first interaction. That caused a save, and would have caused a 403 for viewers. I found it by watching network requests during the redesign, and turned the plugin off.
- **Bug: timestamps showed "6 hr ago" on new docs.** SQLite drops timezone info, so the browser read UTC as local time. Fixed by marking datetimes as UTC in the response schema, and added a regression test.
- **Stale closure in the save engine:** the first version checked React state inside an async callback, so it would read an outdated value. Replaced it with a local flag.
- **Scope pushback:** I chose not to add real-time collaboration (WebSockets + CRDT), even though it would be the flashy option. Optimistic locking gives the data-safety property in a fraction of the time and risk.
- Replaced deprecated APIs flagged in test warnings (`HTTP_413_CONTENT_TOO_LARGE`, `httpx2`).
- *(Add your own: anything you rewrote, restyled, or decided differently after reviewing.)*

## Walkthrough video

The walkthrough is a **captioned screen recording made by an automated Playwright script** ([scripts/record_walkthrough.py](scripts/record_walkthrough.py)). It starts the app on a throwaway database, drives Chrome through each flow as the three demo users, and overlays captions and summary slides. I chose captions over voice-over. *(If you add your own voice-over, say so here.)*

## How I verified correctness and quality

- **Automated:** 15 pytest API tests on a throwaway SQLite DB, focused on the parts where bugs are costly: the permission matrix, revocation, sanitization, conflict rejection, import edge cases (empty, wrong type, fake .docx, >2 MB).
- **Type safety:** `tsc` strict mode in the frontend build.
- **Manual end-to-end in a real browser** as each seeded user: formatting persists across reloads, share badges and sections, the viewer can't type, markdown import, the 409 conflict banner and both resolution paths, and the console is clean apart from the expected 409.
- **Review:** I read every generated file before keeping it, especially `access.py`, the sanitizer allowlist, and the autosave/conflict logic in `DocPage.tsx`.

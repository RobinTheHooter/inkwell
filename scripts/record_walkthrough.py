"""Record a captioned walkthrough video of Inkwell (no voice-over).

Starts the app on a throwaway database, drives the installed Chrome with Playwright
through the main flows, overlays on-screen captions and summary slides, and writes
an MP4.

Usage (from the repo root, with the backend venv and `pip install playwright imageio-ffmpeg`):
    python scripts/record_walkthrough.py --out ../walkthrough
Requires the frontend to be built (frontend/dist).
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
import socket


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


PORT = _free_port()
BASE = f"http://127.0.0.1:{PORT}"

# --------------------------------------------------------------------------------------
# Overlay: fake cursor, caption bar and full-screen slides (injected into every page)
# --------------------------------------------------------------------------------------
OVERLAY_JS = r"""
(() => {
  const css = `
    #__cursor{position:fixed;z-index:2147483647;width:22px;height:22px;pointer-events:none;
      transform:translate(-3px,-2px);transition:transform .08s;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
    #__cursor.down{transform:translate(-3px,-2px) scale(.85)}
    .__ripple{position:fixed;z-index:2147483646;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;
      border:3px solid rgba(51,67,214,.7);pointer-events:none;animation:__rip .5s ease-out forwards}
    @keyframes __rip{from{transform:scale(.3);opacity:1}to{transform:scale(1.6);opacity:0}}
    #__cap{position:fixed;left:50%;bottom:28px;transform:translateX(-50%) translateY(20px);opacity:0;z-index:2147483645;
      max-width:900px;width:max-content;background:rgba(22,23,58,.94);color:#fff;border-radius:16px;padding:14px 22px;
      font:500 18px/1.45 Inter,system-ui,sans-serif;box-shadow:0 18px 40px -10px rgba(0,0,0,.45);
      transition:opacity .35s, transform .35s;display:flex;gap:14px;align-items:flex-start;pointer-events:none}
    #__cap.show{opacity:1;transform:translateX(-50%) translateY(0)}
    #__cap .step{flex-shrink:0;background:#ffd68f;color:#1b1a2e;border-radius:999px;padding:3px 11px;font:700 13px/1.5 Inter,sans-serif;margin-top:2px;letter-spacing:.02em}
    #__cap .sub{display:block;color:#c3c7f2;font-size:15px;font-weight:400;margin-top:3px}
    #__slide{position:fixed;inset:0;z-index:2147483644;display:flex;align-items:center;justify-content:center;opacity:0;
      pointer-events:none;transition:opacity .45s;color:#fff;
      background:radial-gradient(700px 450px at 85% 10%,rgba(91,103,245,.55),transparent 60%),
                 radial-gradient(600px 600px at 0% 100%,rgba(233,169,63,.22),transparent 60%),
                 linear-gradient(160deg,#16173a 0%,#1e2266 55%,#2a35a8 100%)}
    #__slide.show{opacity:1}
    #__slide .inner{width:960px;padding:0 40px}
    #__slide .kicker{font:700 14px/1 Inter,sans-serif;letter-spacing:.16em;text-transform:uppercase;color:#ffd68f;margin-bottom:18px}
    #__slide h1{font:600 52px/1.08 Fraunces,Georgia,serif;letter-spacing:-.02em;margin:0 0 22px}
    #__slide h1 em{color:#ffd68f;font-weight:500}
    #__slide p{font:400 21px/1.55 Inter,sans-serif;color:#d4d7f7;margin:0 0 14px}
    #__slide ul{margin:6px 0 0;padding:0;list-style:none;display:grid;gap:12px}
    #__slide li{font:400 20px/1.45 Inter,sans-serif;color:#e4e6ff;padding-left:30px;position:relative}
    #__slide li::before{content:"";position:absolute;left:4px;top:10px;width:10px;height:10px;border-radius:3px;background:#ffd68f}
    #__slide li b{color:#fff}
  `;
  function mount() {
    if (document.getElementById('__cap')) return;
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    const c = document.createElement('div'); c.id = '__cursor';
    c.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M4 2l15 10.5-6.6 1.2 3.9 7.3-2.7 1.4-3.9-7.4L4 19z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    c.style.left = (window.__cx || 640) + 'px'; c.style.top = (window.__cy || 360) + 'px';
    document.body.appendChild(c);
    const cap = document.createElement('div'); cap.id = '__cap'; document.body.appendChild(cap);
    const sl = document.createElement('div'); sl.id = '__slide'; document.body.appendChild(sl);
    addEventListener('mousemove', e => { window.__cx = e.clientX; window.__cy = e.clientY; c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', e => {
      c.classList.add('down');
      const r = document.createElement('div'); r.className = '__ripple'; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.body.appendChild(r); setTimeout(() => r.remove(), 600);
    }, true);
    addEventListener('mouseup', () => c.classList.remove('down'), true);
  }
  window.__cap = (step, text, sub) => {
    mount();
    const el = document.getElementById('__cap');
    if (!text) { el.classList.remove('show'); return; }
    el.innerHTML = (step ? `<span class="step">${step}</span>` : '') + `<span>${text}${sub ? `<span class="sub">${sub}</span>` : ''}</span>`;
    requestAnimationFrame(() => el.classList.add('show'));
  };
  window.__slide = (html) => {
    mount();
    const el = document.getElementById('__slide');
    const cur = document.getElementById('__cursor');
    if (!html) { el.classList.remove('show'); cur.style.visibility = 'visible'; return; }
    cur.style.visibility = 'hidden';
    el.innerHTML = `<div class="inner">${html}</div>`;
    requestAnimationFrame(() => el.classList.add('show'));
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();
"""

SAMPLE_MD = """# Customer interview notes

Interviewed **three design partners** about how they share drafts today.

## Key findings

- Email attachments create *version confusion*
- People want to see who can edit vs. view
- Import from existing files is a must-have

## Next steps

1. Pilot with the design team
2. Collect feedback in two weeks
"""

# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------

def pause(s: float) -> None:
    time.sleep(s)


def cap(page: Page, step: str, text: str, sub: str = "", hold: float = 0.0) -> None:
    page.evaluate("([a,b,c]) => window.__cap(a,b,c)", [step, text, sub])
    if hold:
        pause(hold)


def hide_cap(page: Page) -> None:
    page.evaluate("() => window.__cap('', '')")


def slide(page: Page, html: str, hold: float) -> None:
    hide_cap(page)
    page.evaluate("h => window.__slide(h)", html)
    pause(hold)
    page.evaluate("() => window.__slide('')")
    pause(0.6)


def move_click(page: Page, locator, *, steps: int = 22, after: float = 0.35) -> None:
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y, steps=steps)
    pause(0.18)
    page.mouse.click(x, y)
    pause(after)


def type_slow(page: Page, text: str, delay: int = 38) -> None:
    page.keyboard.type(text, delay=delay)


def press(page: Page, key: str, times: int = 1) -> None:
    for _ in range(times):
        page.keyboard.press(key)
        pause(0.08)


def wait_saved(page: Page) -> None:
    page.get_by_text("All changes saved").wait_for(timeout=10000)


def sign_in_as(page: Page, name: str, step: str, caption: str) -> None:
    page.goto(f"{BASE}/login")
    page.get_by_text("Welcome back").wait_for()
    cap(page, step, caption, "", 2.2)
    move_click(page, page.locator("button.demo-account", has_text=name), after=0.2)
    page.wait_for_url(lambda url: "/login" not in url)
    if not page.url.rstrip("/").endswith(str(PORT)):  # login may return to the last document
        page.goto(f"{BASE}/")
    page.locator(".doc-section h2").first.wait_for()
    pause(0.4)


def sign_out(page: Page) -> None:
    move_click(page, page.locator('button[aria-label="Sign out"]'), after=0.4)


def start_server(db_path: Path) -> subprocess.Popen:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path.as_posix()}", "SECRET_KEY": "walkthrough"}
    py = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    proc = subprocess.Popen(
        [str(py if py.exists() else sys.executable), "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{BASE}/api/health", timeout=1)
            return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("Server did not start")


# --------------------------------------------------------------------------------------
# The walkthrough
# --------------------------------------------------------------------------------------

def walkthrough(page: Page, sample_md: Path, sample_docx: Path, api) -> None:
    page.goto(f"{BASE}/login")
    page.get_by_text("Welcome back").wait_for()

    slide(page, """
      <div class="kicker">Full Stack Product Engineer · Assignment walkthrough</div>
      <h1>Inkwell: write together, <em>beautifully.</em></h1>
      <p>A lightweight collaborative document editor: rich-text editing, file import, sharing with roles, and persistence.</p>
      <p style="color:#aeb3ec;font-size:18px">FastAPI · SQLAlchemy · SQLite &nbsp;|&nbsp; React · TypeScript · Tiptap &nbsp;|&nbsp; deployed on Render</p>
    """, 9)

    # 1. Sign in -------------------------------------------------------------------
    cap(page, "1 / 8", "Simple demo auth: three seeded users share one demo password.",
        "Real auth was a deliberate scope cut. Distinct identities are what the sharing model needs.", 5.5)
    move_click(page, page.locator("button.demo-account", has_text="Alice Chen"), after=0.2)
    page.wait_for_url(f"{BASE}/")
    page.locator(".doc-card").first.wait_for()

    # 2. Home ------------------------------------------------------------------------
    cap(page, "2 / 8", "Home separates My documents from Shared with me.",
        "Badges show the access level at a glance: Private, Shared · N, Can edit, View only.", 5.5)
    page.mouse.move(640, 470, steps=25)
    pause(1.2)

    # 3. Create & edit ----------------------------------------------------------------
    cap(page, "3 / 8", "Create a document, rename it, and write with rich-text formatting.")
    move_click(page, page.locator("button.action-tile", has_text="Blank document"), after=0.2)
    page.locator(".title-input").wait_for()
    pause(0.6)
    type_slow(page, "Q3 Launch Plan", 55)
    press(page, "Enter")
    pause(0.3)
    move_click(page, page.locator(".ProseMirror"), after=0.3)
    cap(page, "3 / 8", "Headings, bold, italic, underline and lists, from the toolbar, shortcuts or markdown.",
        "Autosave runs 0.8 s after you stop typing. Watch the save status in the header.")
    type_slow(page, "# Launch goals")
    press(page, "Enter")
    type_slow(page, "Ship the editor to ")
    type_slow(page, "**three pilot teams**")
    type_slow(page, " by ")
    page.keyboard.press("Control+i"); type_slow(page, "end of quarter"); page.keyboard.press("Control+i")
    type_slow(page, ", and ")
    page.keyboard.press("Control+u"); type_slow(page, "measure weekly usage"); page.keyboard.press("Control+u")
    type_slow(page, ".")
    press(page, "Enter")
    type_slow(page, "## Milestones")
    press(page, "Enter")
    type_slow(page, "- Sharing with editor and viewer roles")
    press(page, "Enter")
    type_slow(page, "File import for .txt, .md and .docx")
    press(page, "Enter", 2)
    type_slow(page, "1. Internal dogfood")
    press(page, "Enter")
    type_slow(page, "Pilot rollout")
    wait_saved(page)
    pause(1.2)

    cap(page, "3 / 8", "Reload: the content and its formatting come back exactly as saved.",
        "Stored as sanitized HTML. The server strips anything the toolbar can't produce, which blocks stored XSS.")
    pause(1.5)
    page.reload()
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "3 / 8", "Reload: the content and its formatting come back exactly as saved.",
        "Stored as sanitized HTML. The server strips anything the toolbar can't produce, which blocks stored XSS.")
    pause(4.5)
    doc_url = page.url

    # 4. Import -----------------------------------------------------------------------
    move_click(page, page.locator("a.brand"), after=0.3)
    page.locator(".doc-card").first.wait_for()
    cap(page, "4 / 8", "File upload: import a .txt, .md or .docx file as a new editable document.",
        "Supported types and the 2 MB limit are shown in the UI. Invalid files get a clear error.")
    page.mouse.move(*_center(page.locator("button.action-tile", has_text="Import a file")), steps=22)
    pause(2.2)
    page.locator('input[type="file"]').set_input_files(str(sample_md))
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "4 / 8", "Headings, emphasis and both list types survive the import.",
        "Markdown is converted with python-markdown and .docx with mammoth, then sanitized like every other save.")
    page.mouse.move(700, 420, steps=20)
    pause(4.5)

    move_click(page, page.locator("a.brand"), after=0.3)
    page.locator(".doc-card").first.wait_for()
    cap(page, "4 / 8", "Word documents work too: here's a .docx import.")
    page.mouse.move(*_center(page.locator("button.action-tile", has_text="Import a file")), steps=22)
    pause(1.5)
    page.locator('input[type="file"]').set_input_files(str(sample_docx))
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "4 / 8", "Word headings map to editor headings. The footer notes which file it was imported from.",
        "Images, tables and fonts aren't imported. That limit is documented in the README.")
    page.mouse.move(640, 690, steps=20)
    pause(5)

    # 5. Share --------------------------------------------------------------------------
    page.goto(doc_url)
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "5 / 8", "Sharing: the owner grants access by email, as an editor or a viewer.")
    move_click(page, page.locator("header .btn.primary"), after=0.5)
    email = page.locator('input[placeholder="Add people by email"]')
    email.wait_for()
    type_slow(page, "bob@ajaia.test", 45)
    move_click(page, page.locator(".share-form .btn.primary"), after=0.8)
    move_click(page, email, after=0.2)
    type_slow(page, "carol@ajaia.test", 45)
    page.locator('select[aria-label="Access level"]').select_option("viewer")
    pause(0.6)
    move_click(page, page.locator(".share-form .btn.primary"), after=0.6)
    cap(page, "5 / 8", "Roles can be changed or revoked here. Only the owner can share or delete.",
        "Every permission check goes through one function on the server. Users without access get a 404, so IDs don't leak.")
    pause(4.5)
    move_click(page, page.get_by_role("button", name="Done"), after=0.4)

    # 6. Editor view (Bob) ----------------------------------------------------------------
    sign_out(page)
    sign_in_as(page, "Bob Rivera", "6 / 8", "Now we sign in as Bob, who was given edit access.")
    cap(page, "6 / 8", "The document shows up under Shared with me, with a Can edit badge and its owner.", "", 0)
    page.mouse.move(*_center(page.locator(".doc-section").nth(1).locator(".doc-card").first), steps=25)
    pause(4.5)
    move_click(page, page.locator(".doc-section").nth(1).locator(".doc-card", has_text="Q3 Launch Plan"), after=0.3)
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "6 / 8", "Editors can change the content. The footer records who edited it last.")
    page.locator(".ProseMirror li").last.click()
    page.keyboard.press("End")
    type_slow(page, " (week 6)")
    wait_saved(page)
    pause(2.5)

    # 7. Conflict-safe saving --------------------------------------------------------------
    cap(page, "7 / 8", "What if two people edit at the same moment?",
        "Every save includes the version it was based on. The server rejects stale saves (HTTP 409) instead of overwriting.")
    pause(4.5)
    doc_id = int(doc_url.rstrip("/").split("/")[-1])
    current = api.get(f"/api/documents/{doc_id}").json()
    api.patch(f"/api/documents/{doc_id}", data={
        "content": current["content"] + "<p><strong>Alice:</strong> launch date confirmed for May 12.</p>",
        "base_version": current["version"],
    })
    page.locator(".ProseMirror p").first.click()
    page.keyboard.press("End")
    type_slow(page, " Owner: Bob.")
    page.get_by_text("saved a newer version").wait_for(timeout=10000)
    cap(page, "7 / 8", "Alice saved first, so Bob's save was refused. He chooses what happens next, and nothing is lost silently.")
    pause(5.5)
    move_click(page, page.get_by_role("button", name="Load their version"), after=0.4)
    cap(page, "7 / 8", "Alice's change is now loaded. Idle editors also pick up collaborators' saves every 8 seconds.")
    pause(4.5)

    # 8. Viewer (Carol) -------------------------------------------------------------------
    sign_out(page)
    sign_in_as(page, "Carol Okafor", "8 / 8", "Finally, Carol, who only has view access.")
    move_click(page, page.locator(".doc-card", has_text="Q3 Launch Plan"), after=0.3)
    page.locator(".ProseMirror h1").wait_for()
    cap(page, "8 / 8", "Read-only: no toolbar, a clear banner, and the editor won't accept input.",
        "Enforced on the server too: a viewer's save attempt returns 403.")
    page.evaluate("() => window.scrollTo(0, 0)")
    move_click(page, page.locator(".ProseMirror p").first, after=0.2)
    pause(5)

    # Summary slides ------------------------------------------------------------------------
    slide(page, """
      <div class="kicker">What works end to end</div>
      <h1>A coherent core loop</h1>
      <ul>
        <li><b>Documents:</b> create, rename, rich-text edit, autosave, reopen, delete</li>
        <li><b>File upload:</b> .txt / .md / .docx become new editable docs</li>
        <li><b>Sharing:</b> owner, editor and viewer roles; grant, change, revoke</li>
        <li><b>Persistence:</b> SQLite via SQLAlchemy; formatting preserved</li>
        <li><b>Quality:</b> 15 API tests, validation and errors, Render deploy, Export to PDF</li>
      </ul>""", 12)
    slide(page, """
      <div class="kicker">Intentionally deprioritized</div>
      <h1>Depth over breadth</h1>
      <ul>
        <li><b>Real-time co-editing</b> (WebSockets + CRDT). Conflict-safe saves protect the data at a fraction of the cost</li>
        <li><b>Real authentication.</b> Seeded users are enough to demonstrate sharing</li>
        <li><b>Comments, version history,</b> images and tables in documents</li>
        <li><b>Durable hosted data.</b> The free Render disk resets on redeploy (documented)</li>
      </ul>""", 14)
    slide(page, """
      <div class="kicker">Key implementation decisions</div>
      <h1>Small, deliberate choices</h1>
      <ul>
        <li><b>One deployable:</b> FastAPI serves both the API and the built React app. One URL, no CORS</li>
        <li><b>Centralized access control:</b> owner > editor > viewer, checked in one place; 404 for no access</li>
        <li><b>Optimistic concurrency:</b> a version on every save, a 409 on conflict, the user decides</li>
        <li><b>Sanitized HTML storage</b> with an allowlist matching the toolbar</li>
      </ul>""", 15)
    slide(page, """
      <div class="kicker">How AI supported the work</div>
      <h1>Faster, with my judgment in charge</h1>
      <ul>
        <li><b>Claude Code</b> for scaffolding, implementation, tests, docs, and browser-driven checks</li>
        <li><b>Caught in review:</b> opening a doc triggered a save; timestamps were off by a time zone; a click counted as an edit</li>
        <li><b>Verified</b> with API tests on the risky logic plus manual checks as each role</li>
        <li><b>This video</b> was recorded with an automated Playwright script (scripts/record_walkthrough.py)</li>
      </ul>""", 15)
    slide(page, """
      <div class="kicker">With another 2–4 hours</div>
      <h1>What I'd build next</h1>
      <ul>
        <li><b>Version history</b> with restore (the version column already provides the hook)</li>
        <li><b>Postgres + Alembic</b> so the live demo keeps its data</li>
        <li><b>Presence indicators</b> over WebSockets, then Yjs for true co-editing</li>
        <li><b>Playwright smoke test</b> of the share flow in CI</li>
      </ul>""", 12)
    slide(page, """
      <div class="kicker">Thanks for watching</div>
      <h1>Inkwell</h1>
      <p>Live demo: inkwell-vge7.onrender.com</p>
      <p>Code: github.com/RobinTheHooter/inkwell</p>
      <p style="color:#aeb3ec;font-size:18px">Demo accounts: alice@ / bob@ / carol@ajaia.test · password demo1234</p>
    """, 8)


def _center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT.parent / "walkthrough"))
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="inkwell-rec-"))
    sample_md = work / "customer-interview-notes.md"
    sample_md.write_text(SAMPLE_MD, encoding="utf-8")
    sys.path.insert(0, str(BACKEND / "tests"))
    from test_import import make_docx  # builds a minimal valid .docx
    sample_docx = work / "Quarterly_Review.docx"
    sample_docx.write_bytes(make_docx([
        ("Quarterly review", "Heading1"), ("Revenue grew 12% quarter over quarter.", None),
        ("Highlights", "Heading2"), ("Two enterprise pilots signed.", None), ("Hiring plan approved.", None),
    ]))
    server = start_server(work / "walkthrough.db")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=not args.headed)
            # Out-of-band API client acting as Alice (for the concurrent-edit demo).
            api = p.request.new_context(base_url=BASE)
            token = api.post("/api/auth/login", data={"email": "alice@ajaia.test", "password": "demo1234"}).json()["token"]
            api.dispose()
            api = p.request.new_context(base_url=BASE, extra_http_headers={"Authorization": f"Bearer {token}"})

            ctx = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(work / "video"),
                record_video_size={"width": 1280, "height": 720},
            )
            ctx.add_init_script(OVERLAY_JS)
            page = ctx.new_page()
            page.set_default_timeout(15000)
            started = time.time()
            walkthrough(page, sample_md, sample_docx, api)
            duration = time.time() - started
            video_path = Path(page.video.path())
            ctx.close()
            browser.close()
            api.dispose()
    finally:
        server.terminate()

    webm = out / "inkwell-walkthrough.webm"
    shutil.move(str(video_path), webm)
    mp4 = out / "inkwell-walkthrough.mp4"
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-ss", "0.6", "-i", str(webm), "-c:v", "libx264", "-preset", "slow",
             "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
            check=True,
        )
        print(f"MP4: {mp4}")
    except Exception as exc:  # ffmpeg missing: keep the webm
        print(f"Could not convert to MP4 ({exc}); WebM kept")
    print(f"WebM: {webm}\nScripted duration: {duration:.0f}s")


if __name__ == "__main__":
    main()

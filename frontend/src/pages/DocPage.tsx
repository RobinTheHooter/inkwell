import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { api, ApiError, timeAgo, type Doc } from "../api";
import TopBar from "../components/TopBar";
import Toolbar from "../components/Toolbar";
import ShareDialog from "../components/ShareDialog";
import Avatar from "../components/Avatar";
import { CloudAlert, CloudCheck, Download, Eye, Loader2, PenLine, Share2, Users } from "lucide-react";

export default function DocPage() {
  const id = Number(useParams().id);
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDoc(null);
    setError(null);
    if (!Number.isInteger(id)) return setError("Document not found");
    api.getDoc(id).then(setDoc).catch((e) => setError(e.message));
  }, [id]);

  if (error)
    return (
      <>
        <TopBar />
        <div className="center-screen stack">
          <p className="error">{error}</p>
          <Link to="/" className="btn">Back to documents</Link>
        </div>
      </>
    );
  if (!doc)
    return (
      <>
        <TopBar />
        <div className="center-screen muted">Opening document…</div>
      </>
    );
  return <DocEditor key={doc.id} initial={doc} />;
}

type SaveStatus = "saved" | "unsaved" | "saving" | "error" | "conflict";
type Pending = { title?: string; content?: string };

const AUTOSAVE_MS = 800;
const POLL_MS = 8000;

function DocEditor({ initial }: { initial: Doc }) {
  const navigate = useNavigate();
  const location = useLocation();
  // Document metadata. Content lives in the editor itself, not in React state.
  const [meta, setMeta] = useState<Doc>(initial);
  const [title, setTitle] = useState(initial.title);
  const [status, setStatus] = useState<SaveStatus>("saved");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [conflict, setConflict] = useState<Doc | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sharing, setSharing] = useState(false);
  const [words, setWords] = useState(0);

  const version = useRef(initial.version);
  const pending = useRef<Pending>({});
  const inflight = useRef(false);
  const blocked = useRef(false); // true while a conflict is unresolved
  const timer = useRef<number | undefined>(undefined);
  const lastHtml = useRef(initial.content);

  const canEdit = meta.access !== "viewer";

  const editor = useEditor({
    extensions: [StarterKit.configure({
        link: { openOnClick: false, autolink: true },
        // The trailing-node plugin appends an empty paragraph on first interaction, which
        // would register as an edit (an unwanted save, or a 403 for viewers).
        trailingNode: false,
      })],
    content: initial.content,
    editable: initial.access !== "viewer",
    editorProps: { attributes: { class: "prose", spellcheck: "true" } },
    onCreate: ({ editor }) => {
      lastHtml.current = editor.getHTML();
      setWords(countWords(editor.getText()));
    },
    onUpdate: ({ editor }) => {
      const html = editor.getHTML();
      if (html === lastHtml.current) return; // selection-only / no-op transactions
      lastHtml.current = html;
      setWords(countWords(editor.getText()));
      queue({ content: html });
    },
  });

  /** Replace editor content from the server without triggering a save. */
  function applyRemote(content: string) {
    editor?.commands.setContent(content, { emitUpdate: false });
    if (editor) {
      lastHtml.current = editor.getHTML();
      setWords(countWords(editor.getText()));
    }
  }

  // ---------- save engine: debounce, one request at a time, merge pending edits ----------

  const flush = useCallback(async () => {
    window.clearTimeout(timer.current);
    if (inflight.current || blocked.current) return;
    const fields = pending.current;
    if (Object.keys(fields).length === 0) return;
    pending.current = {};
    inflight.current = true;
    let retrying = false;
    setStatus("saving");
    try {
      const saved = await api.updateDoc(initial.id, { ...fields, base_version: version.current });
      version.current = saved.version;
      setMeta(saved);
      setSaveError(null);
      setStatus(Object.keys(pending.current).length ? "unsaved" : "saved");
    } catch (e) {
      pending.current = { ...fields, ...pending.current }; // keep unsaved work; newer edits win
      const err = e as ApiError;
      if (err.status === 409 && err.data?.document) {
        blocked.current = true;
        setConflict(err.data.document);
        setStatus("conflict");
      } else if (err.status === 403 || err.status === 404) {
        blocked.current = true;
        setSaveError(err.message);
        setStatus("error");
      } else {
        setSaveError(err.message);
        setStatus("error");
        retrying = true;
        timer.current = window.setTimeout(flush, 5000); // transient failure: retry
      }
    } finally {
      inflight.current = false;
      // Edits typed while the request was in flight get their own save.
      if (!blocked.current && !retrying && Object.keys(pending.current).length) {
        timer.current = window.setTimeout(flush, AUTOSAVE_MS);
      }
    }
  }, [initial.id]);

  const queue = useCallback(
    (fields: Pending) => {
      Object.assign(pending.current, fields);
      if (!blocked.current) setStatus("unsaved");
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(flush, AUTOSAVE_MS);
    },
    [flush]
  );

  // Ctrl/Cmd+S saves immediately; warn before leaving with unsaved changes.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        flush();
      }
    };
    const onUnload = (e: BeforeUnloadEvent) => {
      if (Object.keys(pending.current).length || inflight.current) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", onUnload);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("beforeunload", onUnload);
      window.clearTimeout(timer.current);
    };
  }, [flush]);

  // Save outstanding edits when navigating away inside the app.
  useEffect(() => () => void flush(), [flush]);

  useEffect(() => {
    // emitUpdate=false: toggling editability must not look like a content change (would trigger a save)
    if (editor && editor.isEditable !== canEdit) editor.setEditable(canEdit, false);
  }, [editor, canEdit]);

  // ---------- lightweight sync: pick up collaborators' saves while idle ----------
  useEffect(() => {
    const tick = async () => {
      if (document.hidden || inflight.current || blocked.current || Object.keys(pending.current).length) return;
      try {
        const latest = await api.getDoc(initial.id);
        if (latest.version > version.current && !Object.keys(pending.current).length && !inflight.current) {
          version.current = latest.version;
          applyRemote(latest.content);
          setTitle(latest.title);
          if (latest.updated_by) setNotice(`${latest.updated_by.name} made changes · updated ${timeAgo(latest.updated_at)}`);
        }
        setMeta(latest);
      } catch (e) {
        if ((e as ApiError).status === 404) {
          blocked.current = true;
          setSaveError("You no longer have access to this document.");
          setStatus("error");
          editor?.setEditable(false, false);
        }
      }
    };
    const handle = window.setInterval(tick, POLL_MS);
    return () => window.clearInterval(handle);
  }, [editor, initial.id]);

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(null), 4000);
    return () => window.clearTimeout(t);
  }, [notice]);

  // ---------- conflict resolution ----------
  function loadTheirs() {
    if (!conflict) return;
    version.current = conflict.version;
    pending.current = {};
    applyRemote(conflict.content);
    setTitle(conflict.title);
    setMeta(conflict);
    blocked.current = false;
    setConflict(null);
    setStatus("saved");
  }

  function keepMine() {
    if (!conflict || !editor) return;
    version.current = conflict.version;
    pending.current = { content: editor.getHTML(), title: title.trim() || undefined };
    blocked.current = false;
    setConflict(null);
    flush();
  }

  // ---------- title ----------
  function onTitleChange(value: string) {
    setTitle(value);
    if (value.trim()) queue({ title: value });
  }
  function onTitleBlur() {
    if (!title.trim()) {
      setTitle("Untitled document");
      queue({ title: "Untitled document" });
    }
  }

  const statusText: Record<SaveStatus, string> = {
    saved: "All changes saved",
    unsaved: "Unsaved changes…",
    saving: "Saving…",
    error: saveError ?? "Couldn't save",
    conflict: "Not saved: conflicting edit",
  };

  return (
    <div className="doc-page">
      <TopBar>
        <div className="doc-header">
          <input
            className="title-input"
            value={title}
            onChange={(e) => onTitleChange(e.target.value)}
            onBlur={onTitleBlur}
            onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
            onFocus={(e) => e.target.select()}
            readOnly={!canEdit}
            maxLength={200}
            aria-label="Document title"
            autoFocus={Boolean((location.state as { focusTitle?: boolean } | null)?.focusTitle)}
          />
          <span className={`save-status status-${status}`} role="status">
            {status === "saved" ? <CloudCheck size={15} /> : status === "saving" || status === "unsaved" ? <Loader2 size={15} className={status === "saving" ? "spin" : ""} /> : <CloudAlert size={15} />}
            <span>{statusText[status]}</span>
          </span>
        </div>
        <div className="doc-header-actions">
          {meta.access !== "owner" && (
            <span className={`badge badge-${meta.access}`} title={`Owned by ${meta.owner.name}`}>
              {meta.access === "editor" ? <><PenLine size={12} /> Can edit</> : <><Eye size={12} /> View only</>}
            </span>
          )}
          <span className="avatars hide-sm">
            <Avatar user={meta.owner} size={30} />
            {meta.shares.slice(0, 3).map((s) => (
              <Avatar key={s.user.id} user={s.user} size={30} />
            ))}
          </span>
          <button className="icon-btn hide-sm" onClick={() => window.print()} title="Export as PDF" aria-label="Export as PDF">
            <Download size={18} />
          </button>
          <button className="btn primary" onClick={() => setSharing(true)}>
            {meta.access === "owner" ? <><Share2 size={15} /> Share</> : <><Users size={15} /> People</>}
          </button>
        </div>
      </TopBar>

      {canEdit && editor && <Toolbar editor={editor} />}

      {conflict && (
        <div className="banner banner-warn" role="alert">
          <span>
            <strong>{conflict.updated_by?.name ?? "Someone"}</strong> saved a newer version while you were editing.
            Your latest changes have not been saved.
          </span>
          <span className="banner-actions">
            <button className="btn small" onClick={loadTheirs}>Load their version</button>
            <button className="btn small danger" onClick={keepMine}>Overwrite with mine</button>
          </span>
        </div>
      )}
      {!canEdit && (
        <div className="banner">
          You have view-only access. Ask {meta.owner.name} for edit access.
        </div>
      )}
      {notice && <div className="toast">{notice}</div>}

      <main className="page-wrap" onClick={() => canEdit && editor && !editor.isFocused && editor.commands.focus("end")}>
        <article className="page" onClick={(e) => e.stopPropagation()}>
          <h1 className="print-title">{title}</h1>
          <EditorContent editor={editor} />
        </article>
      </main>

      <footer className="doc-footer">
        <span>{words} {words === 1 ? "word" : "words"}</span>
        <span>
          Owner: {meta.owner.name}
          {meta.updated_by && ` · Last edited by ${meta.updated_by.name} ${timeAgo(meta.updated_at)}`}
          {meta.source_filename && ` · Imported from ${meta.source_filename}`}
        </span>
      </footer>

      {sharing && (
        <ShareDialog
          doc={meta}
          onClose={() => setSharing(false)}
          onChange={(shares) => setMeta((m) => ({ ...m, shares, share_count: shares.length }))}
        />
      )}
      {status === "error" && blocked.current && (
        <div className="banner banner-warn bottom">
          {saveError} <button className="btn small" onClick={() => navigate("/")}>Back to documents</button>
        </div>
      )}
    </div>
  );
}

function countWords(text: string) {
  const t = text.trim();
  return t ? t.split(/\s+/).length : 0;
}

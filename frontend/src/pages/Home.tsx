import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, FilePlus2, FileUp, Lock, PenLine, Trash2, Users } from "lucide-react";
import { api, timeAgo, type DocSummary } from "../api";
import { useAuth } from "../auth";
import TopBar from "../components/TopBar";
import Avatar from "../components/Avatar";

const ACCEPT = ".txt,.md,.markdown,.docx";

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

export default function HomePage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [docs, setDocs] = useState<{ owned: DocSummary[]; shared: DocSummary[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  function load() {
    api.listDocs().then(setDocs).catch((e) => setError(e.message));
  }
  useEffect(load, []);

  async function newDoc() {
    setBusy("Creating document…");
    try {
      const doc = await api.createDoc();
      navigate(`/d/${doc.id}`, { state: { focusTitle: true } });
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-selecting the same file
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setError("Files must be 2 MB or smaller");
      return;
    }
    setBusy(`Importing ${file.name}…`);
    setError(null);
    try {
      const doc = await api.importDoc(file);
      navigate(`/d/${doc.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(null);
    }
  }

  async function remove(doc: DocSummary) {
    if (!confirm(`Delete "${doc.title}"? This can't be undone and removes access for everyone it's shared with.`)) return;
    try {
      await api.deleteDoc(doc.id);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="home-shell">
      <TopBar />
      <main className="home">
        <section className="home-hero">
          <div>
            <p className="eyebrow">{greeting()}</p>
            <h1>{user?.name.split(" ")[0]}, what are we writing today?</h1>
          </div>
          <div className="actions">
            <button className="action-tile primary-tile" onClick={newDoc} disabled={!!busy}>
              <span className="tile-icon"><FilePlus2 size={22} /></span>
              <span className="tile-text">
                <strong>Blank document</strong>
                <span>Start from a clean page</span>
              </span>
            </button>
            <button className="action-tile" onClick={() => fileInput.current?.click()} disabled={!!busy}>
              <span className="tile-icon"><FileUp size={22} /></span>
              <span className="tile-text">
                <strong>Import a file</strong>
                <span>.txt, .md or .docx · up to 2 MB</span>
              </span>
            </button>
            <input ref={fileInput} type="file" accept={ACCEPT} hidden onChange={onFile} />
          </div>
        </section>

        {busy && <div className="notice">{busy}</div>}
        {error && (
          <div className="error" role="alert">
            {error} <button className="link" onClick={() => setError(null)}>Dismiss</button>
          </div>
        )}

        {!docs ? (
          !error && <div className="card-grid">{[0, 1, 2].map((i) => <div key={i} className="doc-card skeleton" />)}</div>
        ) : (
          <>
            <DocGrid
              title="My documents"
              empty="You haven't created any documents yet. Start a blank one or import a file."
              docs={docs.owned}
              onDelete={remove}
            />
            <DocGrid title="Shared with me" empty="Nothing has been shared with you yet." docs={docs.shared} />
          </>
        )}
      </main>
    </div>
  );
}

function AccessBadge({ doc }: { doc: DocSummary }) {
  if (doc.access === "owner")
    return doc.share_count ? (
      <span className="badge badge-shared"><Users size={12} /> Shared · {doc.share_count}</span>
    ) : (
      <span className="badge badge-owner"><Lock size={12} /> Private</span>
    );
  return doc.access === "editor" ? (
    <span className="badge badge-editor"><PenLine size={12} /> Can edit</span>
  ) : (
    <span className="badge badge-viewer"><Eye size={12} /> View only</span>
  );
}

function DocGrid({
  title,
  docs,
  empty,
  onDelete,
}: {
  title: string;
  docs: DocSummary[];
  empty: string;
  onDelete?: (d: DocSummary) => void;
}) {
  return (
    <section className="doc-section">
      <h2>
        {title} <span className="count">{docs.length}</span>
      </h2>
      {docs.length === 0 ? (
        <p className="empty">{empty}</p>
      ) : (
        <div className="card-grid">
          {docs.map((d) => (
            <Link key={d.id} to={`/d/${d.id}`} className="doc-card">
              <div className="card-paper">
                <div className="paper-title">{d.title}</div>
                <p className="paper-text">{d.excerpt || "Empty document"}</p>
              </div>
              <div className="card-meta">
                <div className="card-title" title={d.title}>{d.title}</div>
                <div className="card-row">
                  <AccessBadge doc={d} />
                  <span className="card-time">{timeAgo(d.updated_at)}</span>
                </div>
                <div className="card-row">
                  <span className="card-owner">
                    <Avatar user={d.owner} size={20} />
                    {d.access === "owner" ? "You" : d.owner.name}
                  </span>
                  {onDelete && (
                    <button
                      className="icon-btn danger small"
                      title="Delete document"
                      aria-label={`Delete ${d.title}`}
                      onClick={(e) => {
                        e.preventDefault();
                        onDelete(d);
                      }}
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

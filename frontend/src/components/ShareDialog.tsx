import { useEffect, useState, type FormEvent } from "react";
import { api, type Doc, type Share, type ShareRole, type User } from "../api";
import Avatar from "./Avatar";
import { X } from "lucide-react";

interface Props {
  doc: Doc;
  onClose: () => void;
  onChange: (shares: Share[]) => void;
}

export default function ShareDialog({ doc, onClose, onChange }: Props) {
  const isOwner = doc.access === "owner";
  const [directory, setDirectory] = useState<User[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<ShareRole>("editor");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (isOwner) api.users().then(setDirectory).catch(() => {});
  }, [isOwner]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const sharedIds = new Set(doc.shares.map((s) => s.user.id));
  const suggestions = directory.filter((u) => !sharedIds.has(u.id) && u.id !== doc.owner.id);

  async function run(action: () => Promise<Share[]>) {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!email.trim()) return setError("Enter an email address");
    if (await run(() => api.share(doc.id, email.trim(), role))) setEmail("");
  }

  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="share-title" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2 id="share-title">Share “{doc.title}”</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>

        {isOwner ? (
          <form className="share-form" onSubmit={onSubmit}>
            <input
              list="share-directory"
              type="email"
              placeholder="Add people by email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoFocus
            />
            <datalist id="share-directory">
              {suggestions.map((u) => (
                <option key={u.id} value={u.email}>{u.name}</option>
              ))}
            </datalist>
            <select value={role} onChange={(e) => setRole(e.target.value as ShareRole)} aria-label="Access level">
              <option value="editor">Can edit</option>
              <option value="viewer">Can view</option>
            </select>
            <button className="btn primary" disabled={busy}>Share</button>
          </form>
        ) : (
          <p className="muted small">Only the owner can change who has access.</p>
        )}
        {isOwner && suggestions.length > 0 && (
          <p className="muted small">
            Demo users: {suggestions.map((u, i) => (
              <span key={u.id}>
                {i > 0 && ", "}
                <button type="button" className="link" onClick={() => setEmail(u.email)}>{u.email}</button>
              </span>
            ))}
          </p>
        )}
        {error && <div className="error" role="alert">{error}</div>}

        <h3 className="people-heading">People with access</h3>
        <ul className="people">
          <li>
            <Avatar user={doc.owner} />
            <div className="person">
              <strong>{doc.owner.name}</strong>
              <span className="muted small">{doc.owner.email}</span>
            </div>
            <span className="muted">Owner</span>
          </li>
          {doc.shares.map((s) => (
            <li key={s.user.id}>
              <Avatar user={s.user} />
              <div className="person">
                <strong>{s.user.name}</strong>
                <span className="muted small">{s.user.email}</span>
              </div>
              {isOwner ? (
                <span className="person-actions">
                  <select
                    value={s.role}
                    disabled={busy}
                    aria-label={`Access for ${s.user.name}`}
                    onChange={(e) => run(() => api.share(doc.id, s.user.email, e.target.value as ShareRole))}
                  >
                    <option value="editor">Can edit</option>
                    <option value="viewer">Can view</option>
                  </select>
                  <button className="btn ghost small danger" disabled={busy} onClick={() => run(() => api.unshare(doc.id, s.user.id))}>
                    Remove
                  </button>
                </span>
              ) : (
                <span className="muted">{s.role === "editor" ? "Can edit" : "Can view"}</span>
              )}
            </li>
          ))}
        </ul>
        <div className="modal-foot">
          <button className="btn" onClick={onClose}>Done</button>
        </div>
      </div>
    </div>
  );
}

import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, FileUp, PenLine, ShieldCheck, Users } from "lucide-react";
import { useAuth } from "../auth";
import Logo from "../components/Logo";

const DEMO_ACCOUNTS = [
  { email: "alice@ajaia.test", name: "Alice Chen", initials: "AC", color: "#4f46e5", note: "Owner of the welcome doc" },
  { email: "bob@ajaia.test", name: "Bob Rivera", initials: "BR", color: "#0891b2", note: "Can edit the welcome doc" },
  { email: "carol@ajaia.test", name: "Carol Okafor", initials: "CO", color: "#c2410c", note: "Can view the welcome doc" },
];
const DEMO_PASSWORD = "demo1234";

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? "/";
  if (user) return <Navigate to={from} replace />;

  async function signIn(e: string, p: string) {
    setBusy(true);
    setError(null);
    try {
      await login(e, p);
      navigate(from, { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter your email and password");
      return;
    }
    signIn(email, password);
  }

  return (
    <div className="login">
      <aside className="login-hero">
        <Logo light size={34} />
        <div className="hero-copy">
          <h1>
            Write together,
            <br />
            <em>beautifully.</em>
          </h1>
          <p>A calm, focused space for your team's documents: draft, import, and share in seconds.</p>
          <ul className="hero-features">
            <li><PenLine size={18} /> Rich text that saves as you type</li>
            <li><Users size={18} /> Share with editors or viewers</li>
            <li><FileUp size={18} /> Import .txt, .md and .docx files</li>
            <li><ShieldCheck size={18} /> Conflict-safe saving, so nobody's edits get lost</li>
          </ul>
        </div>

        <div className="hero-mock" aria-hidden="true">
          <div className="mock-head">
            <span className="mock-title">Q3 Product Brief</span>
            <span className="mock-avatars">
              {DEMO_ACCOUNTS.map((a) => (
                <span key={a.email} style={{ background: a.color }}>{a.initials}</span>
              ))}
            </span>
          </div>
          <div className="mock-line w60 strong" />
          <div className="mock-line w90" />
          <div className="mock-line w80" />
          <div className="mock-line w40" />
          <div className="mock-cursor"><span>Bob</span></div>
        </div>
      </aside>

      <main className="login-panel">
        <div className="login-box">
          <h2>Welcome back</h2>
          <p className="muted">Sign in to continue to your documents.</p>

          <form onSubmit={onSubmit} className="stack">
            <label>
              Email
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" placeholder="you@company.com" />
            </label>
            <label>
              Password
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="••••••••" />
            </label>
            {error && <div className="error" role="alert">{error}</div>}
            <button className="btn primary lg" disabled={busy}>
              {busy ? "Signing in…" : <>Sign in <ArrowRight size={16} /></>}
            </button>
          </form>

          <div className="divider"><span>or jump in with a demo account</span></div>
          <div className="demo-grid">
            {DEMO_ACCOUNTS.map((a) => (
              <button key={a.email} className="demo-account" disabled={busy} onClick={() => signIn(a.email, DEMO_PASSWORD)}>
                <span className="avatar" style={{ background: a.color, width: 36, height: 36, fontSize: 13 }}>{a.initials}</span>
                <span className="demo-text">
                  <strong>{a.name}</strong>
                  <span>{a.note}</span>
                </span>
                <ArrowRight size={16} className="demo-arrow" />
              </button>
            ))}
          </div>
          <p className="muted small center">Demo password for every account: <code>{DEMO_PASSWORD}</code></p>
        </div>
      </main>
    </div>
  );
}

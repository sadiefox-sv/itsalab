import { useState } from "react";
import GlassPanel from "./GlassPanel.jsx";

export default function LoginScreen({ onLogin }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!password || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await onLogin(password);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
      }}
    >
      <div style={{ width: "100%", maxWidth: 380 }}>
        <div style={{ textAlign: "center", marginBottom: 20 }}>
          <span
            style={{
              fontFamily: "var(--font-display)",
              fontWeight: 300,
              fontSize: 32,
              textShadow: "0 2px 10px rgba(0,0,0,0.4)",
            }}
          >
            budget<span style={{ color: "var(--aero-blue-bright)" }}>brain</span>
          </span>
        </div>

        <GlassPanel title="Sign in">
          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <p className="text-muted" style={{ fontSize: 12, margin: "0 0 4px" }}>
              Use your Actual Budget password.
            </p>
            <input
              className="aero-input"
              type="password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoFocus
            />
            {error && (
              <p style={{ color: "var(--overspend-red)", fontSize: 12, margin: 0 }}>
                {error}
              </p>
            )}
            <button className="aero-btn" type="submit" disabled={submitting} style={{ marginTop: 4 }}>
              {submitting ? "Signing in…" : "Sign in"}
            </button>
          </form>
        </GlassPanel>
      </div>
    </div>
  );
}

export default function TopBar({ onRefresh, loading, onLogout }) {
  return (
    <header
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "18px 28px",
      }}
    >
      <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
        <span
          style={{
            fontFamily: "var(--font-display)",
            fontWeight: 300,
            fontSize: 26,
            letterSpacing: "0.01em",
            textShadow: "0 2px 8px rgba(0,0,0,0.4)",
          }}
        >
          budget<span style={{ color: "var(--aero-blue-bright)" }}>brain</span>
        </span>
        <span className="text-muted" style={{ fontSize: 12 }}>
          Fox_Fin
        </span>
      </div>
      <div style={{ display: "flex", gap: 10 }}>
        <button className="aero-btn" onClick={onRefresh} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
        <button
          onClick={onLogout}
          style={{
            background: "none",
            border: "1px solid var(--glass-border-soft)",
            borderRadius: 999,
            color: "var(--text-muted)",
            fontSize: 13,
            padding: "8px 16px",
            cursor: "pointer",
          }}
        >
          Sign out
        </button>
      </div>
    </header>
  );
}

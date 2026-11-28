import GlassPanel from "./GlassPanel.jsx";

function fmt(n) {
  return n.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

export default function SpendingChart({ categories }) {
  const top = categories.slice(0, 6);
  const max = Math.max(...top.map((c) => c.spent), 1);

  return (
    <GlassPanel title="Spending — last 30 days">
      {top.length === 0 ? (
        <p className="text-muted" style={{ fontSize: 13, margin: 0 }}>
          No expenses recorded in this window yet.
        </p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {top.map((c) => {
            const pct = Math.max((c.spent / max) * 100, 3);
            return (
              <div key={c.category}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: 13,
                    marginBottom: 4,
                  }}
                >
                  <span className="text-soft">{c.category}</span>
                  <span style={{ fontWeight: 500 }}>{fmt(c.spent)}</span>
                </div>
                <div
                  style={{
                    height: 10,
                    borderRadius: 999,
                    background: "rgba(6, 20, 40, 0.35)",
                    border: "1px solid var(--glass-border-soft)",
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      width: `${pct}%`,
                      height: "100%",
                      borderRadius: 999,
                      background:
                        "linear-gradient(to right, var(--aero-blue-dark), var(--aero-blue-bright))",
                      boxShadow: "inset 0 1px 0 rgba(255,255,255,0.4)",
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </GlassPanel>
  );
}

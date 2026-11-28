import GlassPanel from "./GlassPanel.jsx";

function fmt(n) {
  return n.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

function statusColor(balance) {
  if (balance < 0) return "var(--overspend-red)";
  if (balance < 20) return "var(--amber-warn)";
  return "var(--income-green)";
}

export default function BudgetStatus({ categories }) {
  return (
    <GlassPanel title="Budget vs Actual — this month">
      {categories.length === 0 ? (
        <p className="text-muted" style={{ fontSize: 13, margin: 0 }}>
          No category budgets set for this month yet. Set some in Actual to
          see them tracked here.
        </p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {categories.map((c) => (
            <div
              key={c.category}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                fontSize: 13,
              }}
            >
              <span className="text-soft">{c.category}</span>
              <span style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <span className="text-muted">budgeted {fmt(c.budgeted)}</span>
                <span style={{ fontWeight: 600, color: statusColor(c.balance) }}>
                  {c.balance < 0 ? "over by " : "left "}
                  {fmt(Math.abs(c.balance))}
                </span>
              </span>
            </div>
          ))}
        </div>
      )}
    </GlassPanel>
  );
}

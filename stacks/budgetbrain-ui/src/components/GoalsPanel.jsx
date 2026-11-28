import { useState } from "react";
import GlassPanel from "./GlassPanel.jsx";
import { api } from "../api.js";

function fmt(n) {
  return n.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

export default function GoalsPanel({ goals, onGoalsChanged }) {
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!name.trim() || !amount) return;
    setSubmitting(true);
    setError(null);
    try {
      await api.createGoal({ name: name.trim(), target_amount: parseFloat(amount) });
      setName("");
      setAmount("");
      setShowForm(false);
      onGoalsChanged();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <GlassPanel
      title="Goals"
      action={
        <button className="aero-btn" onClick={() => setShowForm((s) => !s)}>
          {showForm ? "Cancel" : "+ New goal"}
        </button>
      }
    >
      {showForm && (
        <form
          onSubmit={handleSubmit}
          style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}
        >
          <input
            className="aero-input"
            placeholder="What are you saving for?"
            value={name}
            onChange={(e) => setName(e.target.value)}
            style={{ flex: "1 1 180px" }}
          />
          <input
            className="aero-input"
            placeholder="Target $"
            type="number"
            min="0"
            step="0.01"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            style={{ width: 120 }}
          />
          <button className="aero-btn" type="submit" disabled={submitting}>
            {submitting ? "Saving…" : "Save"}
          </button>
          {error && (
            <p style={{ color: "var(--overspend-red)", fontSize: 12, width: "100%" }}>
              {error}
            </p>
          )}
        </form>
      )}

      {goals.length === 0 ? (
        <p className="text-muted" style={{ fontSize: 13, margin: 0 }}>
          No goals yet — add one to start tracking progress toward a purchase.
        </p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {goals.map((g) => {
            const pct = Math.min(
              100,
              g.target_amount > 0 ? (g.saved_amount / g.target_amount) * 100 : 0
            );
            return (
              <div key={g.id}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    fontSize: 13,
                    marginBottom: 4,
                  }}
                >
                  <span style={{ fontWeight: 500 }}>{g.name}</span>
                  <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <span className="text-muted">
                      {fmt(g.saved_amount)} / {fmt(g.target_amount)}
                    </span>
                    <button
                      onClick={async () => {
                        if (!confirm(`Delete goal "${g.name}"?`)) return;
                        await api.deleteGoal(g.id);
                        onGoalsChanged();
                      }}
                      style={{
                        background: "none",
                        border: "none",
                        color: "var(--text-muted)",
                        cursor: "pointer",
                        fontSize: 13,
                        padding: "2px 4px",
                        lineHeight: 1,
                      }}
                      title="Delete goal"
                    >
                      ✕
                    </button>
                  </span>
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
                        "linear-gradient(to right, #3a8f3f, var(--income-green))",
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

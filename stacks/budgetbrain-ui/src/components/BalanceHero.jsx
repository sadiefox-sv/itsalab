import GlassPanel from "./GlassPanel.jsx";

function fmt(n) {
  return n.toLocaleString(undefined, {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  });
}

export default function BalanceHero({ totalBalance, accounts }) {
  return (
    <GlassPanel title="Total Balance">
      <div
        style={{
          fontFamily: "var(--font-display)",
          fontWeight: 300,
          fontSize: 48,
          lineHeight: 1.1,
          textShadow: "0 2px 10px rgba(0,0,0,0.35)",
          marginBottom: 14,
        }}
      >
        {fmt(totalBalance)}
      </div>
      <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
        {accounts.map((a) => (
          <div key={a.account}>
            <div className="text-muted" style={{ fontSize: 12, marginBottom: 2 }}>
              {a.account}
            </div>
            <div style={{ fontSize: 18, fontWeight: 500 }}>{fmt(a.balance)}</div>
          </div>
        ))}
      </div>
    </GlassPanel>
  );
}

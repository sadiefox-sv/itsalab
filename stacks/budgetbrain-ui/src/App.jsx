import { useCallback, useEffect, useState } from "react";
import { api, getToken, AuthError } from "./api.js";
import TopBar from "./components/TopBar.jsx";
import BalanceHero from "./components/BalanceHero.jsx";
import SpendingChart from "./components/SpendingChart.jsx";
import BudgetStatus from "./components/BudgetStatus.jsx";
import GoalsPanel from "./components/GoalsPanel.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import LoginScreen from "./components/LoginScreen.jsx";

export default function App() {
  const [authed, setAuthed] = useState(!!getToken());
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getSummary();
      setSummary(data);
    } catch (err) {
      if (err instanceof AuthError) {
        setAuthed(false);
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (authed) load();
  }, [authed, load]);

  async function handleLogin(password) {
    await api.login(password);
    setAuthed(true);
  }

  function handleLogout() {
    api.logout();
    setAuthed(false);
    setSummary(null);
  }

  if (!authed) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "1fr 380px",
        gap: 20,
        maxWidth: 1400,
        margin: "0 auto",
        padding: "0 28px 28px",
        minHeight: "100vh",
      }}
    >
      <div style={{ gridColumn: "1 / -1" }}>
        <TopBar onRefresh={load} loading={loading} onLogout={handleLogout} />
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 20, minWidth: 0 }}>
        {error && (
          <div
            className="gadget"
            style={{ padding: 16, borderColor: "var(--overspend-red)" }}
          >
            <p style={{ margin: 0, color: "var(--overspend-red)" }}>
              Couldn't load your budget: {error}
            </p>
            <p className="text-muted" style={{ fontSize: 12, marginTop: 6 }}>
              Check that budgetbrain-api is running and reachable, and that
              VITE_API_KEY matches its API_SHARED_SECRET.
            </p>
          </div>
        )}

        {!summary && !error && (
          <div className="gadget" style={{ padding: 24 }}>
            <p className="text-muted" style={{ margin: 0 }}>Loading your budget…</p>
          </div>
        )}

        {summary && (
          <>
            <BalanceHero totalBalance={summary.total_balance} accounts={summary.accounts} />
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: 20,
              }}
            >
              <SpendingChart categories={summary.spending_by_category_30d} />
              <BudgetStatus categories={summary.budget_status} />
            </div>
            <GoalsPanel goals={summary.goals} onGoalsChanged={load} />
          </>
        )}
      </div>

      <div style={{ minHeight: 520 }}>
        <ChatPanel />
      </div>
    </div>
  );
}

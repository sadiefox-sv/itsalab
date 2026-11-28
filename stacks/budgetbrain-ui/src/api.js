const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8420";
const TOKEN_STORAGE_KEY = "budgetbrain_session_token";

// sessionStorage (not localStorage): the token is cleared when the tab/
// browser closes, rather than persisting indefinitely on disk. A
// reasonable default for a personal finance dashboard.
let token = sessionStorage.getItem(TOKEN_STORAGE_KEY) || null;

export function getToken() {
  return token;
}

export function setToken(newToken) {
  token = newToken;
  if (newToken) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, newToken);
  } else {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export class AuthError extends Error {}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });

  if (res.status === 401) {
    setToken(null);
    throw new AuthError("Session expired — please sign in again.");
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json();
}

export const api = {
  login: async (password) => {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `Login failed (${res.status})`);
    }
    const data = await res.json();
    setToken(data.token);
    return data.token;
  },
  logout: () => setToken(null),

  getSummary: () => request("/dashboard/summary"),
  getGoals: () => request("/goals"),
  createGoal: (goal) =>
    request("/goals", { method: "POST", body: JSON.stringify(goal) }),
  updateGoalSaved: (id, savedAmount) =>
    request(`/goals/${id}/saved`, {
      method: "POST",
      body: JSON.stringify({ saved_amount: savedAmount }),
    }),
  deleteGoal: (id) => request(`/goals/${id}`, { method: "DELETE" }),
  chat: (message, history) =>
    request("/chat", {
      method: "POST",
      body: JSON.stringify({ message, history }),
    }),
};

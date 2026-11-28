# budgetbrain-ui

The dashboard + chat frontend for `budgetbrain-api`. React + Vite, styled
as Windows Aero glass — every panel is a "gadget": rounded glass card,
specular light-sweep across the top, floating drop shadow, docked over an
Aurora-style gradient backdrop. Chat is docked on the right like the real
Windows Sidebar.

## Local dev

```bash
npm install
cp .env.example .env
# edit .env: point VITE_API_BASE_URL at budgetbrain-api, set VITE_API_KEY
# to match its API_SHARED_SECRET
npm run dev
```

Opens on `http://localhost:5173` and talks to `budgetbrain-api` directly
(make sure CORS isn't an issue — see "CORS" below if you hit it).

## Auth

The UI has a login screen. Enter your real Actual Budget password —
`budgetbrain-api` forwards it to Actual's own `/account/login` to
validate it (see `app/auth.py` and the `/auth/login` endpoint in
`app/main.py`), and on success issues a signed, time-limited session
token (`SESSION_TTL_HOURS` in `.env`, default 24h). There's no separate
budgetbrain password to manage, and — unlike the previous approach —
nothing sensitive is baked into the built JS bundle anymore; the token
only exists in the browser's `sessionStorage` after a successful login,
and clears when the tab/browser closes.

`budgetbrain-api`'s `API_SHARED_SECRET` still exists separately for
server-to-server calls (the digest systemd timer uses it via `X-API-Key`)
— both auth methods are accepted side by side.

The login endpoint has basic in-memory brute-force protection (5 failed
attempts locks an IP out for 15 minutes) — worth knowing now that this is
going out over a public Cloudflare Tunnel. If you run `budgetbrain-api`
as multiple replicas later, that in-memory limiter won't share state
across them and would need to move to something like Redis.

**On Authelia**: once that's wired up in front of NPM, it'll gate access
before requests even reach this app — a second layer on top of this
login, or a full replacement if you'd rather simplify. This login flow
was kept self-contained (its own file, `app/auth.py`, on the backend;
`LoginScreen.jsx` on the frontend) specifically so it's easy to remove
later without touching the rest of the app.

## CORS

`budgetbrain-api` supports CORS via a `CORS_ORIGINS` env var (comma-separated
list, empty by default so browser access is off unless explicitly enabled).
Add both your dev server and deployed UI origin to `budgetbrain-api`'s `.env`:

```
CORS_ORIGINS=http://localhost:5173,https://budgetbrain.example.com
```

Then restart `budgetbrain-api` (`sudo systemctl restart budgetbrain-api.service`
if it's running as the systemd service).

## Build & deploy

Via Docker (recommended, matches your existing stack):

```bash
docker build \
  --build-arg VITE_API_BASE_URL=http://192.0.2.10:8420 \
  --build-arg VITE_API_KEY=<your API_SHARED_SECRET> \
  -t budgetbrain-ui .

docker run -d --name budgetbrain-ui --restart unless-stopped -p 8421:80 budgetbrain-ui
```

Or merge `docker-compose.example.yml`'s service block into your existing
compose stack instead of running it standalone.

Then front it with NPM the same way as your other services — e.g.
`budgetbrain.example.com` → `docker-host:8421`.

## What's here

- `src/components/GlassPanel.jsx` — the reusable gadget shell every panel uses
- `src/components/BalanceHero.jsx` — total balance + per-account breakdown
- `src/components/SpendingChart.jsx` — hand-built SVG/CSS bar chart, category spend
- `src/components/BudgetStatus.jsx` — budgeted vs actual per category, color-coded
- `src/components/GoalsPanel.jsx` — goal progress bars + a form to add new ones
- `src/components/ChatPanel.jsx` — docked chat sidebar, calls `/chat`
- `src/styles/aero.css` — the whole design token system lives here

## Known gaps

- Login has basic brute-force protection but is otherwise minimal —
  no "remember me," no password reset flow (not needed, since it's
  just checking against Actual's real password), no MFA. Fine for a
  personal dashboard; revisit if this becomes more broadly used.
- `BudgetStatus` will show an empty state until you've actually set
  category budget amounts in Actual for the current month — not a bug,
  just nothing to show yet.
- No error boundary around individual panels — if `/dashboard/summary`
  partially fails, the whole dashboard shows the error state rather than
  degrading gracefully panel-by-panel. Fine for a first pass, worth
  revisiting if this becomes a daily-driver tool.
- Session-expiry handling is centralized in `api.js`'s `request()`
  helper (any 401 clears the token and flips the app back to the login
  screen), but `ChatPanel` and `GoalsPanel` show that as an inline error
  message rather than immediately redirecting — you'd see it fully
  resolve on the next refresh/reload rather than instantly.

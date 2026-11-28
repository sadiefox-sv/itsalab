# budgetbrain-api

Read-only AI layer over Actual Budget: a FastAPI service that answers
budgeting questions and tracks purchase goals, grounded in real Actual
data via tool-calling against a local Ollama model. This is the backend
half of the combined dashboard + chat + digest design — no UI yet, just
the API and the digest job.

## What it does

- **`/chat`** — ask things like "can I afford a $2000 GPU without
  touching savings" or "why was I over budget in groceries" and get an
  answer grounded in tool calls (`get_budget_status`,
  `simulate_purchase`, etc.), not hallucinated numbers.
- **`/dashboard/summary`** — single payload for a future dashboard UI:
  balances, category spend, budget-vs-actual, goals.
- **`/goals`** — CRUD for purchase goals (target amount, date, priority).
  Lives in its own SQLite file, not in Actual's schema.
- **`/digest`** — generates a plain-language weekly summary and pushes it
  to Gotify. Meant to be called by the included systemd timer.

Actual access is **read-only by design** — this service never calls
`actual.commit()`. You still make changes in Actual's own UI; the AI only
advises. If you want write access later (e.g. "create a transfer to my
GPU savings category"), add it as a new, explicitly-named tool rather
than extending the read helpers, so it's easy to audit later what the
model is allowed to touch.

## Auth

Two auth methods, both accepted:

- **`X-API-Key` header** matching `API_SHARED_SECRET` — for
  server-to-server callers (the digest systemd timer uses this).
- **`Authorization: Bearer <token>`** — for the dashboard UI. The token
  comes from `POST /auth/login` with your real Actual Budget password
  (validated by forwarding it to Actual's own login endpoint — see
  `app/auth.py`). Tokens are signed and expire after `SESSION_TTL_HOURS`
  (default 24h).

`/auth/login` has basic in-memory brute-force protection (5 failed
attempts locks out an IP for 15 minutes) — relevant now that this may
end up reachable over a public Cloudflare Tunnel via the dashboard.

## Setup

```bash
cd budgetbrain-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# fill in .env — pull real values from Infisical rather than hand-typing secrets
```

Make sure the target Ollama model supports tool calling (qwen2.5-instruct
does — this matches what's already running on ai-host) and is pulled:

```bash
# on ai-host
ollama pull qwen2.5:7b-instruct
```

Run it directly to test:

```bash
uvicorn app.main:app --reload --port 8420
curl -X POST localhost:8420/chat -H 'Content-Type: application/json' \
  -d '{"message": "what is my current balance?"}'
```

## Deploying

1. This repo already lives at `/opt/stacks/budgetbrain-api` on
   docker-host, alongside the Actual server container.
2. `scripts/budgetbrain-api.service` — the persistent API process.
3. `scripts/budgetbrain-digest.service` + `.timer` — weekly Gotify
   digest, same shape as the Linkwarden backup timer.

```bash
sudo cp scripts/*.service scripts/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now budgetbrain-api.service
sudo systemctl enable --now budgetbrain-digest.timer
```

Put it behind NPM at something like `budgetbrain.example.com`, internal
only (no Cloudflare Tunnel needed unless you want it reachable while
away from home). The `API_SHARED_SECRET` / `X-API-Key` header is the only
auth right now — fine behind Tailscale/NPM, but layer on Authelia if you
expose it more broadly.

## Known gaps / things to verify before trusting it

- **actualpy field names weren't tested against a live server** in the
  environment this was written in (no network access there). Before
  relying on it, run `get_total_balance()` and `get_budget_status()`
  against your real Actual instance and check the numbers make sense —
  the `budget.balance` / `budget.amount` semantics in particular are
  worth double-checking against your actualpy version.
- **Ollama tool-calling reliability varies by model.** qwen2.5:7b-instruct
  supports it, but if you see the model answering without calling tools
  first (i.e. guessing numbers), tighten the system prompt or try
  `qwen2.5-coder` / a larger quant — smaller models sometimes skip tool
  calls when they think they already know the answer.
- **No conversation persistence yet** — `/chat` takes `history` as a
  request param and returns updated history, but nothing stores it
  server-side between calls. A future dashboard UI would hold history in
  its own state, or you add a session table if you want it durable.
- **`simulate_purchase`'s affordability math is a simple cash-flow
  estimate** (avg income − avg spend), not aware of upcoming bills or
  scheduled transactions. Good enough for a first pass; worth revisiting
  once you see how it performs against real spending patterns.

## Next steps (not built yet)

- Dashboard UI (`budgetbrain-ui`) consuming `/dashboard/summary`, with a
  chat panel hitting `/chat`.
- Multi-goal prioritization logic (sequencing goals when they compete for
  the same free cash flow).
- Optional: bank-sync-aware alerts (large/unusual transaction pushed to
  Gotify same-day, not just in the weekly digest).

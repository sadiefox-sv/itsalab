"""
budgetbrain-api

Endpoints:
  POST /chat              -- conversational Q&A, tool-grounded via Ollama
  GET  /dashboard/summary -- one-shot payload for the dashboard UI
  GET  /goals             -- list active goals
  POST /goals              -- create a goal
  POST /goals/{id}/saved   -- update saved_amount for a goal
  POST /digest             -- generate a text digest and push it to Gotify
                               (call this from a systemd timer, weekly)

Auth: everything behind a shared-secret header (X-API-Key), since this
sits on the LAN behind NPM + Tailscale but has no auth of its own
otherwise. Set API_SHARED_SECRET to enable; if unset, auth is skipped
(fine for first bring-up, tighten before exposing beyond localhost).
"""
import requests
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app import actual_client, auth, goals
from app.config import settings
from app.ollama_bridge import chat as ollama_chat

app = FastAPI(title="budgetbrain-api")

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )


def require_auth(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    """
    Accepts EITHER:
      - X-API-Key matching API_SHARED_SECRET (server-to-server callers,
        e.g. the digest systemd timer), or
      - Authorization: Bearer <session token> issued by /auth/login
        (browser sessions, after the user enters the Actual password).
    If API_SHARED_SECRET isn't configured, auth is skipped entirely (only
    fine for local dev — set it before exposing this beyond localhost).
    """
    if not settings.api_shared_secret:
        return

    if x_api_key and x_api_key == settings.api_shared_secret:
        return

    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if auth.verify_session_token(token):
            return

    raise HTTPException(status_code=401, detail="Not authenticated")


@app.post("/auth/login")
def login(request: Request, password: str = Body(..., embed=True)):
    client_ip = request.client.host if request.client else "unknown"

    if auth.is_locked_out(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again in 15 minutes.",
        )

    # Validate the password against Actual's own server — this app has no
    # separate password of its own to manage or leak.
    try:
        resp = requests.post(
            f"{settings.actual_base_url.rstrip('/')}/account/login",
            json={"loginMethod": "password", "password": password},
            timeout=10,
        )
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="Could not reach Actual server")

    valid = False
    if resp.status_code == 200:
        data = resp.json()
        valid = data.get("status") == "ok" and data.get("data", {}).get("token")

    if not valid:
        auth.record_failed_attempt(client_ip)
        raise HTTPException(status_code=401, detail="Incorrect password")

    auth.clear_attempts(client_ip)
    return {"token": auth.create_session_token()}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/chat", dependencies=[Depends(require_auth)])
def chat_endpoint(message: str = Body(..., embed=True), history: list[dict] | None = Body(default=None, embed=True)):
    return ollama_chat(message, history)


@app.get("/dashboard/summary", dependencies=[Depends(require_auth)])
def dashboard_summary():
    return {
        "total_balance": actual_client.get_total_balance(),
        "accounts": actual_client.get_account_balances(),
        "spending_by_category_30d": actual_client.get_spending_by_category(days=30),
        "budget_status": actual_client.get_budget_status(),
        "avg_monthly_income_3mo": actual_client.get_average_monthly_income(months=3),
        "avg_monthly_spend_3mo": actual_client.get_average_monthly_spend(months=3),
        "goals": goals.goals_as_dicts(),
    }


@app.get("/goals", dependencies=[Depends(require_auth)])
def list_goals_endpoint():
    return goals.goals_as_dicts()


@app.post("/goals", dependencies=[Depends(require_auth)])
def create_goal_endpoint(
    name: str = Body(...),
    target_amount: float = Body(...),
    target_date: str | None = Body(default=None),
    priority: int = Body(default=3),
    notes: str | None = Body(default=None),
):
    g = goals.create_goal(name, target_amount, target_date, priority, notes)
    return g.__dict__


@app.post("/goals/{goal_id}/saved", dependencies=[Depends(require_auth)])
def update_saved_endpoint(goal_id: int, saved_amount: float = Body(..., embed=True)):
    g = goals.update_saved_amount(goal_id, saved_amount)
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    return g.__dict__


@app.delete("/goals/{goal_id}", dependencies=[Depends(require_auth)])
def delete_goal_endpoint(goal_id: int):
    deleted = goals.delete_goal(goal_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"deleted": True, "id": goal_id}


def _push_gotify(title: str, message: str, priority: int = 5):
    if not (settings.gotify_url and settings.gotify_token):
        return {"skipped": "Gotify not configured"}
    resp = requests.post(
        f"{settings.gotify_url.rstrip('/')}/message",
        params={"token": settings.gotify_token},
        json={"title": title, "message": message, "priority": priority},
        timeout=10,
    )
    resp.raise_for_status()
    return {"pushed": True}


@app.post("/digest", dependencies=[Depends(require_auth)])
def run_digest():
    """
    Generates a plain-language weekly digest from real numbers and pushes
    it to Gotify. Intended to be called by a systemd timer, not the UI.
    """
    summary = dashboard_summary()

    top_categories = summary["spending_by_category_30d"][:5]
    over_budget = [b for b in summary["budget_status"] if b["balance"] < 0]

    prompt = (
        "Write a short (4-6 sentence) weekly budget digest for the user, in plain language, "
        "no markdown headers. Base it only on this data:\n"
        f"Total balance: ${summary['total_balance']}\n"
        f"Top spending categories (30d): {top_categories}\n"
        f"Categories currently over budget: {over_budget}\n"
        f"Active goals: {summary['goals']}\n"
    )
    result = ollama_chat(prompt)
    digest_text = result["reply"]

    push_result = _push_gotify("Weekly Budget Digest", digest_text)
    return {"digest": digest_text, "gotify": push_result}

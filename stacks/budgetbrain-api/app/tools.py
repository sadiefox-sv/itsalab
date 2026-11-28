"""
Tools exposed to the Ollama model. This is the piece that keeps the LLM
from hallucinating numbers: it never gets raw DB access, only these
narrow, read-only functions. Add new tools here as the assistant needs
new grounded facts to answer with.
"""
from app import actual_client, goals

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_total_balance",
            "description": "Get the user's total on-budget account balance right now, in dollars.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_spending_by_category",
            "description": "Get total spending per category over the trailing N days.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Lookback window in days, default 30"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_budget_status",
            "description": "Get budgeted amount vs remaining balance per category for the current month.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_transactions",
            "description": "Get the most recent transactions, newest first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Lookback window in days, default 14"},
                    "limit": {"type": "integer", "description": "Max transactions to return, default 50"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_average_monthly_income",
            "description": "Average monthly income over the trailing N months.",
            "parameters": {
                "type": "object",
                "properties": {"months": {"type": "integer", "description": "default 3"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_average_monthly_spend",
            "description": "Average total monthly spend over the trailing N months.",
            "parameters": {
                "type": "object",
                "properties": {"months": {"type": "integer", "description": "default 3"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_goals",
            "description": "List the user's active savings/purchase goals.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_goal",
            "description": "Create a new savings/purchase goal for the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "target_amount": {"type": "number"},
                    "target_date": {"type": "string", "description": "ISO date YYYY-MM-DD, optional"},
                    "priority": {"type": "integer", "description": "1=highest, default 3"},
                    "notes": {"type": "string"},
                },
                "required": ["name", "target_amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_purchase",
            "description": (
                "Estimate whether/when the user can afford a purchase of a given amount, "
                "based on current balance and average monthly free cash flow "
                "(avg income minus avg spend)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {"type": "number", "description": "Cost of the purchase in dollars"},
                    "keep_buffer": {
                        "type": "number",
                        "description": "Minimum balance to keep untouched (e.g. emergency fund), default 0",
                    },
                },
                "required": ["amount"],
            },
        },
    },
]


def _simulate_purchase(amount: float, keep_buffer: float = 0.0) -> dict:
    balance = actual_client.get_total_balance()
    avg_income = actual_client.get_average_monthly_income()
    avg_spend = actual_client.get_average_monthly_spend()
    free_cash_flow = round(avg_income - avg_spend, 2)

    available_to_spend = round(balance - keep_buffer, 2)  # respecting the buffer, before this purchase
    balance_after_purchase = round(balance - amount, 2)   # actual account balance once this purchase is made

    if available_to_spend >= amount:
        return {
            "affordable_now": True,
            "current_balance_before_purchase": balance,
            "purchase_amount": amount,
            "buffer_to_keep": keep_buffer,
            "balance_after_purchase": balance_after_purchase,
            "monthly_free_cash_flow": free_cash_flow,
            "note": "balance_after_purchase is the account balance once this purchase is made. It already accounts for keeping buffer_to_keep untouched, since affordable_now is true.",
        }

    shortfall = round(amount - available_to_spend, 2)
    if free_cash_flow <= 0:
        months_needed = None
    else:
        months_needed = round(shortfall / free_cash_flow, 1)

    return {
        "affordable_now": False,
        "current_balance_before_purchase": balance,
        "purchase_amount": amount,
        "buffer_to_keep": keep_buffer,
        "available_to_spend_now": available_to_spend,
        "shortfall": shortfall,
        "estimated_months_to_afford": months_needed,
        "note": "affordable_now is false because purchase_amount exceeds available_to_spend_now (balance minus buffer_to_keep).",
    }


# name -> callable. Kept separate from TOOL_SCHEMAS (the JSON given to the
# model) so schema drift is a single visible diff, not scattered.
DISPATCH = {
    "get_total_balance": lambda: actual_client.get_total_balance(),
    "get_spending_by_category": lambda days=30: actual_client.get_spending_by_category(days=days),
    "get_budget_status": lambda: actual_client.get_budget_status(),
    "get_recent_transactions": lambda days=14, limit=50: actual_client.get_recent_transactions(days=days, limit=limit),
    "get_average_monthly_income": lambda months=3: actual_client.get_average_monthly_income(months=months),
    "get_average_monthly_spend": lambda months=3: actual_client.get_average_monthly_spend(months=months),
    "list_goals": lambda: goals.goals_as_dicts(),
    "create_goal": lambda name, target_amount, target_date=None, priority=3, notes=None: (
        goals.create_goal(name, target_amount, target_date, priority, notes).__dict__
    ),
    "simulate_purchase": _simulate_purchase,
}


def call_tool(name: str, arguments: dict):
    if name not in DISPATCH:
        return {"error": f"Unknown tool: {name}"}
    try:
        return DISPATCH[name](**arguments)
    except Exception as e:  # noqa: BLE001 — surface tool errors back to the model rather than crashing the request
        return {"error": str(e)}

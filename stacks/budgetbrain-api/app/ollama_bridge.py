"""
The tool-calling loop against Ollama. Mirrors the shape you already used
for the Journiv AI bridge (system prompt + local Ollama backend), but with
a tool round-trip added so the model answers from real numbers instead of
guessing.
"""
import json

from ollama import Client

from app.config import settings
from app.tools import TOOL_SCHEMAS, call_tool

SYSTEM_PROMPT = """You are BudgetBrain, a local financial assistant for the user's personal budget.

Rules:
- Never state a specific dollar figure, balance, or spending number unless it came from a tool call in this conversation. If you don't have a number, call a tool to get it — don't estimate or guess.
- When a tool result includes a field that directly answers the question (e.g. balance_after_purchase), quote that field's value directly rather than computing your own version of it from other fields in the result.
- Be direct and concrete. Skip disclaimers about not being a financial advisor unless the user is asking about investing, taxes, or legal matters.
- When the user asks about affording a purchase, use simulate_purchase rather than reasoning about it yourself.
- Keep answers concise — a sentence or two of framing plus the concrete numbers, not an essay.
"""

MAX_TOOL_ROUNDS = 6


def _client() -> Client:
    return Client(host=settings.ollama_base_url)


def chat(user_message: str, history: list[dict] | None = None) -> dict:
    """
    history: prior turns as [{"role": "user"|"assistant", "content": "..."}]
    Returns {"reply": str, "history": updated_history} so the caller (FastAPI
    endpoint) can persist/return conversation state as it sees fit.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history or [])
    messages.append({"role": "user", "content": user_message})

    client = _client()
    tool_calls_made = []

    for _ in range(MAX_TOOL_ROUNDS):
        response = client.chat(
            model=settings.ollama_model,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        msg = response["message"]
        messages.append(msg)

        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            # Model produced a final answer.
            new_history = (history or []) + [
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": msg.get("content", "")},
            ]
            return {
                "reply": msg.get("content", ""),
                "history": new_history,
                "tool_calls": tool_calls_made,
            }

        for tc in tool_calls:
            name = tc["function"]["name"]
            args = tc["function"].get("arguments", {}) or {}
            if isinstance(args, str):
                args = json.loads(args)
            result = call_tool(name, args)
            tool_calls_made.append({"name": name, "arguments": args, "result": result})
            messages.append(
                {
                    "role": "tool",
                    "content": json.dumps(result),
                }
            )

    # Ran out of tool-call rounds without a final answer — surface what we have.
    fallback = "I gathered some numbers but couldn't finish reasoning about them in time — try asking again, maybe more specifically."
    new_history = (history or []) + [
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": fallback},
    ]
    return {"reply": fallback, "history": new_history, "tool_calls": tool_calls_made}

"""
Central config for budgetbrain-api.

All secrets are read from environment variables — pull these from Infisical
into the process env at deploy time (matches the pattern used for the
Linkwarden / ai-host stacks), rather than hardcoding anything here.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Loads .env into the process environment (does NOT override anything
# already set in the real shell env, e.g. by systemd's EnvironmentFile).
# This replaces the `export $(grep ... | xargs)` shell trick, which
# silently breaks on any value containing a space (like a budget file
# name such as "My Budget").
#
# IMPORTANT: we pass an explicit path here rather than calling
# load_dotenv() with no arguments. The no-argument form relies on
# inspecting the calling stack frame to guess where to look for .env,
# and that guess silently fails under uvicorn's --reload subprocess
# (the worker process gets spawned in a way that breaks the frame
# lookup), resulting in .env never being loaded at all with no error.
# An explicit path removes any ambiguity.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH)


def _require(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None:
        raise RuntimeError(f"Missing required env var: {name}")
    return val


@dataclass(frozen=True)
class Settings:
    # --- Actual Budget ---
    actual_base_url: str = _require("ACTUAL_BASE_URL", "http://localhost:5006")
    actual_password: str = _require("ACTUAL_PASSWORD", "changeme")
    actual_file: str = _require("ACTUAL_FILE", "My Budget")
    actual_encryption_password: str | None = os.environ.get("ACTUAL_ENCRYPTION_PASSWORD") or None

    # --- Ollama (ai-host) ---
    ollama_base_url: str = _require("OLLAMA_BASE_URL", "http://ai-host:11434")
    ollama_model: str = _require("OLLAMA_MODEL", "qwen2.5:7b-instruct")

    # --- Goals DB (lightweight SQLite, separate from Actual's schema) ---
    goals_db_path: str = _require("GOALS_DB_PATH", "/data/budgetbrain/goals.db")

    # --- Gotify (digest / alert push) ---
    gotify_url: str | None = os.environ.get("GOTIFY_URL") or None
    gotify_token: str | None = os.environ.get("GOTIFY_TOKEN") or None

    # --- API auth (this sits behind NPM + Tailscale, but keep a shared
    # secret so nothing on the LAN can hit it unauthenticated) ---
    api_shared_secret: str | None = os.environ.get("API_SHARED_SECRET") or None

    # --- Browser session auth: the UI logs in with the Actual server
    # password (validated against Actual itself, not a separate secret),
    # and gets back a signed session token. api_shared_secret above is
    # still used separately for server-to-server calls (the digest
    # systemd timer), so both can be valid at once. ---
    session_secret: str | None = os.environ.get("SESSION_SECRET") or None
    session_ttl_hours: int = int(os.environ.get("SESSION_TTL_HOURS", "24"))

    # --- CORS: comma-separated list of origins allowed to call this API
    # from a browser (needed for budgetbrain-ui). Empty by default so
    # browser access is off unless explicitly enabled. ---
    cors_origins: list[str] = tuple(
        o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()
    )


settings = Settings()

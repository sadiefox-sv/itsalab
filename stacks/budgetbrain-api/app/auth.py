"""
Browser session auth.

The UI logs in with the real Actual server password (validated by
forwarding it to Actual's own /account/login — see main.py's /auth/login
endpoint), and on success gets back a signed, time-limited session token.
There's no separate budgetbrain-specific password to manage or leak.

This module only handles token issuance/verification and a basic
brute-force limiter for the login endpoint. It deliberately does NOT talk
to Actual directly — that stays in main.py, next to the endpoint
definition, so this file has one job.
"""
import time
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

_SALT = "budgetbrain-session"


def _serializer() -> URLSafeTimedSerializer:
    if not settings.session_secret:
        raise RuntimeError(
            "SESSION_SECRET is not set. Generate one with `openssl rand -hex 32` "
            "and add it to .env before enabling login."
        )
    return URLSafeTimedSerializer(settings.session_secret, salt=_SALT)


def create_session_token() -> str:
    return _serializer().dumps({"authenticated": True})


def verify_session_token(token: str) -> bool:
    try:
        _serializer().loads(token, max_age=settings.session_ttl_hours * 3600)
        return True
    except (BadSignature, SignatureExpired):
        return False


# ---------------------------------------------------------------------
# Basic brute-force protection for /auth/login. In-memory only (state is
# lost on restart) — fine for a single-instance systemd service, and a
# meaningful improvement over nothing now that this is going out over a
# public Cloudflare Tunnel. If this ever runs as multiple replicas,
# this needs to move to something shared (Redis, etc.) instead.
# ---------------------------------------------------------------------
_MAX_ATTEMPTS = 5
_LOCKOUT_SECONDS = 15 * 60

_failed_attempts: dict[str, list[float]] = {}


def is_locked_out(client_ip: str) -> bool:
    now = time.time()
    attempts = _failed_attempts.get(client_ip, [])
    recent = [t for t in attempts if now - t < _LOCKOUT_SECONDS]
    _failed_attempts[client_ip] = recent
    return len(recent) >= _MAX_ATTEMPTS


def record_failed_attempt(client_ip: str) -> None:
    _failed_attempts.setdefault(client_ip, []).append(time.time())


def clear_attempts(client_ip: str) -> None:
    _failed_attempts.pop(client_ip, None)

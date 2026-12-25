from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from fastapi import HTTPException, Request, status

from app.config import settings

SESSION_COOKIE = "sma_" + str(settings.app_port)
CSRF_FIELD = "csrf_token"
_PBKDF2_PREFIX = "pbkdf2_sha256"
_PBKDF2_ITERATIONS = 240_000


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"{_PBKDF2_PREFIX}${_PBKDF2_ITERATIONS}${_b64e(salt)}${_b64e(digest)}"


def verify_password(candidate: str, configured: str) -> bool:
    if not configured:
        return False
    if configured.startswith(f"{_PBKDF2_PREFIX}$"):
        try:
            _, iterations, salt_b64, digest_b64 = configured.split("$", 3)
            digest = hashlib.pbkdf2_hmac(
                "sha256", candidate.encode("utf-8"), _b64d(salt_b64), int(iterations)
            )
            return hmac.compare_digest(digest, _b64d(digest_b64))
        except Exception:
            return False
    return hmac.compare_digest(candidate.encode("utf-8"), configured.encode("utf-8"))


def _sign(payload: bytes) -> str:
    mac = hmac.new(settings.secret_key.encode("utf-8"), payload, hashlib.sha256).digest()
    return _b64e(mac)


def sign_session(username: str) -> tuple[str, str]:
    csrf = secrets.token_urlsafe(24)
    expires = int(time.time()) + max(60, settings.session_ttl_minutes * 60)
    payload = {
        "u": username,
        "csrf": csrf,
        "exp": expires,
        "nonce": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    token = f"{_b64e(raw)}.{_sign(raw)}"
    return token, csrf


def verify_session(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    payload_b64, signature = token.rsplit(".", 1)
    try:
        raw = _b64d(payload_b64)
        if not hmac.compare_digest(_sign(raw), signature):
            return None
        payload = json.loads(raw)
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def read_session(request: Request) -> dict | None:
    return verify_session(request.cookies.get(SESSION_COOKIE))


def csrf_for(request: Request) -> str:
    session = read_session(request)
    return (session or {}).get("csrf", "")


def verify_csrf(request: Request, token: str | None) -> bool:
    expected = csrf_for(request)
    return bool(expected and token and hmac.compare_digest(expected, token))


def api_key_valid(request: Request) -> bool:
    configured = settings.api_key
    if not configured:
        return False
    supplied = request.headers.get("x-api-key", "")
    auth = request.headers.get("authorization", "")
    if not supplied and auth.lower().startswith("bearer "):
        supplied = auth[7:].strip()
    return bool(supplied) and hmac.compare_digest(supplied, configured)


def is_authenticated(request: Request) -> bool:
    return read_session(request) is not None or api_key_valid(request)


def require_api(request: Request) -> None:
    if not api_key_valid(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少或无效的 X-API-Key",
            headers={"WWW-Authenticate": "ApiKey"},
        )


def require_session_or_api(request: Request) -> None:
    if settings.desktop_auth and request.method not in ("GET", "HEAD") and not api_key_valid(request):
        raise HTTPException(401, "Local API key required.")
    if not is_authenticated(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="需要登录或 API Key")


def session_username(request: Request) -> str:
    session = read_session(request)
    if session:
        return str(session.get("u", "user"))
    if api_key_valid(request):
        return "api-client"
    return "unknown"


def cookie_secure() -> bool:
    return settings.app_base_url.lower().startswith("https://")


def hash_author(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


class LoginThrottle:
    """Tiny in-memory brute-force guard for the local admin panel."""

    def __init__(self, max_attempts: int = 8, window_seconds: int = 600) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._attempts[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        return bucket

    def blocked(self, key: str) -> bool:
        now = time.time()
        bucket = self._prune(key, now)
        return len(bucket) >= self.max_attempts

    def fail(self, key: str) -> None:
        now = time.time()
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)


login_throttle = LoginThrottle()


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

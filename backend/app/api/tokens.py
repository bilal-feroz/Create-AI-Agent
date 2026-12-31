"""Short-lived signed session tokens, sent as a bearer header. No cookies, so no CSRF."""

import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass

from app.config import get_settings
from app.domain.errors import Unauthenticated


@dataclass(frozen=True)
class Who:
    user_id: uuid.UUID
    # Demo sessions only open one operation, so visitors cannot reach each other's copies.
    operation_id: uuid.UUID | None


def _sign(payload: str) -> str:
    secret = get_settings().session_secret.encode()
    return hmac.new(secret, f"session:{payload}".encode(), hashlib.sha256).hexdigest()


def issue(user_id: uuid.UUID, operation_id: uuid.UUID | None) -> tuple[str, int]:
    expires = int(time.time()) + get_settings().session_ttl_minutes * 60
    claims = {"u": str(user_id), "o": operation_id and str(operation_id), "exp": expires}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"{payload}.{_sign(payload)}", expires


def verify(token: str) -> Who:
    payload, _, signature = token.partition(".")
    if not hmac.compare_digest(_sign(payload).encode(), signature.encode()):
        raise Unauthenticated("INVALID_SESSION", "Please sign in again")
    claims = json.loads(base64.urlsafe_b64decode(payload))
    if claims["exp"] < time.time():
        raise Unauthenticated("SESSION_EXPIRED", "Your session ended. Please sign in again.")
    return Who(uuid.UUID(claims["u"]), claims["o"] and uuid.UUID(claims["o"]))

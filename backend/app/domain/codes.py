"""Handover codes. A code identifies one step of one shipment. It is never an approval."""

import base64
import hashlib
import hmac
import uuid

from app.config import get_settings


def handover_code(shipment_id: uuid.UUID, step: str) -> str:
    digest = hmac.new(
        get_settings().session_secret.encode(), f"handover:{shipment_id}:{step}".encode(), hashlib.sha256
    ).digest()
    return base64.b32encode(digest)[:8].decode()


def code_matches(shipment_id: uuid.UUID, step: str, given: str) -> bool:
    cleaned = given.strip().upper().replace("-", "").replace(" ", "")
    return hmac.compare_digest(handover_code(shipment_id, step).encode(), cleaned.encode())


def fingerprint(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()

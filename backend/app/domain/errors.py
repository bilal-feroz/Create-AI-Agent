"""Errors that carry a stable code and an HTTP status to the API boundary."""

from typing import Any


class DomainError(Exception):
    status = 409

    def __init__(self, code: str, message: str, *, keep: bool = False, **details: Any):
        super().__init__(message)
        self.code = str(code)
        self.message = message
        self.details = details
        # keep=True commits what was written before the refusal, such as an exception case.
        self.keep = keep


class Conflict(DomainError):
    status = 409


class Invalid(DomainError):
    status = 422


class Forbidden(DomainError):
    status = 403


class NotFound(DomainError):
    status = 404


class Unauthenticated(DomainError):
    status = 401


class TooMany(DomainError):
    status = 429

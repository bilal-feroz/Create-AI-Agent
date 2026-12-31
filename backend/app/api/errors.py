"""Every error has the same shape: code, message, details, correlation id."""

import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app.domain.errors import DomainError
from app.observability import correlation_id, current_correlation_id

log = logging.getLogger("aftershow.api")


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}
    correlation_id: uuid.UUID


def _response(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    body = ErrorBody(code=code, message=message, details=details or {}, correlation_id=current_correlation_id())
    return JSONResponse(body.model_dump(mode="json"), status_code=status)


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace(request: Request, call_next):
        try:
            given = uuid.UUID(request.headers.get("x-correlation-id", ""))
        except ValueError:
            given = uuid.uuid4()
        token = correlation_id.set(given)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            correlation_id.reset(token)
        response.headers["x-correlation-id"] = str(given)
        response.headers["cache-control"] = "no-store"
        level = logging.DEBUG if request.method == "GET" else logging.INFO
        ms = round((time.perf_counter() - started) * 1000, 1)
        extra = {"method": request.method, "path": request.url.path, "status": response.status_code, "ms": ms}
        log.log(level, "request", extra=extra)
        return response

    @app.exception_handler(DomainError)
    async def refused(_: Request, err: DomainError):
        return _response(err.status, err.code, err.message, err.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, err: RequestValidationError):
        fields = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in err.errors()
        ]
        first = f"{fields[0]['field']}: {fields[0]['message']}" if fields else "Check the values you entered"
        return _response(422, "VALIDATION_FAILED", first, {"fields": fields})

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, err: HTTPException):
        return _response(err.status_code, "HTTP_ERROR", str(err.detail))

    @app.exception_handler(OperationalError)
    async def database_down(_: Request, err: OperationalError):
        log.error("database unavailable", exc_info=err)
        return _response(503, "DATABASE_UNAVAILABLE", "The database is not reachable. Try again shortly.")

    @app.exception_handler(Exception)
    async def crashed(_: Request, err: Exception):
        log.error("unhandled error", exc_info=err)
        return _response(500, "INTERNAL_ERROR", "Something went wrong. Nothing was saved.")

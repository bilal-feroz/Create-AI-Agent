from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import errors
from app.api.routes import demo, evenings, health, intake, offers, operations, people, shipments
from app.config import get_settings
from app.observability import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="AFTERSHOW",
        description="Finds a verified next use for exhibition material before clearance.",
        version="0.1.0",
        responses={"default": {"model": errors.ErrorBody, "description": "Refused, with a stable code"}},
        generate_unique_id_function=lambda route: route.name,
    )
    errors.install(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST"],
        allow_headers=["authorization", "content-type", "idempotency-key", "x-correlation-id"],
    )
    for module in (health, demo, evenings, operations, intake, offers, shipments, people):
        app.include_router(module.router)
    return app


app = create_app()

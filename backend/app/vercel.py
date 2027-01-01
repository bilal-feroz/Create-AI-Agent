"""The API as Vercel runs it: under /api on the address of the web app, with no worker beside it."""

import os

os.environ.setdefault("AGENT_RUNS", "requests")
# Also makes the API refuse to start with the secret that is only for development.
ADDRESS = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "not-set.invalid")
os.environ.setdefault("ALLOWED_ORIGINS", f"https://{ADDRESS}")

from fastapi import FastAPI  # noqa: E402

from app import main  # noqa: E402

app = FastAPI(openapi_url=None)
app.mount("/api", main.app)

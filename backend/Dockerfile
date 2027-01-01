FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /srv

# Set to "--group dev" to include the test tools.
ARG UV_GROUPS="--no-dev"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project ${UV_GROUPS}

COPY . .
RUN useradd --create-home app && mkdir -p benchmark-output && chown app benchmark-output
USER app
EXPOSE 8000
# Hosts that choose the port themselves set PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]

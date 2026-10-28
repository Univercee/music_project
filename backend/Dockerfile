# syntax=docker/dockerfile:1
# Build context is the repository root, because the image also carries content/.
#   docker build -f backend/Dockerfile --target runtime .

FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    APP_CONTENT_DIR=/app/content
WORKDIR /app/backend

# ---- dependencies only: cached until pyproject.toml or uv.lock change ----
FROM base AS deps
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

# ---- dev: adds test and lint tools; source is bind-mounted by docker compose ----
FROM deps AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
COPY backend/ ./
COPY content/ /app/content/
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ---- runtime: no build tools, no dev dependencies, non-root ----
FROM base AS runtime
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=deps /opt/venv /opt/venv
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/scripts ./scripts
COPY backend/alembic.ini ./
# Content ships inside the image: every replica of a release serves the same version.
COPY content/ /app/content/
USER app
EXPOSE 8000
# A replica that starts beside the others on a small server answers its first requests in
# seconds (3.9 s seen), so the check waits longer than a healthy one needs.
HEALTHCHECK --interval=10s --timeout=10s --start-period=60s --retries=5 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/healthz', timeout=8).status != 200)"]
# Vertical scaling: uvicorn reads the worker count from WEB_CONCURRENCY.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

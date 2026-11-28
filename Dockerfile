# ── Build stage ──────────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /project/backend

# Install uv for fast dependency resolution
RUN pip install --no-cache-dir uv

COPY backend/pyproject.toml backend/uv.lock* ./

# Install production dependencies into /project/backend/.venv (no dev extras)
RUN uv sync --no-dev --frozen 2>/dev/null || uv sync --no-dev

# ── Runtime stage ─────────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

# Layout mirrors the local repo so that FRONTEND_DIR = parents[2] / "frontend" resolves correctly:
#   /project/backend/app/main.py  →  parents[2] = /project  →  /project/frontend  ✓
WORKDIR /project/backend

COPY --from=builder /project/backend/.venv /project/backend/.venv

COPY backend/ /project/backend/
COPY frontend/ /project/frontend/

ENV PATH="/project/backend/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

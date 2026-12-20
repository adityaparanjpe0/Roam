# Development only. Build with backend/ as the context; keep pins aligned with CI.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
COPY --from=ghcr.io/astral-sh/uv:0.13.8@sha256:5cc1805e2426484abca4ad46ea783bab281fdb225fd82d8ce6d66a81254bac85 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

WORKDIR /app
RUN useradd --create-home --user-group roam && chown roam:roam /app

# Source edits should not reinstall dependencies or mask them under a bind mount.
COPY .python-version pyproject.toml uv.lock ./
RUN uv sync --locked --all-groups --no-cache

COPY app/ app/
COPY alembic.ini ./
COPY migrations/ migrations/
COPY scripts/ scripts/
COPY tests/ tests/

USER roam
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "app"]

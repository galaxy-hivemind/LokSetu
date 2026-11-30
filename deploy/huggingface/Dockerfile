# Hugging Face Space (Docker). The API only; the database is external (Neon).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN useradd -m -u 1000 user
WORKDIR /app/backend

COPY --chown=user backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY --chown=user backend/ ./
COPY --chown=user data/ /app/data/

ENV DATA_DIR=/app/data PATH="/app/backend/.venv/bin:$PATH" ENVIRONMENT=production
USER user
EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]

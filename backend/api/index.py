"""Vercel entrypoint: the same FastAPI app, served as a serverless function."""

from app.main import app  # noqa: F401

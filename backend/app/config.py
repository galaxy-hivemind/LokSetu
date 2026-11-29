"""Runtime settings, read from environment variables or a `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Database: Postgres + pgvector in Docker; SQLite works for local dev and tests.
    database_url: str = f"sqlite:///{REPO_ROOT / 'backend' / 'loksetu.db'}"
    data_dir: Path = REPO_ROOT / "data"
    auto_seed: bool = True

    # Embeddings: "gemini", "hash" (offline, deterministic, dev only) or "auto"
    # (gemini when GEMINI_API_KEY is set, otherwise hash).
    embedding_provider: str = "auto"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    gemini_api_key: str | None = None

    # Observability (Langfuse). Tracing is disabled when keys are missing.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    # Outbound automation: when set, every dispatched webhook is also POSTed here (e.g. n8n).
    n8n_webhook_url: str | None = None

    @property
    def resolved_embedding_provider(self) -> str:
        if self.embedding_provider == "auto":
            return "gemini" if self.gemini_api_key else "hash"
        return self.embedding_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()

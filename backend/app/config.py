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

    # LLM for intake extraction and classification: "auto" (gemini when a key is set),
    # "gemini", or "rules" (offline heuristics + kNN over retrieved cases).
    llm_provider: str = "auto"
    llm_model: str = "gemini-2.5-flash"

    # Policy gate thresholds (Category Master flags always take precedence).
    confidence_threshold: float = 0.85
    ambiguity_margin: float = 0.10

    # Speech (Sarvam AI): speech-to-text for voice complaints.
    sarvam_api_key: str | None = None
    sarvam_stt_model: str = "saarika:v2.5"

    # Observability (Langfuse). Tracing is disabled when keys are missing.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    # Outbound automation: when set, every dispatched webhook is also POSTed here (e.g. n8n).
    n8n_webhook_url: str | None = None

    @property
    def resolved_llm_provider(self) -> str:
        if self.llm_provider == "auto":
            return "gemini" if self.gemini_api_key else "rules"
        return self.llm_provider

    @property
    def resolved_embedding_provider(self) -> str:
        if self.embedding_provider == "auto":
            return "gemini" if self.gemini_api_key else "hash"
        return self.embedding_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()

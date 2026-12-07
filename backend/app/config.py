"""Runtime settings, read from environment variables or a `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Database: Postgres + pgvector in Docker; SQLite works for local dev and tests.
    database_url: str = f"sqlite:///{REPO_ROOT / 'backend' / 'loksetu.db'}"
    data_dir: Path = REPO_ROOT / "data"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, v: str) -> str:
        """Hosts hand out `postgres://` or `postgresql://`; SQLAlchemy needs the psycopg driver."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v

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
    llm_model: str = "gemini-3.5-flash"
    # Tried in order when the primary model is overloaded (503/504) or rate limited (429).
    llm_fallback_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"

    # Policy gate thresholds (Category Master flags always take precedence).
    confidence_threshold: float = 0.85
    ambiguity_margin: float = 0.10

    # Speech (Sarvam AI): speech-to-text for voice complaints.
    sarvam_api_key: str | None = None
    sarvam_stt_model: str = "saarika:v2.5"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "priya"

    # Duplicate grouping: score = 0.6*semantic + 0.25*location + 0.15*time within the window.
    dedup_threshold: float = 0.75
    dedup_window_days: int = 7

    # Proactive SLA scan. 0 disables the background scheduler (the scan endpoint still works).
    sla_scan_minutes: int = 15
    sla_risk_threshold: float = 0.70
    # Exposes /demo/* helpers (age a case, force a scan) for recorded demos. Never in production.
    demo_mode: bool = False

    # Sign-in. JWT_SECRET must be set in production; in development a random one is generated at
    # start (tokens then stop working on restart).
    environment: str = "development"
    jwt_secret: str | None = None
    # Shared secret for the scheduled deadline scan (Vercel Cron has no background thread).
    cron_secret: str | None = None
    # Set on Vercel: flush traces after each request, because the function freezes afterwards.
    serverless: bool = Field(default=False, validation_alias=AliasChoices("SERVERLESS", "VERCEL"))
    jwt_hours: int = 8
    # Phone line (Twilio-style voice webhooks). All three are needed; without them the line is off.
    # PUBLIC_API_URL is this API's public address, e.g. https://loksetu-api.vercel.app (no slash).
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    # The line's own number (E.164, e.g. +12025550123). Needed only to call citizens back.
    twilio_phone_number: str | None = None
    public_api_url: str | None = None
    # Calls allowed per caller per hour, and recordings per call (each costs speech and LLM calls).
    phone_calls_per_hour: int = 8
    phone_max_turns: int = 4
    # Citizens sign in with Google: the OAuth web client ID (public, *.apps.googleusercontent.com).
    google_client_id: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Demo accounts (supervisor, admin, agent and one officer per department) are created when
    # the users table is empty. Never enabled in production unless DEMO_PASSWORD is set.
    seed_demo_users: bool = True
    # One-click demo sign-in buttons (every officer, the supervisor, the admin and one demo
    # citizen), with no password. On in development; in production only with DEMO_SIGN_IN=true,
    # because anyone who opens the site can then act as these accounts.
    demo_sign_in: bool | None = None
    demo_password: str = "loksetu-demo"
    # Per-IP limit for the public citizen endpoints (protects the LLM quota). 0 disables it.
    public_rate_limit_per_minute: int = 40

    # Observability (Langfuse). Tracing is disabled when keys are missing.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    # Region URL: https://cloud.langfuse.com (EU) or https://us.cloud.langfuse.com (US).
    # Both LANGFUSE_BASE_URL (current name) and LANGFUSE_HOST (older name) are accepted.
    langfuse_host: str = Field(
        default="https://cloud.langfuse.com",
        validation_alias=AliasChoices("LANGFUSE_BASE_URL", "LANGFUSE_HOST"),
    )
    # Keeps test and demo traces out of production dashboards and evaluations.
    langfuse_environment: str = "development"
    app_version: str = "0.1.0"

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


def demo_sign_in_enabled() -> bool:
    s = get_settings()
    return s.demo_sign_in if s.demo_sign_in is not None else s.environment != "production"

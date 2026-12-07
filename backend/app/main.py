"""LokSetu API: the mock grievance CMS that LokSetu's agents read from and act on."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.api import agent, grievances, insights, ops, phone_sim, photos, reference, telephony
from app.api import auth as auth_api
from app.api import citizen as citizen_api
from app.config import get_settings
from app.db import SessionLocal, engine, init_db
from app.models import Category, HistoryCase
from app.observability import flush as flush_tracing
from app.observability import init_tracing, langfuse_enabled, shutdown_tracing
from app.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("loksetu")


def _embed_in_background() -> None:
    from app.embeddings import embed_history

    try:
        with SessionLocal() as db:
            count = embed_history(db)
        if count:
            log.info("Embedded %d history cases", count)
    except Exception:
        log.exception("Embedding history failed; it will resume on the next start")


def _add_categories() -> None:
    """LokSetu's added categories, on every start (even with AUTO_SEED off, as on Vercel)."""
    from app.seed import is_seeded, load_category_additions

    try:
        with SessionLocal() as db:
            if is_seeded(db):  # their departments must exist first
                log.info("Category additions: %d", load_category_additions(db))
    except Exception:
        log.exception("Could not add LokSetu's extra categories")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    init_tracing()
    settings = get_settings()
    if settings.auto_seed:
        from app.accounts import ensure_demo_users
        from app.seed import is_seeded, seed

        with SessionLocal() as db:
            if not is_seeded(db):
                log.info("Seeding from %s: %s", settings.data_dir, seed(db))
            ensure_demo_users(db)
            # Real embeddings are rate limited on free API tiers, so finish them in the background.
            if settings.resolved_embedding_provider == "hash":
                _embed_in_background()  # instant and offline
            else:
                threading.Thread(
                    target=_embed_in_background, name="embed-history", daemon=True
                ).start()
    _add_categories()
    start_scheduler()
    yield
    stop_scheduler()
    shutdown_tracing()


app = FastAPI(
    title="LokSetu Mock Grievance CMS",
    version="0.1.0",
    description=(
        "Mock backend for the HackFusion 4 agentic grievance redressal system. "
        "All data is synthetic. Contacts and webhook IDs are non-operational placeholders."
    ),
    lifespan=lifespan,
)
if get_settings().serverless:

    @app.middleware("http")
    async def flush_traces_before_freeze(request, call_next):
        # A serverless function is frozen once it responds, so send traces now.
        response = await call_next(request)
        await run_in_threadpool(flush_tracing)
        return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_api.router)
app.include_router(agent.router)
app.include_router(citizen_api.router)
app.include_router(telephony.router)
app.include_router(phone_sim.router)
app.include_router(reference.router)
app.include_router(grievances.router)
app.include_router(photos.router)
app.include_router(ops.router)
app.include_router(insights.router)


@app.get("/health", tags=["meta"])
def health():
    s = get_settings()
    with SessionLocal() as db:
        categories = db.scalar(select(func.count()).select_from(Category))
        history = db.scalar(select(func.count()).select_from(HistoryCase))
        embedded = db.scalar(
            select(func.count()).select_from(HistoryCase).where(HistoryCase.embedding.is_not(None))
        )
    return {
        "status": "ok",
        "database": engine.dialect.name,
        "categories": categories,
        "history_cases": history,
        "history_embedded": embedded,
        "embedding_provider": s.resolved_embedding_provider,
        "llm_provider": s.resolved_llm_provider,
        "voice_enabled": bool(s.sarvam_api_key),
        "langfuse_enabled": langfuse_enabled(),
    }

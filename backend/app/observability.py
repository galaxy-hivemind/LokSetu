"""Langfuse tracing. Every agent hop, tool call and policy decision is wrapped in `observe`.

When LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are not set, `observe` is a no-op and
`current_trace_id()` returns None, so the app runs the same without tracing.
"""

import functools
import logging
from collections.abc import Callable

from app.config import get_settings

log = logging.getLogger(__name__)

_client = None


def langfuse_enabled() -> bool:
    s = get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)


def init_tracing() -> None:
    """Create the Langfuse singleton client from settings (call once at startup)."""
    global _client
    if not langfuse_enabled() or _client is not None:
        return
    from langfuse import Langfuse

    s = get_settings()
    _client = Langfuse(
        public_key=s.langfuse_public_key, secret_key=s.langfuse_secret_key, host=s.langfuse_host
    )
    log.info("Langfuse tracing enabled (%s)", s.langfuse_host)


def shutdown_tracing() -> None:
    if _client is not None:
        _client.flush()


def observe(*dargs, **dkwargs) -> Callable:
    """`@observe` / `@observe(name=..., as_type=...)`, backed by Langfuse when configured."""
    if langfuse_enabled():
        from langfuse import observe as lf_observe

        return lf_observe(*dargs, **dkwargs)

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            return fn(*args, **kwargs)

        return wrapper

    if dargs and callable(dargs[0]) and not dkwargs:
        return decorator(dargs[0])
    return decorator


def annotate(**fields) -> None:
    """Attach compact input/output/metadata to the current span (instead of raw ORM objects)."""
    if _client is None:
        return
    try:
        _client.update_current_span(**fields)
    except Exception:  # pragma: no cover
        pass


def current_trace_id() -> str | None:
    if _client is None:
        return None
    try:
        return _client.get_current_trace_id()
    except Exception:  # pragma: no cover - tracing must never break a request
        return None


def trace_url(trace_id: str | None) -> str | None:
    if _client is None or not trace_id:
        return None
    try:
        return _client.get_trace_url(trace_id=trace_id)
    except Exception:  # pragma: no cover
        return None

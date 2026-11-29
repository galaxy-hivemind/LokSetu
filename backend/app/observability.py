"""Langfuse tracing, following Langfuse's own best practices.

- One trace per unit of work (one intake turn, one submission, one scan); a `session_id` ties
  the intake and submit traces of one conversation together.
- Observations use the most specific type (agent, chain, retriever, embedding, guardrail,
  tool, generation) and verb-first, low-cardinality names, which evaluators and dashboards
  depend on. Run-specific values go in metadata, never in names.
- The root observation carries a readable input and output (what a reviewer needs at a glance).
- LLM calls are generations with model, token usage and (when the model exposes it) thinking.
- Privacy: a global `mask` strips phone numbers, e-mails and Aadhaar-style numbers, and
  complaint text that looks sensitive is withheld from traces (`trace_text`).

When LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are missing everything here is a no-op.
"""

import contextvars
import functools
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

from app.config import get_settings

log = logging.getLogger(__name__)

_client = None
_withhold: contextvars.ContextVar[bool] = contextvars.ContextVar("withhold_content", default=False)
WITHHELD = "[withheld: potentially sensitive complaint]"


def langfuse_enabled() -> bool:
    s = get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)


def _mask(*, data: Any, **_: Any) -> Any:
    """Defence in depth: redact personal identifiers in anything sent to Langfuse."""
    from app.agents.text import redact_pii

    if isinstance(data, str):
        return redact_pii(data)
    if isinstance(data, dict):
        return {k: _mask(data=v) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [_mask(data=v) for v in data]
    return data


def init_tracing() -> None:
    """Create the Langfuse client from settings (call once at startup)."""
    global _client
    if not langfuse_enabled() or _client is not None:
        return
    from langfuse import Langfuse

    s = get_settings()
    # FastAPI (0.16x) emits its own OpenTelemetry spans for routing, dependencies and response
    # serialization. They are framework noise, so keep them out of Langfuse; the agent runs
    # are started as roots (see `root_observe`) so the trace root is the agent, not the route.
    _client = Langfuse(
        blocked_instrumentation_scopes=["fastapi", "starlette"],
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key,
        base_url=s.langfuse_host,
        environment=s.langfuse_environment,
        release=s.app_version,
        mask=_mask,
    )
    log.info("Langfuse tracing enabled (%s, env=%s)", s.langfuse_host, s.langfuse_environment)


def shutdown_tracing() -> None:
    if _client is not None:
        _client.flush()
        _client.shutdown()


def flush() -> None:
    if _client is not None:
        _client.flush()


# ---------------------------------------------------------------- decorators and spans


def observe(*dargs, **dkwargs) -> Callable:
    """`@observe(name=..., as_type=...)`, backed by Langfuse when configured, a no-op otherwise."""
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


def root_observe(**kwargs) -> Callable:
    """Like `observe`, but always starts a fresh trace, detached from any framework span.

    The root observation owns the trace input/output, so the trace reads as one agent run.
    """

    def decorator(fn):
        inner = observe(**kwargs)(fn)

        @functools.wraps(fn)
        def wrapper(*args, **kw):
            if _client is None:
                return inner(*args, **kw)
            from opentelemetry import context as otel_context

            token = otel_context.attach(otel_context.Context())
            try:
                return inner(*args, **kw)
            finally:
                otel_context.detach(token)

        return wrapper

    return decorator


class _NoopObservation:
    def update(self, **_: Any) -> None:
        pass


@contextmanager
def observation(name: str, as_type: str = "span", **kwargs: Any) -> Iterator[Any]:
    """A child observation as a context manager. Yields an object with `.update(**fields)`."""
    if _client is None:
        yield _NoopObservation()
        return
    with _client.start_as_current_observation(name=name, as_type=as_type, **kwargs) as obs:
        yield obs


def propagate(**attrs: Any):
    """Set session_id / tags / metadata / user_id on this and all child observations."""
    if _client is None:
        return nullcontext()
    from langfuse import propagate_attributes

    return propagate_attributes(**{k: v for k, v in attrs.items() if v is not None})


def annotate(**fields: Any) -> None:
    """Update the current observation (input, output, metadata, level...), keeping its type.

    `Langfuse.update_current_span` rewraps the span as a plain `span` and so would overwrite an
    `agent`, `tool`, `chain`, `guardrail` or `retriever` type; this wraps it with its own type.
    """
    if _client is None:
        return
    try:
        from langfuse._client.span import LangfuseObservationWrapper
        from opentelemetry import trace as otel_trace

        span = otel_trace.get_current_span()
        if not span.get_span_context().is_valid:
            return
        kind = (getattr(span, "attributes", None) or {}).get("langfuse.observation.type", "span")
        LangfuseObservationWrapper(
            otel_span=span,
            langfuse_client=_client,
            as_type=kind,
            environment=get_settings().langfuse_environment,
        ).update(**fields)
    except Exception:  # tracing must never break a request
        log.debug("annotate failed", exc_info=True)


def score(
    trace_id: str | None,
    name: str,
    value: float,
    data_type: str = "NUMERIC",
    comment: str | None = None,
) -> None:
    """Attach a score (feedback, policy outcome, confidence) to a trace."""
    if _client is None or not trace_id:
        return
    try:
        _client.create_score(
            trace_id=trace_id, name=name, value=value, data_type=data_type, comment=comment
        )
    except Exception:
        log.debug("score failed", exc_info=True)


# ---------------------------------------------------------------- privacy


@contextmanager
def withhold_content(flag: bool) -> Iterator[None]:
    """While active, `trace_text` replaces complaint text so it never reaches Langfuse."""
    token = _withhold.set(flag)
    try:
        yield
    finally:
        _withhold.reset(token)


def trace_text(text: str | None) -> str | None:
    return WITHHELD if (text and _withhold.get()) else text


# ---------------------------------------------------------------- ids


def current_trace_id() -> str | None:
    if _client is None:
        return None
    try:
        return _client.get_current_trace_id()
    except Exception:  # pragma: no cover
        return None


def trace_url(trace_id: str | None) -> str | None:
    if _client is None or not trace_id:
        return None
    try:
        return _client.get_trace_url(trace_id=trace_id)
    except Exception:  # pragma: no cover
        return None

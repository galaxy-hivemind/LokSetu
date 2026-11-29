"""Privacy and no-op behaviour of the tracing helpers (no Langfuse account needed)."""

import app.observability as obs
from app.agents import text as T
from app.agents.graph import _traced_draft


def test_mask_redacts_personal_identifiers_recursively():
    data = {
        "msg": "call 9876543210 or mail a@b.com",
        "nested": [{"id": "1234 5678 9012"}, ("ok", "+91 98765 43210")],
        "n": 3,
    }
    out = obs._mask(data=data)
    flat = str(out)
    assert "9876543210" not in flat and "a@b.com" not in flat
    assert "5678" not in flat and "98765" not in flat
    assert out["n"] == 3


def test_trace_text_withholds_only_inside_the_context():
    assert obs.trace_text("big pothole") == "big pothole"
    with obs.withhold_content(True):
        assert obs.trace_text("men are harassing women") == obs.WITHHELD
        assert obs.trace_text(None) is None
        assert _traced_draft({"description": "x y z", "summary": "s", "urgency": "HIGH"}) == {
            "description": obs.WITHHELD,
            "summary": obs.WITHHELD,
            "urgency": "HIGH",
        }
    assert obs.trace_text("big pothole") == "big pothole"


def test_withhold_context_resets_after_errors():
    try:
        with obs.withhold_content(True):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert obs.trace_text("visible") == "visible"


def test_sensitive_complaints_are_flagged_for_withholding():
    assert T.safety_signal("Some men are harassing women near the bus stop")
    assert not T.safety_signal("Big pothole near the market")


def test_helpers_are_noops_when_tracing_is_off():
    assert obs.langfuse_enabled() is False
    assert obs.current_trace_id() is None and obs.trace_url("abc") is None
    obs.annotate(input="x")  # must not raise
    obs.score("t", "n", 1.0)
    with obs.observation("x", as_type="tool") as o:
        o.update(output="y")
    with obs.propagate(session_id="s", tags=["a"]):
        pass

    @obs.root_observe(name="r", as_type="agent")
    def f(a):
        return a + 1

    assert f(1) == 2


def test_annotate_keeps_the_observation_type(monkeypatch):
    """`update_current_span` rewraps spans as plain `span`; `annotate` must not do that."""
    from unittest.mock import MagicMock

    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")
    monkeypatch.setattr(obs, "_client", MagicMock())  # no network, no Langfuse exporter

    for name, kind in [
        ("file-grievance", "chain"),
        ("assign-department", "tool"),
        ("apply-policy-gate", "guardrail"),
    ]:
        with tracer.start_as_current_span(name, attributes={"langfuse.observation.type": kind}):
            obs.annotate(input={"a": 1}, output={"b": 2})

    types = {
        s.name: s.attributes["langfuse.observation.type"] for s in exporter.get_finished_spans()
    }
    assert types == {
        "file-grievance": "chain",
        "assign-department": "tool",
        "apply-policy-gate": "guardrail",
    }

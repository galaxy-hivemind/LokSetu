"""Complaints the Category Master does not name are not forced into a wrong category."""

import pytest

from app.agents import graph
from app.agents.llm import LLMClassification
from app.db import SessionLocal
from app.models import Category

POWER_CUT = "Our houses in Malegaon have had no electricity for three days."


class FakeLLM:
    name = "fake-llm"

    def __init__(self, result: LLMClassification):
        self.result = result

    def classify(self, text, categories, evidence):
        return self.result


def _classify(monkeypatch, result: LLMClassification):
    monkeypatch.setattr(graph, "get_llm", lambda: FakeLLM(result))
    with SessionLocal() as db:
        return graph._classify(db, POWER_CUT, [])


def test_household_power_cut_has_its_own_category(client):
    with SessionLocal() as db:
        c = db.get(Category, "X001")
    assert "power outage" in c.subcategory.lower()
    assert c.responsible_department_id == "D005" and not c.sensitive


def test_exact_fit_is_kept(client, monkeypatch):
    s = _classify(
        monkeypatch,
        LLMClassification(
            category_id="X001",
            confidence=0.93,
            runner_up_category_id="C009",
            runner_up_confidence=0.05,
            rationale="Homes without power.",
            fit="exact",
        ),
    )
    assert s.category_id == "X001" and s.confidence == 0.93 and s.fit == "exact"


def test_partial_fit_is_never_routed_without_a_person(client, monkeypatch):
    s = _classify(
        monkeypatch,
        LLMClassification(
            category_id="C009",
            confidence=0.95,
            runner_up_category_id=None,
            runner_up_confidence=0.0,
            rationale="Electricity.",
            fit="partial",
        ),
    )
    assert s.category_id == "C009" and s.fit == "partial"
    assert s.confidence <= graph.UNSURE_FIT_CAP  # below the gate's threshold: HUMAN_REVIEW


def test_no_fit_goes_to_the_unlisted_category(client, monkeypatch):
    s = _classify(
        monkeypatch,
        LLMClassification(
            category_id="C015",
            confidence=0.7,
            runner_up_category_id=None,
            runner_up_confidence=0.0,
            rationale="Nothing matches.",
            fit="none",
        ),
    )
    assert s.category_id == graph.UNLISTED_CATEGORY and s.runner_up_category_id == "C015"


def test_no_fit_never_downgrades_a_sensitive_category(client, monkeypatch):
    s = _classify(
        monkeypatch,
        LLMClassification(
            category_id="C017",
            confidence=0.8,
            runner_up_category_id=None,
            runner_up_confidence=0.0,
            rationale="Harassment.",
            fit="none",
        ),
    )
    assert s.category_id == "C017"


def _offline(monkeypatch, text):
    from app.vector_search import search_similar

    monkeypatch.setattr(graph, "get_llm", lambda: None)
    with SessionLocal() as db:
        return graph._classify(db, text, search_similar(db, text, k=5))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Our houses have had no electricity for three days", "X001"),
        ("घरात तीन दिवसांपासून वीज नाही", "X001"),
        ("हमारे घरों में तीन दिन से बिजली नहीं है", "X001"),
        ("The transformer burned and the voltage is too low", "X002"),
        ("The hand pump in our wadi is broken", "X004"),
    ],
)
def test_offline_fallback_knows_the_added_categories(client, monkeypatch, text, expected):
    s = _offline(monkeypatch, text)
    assert s.category_id == expected
    assert s.confidence <= graph.UNSURE_FIT_CAP  # offline guesses always reach a person


def test_offline_fallback_keeps_safety_cases_sensitive(client, monkeypatch):
    s = _offline(monkeypatch, "A man harasses women at the bus stop and there is no electricity")
    with SessionLocal() as db:
        assert db.get(Category, s.category_id).sensitive

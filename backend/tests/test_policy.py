"""Unit tests for the deterministic policy gate and the text helpers it relies on."""

import pytest

from app import policy
from app.agents import text as T
from app.models import Category


def cat(**kw) -> Category:
    base = dict(
        category_id="CX",
        category="Test",
        subcategory="Test sub",
        responsible_department_id="D001",
        responsible_department="Dept",
        default_assignee="Officer",
        sla_days=5,
        sensitive=False,
        identity_hiding=False,
        default_priority="MEDIUM",
        auto_resolution_allowed=True,
        policy_note="",
    )
    return Category(**{**base, **kw})


def test_p1_sensitive_always_human_even_at_full_confidence():
    d = policy.evaluate(cat(sensitive=True, identity_hiding=True), confidence=1.0, margin=1.0)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P1")
    assert d.mask_pii


def test_p2_identity_hiding():
    d = policy.evaluate(cat(identity_hiding=True), 1.0, 1.0)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P2")


def test_p3_auto_resolution_not_allowed():
    d = policy.evaluate(cat(auto_resolution_allowed=False), 1.0, 1.0)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P3")


def test_p6_safety_signal_overrides_routine_category():
    d = policy.evaluate(cat(), 0.99, 0.9, safety_signal=True)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P6")
    assert d.sensitive_override and d.mask_pii


def test_p4_low_confidence():
    d = policy.evaluate(cat(), 0.84, 0.5)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P4")


def test_p5_ambiguous_top_two():
    d = policy.evaluate(cat(), 0.9, 0.05)
    assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P5")


def test_p7_auto_route():
    d = policy.evaluate(cat(), 0.9, 0.5)
    assert (d.decision, d.rule_id) == (policy.AUTO_ROUTE, "P7")
    assert not d.requires_human


def test_threshold_is_configurable():
    assert policy.evaluate(cat(), 0.7, 0.5, threshold=0.6).decision == policy.AUTO_ROUTE


def test_flags_come_from_the_master_not_from_category_ids():
    # Same id as a sensitive category, but the (hypothetical) master says it is routine.
    d = policy.evaluate(cat(category_id="C017"), 0.95, 0.5)
    assert d.decision == policy.AUTO_ROUTE


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Someone is harassing girls near the school", True),
        ("There is an exposed wire hanging near the pole", True),
        ("He threatened to kill us", True),
        ("आमच्या भागात महिलांची छेड काढली जाते", True),
        ("मुलीला धमकी दिली जात आहे", True),
        ("Big pothole near the market", False),
        ("Garbage not collected for a week", False),
        ("पाणी येत नाही", False),
    ],
)
def test_safety_signal(text, expected):
    assert T.safety_signal(text) is expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("रस्त्यावर मोठा खड्डा आहे आणि पाणी साचते", "mr"),
        ("हमारे गांव में पानी नहीं आ रहा है", "hi"),
        ("The road is broken", "en"),
    ],
)
def test_detect_language(text, expected):
    assert T.detect_language(text) == expected


def test_find_taluka_english_and_devanagari():
    assert T.find_taluka("pothole in Ardhapur town") == "Ardhapur"
    assert T.find_taluka("किनवट येथे पाणी नाही") == "Kinwat"
    assert T.find_taluka("somewhere in Pune") is None


def test_redact_pii():
    out = T.redact_pii("Call me on +91 98765 43210 or a@b.com, id 1234 5678 9012")
    assert "98765" not in out and "a@b.com" not in out and "5678" not in out

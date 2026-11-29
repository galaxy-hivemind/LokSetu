"""Holistic priority score (0-100) with visible factors.

    severity            0-40  Category Master priority (sensitive cases get 40)
    urgency             0-20  from the citizen's complaint (intake)
    affected population 0-25  scope words in the text, plus distinct citizens in the incident
    vulnerability       0-15  children, elderly, patients, women (sensitive cases get 15)

Raw submission count is never used alone: repeated reports by the same person count once, and
the incident contribution is capped, so volume cannot outrank severity.
"""

import math
import re
from dataclasses import dataclass

from app.agents.text import tokens
from app.models import Category, Grievance

SEVERITY = {"CRITICAL": 40, "HIGH": 30, "MEDIUM": 20, "LOW": 10}
URGENCY = {"CRITICAL": 20, "HIGH": 14, "MEDIUM": 7, "LOW": 0}
ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]

_SCOPE_EN = re.compile(
    r"\b(village|whole|entire|colony|ward|everyone|families|residents|school|hospital|market|"
    r"hundreds|many people|street|lane|locality|area)\b",
    re.I,
)
_SCOPE_DEV = {"गाव", "गावात", "संपूर्ण", "सर्व", "कॉलनी", "वस्ती", "परिसर", "मोहल्ला", "शाळा", "बाजार"}
_VULN = {
    "children": re.compile(r"\b(child|children|kids?|student|students|school|infant)\b", re.I),
    "elderly": re.compile(r"\b(elderly|senior citizen|old (?:man|woman|people)|aged)\b", re.I),
    "health": re.compile(r"\b(patient|patients|pregnan\w+|hospital|sick|disease|disabled)\b", re.I),
    "women": re.compile(r"\b(women|woman|girls?|ladies)\b", re.I),
}
_VULN_DEV = {
    "children": {"मुले", "मुलांना", "मुलं", "बच्चे", "बच्चों", "विद्यार्थी", "शाळा"},
    "elderly": {"वृद्ध", "ज्येष्ठ", "बुजुर्ग"},
    "health": {"रुग्ण", "मरीज", "आजारी", "गर्भवती"},
    "women": {"महिला", "महिलांना", "स्त्रिया", "मुली"},
}


@dataclass
class PriorityResult:
    score: float
    label: str
    factors: dict


def _label(score: float) -> str:
    return (
        "CRITICAL" if score >= 70 else "HIGH" if score >= 50 else "MEDIUM" if score >= 30 else "LOW"
    )


def _max_label(a: str, b: str) -> str:
    return a if ORDER.index(a) >= ORDER.index(b) else b


def score_priority(g: Grievance, category: Category, incident_citizens: int = 1) -> PriorityResult:
    text = f"{g.description} {g.original_text}"
    toks = set(tokens(text))

    severity = 40 if (g.sensitive or category.sensitive) else SEVERITY[category.default_priority]
    urgency = URGENCY.get(str(g.urgency), 7)

    scope_hits = len(set(m.lower() for m in _SCOPE_EN.findall(text))) + len(toks & _SCOPE_DEV)
    text_scope = 0 if scope_hits == 0 else 8 if scope_hits == 1 else 12
    incident_scope = (
        min(13, round(6 * math.log2(incident_citizens))) if incident_citizens > 1 else 0
    )
    affected = min(25, text_scope + incident_scope)

    classes = [k for k, rx in _VULN.items() if rx.search(text)]
    classes += [k for k, words in _VULN_DEV.items() if toks & words and k not in classes]
    vulnerability = 15 if (g.sensitive or category.sensitive) else min(15, 5 * len(classes))

    total = min(100.0, float(severity + urgency + affected + vulnerability))
    # Never below the master's floor, and automatic re-scoring never lowers an existing priority.
    label = _max_label(_label(total), category.default_priority)
    if g.priority in ORDER:
        label = _max_label(label, g.priority)
    return PriorityResult(
        score=total,
        label=label,
        factors={
            "severity": severity,
            "urgency": urgency,
            "affected_population": affected,
            "vulnerability": vulnerability,
            "detail": {
                "scope_words": scope_hits,
                "distinct_citizens_in_incident": incident_citizens,
                "vulnerable_groups": classes,
                "master_priority_floor": category.default_priority,
            },
        },
    )

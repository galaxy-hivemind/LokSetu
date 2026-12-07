"""Complaint numbers as people actually type or say them.

A full number looks like LS-2026-000042, but the phone line reads out only the last six digits
(a caller cannot type letters on a keypad), and people drop the prefix anyway. So "42", "000042",
"2026-42", "LS2026000042" and "ls-2026-000042" all mean the same complaint. A short number may
match one complaint per year: callers of `candidates` check the access code to pick the right one.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Grievance

_WITH_YEAR = re.compile(r"(?:LS)?\W*(\d{4})\W+(\d{1,6})")
_COMPACT = re.compile(r"(?:LS)?(\d{4})(\d{6})")
_SHORT = re.compile(r"(?:LS)?\W*(\d{1,6})")


def full(year: str, seq: str) -> str:
    return f"LS-{year}-{int(seq):06d}"


def normalize(raw: str) -> tuple[str | None, str | None]:
    """(exact reference, six-digit suffix): one of them is set, or neither for nonsense input."""
    s = raw.strip().upper()
    if m := _WITH_YEAR.fullmatch(s):
        return full(*m.groups()), None
    compact = re.sub(r"[^A-Z0-9]", "", s)
    if m := _COMPACT.fullmatch(compact):
        return full(*m.groups()), None
    if m := _SHORT.fullmatch(s):
        return None, f"{int(m.group(1)):06d}"
    return (s or None), None


def candidates(db: Session, raw: str) -> list[Grievance]:
    """Every complaint the typed number could mean, newest first."""
    exact, suffix = normalize(raw)
    if exact:
        stmt = select(Grievance).where(Grievance.ref_no == exact)
    elif suffix:
        stmt = select(Grievance).where(Grievance.ref_no.like(f"LS-%-{suffix}"))
    else:
        return []
    return list(db.scalars(stmt.order_by(Grievance.id.desc())).all())

"""Load the HackFusion synthetic CSVs into the database.

Usage:
    python -m app.seed            # load reference data + history (idempotent)
    python -m app.seed --embed    # also embed history cases for RAG
    python -m app.seed --reset    # drop and recreate all tables first
"""

import argparse
import csv
import logging
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base, SessionLocal, engine, init_db
from app.models import Category, Department, HistoryCase

log = logging.getLogger(__name__)

CATEGORY_FILE = "grievance_category_master.csv"
HISTORY_FILE = "mock_grievance_history.csv"
DEPARTMENT_FILE = "department_directory.csv"


def _read(path: Path) -> list[dict[str, str]]:
    # The organiser files start with a UTF-8 byte-order mark.
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [
            {k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(fh)
        ]


def _bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes", "y"}


def _date(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


def _talukas(mapping: str) -> list[str]:
    # "All 16 sample talukas: Nanded; Ardhapur; ..." -> ["Nanded", "Ardhapur", ...]
    names = mapping.split(":", 1)[1] if ":" in mapping else mapping
    return [t.strip() for t in names.split(";") if t.strip()]


def load_departments(db: Session, data_dir: Path) -> int:
    rows = _read(data_dir / DEPARTMENT_FILE)
    for r in rows:
        db.merge(
            Department(
                department_id=r["department_id"],
                department_name=r["department_name"],
                service_scope=r["service_scope"],
                jurisdiction_type=r["jurisdiction_type"],
                jurisdiction_talukas=_talukas(r["jurisdiction_mapping"]),
                contact_email_demo=r["contact_email_demo"],
                contact_channel=r["contact_channel"],
                mock_webhook_id=r["mock_webhook_id"],
                is_real_contact=_bool(r["is_real_contact"]),
                notes=r["notes"],
            )
        )
    return len(rows)


# Problems villagers report that the provided Category Master has no row for (a power cut at home
# is not a streetlight). Same columns and the same policy flags, kept apart from the official file
# and shipped with the code, so every deployment has them. Ids start with X to never clash.
ADDITIONS_FILE = Path(__file__).parent / "data" / "category_additions.csv"


def load_categories(db: Session, data_dir: Path) -> int:
    return _merge_categories(db, _read(data_dir / CATEGORY_FILE))


def load_category_additions(db: Session) -> int:
    """Add or update LokSetu's extra categories. Safe to run on every start."""
    n = _merge_categories(db, _read(ADDITIONS_FILE))
    db.commit()
    return n


def _merge_categories(db: Session, rows: list[dict]) -> int:
    # Load the existing rows in one query; `merge` then finds them without a query per row.
    ids = [r["category_id"] for r in rows]
    existing = db.scalars(select(Category).where(Category.category_id.in_(ids))).all()  # noqa: F841
    for r in rows:
        db.merge(
            Category(
                category_id=r["category_id"],
                category=r["category"],
                subcategory=r["subcategory"],
                responsible_department_id=r["responsible_department_id"],
                responsible_department=r["responsible_department"],
                default_assignee=r["default_assignee"],
                sla_days=int(r["sla_days"]),
                sensitive=_bool(r["sensitive"]),
                identity_hiding=_bool(r["identity_hiding"]),
                default_priority=r["default_priority"].upper(),
                auto_resolution_allowed=_bool(r["auto_resolution_allowed"]),
                policy_note=r["policy_note"],
            )
        )
    return len(rows)


def load_history(db: Session, data_dir: Path) -> int:
    rows = _read(data_dir / HISTORY_FILE)
    existing = {
        gid: (emb, model)
        for gid, emb, model in db.execute(
            select(HistoryCase.grievance_id, HistoryCase.embedding, HistoryCase.embedding_model)
        )
    }
    for r in rows:
        emb, model = existing.get(r["grievance_id"], (None, None))
        db.merge(
            HistoryCase(
                grievance_id=r["grievance_id"],
                complaint_text=r["complaint_text"],
                category_id=r["category_id"],
                category=r["category"],
                subcategory=r["subcategory"],
                department_id=r["department_id"],
                taluka=r["broad_location_taluka"],
                locality=r["broad_location_locality"],
                submission_date=_date(r["submission_date"]),
                resolution_date=_date(r["resolution_date"]),
                status=r["status"],
                resolution_text=r["resolution_text"],
                citizen_feedback=r["citizen_feedback"],
                priority=r["priority"].upper(),
                sla_days=int(r["sla_days"]),
                sensitive=_bool(r["sensitive"]),
                identity_hiding=_bool(r["identity_hiding"]),
                resolution_actor=r["resolution_actor"],
                ai_auto_closed=_bool(r["ai_auto_closed"]),
                data_origin=r["data_origin"] or "SYNTHETIC_DEMO",
                embedding=emb,  # keep embeddings across re-seeds
                embedding_model=model,
            )
        )
    return len(rows)


def seed(db: Session, data_dir: Path | None = None) -> dict[str, int]:
    data_dir = data_dir or get_settings().data_dir
    # Parents first, flushed in order: Postgres enforces the foreign keys (SQLite does not).
    counts = {"departments": load_departments(db, data_dir)}
    db.flush()
    counts["categories"] = load_categories(db, data_dir)
    counts["category_additions"] = _merge_categories(db, _read(ADDITIONS_FILE))
    db.flush()
    counts["history_cases"] = load_history(db, data_dir)
    db.commit()
    return counts


def is_seeded(db: Session) -> bool:
    return (db.scalar(select(func.count()).select_from(Category)) or 0) > 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--embed", action="store_true", help="embed history cases after loading")
    parser.add_argument("--users", action="store_true", help="also create the demo staff accounts")
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.reset:
        from app import models  # noqa: F401

        Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as db:
        print("Seeded:", seed(db))
        if args.users:
            from app.accounts import ensure_demo_users

            print("Accounts created:", ensure_demo_users(db))
        if args.embed:
            from app.embeddings import embed_history

            print("Embedded:", embed_history(db), "history cases")


if __name__ == "__main__":
    main()

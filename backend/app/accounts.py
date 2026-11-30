"""Demo accounts. Created only when the users table is empty."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import get_settings
from app.models import Department, Role, User

log = logging.getLogger(__name__)

# Departments whose officers may see the identity of citizens in identity-hiding categories:
# the women support cell, child protection unit and public safety liaison.
IDENTITY_DEPARTMENTS = {"D016", "D017", "D018"}


def ensure_demo_users(db: Session) -> int:
    s = get_settings()
    if not s.seed_demo_users:
        return 0
    if s.environment == "production" and s.demo_password == "loksetu-demo":
        log.warning("Not creating demo users in production with the default demo password")
        return 0
    if (db.scalar(select(func.count()).select_from(User)) or 0) > 0:
        return 0

    pwd = hash_password(s.demo_password)
    users = [
        User(
            username="admin",
            display_name="Administrator",
            password_hash=pwd,
            role=Role.ADMIN,
            scope="all",
            can_view_identity=True,
        ),
        User(
            username="supervisor",
            display_name="District Supervisor",
            password_hash=pwd,
            role=Role.SUPERVISOR,
            scope="all",
            can_view_identity=True,
        ),
        User(
            username="ai-agent",
            display_name="LokSetu AI agent (service account)",
            password_hash=pwd,
            role=Role.AGENT,
            scope="all",
        ),
    ]
    for d in db.scalars(select(Department).order_by(Department.department_id)):
        users.append(
            User(
                username=f"officer.{d.department_id.lower()}",
                display_name=f"Duty officer, {d.department_name}",
                password_hash=pwd,
                role=Role.OFFICER,
                department_id=d.department_id,
                scope="department",
                can_view_identity=d.department_id in IDENTITY_DEPARTMENTS,
            )
        )
    db.add_all(users)
    db.commit()
    log.info("Created %d demo accounts (see README for the sign-ins)", len(users))
    return len(users)

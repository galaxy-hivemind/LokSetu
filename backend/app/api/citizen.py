"""The signed-in citizen's own complaints."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.db import get_db
from app.models import Category, CitizenAccount, Grievance

router = APIRouter(prefix="/citizen", tags=["citizen"])


class MyComplaint(BaseModel):
    ref_no: str
    access_code: str  # theirs: it lets them open the tracking page without retyping it
    description: str
    category: str | None
    status: str
    taluka: str
    created_at: datetime
    sla_due_at: datetime


@router.get("/grievances", response_model=list[MyComplaint], summary="Complaints I filed")
def my_grievances(
    db: Session = Depends(get_db), account: CitizenAccount = Depends(auth.citizen_account)
):
    rows = db.scalars(
        select(Grievance)
        .where(Grievance.citizen_account_id == account.id)
        .order_by(Grievance.created_at.desc())
        .limit(100)
    ).all()
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    return [
        MyComplaint(
            ref_no=g.ref_no,
            access_code=g.access_code or "",
            description=g.description or g.original_text,
            category=(
                f"{cats[g.category_id].category} / {cats[g.category_id].subcategory}"
                if g.category_id in cats
                else None
            ),
            status=str(g.status),
            taluka=g.taluka,
            created_at=g.created_at,
            sla_due_at=g.sla_due_at,
        )
        for g in rows
    ]

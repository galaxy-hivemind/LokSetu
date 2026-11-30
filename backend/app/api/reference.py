"""Read-only reference data: Category Master, Department Directory, history search."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.auth import CurrentUser
from app.db import get_db
from app.embeddings import get_embedder
from app.models import Category, Department, HistoryCase
from app.observability import annotate, root_observe, trace_text
from app.schemas import (
    CategoryOut,
    DepartmentOut,
    HistoryCaseOut,
    HistoryMatchOut,
    HistorySearchIn,
    HistorySearchOut,
)
from app.vector_search import search_similar

router = APIRouter()


@router.get("/categories", response_model=list[CategoryOut], tags=["reference"])
def list_categories(sensitive: bool | None = None, db: Session = Depends(get_db)):
    stmt = select(Category).order_by(Category.category_id)
    if sensitive is not None:
        stmt = stmt.where(Category.sensitive == sensitive)
    return db.scalars(stmt).all()


@router.get("/categories/{category_id}", response_model=CategoryOut, tags=["reference"])
def get_category(category_id: str, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if cat is None:
        raise HTTPException(404, "Category not found")
    return cat


@router.get("/departments", response_model=list[DepartmentOut], tags=["reference"])
def list_departments(taluka: str | None = None, db: Session = Depends(get_db)):
    depts = db.scalars(select(Department).order_by(Department.department_id)).all()
    if taluka:
        depts = [d for d in depts if taluka in d.jurisdiction_talukas]
    return depts


@router.get("/departments/{department_id}", response_model=DepartmentOut, tags=["reference"])
def get_department(department_id: str, db: Session = Depends(get_db)):
    dept = db.get(Department, department_id)
    if dept is None:
        raise HTTPException(404, "Department not found")
    return dept


@router.get("/history", response_model=list[HistoryCaseOut], tags=["history"])
def list_history(
    category_id: str | None = None,
    taluka: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.staff),
):
    stmt = select(HistoryCase).order_by(HistoryCase.grievance_id)
    if category_id:
        stmt = stmt.where(HistoryCase.category_id == category_id)
    if taluka:
        stmt = stmt.where(HistoryCase.taluka == taluka)
    return db.scalars(stmt.limit(min(limit, 200)).offset(offset)).all()


@router.post("/history/search", response_model=HistorySearchOut, tags=["history"])
@root_observe(name="search-history", as_type="retriever", capture_input=False, capture_output=False)
def search_history(
    body: HistorySearchIn, db: Session = Depends(get_db), _: CurrentUser = Depends(auth.staff)
):
    """Top-k semantically similar past cases (Case Memory / RAG)."""
    annotate(
        input={
            "query": trace_text(body.query),
            "k": body.k,
            "filters": body.model_dump(exclude={"query", "k"}),
        }
    )
    embedder = get_embedder()
    matches = search_similar(
        db,
        body.query,
        k=body.k,
        category_id=body.category_id,
        taluka=body.taluka,
        embedder=embedder,
    )
    annotate(output=[{"id": m.case.grievance_id, "similarity": m.similarity} for m in matches])
    return HistorySearchOut(
        embedding_model=embedder.name,
        matches=[HistoryMatchOut(similarity=m.similarity, case=m.case) for m in matches],
    )

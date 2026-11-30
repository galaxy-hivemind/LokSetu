"""Photo evidence: citizens attach photos of the problem, officers attach photos of the fix.

Rules
- Every upload is re-encoded (see app/images.py), so location and camera data never reach storage.
- Citizens prove ownership with the complaint's access code; staff are limited to their department.
- Photos are private: they are served only to the owner (with the code) or in-scope staff, and are
  never cached.
- The AI before/after comparison is advice for an officer. It never changes a status, it is
  switched off for sensitive and identity-protected cases (photos may show people), and it is
  labelled as unverified everywhere it appears.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, auth, images
from app.agents.llm import get_llm
from app.api.grievances import _load_for_citizen, _load_scoped
from app.auth import CurrentUser
from app.db import get_db
from app.models import Actor, Category, Grievance, Photo, PhotoAssessment
from app.observability import annotate, root_observe, trace_text
from app.schemas import ActorContext, PhotoAssessmentOut, PhotoOut

router = APIRouter(tags=["photos"])

MAX_PHOTOS_PER_KIND = 4
MAX_ASSESSMENTS = 5
SENSITIVE_MESSAGE = (
    "Photo comparison by AI is switched off for sensitive and identity-protected cases, because "
    "photos can show people. Please compare the photos yourself."
)


async def _read(file: UploadFile) -> bytes:
    return await file.read(
        images.MAX_UPLOAD_BYTES + 1
    )  # one byte more than allowed is enough to refuse


def _store(
    db: Session,
    g: Grievance,
    raw: bytes,
    kind: str,
    by: str,
    caption: str | None,
    ctx: ActorContext,
) -> Photo:
    held = db.scalar(
        select(func.count())
        .select_from(Photo)
        .where(Photo.grievance_id == g.id, Photo.kind == kind)
    )
    if (held or 0) >= MAX_PHOTOS_PER_KIND:
        raise HTTPException(
            409, f"A complaint can have at most {MAX_PHOTOS_PER_KIND} {kind.lower()} photos"
        )
    try:
        img = images.sanitize(raw)
    except images.ImageRejected as exc:
        raise HTTPException(422, str(exc)) from exc
    photo = Photo(
        grievance_id=g.id,
        kind=kind,
        uploaded_by=by,
        content_type=img.content_type,
        data=img.data,
        size=len(img.data),
        width=img.width,
        height=img.height,
        sha256=img.sha256,
        caption=(caption or "").strip()[:200] or None,
    )
    db.add(photo)
    db.flush()
    audit.record(
        db, ctx, "add_photo", g.id, after={"photo_id": photo.id, "kind": kind, "size": photo.size}
    )
    db.commit()
    return photo


@router.post(
    "/grievances/{ref}/photos/citizen",
    response_model=PhotoOut,
    status_code=201,
    summary="Citizen: attach a photo of the problem (reference number plus access code)",
    dependencies=[Depends(auth.public_rate_limit)],
)
async def citizen_upload(
    ref: str,
    file: UploadFile = File(...),
    code: str = Form(min_length=4, max_length=12),
    caption: str | None = Form(default=None, max_length=200),
    db: Session = Depends(get_db),
):
    g = _load_for_citizen(db, ref, code)
    raw = await _read(file)
    return _store(db, g, raw, "BEFORE", "citizen", caption, ActorContext(actor=Actor.CITIZEN))


@router.post(
    "/grievances/{ref}/photos",
    response_model=PhotoOut,
    status_code=201,
    summary="Staff: attach a photo (default: of the finished work)",
)
async def staff_upload(
    ref: str,
    file: UploadFile = File(...),
    kind: str = Form(default="AFTER", pattern="^(BEFORE|AFTER)$"),
    caption: str | None = Form(default=None, max_length=200),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(auth.humans),
):
    g = _load_scoped(db, ref, user)
    raw = await _read(file)
    return _store(db, g, raw, kind, user.username, caption, auth.actor_for(user, None))


@router.get("/grievances/{ref}/photos", response_model=list[PhotoOut], summary="Staff: list photos")
def list_photos(ref: str, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)):
    g = _load_scoped(db, ref, user)
    return db.scalars(select(Photo).where(Photo.grievance_id == g.id).order_by(Photo.id)).all()


@router.get(
    "/grievances/{ref}/photos/citizen",
    response_model=list[PhotoOut],
    summary="Citizen: list the photos of your complaint",
)
def citizen_list(
    ref: str, code: str = Query(min_length=4, max_length=12), db: Session = Depends(get_db)
):
    g = _load_for_citizen(db, ref, code)
    return db.scalars(select(Photo).where(Photo.grievance_id == g.id).order_by(Photo.id)).all()


@router.get(
    "/photos/{photo_id}", summary="The photo itself (in-scope staff, or the owner with the code)"
)
def get_photo(
    photo_id: int,
    code: str | None = Query(default=None, max_length=12),
    user: CurrentUser | None = Depends(auth.optional_user),
    db: Session = Depends(get_db),
):
    photo = db.get(Photo, photo_id)
    g = db.get(Grievance, photo.grievance_id) if photo else None
    if photo is None or g is None:
        raise HTTPException(404, "Photo not found")
    if user is not None:
        if user.role not in ("officer", "supervisor", "admin", "agent"):
            raise HTTPException(403, "Your role is not allowed to do this")
        auth.ensure_scope(user, g)
    elif code is None:
        raise HTTPException(401, "Sign in, or give the complaint's access code")
    elif not auth.codes_match(code, g.access_code):
        raise HTTPException(404, "Photo not found")
    return Response(
        content=photo.data,
        media_type=photo.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


@root_observe(
    name="assess-photo-evidence", as_type="agent", capture_input=False, capture_output=False
)
def _assess(db: Session, g: Grievance, user: CurrentUser) -> PhotoAssessment:
    photos = db.scalars(select(Photo).where(Photo.grievance_id == g.id).order_by(Photo.id)).all()
    before = [p for p in photos if p.kind == "BEFORE"]
    after = [p for p in photos if p.kind == "AFTER"]
    if not before or not after:
        raise HTTPException(422, "Add at least one before photo and one after photo first")
    if (
        db.scalar(
            select(func.count())
            .select_from(PhotoAssessment)
            .where(PhotoAssessment.grievance_id == g.id)
        )
        or 0
    ) >= MAX_ASSESSMENTS:
        raise HTTPException(409, "The limit of AI comparisons for this complaint has been reached")
    llm = get_llm()
    if llm is None:
        raise HTTPException(503, "Photo comparison needs the AI model, which is not configured")
    cat = db.get(Category, g.category_id)
    annotate(
        input={
            "ref_no": g.ref_no,
            "before": len(before),
            "after": len(after),
            "text": trace_text(g.description),
        },
    )
    verdict = llm.compare_photos(
        g.description,
        f"{cat.category} / {cat.subcategory}" if cat else g.category_id,
        [(p.data, p.content_type) for p in before],
        [(p.data, p.content_type) for p in after],
    )
    if verdict is None:
        raise HTTPException(503, "The AI could not compare the photos right now. Please try again.")
    model = getattr(llm, "last_model", None) or llm.name
    row = PhotoAssessment(
        grievance_id=g.id,
        before_photo_ids=[p.id for p in before],
        after_photo_ids=[p.id for p in after],
        model=model,
        result=verdict.model_dump(),
        requested_by=user.username,
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        ActorContext(
            actor=Actor.AI_SYSTEM,
            model=model,
            confidence=verdict.confidence,
            reasoning=f"Photo comparison requested by {user.username}: {verdict.after_status}. "
            f"{verdict.observations}"[:1000],
        ),
        "photo_assessment",
        g.id,
        after={"assessment_id": row.id, "after_status": verdict.after_status},
    )
    db.commit()
    annotate(output={"after_status": verdict.after_status, "confidence": verdict.confidence})
    return row


@router.post(
    "/grievances/{ref}/photos/assess",
    response_model=PhotoAssessmentOut,
    summary="Officer: ask the AI to compare before and after photos (advice only)",
)
def assess(ref: str, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.humans)):
    g = _load_scoped(db, ref, user)
    if g.sensitive or g.identity_hiding:
        raise HTTPException(403, SENSITIVE_MESSAGE)
    return _assess(db, g, user)

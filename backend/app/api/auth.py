"""Sign-in and account management."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, google_auth
from app.auth import CurrentUser
from app.config import demo_sign_in_enabled
from app.db import get_db
from app.models import CitizenAccount, Department, Role, User, as_utc, utcnow
from app.schemas import (
    CitizenOut,
    CitizenTokenOut,
    DemoAccount,
    DemoAccounts,
    DemoStaffIn,
    GoogleLoginIn,
    LoginIn,
    PasswordChange,
    TokenOut,
    UserCreate,
    UserOut,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut, summary="Sign in with a username and password")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    keys = [f"user:{body.username.strip().lower()}", f"ip:{ip}"]
    for k in keys:
        auth.check_login_allowed(k)
    user = auth.authenticate(db, body.username, body.password, body.portal)
    if user is None:
        for k in keys:
            auth.record_login_failure(k)
        # The same message for an unknown user and a wrong password.
        raise HTTPException(401, "Wrong username or password")
    for k in keys:
        auth.clear_login_failures(k)
    token, ttl = auth.create_token(user)
    return TokenOut(access_token=token, expires_in=ttl, user=UserOut.model_validate(user))


@router.post(
    "/google",
    response_model=CitizenTokenOut,
    summary="Citizen sign-in: exchange a Google ID token for a LokSetu session",
)
def google_login(body: GoogleLoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    auth.check_login_allowed(f"google:{ip}")
    try:
        claims = google_auth.verify_id_token(body.credential)
    except HTTPException as exc:
        if exc.status_code == 401:
            auth.record_login_failure(f"google:{ip}")
        raise
    account = db.scalar(select(CitizenAccount).where(CitizenAccount.google_sub == claims["sub"]))
    if account is None:
        account = CitizenAccount(google_sub=claims["sub"], email=claims["email"].lower())
        db.add(account)
    account.email = claims["email"].lower()
    account.name = (claims.get("name") or claims["email"].split("@")[0])[:200]
    account.picture = (claims.get("picture") or "")[:500] or None
    account.last_login = as_utc(utcnow())
    db.commit()
    token, ttl = auth.create_citizen_token(account)
    return CitizenTokenOut(
        access_token=token, expires_in=ttl, citizen=CitizenOut.model_validate(account)
    )


# ---------------------------------------------------------------- demo sign-in (no password)

DEMO_CITIZEN = {
    "google_sub": "demo-citizen-rajhans-magar",
    "email": "rajhans.magar@demo.invalid",  # .invalid: never a real inbox
    "name": "Rajhans Magar",
}


def _demo_on() -> None:
    if not demo_sign_in_enabled():
        raise HTTPException(404, "Demo sign-in is not enabled on this server")


def _demo_staff(db: Session) -> list[User]:
    """The seeded demo accounts that may be entered with one click. Never the AI service account."""
    rows = db.scalars(
        select(User).where(
            User.active.is_(True),
            (User.username.like("officer.%")) | (User.username.in_(["supervisor", "admin"])),
        )
    ).all()
    return [u for u in rows if u.role != Role.AGENT]


@router.get("/demo", response_model=DemoAccounts, summary="Demo accounts for one-click sign-in")
def demo_accounts(db: Session = Depends(get_db)):
    _demo_on()
    depts = {d.department_id: d.department_name for d in db.scalars(select(Department))}
    staff = sorted(
        _demo_staff(db),
        key=lambda u: (u.department_id or "", u.username != "supervisor", u.username),
    )
    out = DemoAccounts(citizen_name=DEMO_CITIZEN["name"])
    for u in staff:
        item = DemoAccount(
            username=u.username,
            display_name=u.display_name,
            role=str(u.role),
            department_id=u.department_id,
            department_name=depts.get(u.department_id or ""),
        )
        (out.officers if u.role == Role.OFFICER else out.supervisors).append(item)
    return out


@router.post(
    "/demo/staff",
    response_model=TokenOut,
    summary="Demo: sign in as a demo officer, supervisor or admin",
    dependencies=[Depends(auth.public_rate_limit)],
)
def demo_staff_login(body: DemoStaffIn, db: Session = Depends(get_db)):
    _demo_on()
    user = next((u for u in _demo_staff(db) if u.username == body.username), None)
    if user is None or str(user.role) not in auth.PORTAL_ROLES[body.portal]:
        raise HTTPException(404, "No such demo account for this portal")
    user.last_login = as_utc(utcnow())
    db.commit()
    token, ttl = auth.create_token(user)
    return TokenOut(access_token=token, expires_in=ttl, user=UserOut.model_validate(user))


@router.post(
    "/demo/citizen",
    response_model=CitizenTokenOut,
    summary="Demo: sign in as the demo citizen",
    dependencies=[Depends(auth.public_rate_limit)],
)
def demo_citizen_login(db: Session = Depends(get_db)):
    _demo_on()
    sub = DEMO_CITIZEN["google_sub"]
    account = db.scalar(select(CitizenAccount).where(CitizenAccount.google_sub == sub))
    if account is None:
        account = CitizenAccount(**DEMO_CITIZEN)
        db.add(account)
    account.last_login = as_utc(utcnow())
    db.commit()
    token, ttl = auth.create_citizen_token(account)
    return CitizenTokenOut(
        access_token=token, expires_in=ttl, citizen=CitizenOut.model_validate(account)
    )


@router.get("/citizen/me", response_model=CitizenOut, summary="The signed-in citizen")
def citizen_me(account: CitizenAccount = Depends(auth.citizen_account)):
    return account


@router.get("/me", response_model=UserOut, summary="The signed-in user")
def me(user: CurrentUser = Depends(auth.current_user), db: Session = Depends(get_db)):
    return db.get(User, user.id)


@router.post("/password", status_code=204, summary="Change your own password")
def change_password(
    body: PasswordChange,
    user: CurrentUser = Depends(auth.current_user),
    db: Session = Depends(get_db),
):
    row = db.get(User, user.id)
    if not auth.verify_password(body.current_password, row.password_hash):
        raise HTTPException(403, "The current password is wrong")
    row.password_hash = auth.hash_password(body.new_password)
    db.commit()


@router.get("/users", response_model=list[UserOut], summary="Admin: list accounts")
def list_users(_: CurrentUser = Depends(auth.admin_only), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.role, User.username)).all()


@router.post("/users", response_model=UserOut, status_code=201, summary="Admin: create an account")
def create_user(
    body: UserCreate, _: CurrentUser = Depends(auth.admin_only), db: Session = Depends(get_db)
):
    if auth.find_user(db, body.username):
        raise HTTPException(409, "That username is taken")
    if body.role == "officer":
        if not body.department_id or db.get(Department, body.department_id) is None:
            raise HTTPException(422, "An officer needs a valid department_id")
    user = User(
        username=body.username,
        display_name=body.display_name,
        password_hash=auth.hash_password(body.password),
        role=body.role,
        department_id=body.department_id,
        scope=body.scope,
        can_view_identity=body.can_view_identity,
    )
    db.add(user)
    db.commit()
    return user


@router.patch(
    "/users/{user_id}", response_model=UserOut, summary="Admin: deactivate or reset a password"
)
def update_user(
    user_id: int,
    body: UserUpdate,
    admin: CurrentUser = Depends(auth.admin_only),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if body.active is not None:
        if user.id == admin.id and not body.active:
            raise HTTPException(422, "You cannot deactivate your own account")
        user.active = body.active
    if body.password:
        user.password_hash = auth.hash_password(body.password)
    db.commit()
    return user

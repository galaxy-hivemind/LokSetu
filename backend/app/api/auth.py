"""Sign-in and account management."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, google_auth
from app.auth import CurrentUser
from app.db import get_db
from app.models import CitizenAccount, Department, User, as_utc, utcnow
from app.schemas import (
    CitizenOut,
    CitizenTokenOut,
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

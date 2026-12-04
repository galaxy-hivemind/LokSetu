"""Sign-in, roles and what each role may do.

Roles
  officer     handles complaints. Sees only their department's cases unless `scope == "all"`.
              Sees citizen identity only for identity-hiding categories when `can_view_identity`.
  supervisor  sees every case and every identity, runs scans, reads insights.
  admin       everything a supervisor can, plus user management.
  agent       service account for the AI agent calling the HTTP API. May act as AI_SYSTEM.

Citizens sign in with Google (a separate account table and token role, "citizen", that never
opens a staff route). Each complaint also has an access code so it can be followed from a link.

Human requests never choose their own actor. The audit entry is derived from the signed-in user,
so an officer cannot record an action as the AI (or as another officer).
"""

import base64
import hashlib
import hmac
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Actor, CitizenAccount, Grievance, Role, User, as_utc, utcnow
from app.schemas import ActorContext

log = logging.getLogger(__name__)
_bearer = HTTPBearer(auto_error=False)
ALGORITHM = "HS256"

# ---------------------------------------------------------------- passwords (scrypt)

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    b64 = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
    return f"scrypt${_N}${_R}${_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        calc = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=32,
        )
        return hmac.compare_digest(calc, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


# A real hash to compare against when the username is unknown, so timing does not reveal
# which usernames exist.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(12))

# ---------------------------------------------------------------- tokens

_secret: str | None = None


def jwt_secret() -> str:
    global _secret
    if _secret is None:
        configured = get_settings().jwt_secret
        if configured:
            _secret = configured
        elif get_settings().environment == "production":
            raise RuntimeError("JWT_SECRET must be set when ENVIRONMENT=production")
        else:
            _secret = secrets.token_urlsafe(48)
            log.warning(
                "JWT_SECRET is not set: using a random one. Tokens stop working on restart."
            )
    return _secret


def create_token(user: User) -> tuple[str, int]:
    hours = get_settings().jwt_hours
    now = utcnow()
    exp = now + timedelta(hours=hours)
    token = jwt.encode(
        {"sub": str(user.id), "role": user.role, "iat": now, "exp": exp},
        jwt_secret(),
        algorithm=ALGORITHM,
    )
    return token, hours * 3600


CITIZEN_ROLE = "citizen"


def create_citizen_token(account: CitizenAccount) -> tuple[str, int]:
    hours = get_settings().jwt_hours
    now = utcnow()
    token = jwt.encode(
        {
            "sub": f"c{account.id}",
            "role": CITIZEN_ROLE,
            "iat": now,
            "exp": now + timedelta(hours=hours),
        },
        jwt_secret(),
        algorithm=ALGORITHM,
    )
    return token, hours * 3600


# ---------------------------------------------------------------- login throttling

_MAX_FAILURES = 5
_WINDOW = 15 * 60
_failures: dict[str, list[float]] = {}
_lock = threading.Lock()


def check_login_allowed(key: str) -> None:
    now = time.monotonic()
    with _lock:
        recent = [t for t in _failures.get(key, []) if now - t < _WINDOW]
        _failures[key] = recent
        if len(recent) >= _MAX_FAILURES:
            wait = int(_WINDOW - (now - recent[0])) // 60 + 1
            raise HTTPException(
                429, f"Too many failed sign-ins. Try again in about {wait} minute(s)."
            )


def record_login_failure(key: str) -> None:
    with _lock:
        _failures.setdefault(key, []).append(time.monotonic())


def clear_login_failures(key: str) -> None:
    with _lock:
        _failures.pop(key, None)


def reset_throttle() -> None:  # used by tests
    with _lock:
        _failures.clear()
        _hits.clear()


# ---------------------------------------------------------------- per-IP limit for public routes

_hits: dict[str, list[float]] = {}


def public_rate_limit(request: Request) -> None:
    limit = get_settings().public_rate_limit_per_minute
    if limit <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _lock:
        recent = [t for t in _hits.get(ip, []) if now - t < 60]
        if len(recent) >= limit:
            _hits[ip] = recent
            raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
        recent.append(now)
        _hits[ip] = recent


# ---------------------------------------------------------------- current user


@dataclass
class CurrentUser:
    id: int
    username: str
    display_name: str
    role: str
    department_id: str | None
    scope: str
    can_view_identity: bool

    @property
    def is_agent(self) -> bool:
        return self.role == Role.AGENT

    @property
    def is_leadership(self) -> bool:
        return self.role in (Role.SUPERVISOR, Role.ADMIN)


def _unauthorised(detail: str = "Sign in to continue") -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> CurrentUser | None:
    if creds is None:
        return None
    try:
        claims = jwt.decode(creds.credentials, jwt_secret(), algorithms=[ALGORITHM])
        if claims.get("role") == CITIZEN_ROLE:
            return None  # a citizen's token is never a staff identity
        user = db.get(User, int(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorised("Your session is not valid. Please sign in again.") from None
    if user is None or not user.active:
        raise _unauthorised("This account is not active")
    return CurrentUser(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        department_id=user.department_id,
        scope=user.scope,
        can_view_identity=user.can_view_identity,
    )


def current_user(user: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise _unauthorised()
    return user


def citizen_account(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> CitizenAccount:
    """The signed-in citizen. Staff tokens are refused: the portals are separate."""
    if creds is None:
        raise _unauthorised("Sign in with Google to continue")
    try:
        claims = jwt.decode(creds.credentials, jwt_secret(), algorithms=[ALGORITHM])
        role = claims.get("role")
        account = (
            db.get(CitizenAccount, int(str(claims["sub"])[1:])) if role == CITIZEN_ROLE else None
        )
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorised("Your session is not valid. Please sign in again.") from None
    if role != CITIZEN_ROLE:
        raise HTTPException(403, "This is the citizens' portal. Staff use their own portal.")
    if account is None:
        raise _unauthorised("Your session is not valid. Please sign in again.")
    return account


def require(*roles: Role):
    allowed = {str(r) for r in roles}

    def dependency(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in allowed:
            raise HTTPException(403, "Your role is not allowed to do this")
        return user

    return dependency


# Who may use which kind of endpoint.
staff = require(Role.OFFICER, Role.SUPERVISOR, Role.ADMIN, Role.AGENT)
humans = require(Role.OFFICER, Role.SUPERVISOR, Role.ADMIN)
leadership = require(Role.SUPERVISOR, Role.ADMIN)
admin_only = require(Role.ADMIN)


# ---------------------------------------------------------------- scope and identity


def in_scope(user: CurrentUser, g: Grievance) -> bool:
    if user.is_leadership or user.is_agent or user.scope == "all":
        return True
    return user.department_id is not None and g.department_id == user.department_id


def ensure_scope(user: CurrentUser, g: Grievance) -> None:
    if not in_scope(user, g):
        raise HTTPException(403, "This case belongs to another department")


def can_see_identity(user: CurrentUser, g: Grievance) -> bool:
    if user.is_leadership:
        return True
    if user.is_agent:
        return False
    return user.can_view_identity and in_scope(user, g)


def actor_for(user: CurrentUser, body_ctx: ActorContext | None) -> ActorContext:
    """The actor recorded in the audit trail.

    Humans are always recorded as themselves. Only the agent service account may name an AI
    actor, and it may not claim to be a human.
    """
    if user.is_agent:
        if body_ctx is None or body_ctx.actor not in (Actor.AI_SYSTEM, Actor.SYSTEM_SCHEDULER):
            raise HTTPException(
                403, "The agent account may only act as AI_SYSTEM or SYSTEM_SCHEDULER"
            )
        return body_ctx
    return ActorContext(actor=Actor.HUMAN_OFFICER, actor_id=user.username)


# ---------------------------------------------------------------- citizen access codes

_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L


def new_access_code(numeric: bool = False) -> str:
    """Six characters. Phone callers get digits only, because a keypad has no letters."""
    alphabet = "0123456789" if numeric else _CODE_ALPHABET
    return "".join(secrets.choice(alphabet) for _ in range(6))


def codes_match(given: str | None, stored: str | None) -> bool:
    if not given or not stored:
        return False
    return hmac.compare_digest(given.strip().upper().replace(" ", ""), stored)


# ---------------------------------------------------------------- accounts


def find_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username.strip().lower()))


PORTAL_ROLES = {
    "officer": {str(Role.OFFICER)},
    "supervisor": {str(Role.SUPERVISOR), str(Role.ADMIN)},
}


def authenticate(
    db: Session, username: str, password: str, portal: str | None = None
) -> User | None:
    user = find_user(db, username)
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not (user and ok and user.active):
        return None
    # A correct password for the wrong portal is refused with the same message as a wrong one.
    if portal is not None and user.role not in PORTAL_ROLES[portal]:
        return None
    user.last_login = as_utc(utcnow())
    db.commit()
    return user

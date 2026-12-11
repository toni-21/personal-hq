import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from zoneinfo import available_timezones

from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import Connection, or_, select

from app import database
from app import owner as db

path = "/api/auth"
router = APIRouter(prefix=path)
cookie = "hq_session"
# Cover every owner API route, not just authentication.
cookie_path = "/api"
# The owner asked for explicit sign-out only. Keep a long-lived session until
# logout or password reset; the laptop remains the trust boundary.
lifetime = timedelta(days=3650)
zones = available_timezones() - {"localtime"}
Theme = Literal["dark", "light"]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]
Password = Annotated[str, Field(min_length=1)]


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Empty):
    username: Name
    password: Password

    @field_validator("username")
    @classmethod
    def printable(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Invalid username")
        return value


class Setup(Login):
    code: str = Field(min_length=1, max_length=128)
    theme: Theme


class ThemeChange(Empty):
    theme: Theme


class Preferences(Empty):
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    theme: Theme
    locale: Literal["en-GB", "en-US"]
    timezone: str

    @field_validator("display_name")
    @classmethod
    def printable(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Invalid display name")
        return value

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        if value not in zones:
            raise ValueError("Invalid time zone")
        return value


class Profile(Preferences):
    username: str


class State(BaseModel):
    setup: bool
    profile: Profile | None = None


def trusted(request: Request) -> bool:
    port = os.getenv("HQ_WEB_PORT", "3000")
    origins = {
        f"{scheme}://{host}{suffix}"
        for host in ("localhost", "127.0.0.1")
        for scheme in ("http", "https")
        for suffix in (
            ("",)
            if (scheme, port) in (("http", "80"), ("https", "443"))
            else (":" + port,)
        )
    }
    configured = os.getenv("HQ_WEB_ORIGIN", "").strip().rstrip("/")
    if configured:
        origins.add(configured)
    origin = request.headers.getlist("origin")
    if origin and (len(origin) != 1 or origin[0] not in origins):
        return False
    return request.method == "GET" or bool(
        origin
        and request.headers.getlist("x-hq-request") == ["1"]
        and request.headers.get("content-type", "").split(";")[0].strip().lower()
        == "application/json"
    )


def secure(request: Request) -> bool:
    configured = os.getenv("HQ_WEB_ORIGIN", "").strip()
    return (
        request.url.scheme == "https"
        or request.headers.get("origin", "").startswith("https://")
        or configured.startswith("https://")
    )


def issue(request: Request, response: Response, token: str) -> None:
    # Remove the pre-1.3 cookie scoped to /api/auth. Browsers send both when
    # the paths overlap, and the legacy token shadows the current one.
    response.delete_cookie(
        cookie,
        path=path,
        httponly=True,
        secure=secure(request),
        samesite="lax",
    )
    response.set_cookie(
        cookie,
        token,
        max_age=int(lifetime.total_seconds()),
        path=cookie_path,
        httponly=True,
        secure=secure(request),
        samesite="lax",
    )


def current(request: Request) -> str:
    return db.digest(request.cookies.get(cookie, ""))


def utc(value: datetime) -> datetime:
    # SQLite test databases return naive UTC timestamps.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def expiry(conn: Connection, request: Request) -> datetime | None:
    value = conn.scalar(
        select(db.sessions.c.expires_at).where(db.sessions.c.digest == current(request))
    )
    return utc(value) if value else None


def require(request: Request, conn: Connection) -> None:
    end = expiry(conn, request)
    if not end or end <= datetime.now(UTC):
        raise HTTPException(401, "Sign in again.")


def profile(conn: Connection) -> State:
    row = (
        conn.execute(select(*(db.account.c[key] for key in Profile.model_fields)))
        .mappings()
        .one()
    )
    return State(setup=False, profile=Profile.model_validate(dict(row)))


@router.get("/state")
def state(request: Request) -> State:
    with database.engine().begin() as conn:
        db.lock(conn)
        end = expiry(conn, request)
        if end and end > datetime.now(UTC):
            return profile(conn)
        return State(setup=not conn.scalar(select(db.account.c.id)))


def denied(seconds: int) -> JSONResponse:
    return JSONResponse(
        {"detail": "Too many attempts. Try again in a minute."},
        429,
        headers={"Retry-After": str(seconds)},
    )


def authenticate(
    request: Request, response: Response, data: Login
) -> State | JSONResponse:
    with database.engine().begin() as conn:
        gate = db.lock(conn)
        now = datetime.now(UTC)
        row = conn.execute(select(db.account)).mappings().one_or_none()
        if isinstance(data, Setup) and row:
            raise HTTPException(409, "Owner already configured.")
        if gate.blocked_until and utc(gate.blocked_until) > now:
            return denied(int((utc(gate.blocked_until) - now).total_seconds()) + 1)
        valid = False
        if isinstance(data, Setup):
            valid = bool(
                gate.setup_expires_at
                and utc(gate.setup_expires_at) > now
                and secrets.compare_digest(db.digest(data.code), gate.setup_digest)
            )
        elif row:
            try:
                valid = (
                    db.hasher.verify(row.password_hash, data.password)
                    and row.username.casefold() == data.username.casefold()
                )
            except VerifyMismatchError:
                pass
        if not valid:
            # Return normally so failed attempts commit.
            if gate.failures >= 4:
                conn.execute(
                    db.access.update().values(
                        failures=0, blocked_until=now + timedelta(minutes=1)
                    )
                )
                return denied(60)
            conn.execute(db.access.update().values(failures=gate.failures + 1))
            return JSONResponse(
                {
                    "detail": "Invalid or expired setup code."
                    if isinstance(data, Setup)
                    else "Invalid username or password."
                },
                401,
            )
        if isinstance(data, Setup):
            conn.execute(
                db.account.insert().values(
                    id=1,
                    username=data.username,
                    password_hash=db.hasher.hash(data.password),
                    display_name=data.username,
                    theme=data.theme,
                    locale="en-GB",
                    timezone="Europe/London",
                )
            )
        conn.execute(
            db.access.update().values(
                setup_digest=None, setup_expires_at=None, **db.clear
            )
        )
        conn.execute(
            db.sessions.delete().where(
                or_(
                    db.sessions.c.digest == current(request),
                    db.sessions.c.expires_at <= now,
                )
            )
        )
        token = secrets.token_urlsafe(32)
        conn.execute(
            db.sessions.insert().values(
                digest=db.digest(token), expires_at=now + lifetime
            )
        )
        issue(request, response, token)
        return profile(conn)


@router.post("/setup", response_model=State)
def setup(request: Request, response: Response, data: Setup) -> State | JSONResponse:
    return authenticate(request, response, data)


@router.post("/login", response_model=State)
def login(request: Request, response: Response, data: Login) -> State | JSONResponse:
    return authenticate(request, response, data)


def change(
    request: Request,
    response: Response,
    action: Literal["logout", "activity", "profile"],
    preferences: Preferences | ThemeChange | None = None,
) -> State:
    with database.engine().begin() as conn:
        db.lock(conn)
        end = expiry(conn, request)
        now = datetime.now(UTC)
        if not end or end <= now:
            raise HTTPException(401, "Sign in again.")
        match = db.sessions.c.digest == current(request)
        if action == "logout":
            conn.execute(db.sessions.delete().where(match))
            for old_path in (cookie_path, path):
                response.delete_cookie(
                    cookie,
                    path=old_path,
                    httponly=True,
                    secure=secure(request),
                    samesite="lax",
                )
            return State(setup=False)
        if preferences:
            conn.execute(db.account.update().values(**preferences.model_dump()))
        if end <= now + lifetime - timedelta(days=1):
            conn.execute(
                db.sessions.update().where(match).values(expires_at=now + lifetime)
            )
            issue(request, response, request.cookies[cookie])
        return profile(conn)


@router.post("/activity")
def activity(request: Request, response: Response, data: Empty) -> State:
    return change(request, response, "activity")


@router.post("/profile")
def edit(
    request: Request, response: Response, data: Preferences | ThemeChange
) -> State:
    return change(request, response, "profile", data)


@router.post("/logout")
def logout(request: Request, response: Response, data: Empty) -> State:
    return change(request, response, "logout")

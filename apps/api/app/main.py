import logging
import os

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import (
    ai,
    ai_pages,
    auth,
    endeavours,
    finance,
    memories,
    notes,
    playbooks,
    reports,
    telegram,
    travel,
)
from app.database import engine

app = FastAPI(title="Personal HQ", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.include_router(endeavours.router)
app.include_router(endeavours.items_router)
app.include_router(ai.router)
app.include_router(playbooks.router)
app.include_router(ai_pages.router)
app.include_router(notes.router)
app.include_router(memories.router)
app.include_router(reports.reports_router)
app.include_router(reports.automation_router)
app.include_router(telegram.router)
app.include_router(finance.router)
app.include_router(travel.router)


@app.on_event("startup")
def start_telegram_bot() -> None:
    telegram.start()


@app.on_event("shutdown")
async def stop_telegram_bot() -> None:
    await telegram.stop()


app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        host.strip()
        for host in os.getenv("HQ_ALLOWED_HOSTS", "localhost,127.0.0.1,api").split(",")
        if host.strip()
    ],
    www_redirect=False,
)


def _field_name(location: tuple[object, ...]) -> str:
    name = ""
    for part in location:
        if part == "body":
            continue
        text = str(part)
        if text.isdigit():
            name += f"[{text}]"
        else:
            name += f".{text}" if name else text
    return name or "request"


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> Response:
    details: list[str] = []
    errors: list[dict[str, str]] = []
    for error in exc.errors()[:6]:
        field = _field_name(tuple(error.get("loc", ())))
        message = str(error.get("msg", "Invalid value")).replace("Value error, ", "")[
            :240
        ]
        details.append(f"{field}: {message}")
        errors.append({"field": field, "message": message})
    detail = "; ".join(details)[:600] or "Check the supplied fields."
    return JSONResponse({"detail": detail, "errors": errors}, 422)


@app.middleware("http")
async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    if not auth.trusted(request):
        result: Response = JSONResponse({"detail": "Request denied."}, 403)
    else:
        try:
            result = await call_next(request)
        except (SQLAlchemyError, ValidationError) as exc:
            log.warning("Owner service unavailable (%s)", type(exc).__name__)
            result = JSONResponse({"detail": "Owner service unavailable."}, 503)
    result.headers["Cache-Control"] = "no-store"
    return result


log = logging.getLogger("uvicorn.error")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def probe() -> bool:
    with engine().connect() as conn:
        return bool(
            conn.scalar(
                text(
                    """SELECT to_regclass('public.alembic_version') IS NOT NULL
                    AND EXISTS (SELECT 1 FROM owner_access WHERE id=1)
                    AND to_regclass('public.owner_account') IS NOT NULL
                    AND to_regclass('public.owner_session') IS NOT NULL
                    AND to_regclass('public.endeavours') IS NOT NULL
                    AND to_regclass('public.endeavour_items') IS NOT NULL
                    AND to_regclass('public.endeavour_links') IS NOT NULL
                    AND to_regclass('public.commitment_checkins') IS NOT NULL
                    AND to_regclass('public.ai_audit') IS NOT NULL
                    AND to_regclass('public.ai_focus') IS NOT NULL
                    AND to_regclass('public.reports') IS NOT NULL
                    AND to_regclass('public.automation_failures') IS NOT NULL
                    AND to_regclass('public.telegram_messages') IS NOT NULL
                    AND to_regclass('public.telegram_state') IS NOT NULL
                    AND to_regclass('public.finance_entries') IS NOT NULL
                    AND to_regclass('public.finance_budgets') IS NOT NULL
                    AND to_regclass('public.finance_goals') IS NOT NULL
                    AND to_regclass('public.finance_accounts') IS NOT NULL
                    AND to_regclass('public.finance_transactions') IS NOT NULL
                    AND to_regclass('public.finance_budget_periods') IS NOT NULL
                    AND to_regclass('public.trips') IS NOT NULL"""
                )
            )
        )


@app.get("/ready")
def ready(response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    try:
        if probe():
            return {"status": "ready"}
    except (SQLAlchemyError, ValidationError) as exc:
        log.warning("Database unavailable (%s)", type(exc).__name__)
    response.status_code = 503
    return {"status": "unavailable"}

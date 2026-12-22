"""Все ошибки REST - application/problem+json, RFC 9457 (API-01).

В 500 и 503 нет трассировки, текста SQL и адресов подключения (SEC-12).
"""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from errors import ServiceError

log = logging.getLogger("api.problem")

BASE = "https://example.com/problems/"

# код ошибки -> (статус, заголовок)
PROBLEMS: dict[str, tuple[int, str]] = {
    "validation-error": (422, "Validation Failed"),
    "unauthorized": (401, "Unauthorized"),
    "invalid-credentials": (401, "Unauthorized"),
    "forbidden": (403, "Forbidden"),
    "not-found": (404, "Not Found"),
    "method-not-allowed": (405, "Method Not Allowed"),
    "rate-limited": (429, "Too Many Requests"),
    "email-taken": (409, "Email Already Taken"),
    "already-enrolled": (409, "Already Enrolled"),
    "course-id-taken": (409, "Course Id Taken"),
    "course-has-enrollments": (409, "Course Has Enrollments"),
    "course-not-found": (404, "Course Not Found"),
    "student-not-found": (404, "Student Not Found"),
    "enrollment-not-found": (404, "Enrollment Not Found"),
    "lesson-not-found": (404, "Lesson Not Found"),
    "video-not-found": (404, "Video Not Found"),
    "video-too-large": (413, "Video Too Large"),
    "unsupported-video-type": (415, "Unsupported Video Type"),
    "range-not-satisfiable": (416, "Range Not Satisfiable"),
    "ai-bad-response": (502, "AI Bad Response"),
    "ai-unavailable": (503, "AI Unavailable"),
    "database-unavailable": (503, "Service Unavailable"),
    "internal-error": (500, "Internal Server Error"),
}

STATUS_CODES = {
    401: "unauthorized",
    403: "forbidden",
    404: "not-found",
    405: "method-not-allowed",
    413: "video-too-large",
    415: "unsupported-video-type",
    429: "rate-limited",
}


def problem(
    request: Request,
    code: str,
    detail: str | None = None,
    *,
    status: int | None = None,
    headers: dict[str, str] | None = None,
    errors: list[dict] | None = None,
) -> JSONResponse:
    default_status, title = PROBLEMS.get(code, (status or 500, HTTPStatus(status or 500).phrase))
    status = status or default_status
    body: dict = {"type": BASE + code, "title": title, "status": status}
    if detail:
        body["detail"] = detail
    body["instance"] = request.url.path
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(body, status_code=status, headers=headers, media_type="application/problem+json")


def _log_denial(request: Request, status: int) -> None:
    # SEC-12: отказы 401, 403, 429 пишутся в stdout с временем и номером пользователя
    if status in (401, 403, 429):
        user = getattr(request.state, "user", None)
        who = f"user={user.id}" if user else "user=anonymous"
        log.warning("denied status=%d %s %s %s", status, request.method, request.url.path, who)


def install(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def on_service_error(request: Request, exc: ServiceError):
        status = PROBLEMS.get(exc.code, (400, ""))[0]
        _log_denial(request, status)
        return problem(request, exc.code, exc.message, headers=exc.headers, errors=exc.errors)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(request: Request, exc: RequestValidationError):
        errors = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", ())]
            field = ".".join(loc[1:]) if len(loc) > 1 else (loc[0] if loc else "")
            errors.append({"field": field or "body", "message": err.get("msg", "invalid value")})
        return problem(request, "validation-error", f"{len(errors)} invalid value(s) in the request", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(request: Request, exc: StarletteHTTPException):
        status = exc.status_code
        _log_denial(request, status)
        code = STATUS_CODES.get(status, "not-found" if status == 404 else "")
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail != HTTPStatus(status).phrase else None
        if code:
            return problem(request, code, detail, status=status, headers=exc.headers)
        return problem(request, f"http-{status}", detail, status=status, headers=exc.headers)

    @app.exception_handler(OperationalError)
    async def on_db_down(request: Request, exc: OperationalError):
        log.error("database unavailable: %s", type(exc.orig).__name__ if exc.orig else "OperationalError")
        return problem(request, "database-unavailable", "База данных недоступна, попробуйте позже")

    @app.exception_handler(DBAPIError)
    async def on_db_error(request: Request, exc: DBAPIError):
        if exc.connection_invalidated:
            log.error("database connection lost")
            return problem(request, "database-unavailable", "База данных недоступна, попробуйте позже")
        log.exception("database error")
        return problem(request, "internal-error", "Внутренняя ошибка сервера")

    @app.exception_handler(Exception)
    async def on_unexpected(request: Request, exc: Exception):
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return problem(request, "internal-error", "Внутренняя ошибка сервера")

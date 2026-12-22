import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import counter
import problem
import videos
from config import settings
from db import SessionLocal
from graphql_api import make_router
from realtime import hub
from routers import assistant, auth, courses, lessons, people, ws

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("api")


class RedactQuery(logging.Filter):
    """uvicorn пишет путь WebSocket вместе с ?ticket=...: строку запроса в журнал не пускаем (SEC-12)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args and isinstance(record.args, tuple):
            record.args = tuple(a.split("?", 1)[0] if isinstance(a, str) and "?" in a else a for a in record.args)
        return True


for name in ("uvicorn.error", "uvicorn.access"):
    logging.getLogger(name).addFilter(RedactQuery())


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub.loop = asyncio.get_running_loop()
    videos.video_dir()
    log.info("API started env=%s ai_mode=%s", settings.env, settings.ai_mode)
    yield
    hub.loop = None


docs_enabled = not settings.is_production
app = FastAPI(
    title="Course Catalog API",
    version="1.0.0",
    description="Каталог курсов: REST, GraphQL (/graphql), WebSocket (/ws). Ошибки - RFC 9457.",
    lifespan=lifespan,
    # SEC-11: в production документация и схема выключены
    docs_url="/docs" if docs_enabled else None,
    redoc_url="/redoc" if docs_enabled else None,
    openapi_url="/openapi.json" if docs_enabled else None,
)

problem.install(app)
counter.install(app)

# SEC-08: точный список источников, без cookie, только нужные методы и заголовки
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "Range"],
    expose_headers=["X-Total-Count", "X-SQL-Queries", "Content-Range", "Accept-Ranges", "Retry-After"],
    max_age=600,
)


access_log = logging.getLogger("api.access")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    started = time.monotonic()
    response = await call_next(request)
    # свой журнал доступа: путь без строки запроса - тексты поиска и билеты в журнал не попадают
    access_log.info(
        "%s %s %d %dms", request.method, request.url.path, response.status_code, (time.monotonic() - started) * 1000
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.get(
    "/health",
    summary="Проверка готовности: 200 или 503, если БД недоступна",
    tags=["health"],
    responses={503: {"description": "БД недоступна"}},
)
def health(request: Request):
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        log.error("health: database unavailable")
        return problem.problem(request, "database-unavailable", "База данных недоступна")
    return {"status": "ok"}


for module in (auth, courses, lessons, people, assistant, ws):
    app.include_router(module.router)

app.include_router(make_router(), prefix="/graphql", tags=["graphql"])

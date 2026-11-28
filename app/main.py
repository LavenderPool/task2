import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.logging_config import setup_logging
from app.routers import comments, labels, projects, tasks, users

setup_logging(settings.log_level)

logger = logging.getLogger(__name__)


def check_database() -> None:
    """Открывает соединение и выполняет SELECT 1; при ошибке выбрасывает исключение."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("TaskFlow API starting (LOG_LEVEL=%s)", settings.log_level.upper())
    try:
        check_database()
    except Exception:
        logger.critical(
            "Database is unreachable at startup; API is running without a database",
            exc_info=True,
        )
    else:
        logger.info("Database connection verified")
    yield
    logger.info("TaskFlow API stopped")


app = FastAPI(
    title="TaskFlow API",
    version="1.0.0",
    description="REST API для управления задачами команды",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    logger.debug(
        "Incoming %s %s query=%s",
        request.method,
        request.url.path,
        dict(request.query_params),
    )
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
        raise
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "%s %s -> %d (%.1f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


app.include_router(users.router)
app.include_router(projects.router)
app.include_router(labels.router)
app.include_router(tasks.router)
app.include_router(comments.router)


@app.get("/health")
def health() -> dict:
    try:
        check_database()
    except Exception:
        logger.exception("Health check failed: database connection error")
        raise HTTPException(status_code=503, detail="Database connection failed") from None
    return {"status": "ok", "database": "up"}

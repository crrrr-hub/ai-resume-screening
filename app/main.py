"""FastAPI application factory and entrypoint for the resume screening system."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import BASE_DIR, settings
from app.utils.logging import get_logger, setup_logging


def create_app(*, run_init: bool = True) -> FastAPI:
    """Build and configure the FastAPI application.

    Args:
        run_init: Whether to initialise database tables on startup.

    Returns:
        Configured FastAPI app.
    """
    setup_logging()
    logger = get_logger("app")
    app = FastAPI(title=settings.app_name, debug=settings.debug_enabled)

    # Session cookie for authenticated admin sessions.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        max_age=settings.session_max_age_minutes * 60,
        same_site="lax",
        https_only=False,
    )

    # Static assets (css/js/images) served under /static.
    static_dir = Path(BASE_DIR) / "app" / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Routers.
    from app.routers import (
        ai_models,
        auth,
        dashboard,
        jobs,
        logs,
        resumes,
        rules,
        scores,
        screening,
        settings as settings_router,
        users,
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(jobs.router)
    app.include_router(resumes.router)
    app.include_router(scores.router)
    app.include_router(screening.router)
    app.include_router(ai_models.router)
    app.include_router(rules.router)
    app.include_router(dashboard.router)
    app.include_router(logs.router)
    app.include_router(settings_router.router)

    if run_init:

        @app.on_event("startup")
        def _startup() -> None:
            """Initialise database tables and default seed data."""
            try:
                from app.database import engine, init_db
                from app.services.score_service import ensure_default_rule
                from sqlmodel import Session

                init_db()
                with Session(engine) as db:
                    ensure_default_rule(db)
                logger.info("Application started and database initialised")
            except Exception as exc:  # pragma: no cover
                logger.error("Database initialisation failed: %s", exc, exc_info=True)

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        """Return a structured JSON error for unexpected exceptions."""
        logger.error("Unhandled error on %s: %s", request.url.path, exc, exc_info=True)
        return JSONResponse(status_code=500, content={"detail": "服务器内部错误，请稍后重试"})

    return app


app = create_app()


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)

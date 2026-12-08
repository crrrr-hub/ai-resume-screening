"""SQLModel database engine and session management."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from sqlmodel import Session, SQLModel, create_engine

from app.config import settings


def build_engine(*, url: str | None = None, echo: bool | None = None):
    """Create a SQLAlchemy engine for the given database URL.

    Args:
        url: Optional database URL. Defaults to settings.database_url.
        echo: Optional SQL echo flag. Defaults to settings.db_echo.

    Returns:
        A configured SQLAlchemy engine.
    """
    db_url = url or settings.database_url
    engine_kwargs: dict[str, Any] = {
        "echo": settings.db_echo if echo is None else echo,
        "pool_pre_ping": True,
        "pool_recycle": 3600,
    }
    if db_url.startswith("mysql"):
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10
    return create_engine(db_url, **engine_kwargs)


engine = build_engine()


def get_session() -> Generator[Session, None, None]:
    """Yield a database session, ensuring it is closed afterwards."""
    with Session(engine) as session:
        yield session


def init_db() -> None:
    """Create all tables defined on SQLModel.metadata."""
    import app.models  # noqa: F401  (ensures models are registered)

    SQLModel.metadata.create_all(engine)

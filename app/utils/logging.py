"""Logging configuration and operation-log helpers."""

from __future__ import annotations

import logging
import logging.handlers
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlmodel import Session

from app.config import settings
from app.models import OperationLog


def setup_logging() -> None:
    """Configure root logger with a rotating daily file handler."""
    log_dir: Path = settings.log_path
    log_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    # Avoid duplicate handlers when uvicorn reloads.
    for handler in list(root.handlers):
        root.removeHandler(handler)

    # Console handler.
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(console)

    # Daily rotating file handler.
    daily = logging.handlers.TimedRotatingFileHandler(
        str(log_dir / "app.log"),
        when="midnight",
        backupCount=30,
        encoding="utf-8",
    )
    daily.suffix = "%Y-%m-%d"
    daily.setLevel(level)
    daily.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    root.addHandler(daily)


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger."""
    return logging.getLogger(name)


def write_operation_log(
    db: Session,
    *,
    user_id: int | None,
    username: str,
    action: str,
    target_id: int | None = None,
    detail: dict[str, Any] | None = None,
    ip: str = "",
) -> None:
    """Persist an operation log entry.

    Args:
        db: Database session.
        user_id: Acting user id (optional).
        username: Acting username.
        action: Action type (login/upload/score/delete/config ...).
        target_id: Related entity id (optional).
        detail: Optional JSON detail dict.
        ip: Client IP address.
    """
    try:
        db.add(
            OperationLog(
                user_id=user_id,
                username=username,
                action=action,
                target_id=target_id,
                detail=detail or {},
                ip=ip,
                created_at=datetime.now(),
            )
        )
        db.commit()
    except Exception as exc:  # pragma: no cover - logging must never break requests
        get_logger("operation").error("Failed to write operation log: %s", exc)
        db.rollback()

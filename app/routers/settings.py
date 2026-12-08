"""System settings routes (SuperAdmin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session

from app.database import get_session
from app.models import Role, SystemSetting, User
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/settings", tags=["settings"])
SETTING_KEYS = ("RESUME_RETENTION_DAYS",)


def require_superadmin(user: User = Depends(get_current_user)) -> User:
    """Restrict system settings to SuperAdmin."""
    if user.role != Role.SuperAdmin.value:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="仅超级管理员可修改系统配置")
    return user


def get_setting(db: Session, key: str, default: str = "") -> str:
    """Return a system setting value or default."""
    row = db.get(SystemSetting, key)
    return row.value if row else default


@router.get("")
def settings_page(
    request: Request,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Render the system settings page."""
    retention = get_setting(db, "RESUME_RETENTION_DAYS") or ""
    return render(request, "settings.html", {
        "menu": "settings", "admin": admin,
        "retention_days": retention, "error": "",
    })


@router.post("")
def settings_update(
    request: Request,
    resume_retention_days: str = Form(""),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Update configurable system settings."""
    ip = get_client_ip(request)
    try:
        days = int(resume_retention_days)
        if days not in (30, 60, 90, 180):
            raise ValueError
    except ValueError:
        return render(request, "settings.html", {
            "menu": "settings", "admin": admin,
            "retention_days": resume_retention_days, "error": "保留天数仅支持 30/60/90/180",
        })
    row = db.get(SystemSetting, "RESUME_RETENTION_DAYS")
    if row:
        row.value = str(days)
        db.add(row)
    else:
        db.add(SystemSetting(key="RESUME_RETENTION_DAYS", value=str(days)))
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="settings_update",
                        detail={"RESUME_RETENTION_DAYS": days}, ip=ip)
    return RedirectResponse("/settings?msg=updated", status_code=302)

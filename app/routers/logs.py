"""Operation log viewing (Admin+) and clearing (SuperAdmin)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, col, delete as sq_delete, select

from app.database import get_session
from app.models import OperationLog, Role, User
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/logs", tags=["logs"])


def require_log_view(user: User = Depends(get_current_user)) -> User:
    """Allow log viewing for SuperAdmin / Admin."""
    if user.role not in {Role.SuperAdmin.value, Role.Admin.value}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="权限不足")
    return user


@router.get("")
def list_logs(
    request: Request,
    admin: User = Depends(require_log_view),
    db: Session = Depends(get_session),
) -> Response:
    """List operation logs."""
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = max(10, min(200, int(request.query_params.get("page_size", 30))))
    stmt = select(OperationLog).order_by(col(OperationLog.id).desc())
    total = len(db.exec(stmt).all())
    logs = db.exec(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return render(request, "logs.html", {
        "logs": logs, "page": page,
        "pages": max(1, (total + page_size - 1) // page_size),
        "total": total, "menu": "logs", "admin": admin,
    })


@router.post("/clear")
def clear_logs(
    request: Request,
    admin: User = Depends(require_log_view),
    db: Session = Depends(get_session),
) -> Response:
    """Clear all operation logs (SuperAdmin only)."""
    ip = get_client_ip(request)
    if admin.role != Role.SuperAdmin.value:
        return RedirectResponse("/logs?msg=noperm", status_code=302)
    db.exec(sq_delete(OperationLog))
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="logs_clear",
                        ip=ip)
    return RedirectResponse("/logs?msg=cleared", status_code=302)

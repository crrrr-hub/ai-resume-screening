"""Role-based access control helpers and FastAPI dependencies."""

from __future__ import annotations

from typing import Callable, Iterable

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session as DbSession

from app.database import get_session
from app.models import Role, User, UserStatus
from app.utils.security import session_is_fresh


def get_current_user(request: Request, db: DbSession = Depends(get_session)) -> User:
    """Resolve the currently logged-in user from the session cookie.

    Raises:
        HTTPException: 401 when not logged in or session idle has expired.
        403 when the account is disabled.
    """
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或会话已过期",
        )
    if not session_is_fresh(request.session):
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="会话空闲超时，请重新登录",
        )
    user = db.get(User, int(user_id))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if user.status == UserStatus.Disabled.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")
    return user


def require_roles(*roles: Role) -> Callable:
    """Return a dependency that enforces the given roles.

    Args:
        *roles: Allowed roles.

    Returns:
        A FastAPI dependency callable.
    """
    allowed = {r.value for r in roles}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足，无法执行该操作",
            )
        return user

    return checker


def has_permission(user: User, action: str) -> bool:
    """Check an action against the role permission matrix.

    Roles: superadmin (all), admin (business ops, read-only logs), viewer (read-only).
    """
    read_only = {"view", "list", "read", "download", "score_detail"}
    admin_business = {"create_job", "update_job", "delete_job", "upload_resume",
                      "edit_resume", "score", "delete_resume", "view_logs"}
    super_only = {"manage_system", "manage_ai_models", "delete_user", "manage_rules",
                  "delete_data", "clear_logs"}

    if user.role == Role.SuperAdmin.value:
        return True
    if user.role == Role.Admin.value:
        return action in read_only or action in admin_business
    if user.role == Role.Viewer.value:
        return action in read_only
    return False


def role_level(role: str) -> int:
    """Return an ordering level for a role (higher = more privileged)."""
    return {Role.SuperAdmin.value: 3, Role.Admin.value: 2, Role.Viewer.value: 1}.get(role, 0)


def can_manage_user(operator: User, target: User) -> bool:
    """Decide whether operator may modify target user account.

    A superadmin may manage anyone; an admin may manage non-superadmin users
    but never delete the built-in superadmin.
    """
    if operator.role == Role.SuperAdmin.value:
        return True
    if operator.role == Role.Admin.value:
        return target.role != Role.SuperAdmin.value
    return False


def iter_role_values() -> Iterable[str]:
    """Yield all role enum values."""
    return [r.value for r in Role]

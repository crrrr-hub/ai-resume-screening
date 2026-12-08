"""User management routes with RBAC enforcement."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, col, select

from app.database import get_session
from app.models import Role, User, UserStatus
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import can_manage_user, get_current_user
from app.utils.security import hash_password
from app.utils.templating import render


router = APIRouter(prefix="/users", tags=["users"])
ROLE_NAMES = {r.value: r.name for r in Role}
STATUS_NAMES = {s.value: s.name for s in UserStatus}


def require_users_manage(user: User = Depends(get_current_user)) -> User:
    """Allow user management for SuperAdmin / Admin."""
    if user.role not in {Role.SuperAdmin.value, Role.Admin.value}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="权限不足")
    return user


def require_superadmin(user: User = Depends(get_current_user)) -> User:
    """Restrict a route to SuperAdmin only."""
    if user.role != Role.SuperAdmin.value:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="仅超级管理员可执行该操作")
    return user


def _pagination(request: Request) -> tuple[int, int, str]:
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = max(5, min(100, int(request.query_params.get("page_size", 20))))
    q = request.query_params.get("q", "").strip()
    return page, page_size, q


def _list_context(admin: User, request: Request, db: Session, page: int,
                  page_size: int, q: str, error: str = "") -> dict:
    stmt = select(User)
    if q:
        stmt = stmt.where(
            col(User.username).like(f"%{q}%") | col(User.real_name).like(f"%{q}%")
        )
    total = len(db.exec(stmt).all())
    users = db.exec(
        stmt.order_by(User.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "users": users, "q": q, "page": page,
        "pages": max(1, (total + page_size - 1) // page_size),
        "total": total, "roles": ROLE_NAMES, "statuses": STATUS_NAMES,
        "menu": "users", "admin": admin, "error": error,
    }


@router.get("")
def list_users(
    request: Request,
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """List users with search and pagination."""
    page, page_size, q = _pagination(request)
    return render(request, "users.html", _list_context(admin, request, db, page, page_size, q))


@router.get("/create")
def user_create_form(
    request: Request,
    admin: User = Depends(require_users_manage),
) -> Response:
    """Render the create-user form."""
    return render(request, "user_form.html", {
        "user": None, "is_edit": False, "menu": "users", "admin": admin,
        "roles": ROLE_NAMES, "statuses": STATUS_NAMES, "error": "",
    })


@router.post("")
def user_create(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    real_name: str = Form(""),
    role: str = Form(...),
    department: str = Form(""),
    status: str = Form(UserStatus.Active.value),
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Create a new user."""
    ip = get_client_ip(request)
    error = ""
    if len(username) < 3 or len(password) < 6:
        error = "用户名至少3位，密码至少6位"
    if admin.role != Role.SuperAdmin.value and role == Role.SuperAdmin.value:
        error = "运营管理员不能创建超级管理员"
    if error:
        return render(request, "user_form.html", {
            "user": None, "is_edit": False, "menu": "users", "admin": admin,
            "roles": ROLE_NAMES, "statuses": STATUS_NAMES, "error": error,
        })
    if db.exec(select(User).where(User.username == username)).first():
        return render(request, "user_form.html", {
            "user": None, "is_edit": False, "menu": "users", "admin": admin,
            "roles": ROLE_NAMES, "statuses": STATUS_NAMES, "error": "用户名已存在",
        })
    new_user = User(
        username=username,
        password_hash=hash_password(password),
        real_name=real_name,
        role=role,
        department=department,
        status=status,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    write_operation_log(db, user_id=admin.id, username=admin.username, action="user_create",
                        target_id=new_user.id, detail={"username": username}, ip=ip)
    return RedirectResponse("/users?msg=created", status_code=302)


@router.get("/{user_id}/edit")
def user_edit_form(
    request: Request,
    user_id: int,
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Render the edit-user form."""
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/users?msg=notfound", status_code=302)
    return render(request, "user_form.html", {
        "user": target, "is_edit": True, "menu": "users", "admin": admin,
        "roles": ROLE_NAMES, "statuses": STATUS_NAMES, "error": "",
    })


@router.post("/{user_id}")
def user_update(
    request: Request,
    user_id: int,
    real_name: str = Form(""),
    role: str = Form(...),
    department: str = Form(""),
    status: str = Form(...),
    password: str = Form(""),
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Update a user (optionally changing the password)."""
    ip = get_client_ip(request)
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/users?msg=notfound", status_code=302)
    if not can_manage_user(admin, target):
        return RedirectResponse("/users?msg=noperm", status_code=302)
    if admin.role != Role.SuperAdmin.value and role == Role.SuperAdmin.value:
        return RedirectResponse("/users?msg=noperm", status_code=302)
    target.real_name = real_name
    target.role = role
    target.department = department
    target.status = status
    if password:
        if len(password) < 6:
            return RedirectResponse(f"/users/{user_id}/edit?msg=shortpass", status_code=302)
        target.password_hash = hash_password(password)
    db.add(target)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="user_update",
                        target_id=target.id, ip=ip)
    return RedirectResponse("/users?msg=updated", status_code=302)


@router.post("/{user_id}/reset-password")
def user_reset_password(
    request: Request,
    user_id: int,
    new_password: str = Form(...),
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Reset a user's password directly (Admin+)."""
    ip = get_client_ip(request)
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/users?msg=notfound", status_code=302)
    if not can_manage_user(admin, target):
        return RedirectResponse("/users?msg=noperm", status_code=302)
    if len(new_password) < 6:
        return RedirectResponse(f"/users/{user_id}/edit?msg=shortpass", status_code=302)
    target.password_hash = hash_password(new_password)
    db.add(target)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="user_reset_password",
                        target_id=target.id, ip=ip)
    return RedirectResponse("/users?msg=password_reset", status_code=302)


@router.post("/{user_id}/toggle")
def user_toggle(
    request: Request,
    user_id: int,
    admin: User = Depends(require_users_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Enable / disable a user account."""
    ip = get_client_ip(request)
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/users?msg=notfound", status_code=302)
    if not can_manage_user(admin, target):
        return RedirectResponse("/users?msg=noperm", status_code=302)
    if target.id == admin.id:
        return RedirectResponse("/users?msg=self", status_code=302)
    target.status = (
        UserStatus.Disabled.value if target.status == UserStatus.Active.value
        else UserStatus.Active.value
    )
    db.add(target)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="user_toggle",
                        target_id=target.id, detail={"status": target.status}, ip=ip)
    return RedirectResponse("/users?msg=toggled", status_code=302)


@router.post("/{user_id}/delete")
def user_delete(
    request: Request,
    user_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Delete a user (SuperAdmin only)."""
    ip = get_client_ip(request)
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/users?msg=notfound", status_code=302)
    if target.id == admin.id:
        return RedirectResponse("/users?msg=self", status_code=302)
    db.delete(target)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="user_delete",
                        target_id=target.id, detail={"username": target.username}, ip=ip)
    return RedirectResponse("/users?msg=deleted", status_code=302)

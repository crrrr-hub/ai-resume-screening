"""Authentication routes: captcha, login, logout."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.models import User, UserStatus
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.security import (
    generate_captcha_text,
    render_captcha_image,
    session_touch,
    verify_password,
)
from app.utils.templating import render


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login")
def login_page(request: Request) -> Response:
    """Render the login page."""
    if request.session.get("user_id"):
        return RedirectResponse("/dashboard", status_code=302)
    return render(request, "login.html", {"error": "", "notice": ""})


@router.get("/captcha")
def captcha(request: Request) -> Response:
    """Generate and return a captcha image, storing the answer in the session."""
    text = generate_captcha_text(4)
    request.session["captcha_text"] = text
    request.session["captcha_exp"] = (
        datetime.utcnow() + timedelta(seconds=settings.captcha_ttl_seconds)
    ).isoformat()
    image = render_captcha_image(text)
    return Response(content=image, media_type="image/png")


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    captcha: str = Form(...),
    db: Session = Depends(get_session),
) -> Response:
    """Validate captcha and credentials, then start an authenticated session."""
    ip = get_client_ip(request)

    # Captcha validation (one-time, TTL-bound).
    stored = request.session.get("captcha_text", "")
    exp_raw = request.session.get("captcha_exp", "")
    try:
        exp = datetime.fromisoformat(exp_raw)
        valid_ttl = exp > datetime.utcnow()
    except (ValueError, TypeError):
        exp, valid_ttl = None, False
    if not stored or not valid_ttl or stored.lower() != captcha.strip().lower():
        request.session.pop("captcha_text", None)
        request.session.pop("captcha_exp", None)
        write_operation_log(
            db, user_id=None, username=username, action="login_captcha_failed",
            detail={"reason": "验证码错误"}, ip=ip,
        )
        return render(request, "login.html", {"error": "验证码错误或已过期，请刷新重试", "notice": ""})

    # Invalidate the one-time captcha.
    request.session.pop("captcha_text", None)
    request.session.pop("captcha_exp", None)

    # Session-level brute-force lockout for unknown usernames.
    session_fails = int(request.session.get("login_fails", 0))
    session_locked = request.session.get("login_locked_until")
    if session_locked:
        try:
            locked_until = datetime.fromisoformat(session_locked)
            if locked_until > datetime.utcnow():
                return render(request, "login.html", {
                    "error": "登录失败次数过多，账号已暂时锁定，请15分钟后再试", "notice": ""})
        except ValueError:
            pass

    user = db.exec(select(User).where(User.username == username)).first()
    if not user:
        session_fails += 1
        request.session["login_fails"] = session_fails
        if session_fails >= settings.login_max_fails:
            request.session["login_locked_until"] = (
                datetime.utcnow() + timedelta(minutes=settings.lock_time_minutes)
            ).isoformat()
            request.session["login_fails"] = 0
        write_operation_log(
            db, user_id=None, username=username, action="login_failed",
            detail={"reason": "用户不存在"}, ip=ip,
        )
        return render(request, "login.html", {"error": "用户名或密码错误", "notice": ""})

    # Account-level lockout.
    if user.locked_until and user.locked_until > datetime.now():
        return render(request, "login.html", {
            "error": "账号已锁定，请15分钟后再试", "notice": ""})

    if user.status != UserStatus.Active.value:
        return render(request, "login.html", {"error": "账号已被禁用，请联系管理员", "notice": ""})

    if not verify_password(password, user.password_hash):
        user.login_fail_count = (user.login_fail_count or 0) + 1
        if user.login_fail_count >= settings.login_max_fails:
            user.locked_until = datetime.now() + timedelta(minutes=settings.lock_time_minutes)
            user.login_fail_count = 0
        db.add(user)
        db.commit()
        write_operation_log(
            db, user_id=user.id, username=user.username, action="login_failed",
            detail={"reason": "密码错误"}, ip=ip,
        )
        return render(request, "login.html", {"error": "用户名或密码错误", "notice": ""})

    # Success: reset counters, update session and last login.
    user.login_fail_count = 0
    user.locked_until = None
    user.last_login = datetime.now()
    db.add(user)
    db.commit()
    request.session["user_id"] = user.id
    request.session["username"] = user.username
    request.session["real_name"] = user.real_name
    request.session["role"] = user.role
    session_touch(request.session)
    write_operation_log(
        db, user_id=user.id, username=user.username, action="login", ip=ip,
    )
    return RedirectResponse("/dashboard", status_code=302)


@router.get("/logout")
def logout(request: Request, db: Session = Depends(get_session)) -> Response:
    """Clear the session and log the action."""
    ip = get_client_ip(request)
    user_id = request.session.get("user_id")
    username = request.session.get("username", "")
    if user_id:
        write_operation_log(
            db, user_id=user_id, username=username, action="logout", ip=ip,
        )
    request.session.clear()
    return RedirectResponse("/auth/login", status_code=302)

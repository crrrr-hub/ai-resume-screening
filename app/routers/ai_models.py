"""AI model configuration routes (SuperAdmin only for mutations)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import update
from sqlmodel import Session, select

from app.database import get_session
from app.models import AIModel, Role, User
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.security import decrypt_secret, encrypt_secret
from app.utils.templating import render


router = APIRouter(prefix="/ai-models", tags=["ai_models"])
SUPPORTED = ["deepseek", "qwen", "xiaomi", "kimi"]


def require_superadmin(user: User = Depends(get_current_user)) -> User:
    """Restrict AI model configuration to SuperAdmin."""
    if user.role != Role.SuperAdmin.value:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="仅超级管理员可配置 AI 模型")
    return user


def _mask_key(key: str) -> str:
    """Return a masked hint of a (possibly encrypted) API key."""
    if not key:
        return ""
    return (key[:4] + "****" + key[-4:]) if len(key) > 8 else "****"


@router.get("")
def list_models(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """List AI model configurations."""
    models = db.exec(select(AIModel).order_by(AIModel.sort_order, AIModel.id)).all()
    return render(request, "ai_models.html", {
        "models": models, "menu": "ai_models", "admin": admin,
        "supported": SUPPORTED, "mask_key": _mask_key,
    })


@router.get("/create")
def model_create_form(
    request: Request,
    admin: User = Depends(require_superadmin),
) -> Response:
    """Render the create AI model form."""
    return render(request, "ai_model_form.html", {
        "model": None, "is_edit": False, "supported": SUPPORTED,
        "menu": "ai_models", "admin": admin, "error": "",
    })


@router.post("")
def model_create(
    request: Request,
    name: str = Form(...),
    display_name: str = Form(...),
    api_url: str = Form(...),
    api_key: str = Form(""),
    timeout: int = Form(60),
    max_tokens: int = Form(4096),
    is_active: str = Form(""),
    sort_order: int = Form(0),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Create an AI model config."""
    ip = get_client_ip(request)
    name = name.strip().lower()
    if name not in SUPPORTED:
        return render(request, "ai_model_form.html", {
            "model": None, "is_edit": False, "supported": SUPPORTED,
            "menu": "ai_models", "admin": admin, "error": "仅支持 deepseek/qwen/xiaomi/kimi",
        })
    if db.exec(select(AIModel).where(AIModel.name == name)).first():
        return render(request, "ai_model_form.html", {
            "model": None, "is_edit": False, "supported": SUPPORTED,
            "menu": "ai_models", "admin": admin, "error": "该模型已存在",
        })
    active = is_active == "on"
    if active:
        db.exec(
            update(AIModel).where(AIModel.is_active == True).values(is_active=False)  # noqa: E712
        )
    model = AIModel(
        name=name,
        display_name=display_name.strip(),
        api_url=api_url.strip(),
        api_key=encrypt_secret(api_key),
        timeout=max(1, timeout),
        max_tokens=max(1, max_tokens),
        is_active=active,
        sort_order=sort_order,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    write_operation_log(db, user_id=admin.id, username=admin.username, action="ai_model_create",
                        target_id=model.id, detail={"name": name}, ip=ip)
    return RedirectResponse("/ai-models?msg=created", status_code=302)


@router.get("/{model_id}/edit")
def model_edit_form(
    request: Request,
    model_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Render the edit AI model form."""
    model = db.get(AIModel, model_id)
    if not model:
        return RedirectResponse("/ai-models?msg=notfound", status_code=302)
    return render(request, "ai_model_form.html", {
        "model": model, "is_edit": True, "supported": SUPPORTED,
        "menu": "ai_models", "admin": admin, "error": "", "key_hint": _mask_key(model.api_key),
    })


@router.post("/{model_id}")
def model_update(
    request: Request,
    model_id: int,
    display_name: str = Form(...),
    api_url: str = Form(...),
    api_key: str = Form(""),
    timeout: int = Form(60),
    max_tokens: int = Form(4096),
    is_active: str = Form(""),
    sort_order: int = Form(0),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Update an AI model config."""
    ip = get_client_ip(request)
    model = db.get(AIModel, model_id)
    if not model:
        return RedirectResponse("/ai-models?msg=notfound", status_code=302)
    model.display_name = display_name.strip()
    model.api_url = api_url.strip()
    # Only overwrite the key when a new one is supplied.
    if api_key:
        model.api_key = encrypt_secret(api_key)
    model.timeout = max(1, timeout)
    model.max_tokens = max(1, max_tokens)
    model.sort_order = sort_order
    if is_active == "on":
        db.exec(
            update(AIModel).where(AIModel.is_active == True).values(is_active=False)  # noqa: E712
        )
        model.is_active = True
    else:
        model.is_active = False
    db.add(model)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="ai_model_update",
                        target_id=model.id, detail={"name": model.name}, ip=ip)
    return RedirectResponse("/ai-models?msg=updated", status_code=302)


@router.post("/{model_id}/toggle")
def model_toggle(
    request: Request,
    model_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Toggle a model, ensuring only one is active at a time (default model)."""
    ip = get_client_ip(request)
    model = db.get(AIModel, model_id)
    if not model:
        return RedirectResponse("/ai-models?msg=notfound", status_code=302)
    if model.is_active:
        model.is_active = False
    else:
        db.exec(
            update(AIModel).where(AIModel.is_active == True).values(is_active=False)  # noqa: E712
        )
        model.is_active = True
    db.add(model)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="ai_model_toggle",
                        target_id=model.id, detail={"is_active": model.is_active}, ip=ip)
    return RedirectResponse("/ai-models?msg=toggled", status_code=302)


@router.post("/{model_id}/delete")
def model_delete(
    request: Request,
    model_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Delete an AI model config."""
    ip = get_client_ip(request)
    model = db.get(AIModel, model_id)
    if not model:
        return RedirectResponse("/ai-models?msg=notfound", status_code=302)
    db.delete(model)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="ai_model_delete",
                        target_id=model_id, detail={"name": model.name}, ip=ip)
    return RedirectResponse("/ai-models?msg=deleted", status_code=302)

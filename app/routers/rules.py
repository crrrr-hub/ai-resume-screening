"""Score rule configuration routes (visual, versioned, rollback support)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, col, select

from app.database import get_session
from app.models import Role, ScoreRule, ScoreRuleType, User
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/rules", tags=["rules"])
METHODS = [("keyword", "关键词匹配"), ("regex", "正则匹配"), ("ai", "AI 语义判断")]


def require_superadmin(user: User = Depends(get_current_user)) -> User:
    """Restrict score rule management to SuperAdmin."""
    if user.role != Role.SuperAdmin.value:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="仅超级管理员可配置评分规则")
    return user


def _dimensions_from_form(
    names: list[str], weights: list[str], methods: list[str],
    keywords: list[str], patterns: list[str],
) -> list[dict]:
    """Zip parallel form arrays into dimension config dicts."""
    dims: list[dict] = []
    size = len(names)
    for i in range(size):
        name = (names[i] or "").strip()
        weight = _to_float(weights[i] if i < len(weights) else "0")
        method = methods[i] if i < len(methods) else "keyword"
        kw = (keywords[i] if i < len(keywords) else "").strip()
        pattern = (patterns[i] if i < len(patterns) else "").strip()
        if not name:
            continue
        dim = {"name": name, "weight": weight, "method": method}
        if kw:
            dim["keywords"] = [k.strip() for k in kw.split(",") if k.strip()]
        if pattern:
            dim["pattern"] = pattern
        dims.append(dim)
    return dims


def _bonuses_from_form(b_names: list[str], b_values: list[str],
                       b_types: list[str], b_keywords: list[str]) -> list[dict]:
    """Zip bonus/penalty form arrays."""
    bonuses: list[dict] = []
    for i in range(len(b_names)):
        name = (b_names[i] or "").strip()
        if not name:
            continue
        bonuses.append({
            "name": name,
            "type": b_types[i] if i < len(b_types) else "bonus",
            "value": _to_float(b_values[i] if i < len(b_values) else "0"),
            "keywords": [k.strip() for k in (b_keywords[i] if i < len(b_keywords) else "").split(",") if k.strip()],
        })
    return bonuses


def _to_float(value: str) -> float:
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0


def _weights(dimensions: list[dict]) -> dict[str, float]:
    return {d["name"]: float(d.get("weight", 0) or 0) for d in dimensions if d.get("name")}


def _validate_weights(dimensions: list[dict]) -> str:
    """Ensure dimension weights sum to 100%."""
    total = sum(float(d.get("weight", 0) or 0) for d in dimensions)
    if dimensions and abs(total - 100.0) > 0.01:
        return f"各维度权重之和必须等于 100%，当前为 {total:g}%"
    return ""


@router.get("")
def list_rules(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """List score rules."""
    rules = db.exec(select(ScoreRule).order_by(ScoreRule.rule_type, ScoreRule.id)).all()
    return render(request, "rules.html", {
        "rules": rules, "methods": METHODS, "menu": "rules", "admin": admin,
        "types": {t.value: t.name for t in ScoreRuleType}, "error": "",
    })


@router.get("/create")
def rule_create_form(
    request: Request,
    admin: User = Depends(require_superadmin),
) -> Response:
    """Render the create-rule form."""
    return render(request, "rule_form.html", {
        "rule": None, "is_edit": False, "methods": METHODS, "menu": "rules",
        "admin": admin, "error": "",
    })


@router.post("")
def rule_create(
    request: Request,
    name: str = Form(...),
    dimension_name: list[str] = Form(default=[]),
    dimension_weight: list[str] = Form(default=[]),
    dimension_method: list[str] = Form(default=[]),
    dimension_keywords: list[str] = Form(default=[]),
    dimension_pattern: list[str] = Form(default=[]),
    bonus_name: list[str] = Form(default=[]),
    bonus_value: list[str] = Form(default=[]),
    bonus_type: list[str] = Form(default=[]),
    bonus_keywords: list[str] = Form(default=[]),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Create a custom score rule."""
    ip = get_client_ip(request)
    dimensions = _dimensions_from_form(dimension_name, dimension_weight,
                                       dimension_method, dimension_keywords, dimension_pattern)
    bonuses = _bonuses_from_form(bonus_name, bonus_value, bonus_type, bonus_keywords)
    err = _validate_weights(dimensions)
    if not name.strip():
        err = "规则名称不能为空"
    if err:
        return render(request, "rule_form.html", {
            "rule": None, "is_edit": False, "methods": METHODS, "menu": "rules",
            "admin": admin, "error": err,
        })
    rule = ScoreRule(
        name=name.strip(),
        rule_type=ScoreRuleType.Custom.value,
        dimensions=dimensions,
        weights=_weights(dimensions),
        bonuses=bonuses,
        version=1,
        history=[],
        created_by=admin.id,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    write_operation_log(db, user_id=admin.id, username=admin.username, action="rule_create",
                        target_id=rule.id, detail={"name": rule.name}, ip=ip)
    return RedirectResponse("/rules?msg=created", status_code=302)


@router.get("/{rule_id}/edit")
def rule_edit_form(
    request: Request,
    rule_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Render the edit-rule form."""
    rule = db.get(ScoreRule, rule_id)
    if not rule:
        return RedirectResponse("/rules?msg=notfound", status_code=302)
    return render(request, "rule_form.html", {
        "rule": rule, "is_edit": True, "methods": METHODS, "menu": "rules",
        "admin": admin, "error": "",
    })


@router.post("/{rule_id}")
def rule_update(
    request: Request,
    rule_id: int,
    name: str = Form(...),
    dimension_name: list[str] = Form(default=[]),
    dimension_weight: list[str] = Form(default=[]),
    dimension_method: list[str] = Form(default=[]),
    dimension_keywords: list[str] = Form(default=[]),
    dimension_pattern: list[str] = Form(default=[]),
    bonus_name: list[str] = Form(default=[]),
    bonus_value: list[str] = Form(default=[]),
    bonus_type: list[str] = Form(default=[]),
    bonus_keywords: list[str] = Form(default=[]),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Update a rule, bumping the version and keeping history."""
    ip = get_client_ip(request)
    rule = db.get(ScoreRule, rule_id)
    if not rule:
        return RedirectResponse("/rules?msg=notfound", status_code=302)
    dimensions = _dimensions_from_form(dimension_name, dimension_weight,
                                       dimension_method, dimension_keywords, dimension_pattern)
    bonuses = _bonuses_from_form(bonus_name, bonus_value, bonus_type, bonus_keywords)
    err = _validate_weights(dimensions)
    if not name.strip():
        err = "规则名称不能为空"
    if err:
        return render(request, "rule_form.html", {
            "rule": rule, "is_edit": True, "methods": METHODS, "menu": "rules",
            "admin": admin, "error": err,
        })
    # Save previous version into history.
    history = list(rule.history or [])
    history.append({
        "version": rule.version,
        "dimensions": rule.dimensions or [],
        "weights": rule.weights or {},
        "bonuses": rule.bonuses or [],
        "name": rule.name,
    })
    rule.name = name.strip()
    rule.dimensions = dimensions
    rule.weights = _weights(dimensions)
    rule.bonuses = bonuses
    rule.version = (rule.version or 1) + 1
    rule.history = history
    db.add(rule)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="rule_update",
                        target_id=rule.id, detail={"version": rule.version}, ip=ip)
    return RedirectResponse("/rules?msg=updated", status_code=302)


@router.post("/{rule_id}/delete")
def rule_delete(
    request: Request,
    rule_id: int,
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Delete a custom rule (prebuilt rules are protected)."""
    ip = get_client_ip(request)
    rule = db.get(ScoreRule, rule_id)
    if not rule:
        return RedirectResponse("/rules?msg=notfound", status_code=302)
    if rule.rule_type == ScoreRuleType.Prebuilt.value:
        return RedirectResponse("/rules?msg=prebuilt_protected", status_code=302)
    db.delete(rule)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="rule_delete",
                        target_id=rule_id, detail={"name": rule.name}, ip=ip)
    return RedirectResponse("/rules?msg=deleted", status_code=302)


@router.post("/{rule_id}/rollback")
def rule_rollback(
    request: Request,
    rule_id: int,
    version: str = Form(""),
    admin: User = Depends(require_superadmin),
    db: Session = Depends(get_session),
) -> Response:
    """Roll a rule back to a previous stored version."""
    ip = get_client_ip(request)
    rule = db.get(ScoreRule, rule_id)
    if not rule:
        return RedirectResponse("/rules?msg=notfound", status_code=302)
    history = list(rule.history or [])
    target = next((h for h in history if str(h.get("version")) == version), None)
    if not target:
        return RedirectResponse("/rules?msg=rollback_missing", status_code=302)
    rule.name = target.get("name", rule.name)
    rule.dimensions = target.get("dimensions", rule.dimensions)
    rule.weights = target.get("weights", rule.weights)
    rule.bonuses = target.get("bonuses", rule.bonuses)
    rule.version = (rule.version or 1) + 1
    db.add(rule)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="rule_rollback",
                        target_id=rule.id, detail={"version": target.get("version")}, ip=ip)
    return RedirectResponse("/rules?msg=rolled_back", status_code=302)

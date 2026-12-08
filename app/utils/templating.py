"""Jinja2 template rendering helpers."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import HTMLResponse

from app.config import BASE_DIR


_templates = Jinja2Templates(directory=str(Path(BASE_DIR) / "app" / "templates"))


MSG_MAP = {
    "created": "创建成功",
    "updated": "更新成功",
    "deleted": "删除成功",
    "uploaded": "上传成功",
    "scored": "简历已上传并完成自动评分",
    "rescored": "手动重新评分完成",
    "notfound": "目标不存在或已被删除",
    "noperm": "权限不足，无法完成该操作",
    "self": "不能对自己执行该操作",
    "toggled": "状态已切换",
    "password_reset": "密码已重置",
    "created_user": "用户创建成功",
    "deleted_user": "用户已删除",
    "batch_deleted": "批量删除完成",
    "file_missing": "文件不存在或已被清理",
    "need_job": "请选择一个岗位后再评分",
    "job_closed": "该岗位已关闭，无法评分",
    "cleared": "日志已清空",
    "prebuilt_protected": "预置规则不可删除，仅可调整权重",
    "rollback_missing": "未找到指定版本，无法回滚",
    "rolled_back": "已回滚到指定版本",
    "shortpass": "新密码至少 6 位",
}


def render(request: Request, template_name: str, context: dict | None = None,
           status_code: int = 200) -> HTMLResponse:
    """Render a template with common context injected.

    Args:
        request: The incoming request.
        template_name: Template name under app/templates.
        context: Extra template variables.
        status_code: Response status code.
    """
    ctx: dict = {
        "request": request,
        "current_user": request.session.get("user_id"),
        "app_name": "简历筛选系统",
        "msg": request.query_params.get("msg", ""),
        "msg_text": MSG_MAP.get(request.query_params.get("msg", ""), ""),
    }
    if context:
        ctx.update(context)
    return _templates.TemplateResponse(request, template_name, ctx, status_code=status_code)


def templates() -> Jinja2Templates:
    """Expose the templates instance (for advanced use)."""
    return _templates

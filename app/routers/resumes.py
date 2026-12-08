"""Resume upload, parsing, listing and retention routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlmodel import Session, col, select

from app.config import settings
from app.database import get_session
from app.models import Job, JobStatus, Resume, ResumeStatus, Role, Score, User
from app.services.parser import ParserError, parse_resume
from app.services.score_service import (
    ensure_default_rule,
    get_active_rule,
    get_default_model,
    store_base_score,
)
from app.utils.file_validation import FileValidationError, validate_file
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rate_limit import upload_rate_limiter
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/resumes", tags=["resumes"])
STATUS_NAMES = {s.value: s.name for s in ResumeStatus}


def require_upload(user: User = Depends(get_current_user)) -> User:
    """Allow upload / edit for SuperAdmin / Admin."""
    if user.role not in {Role.SuperAdmin.value, Role.Admin.value}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="权限不足")
    return user


def _pagination(request: Request) -> tuple[int, int, str, str, str]:
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = max(5, min(100, int(request.query_params.get("page_size", 20))))
    q = request.query_params.get("q", "").strip()
    start = request.query_params.get("start", "").strip()
    end = request.query_params.get("end", "").strip()
    return page, page_size, q, start, end


def _list_context(request: Request, admin: User, db: Session, page: int, page_size: int,
                  q: str, start: str, end: str) -> dict:
    stmt = select(Resume)
    if q:
        stmt = stmt.where(col(Resume.name).like(f"%{q}%") | col(Resume.email).like(f"%{q}%"))
    if start:
        stmt = stmt.where(col(Resume.upload_time) >= _parse_ts(start, start_of_day=True))
    if end:
        stmt = stmt.where(col(Resume.upload_time) <= _parse_ts(end, end_of_day=True))
    total = len(db.exec(stmt).all())
    resumes = db.exec(
        stmt.order_by(col(Resume.upload_time).desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    latest_scores = {
        s.resume_id: s
        for s in db.exec(select(Score).order_by(Score.id.desc())).all()
    }
    return {
        "resumes": resumes, "scores": latest_scores, "q": q, "start": start, "end": end,
        "page": page, "pages": max(1, (total + page_size - 1) // page_size),
        "total": total, "statuses": STATUS_NAMES, "menu": "resumes", "admin": admin,
    }


def _parse_ts(value: str, *, start_of_day: bool = False, end_of_day: bool = False) -> datetime:
    try:
        d = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        d = datetime.now()
    if start_of_day:
        return d.replace(hour=0, minute=0, second=0, microsecond=0)
    if end_of_day:
        return d.replace(hour=23, minute=59, second=59, microsecond=999999)
    return d


@router.get("")
def list_resumes(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """List resumes."""
    page, page_size, q, start, end = _pagination(request)
    return render(request, "resumes.html", _list_context(request, admin, db, page, page_size, q, start, end))


@router.get("/upload")
def upload_form(
    request: Request,
    admin: User = Depends(require_upload),
    db: Session = Depends(get_session),
) -> Response:
    """Render the upload form with open jobs."""
    jobs = db.exec(
        select(Job).where(Job.status == JobStatus.Open.value).order_by(Job.id)
    ).all()
    return render(request, "resume_upload.html", {
        "jobs": jobs, "menu": "resumes", "admin": admin,
        "max_size_mb": settings.max_file_size_mb,
        "error": "", "notice": "",
    })


@router.post("/upload")
async def upload_resume(
    request: Request,
    file: UploadFile = File(...),
    job_id: str = Form(""),
    admin: User = Depends(require_upload),
    db: Session = Depends(get_session),
) -> Response:
    """Validate, store, parse and auto-score an uploaded resume."""
    ip = get_client_ip(request)
    if not upload_rate_limiter.allow(ip):
        return render(request, "resume_upload.html", {
            "jobs": db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all(),
            "menu": "resumes", "admin": admin, "max_size_mb": settings.max_file_size_mb,
            "error": "上传过于频繁，请稍后再试", "notice": "",
        })

    data = await file.read()
    if len(data) > settings.max_file_size_bytes:
        return render(request, "resume_upload.html", {
            "jobs": db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all(),
            "menu": "resumes", "admin": admin, "max_size_mb": settings.max_file_size_mb,
            "error": f"文件超过 {settings.max_file_size_mb}MB 限制", "notice": "",
        })
    if not data:
        return render(request, "resume_upload.html", {
            "jobs": db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all(),
            "menu": "resumes", "admin": admin, "max_size_mb": settings.max_file_size_mb,
            "error": "文件为空", "notice": "",
        })

    original_name = file.filename or "resume"
    try:
        validate_file(data, original_name)
        structured, raw_text = parse_resume(original_name, data)
    except FileValidationError as exc:
        return render(request, "resume_upload.html", {
            "jobs": db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all(),
            "menu": "resumes", "admin": admin, "max_size_mb": settings.max_file_size_mb,
            "error": str(exc), "notice": "",
        })
    except ParserError as exc:
        return render(request, "resume_upload.html", {
            "jobs": db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all(),
            "menu": "resumes", "admin": admin, "max_size_mb": settings.max_file_size_mb,
            "error": str(exc), "notice": "",
        })

    # Persist to disk with a collision-free name.
    safe_ext = Path(original_name).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}_{original_name}"
    upload_dir = settings.upload_path
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / stored_name
    stored_path.write_bytes(data)
    relative_path = str(Path(settings.upload_dir) / stored_name).replace("\\", "/")

    resume = Resume(
        file_name=original_name,
        file_path=relative_path,
        name=structured["name"],
        email=structured["email"],
        phone=structured["phone"],
        skills=structured["skills"],
        experience=structured["experience"],
        education=structured["education"],
        raw_text=raw_text,
        status=ResumeStatus.Parsed.value,
        upload_time=datetime.now(),
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    write_operation_log(db, user_id=admin.id, username=admin.username, action="resume_upload",
                        target_id=resume.id, detail={"name": resume.name}, ip=ip)

    # Auto-score against the selected (open) job.
    job = None
    if job_id:
        job = db.get(Job, int(job_id))
    if job and job.status == JobStatus.Open.value:
        rule = ensure_default_rule(db)
        model = get_default_model(db)
        store_base_score(db, resume, job, rule, model, is_manual=False)
        return RedirectResponse(f"/resumes/{resume.id}?msg=scored", status_code=302)

    notice = "简历已解析成功。未选择开放岗位或暂无开放岗位，跳过自动评分。"
    return RedirectResponse(f"/resumes/{resume.id}?msg=uploaded", status_code=302)


@router.get("/{resume_id}")
def resume_detail(
    request: Request,
    resume_id: int,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Show resume detail and its score history."""
    resume = db.get(Resume, resume_id)
    if not resume:
        return RedirectResponse("/resumes?msg=notfound", status_code=302)
    scores = db.exec(
        select(Score).where(Score.resume_id == resume_id).order_by(Score.id.desc())
    ).all()
    jobs = db.exec(select(Job)).all()
    job_map = {j.id: j for j in jobs}
    open_jobs = [j for j in jobs if j.status == JobStatus.Open.value]
    latest = scores[0] if scores else None
    return render(request, "resume_detail.html", {
        "resume": resume, "scores": scores, "latest": latest, "job_map": job_map,
        "open_jobs": open_jobs,
        "statuses": STATUS_NAMES, "menu": "resumes", "admin": admin,
    })


@router.get("/{resume_id}/download")
def download_resume(
    request: Request,
    resume_id: int,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Download the original resume file."""
    resume = db.get(Resume, resume_id)
    if not resume:
        return RedirectResponse("/resumes?msg=notfound", status_code=302)
    path = settings.upload_path / Path(resume.file_path).name
    if not path.exists():
        return RedirectResponse("/resumes?msg=file_missing", status_code=302)
    return FileResponse(str(path), filename=resume.file_name)


@router.post("/{resume_id}/delete")
def delete_resume(
    request: Request,
    resume_id: int,
    admin: User = Depends(require_upload),
    db: Session = Depends(get_session),
) -> Response:
    """Delete a resume file and record."""
    ip = get_client_ip(request)
    resume = db.get(Resume, resume_id)
    if not resume:
        return RedirectResponse("/resumes?msg=notfound", status_code=302)
    _remove_file(resume.file_path)
    for score in db.exec(select(Score).where(Score.resume_id == resume_id)).all():
        db.delete(score)
    db.delete(resume)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="resume_delete",
                        target_id=resume_id, detail={"name": resume.name}, ip=ip)
    return RedirectResponse("/resumes?msg=deleted", status_code=302)


@router.post("/batch-delete")
def batch_delete(
    request: Request,
    start: str = Form(""),
    end: str = Form(""),
    admin: User = Depends(require_upload),
    db: Session = Depends(get_session),
) -> Response:
    """Delete resumes uploaded within a date range (inclusive)."""
    ip = get_client_ip(request)
    stmt = select(Resume)
    if start:
        stmt = stmt.where(col(Resume.upload_time) >= _parse_ts(start, start_of_day=True))
    if end:
        stmt = stmt.where(col(Resume.upload_time) <= _parse_ts(end, end_of_day=True))
    if not start and not end:
        return render(request, "resumes.html", {
            **{"error": "请选择日期范围", "menu": "resumes", "admin": admin,
               "resumes": [], "scores": {}, "q": "", "start": "", "end": "",
               "page": 1, "pages": 1, "total": 0, "statuses": STATUS_NAMES}
        })
    resumes = db.exec(stmt).all()
    count = len(resumes)
    for resume in resumes:
        _remove_file(resume.file_path)
        for score in db.exec(select(Score).where(Score.resume_id == resume.id)).all():
            db.delete(score)
        db.delete(resume)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="resume_batch_delete",
                        detail={"start": start, "end": end, "count": count}, ip=ip)
    return RedirectResponse(f"/resumes?msg=batch_deleted&count={count}", status_code=302)


def _remove_file(relative_path: str) -> None:
    """Best-effort removal of a stored resume file."""
    try:
        target = settings.upload_path / Path(relative_path).name
        if target.exists():
            target.unlink()
    except OSError:
        pass

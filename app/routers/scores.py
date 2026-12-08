"""Score result listing, detail and manual rescoring."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, col, select

from app.database import get_session
from app.models import Job, JobStatus, Resume, Role, Score, User
from app.services.score_service import (
    ensure_default_rule,
    get_default_model,
    store_base_score,
)
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/scores", tags=["scores"])


def require_score(user: User = Depends(get_current_user)) -> User:
    """Allow manual scoring for SuperAdmin / Admin."""
    if user.role not in {Role.SuperAdmin.value, Role.Admin.value}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="权限不足")
    return user


def _pagination(request: Request) -> tuple[int, int]:
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = max(5, min(100, int(request.query_params.get("page_size", 20))))
    return page, page_size


@router.get("")
def list_scores(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """List score results with related resume / job info."""
    page, page_size = _pagination(request)
    stmt = select(Score).order_by(col(Score.id).desc())
    total = len(db.exec(stmt).all())
    scores = db.exec(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    resume_map = {r.id: r for r in db.exec(select(Resume)).all()}
    job_map = {j.id: j for j in db.exec(select(Job)).all()}
    return render(request, "scores.html", {
        "scores": scores, "resume_map": resume_map, "job_map": job_map,
        "page": page, "pages": max(1, (total + page_size - 1) // page_size),
        "total": total, "menu": "scores", "admin": admin,
    })


@router.get("/{score_id}")
def score_detail(
    request: Request,
    score_id: int,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Show a single score result."""
    score = db.get(Score, score_id)
    if not score:
        return RedirectResponse("/scores?msg=notfound", status_code=302)
    resume = db.get(Resume, score.resume_id)
    job = db.get(Job, score.job_id)
    return render(request, "score_detail.html", {
        "score": score, "resume": resume, "job": job, "menu": "scores", "admin": admin,
    })


@router.post("/{resume_id}/rescore")
def rescore(
    request: Request,
    resume_id: int,
    job_id: str = Form(""),
    admin: User = Depends(require_score),
    db: Session = Depends(get_session),
) -> Response:
    """Manually re-run scoring for a resume, keeping only the latest 5 records."""
    ip = get_client_ip(request)
    resume = db.get(Resume, resume_id)
    if not resume:
        return RedirectResponse("/resumes?msg=notfound", status_code=302)
    job = db.get(Job, int(job_id)) if job_id else None
    if not job:
        return RedirectResponse(f"/resumes/{resume_id}?msg=need_job", status_code=302)
    if job.status != JobStatus.Open.value:
        return RedirectResponse(f"/resumes/{resume_id}?msg=job_closed", status_code=302)

    rule = ensure_default_rule(db)
    model = get_default_model(db)
    score = store_base_score(db, resume, job, rule, model, is_manual=True)
    _trim_history(db, resume_id, keep=5)
    write_operation_log(db, user_id=admin.id, username=admin.username, action="score_manual",
                        target_id=resume_id, detail={"score": score.total_score}, ip=ip)
    return RedirectResponse(f"/scores/{score.id}?msg=rescored", status_code=302)


def _trim_history(db: Session, resume_id: int, keep: int = 5) -> None:
    """Keep only the latest `keep` score records for a resume."""
    records = db.exec(
        select(Score).where(Score.resume_id == resume_id).order_by(col(Score.id).desc())
    ).all()
    for old in records[keep:]:
        db.delete(old)
    db.commit()

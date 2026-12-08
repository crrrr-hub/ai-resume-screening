"""Dashboard overview routes."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlmodel import Session, col, func, select

from app.database import get_session
from app.models import Job, JobStatus, Resume, ResumeStatus, Score, User
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Render the dashboard with summary statistics."""
    total_jobs = len(db.exec(select(Job)).all())
    open_jobs = len(db.exec(select(Job).where(Job.status == JobStatus.Open.value)).all())
    total_resumes = len(db.exec(select(Resume)).all())
    total_scores = len(db.exec(select(Score)).all())
    avg_score = db.exec(
        select(func.avg(Score.total_score))
    ).one() or 0.0
    scored_resumes = len(
        db.exec(select(Resume).where(Resume.status == ResumeStatus.Scored.value)).all()
    )
    failed_scores = len(
        db.exec(select(Score).where(Score.ai_status == "failed")).all()
    )
    today = datetime.now().date()
    week_ago = datetime.now() - timedelta(days=7)
    recent_resumes = db.exec(
        select(Resume).order_by(col(Resume.upload_time).desc()).limit(8)
    ).all()
    recent_scores = db.exec(
        select(Score).order_by(col(Score.id).desc()).limit(8)
    ).all()
    resume_map = {r.id: r for r in db.exec(select(Resume)).all()}
    job_map = {j.id: j for j in db.exec(select(Job)).all()}
    uploaded_today = len(
        db.exec(select(Resume).where(func.date(Resume.upload_time) == today)).all()  # type: ignore
    )
    last_week = len(
        db.exec(select(Resume).where(col(Resume.upload_time) >= week_ago)).all()
    )
    return render(request, "dashboard.html", {
        "total_jobs": total_jobs, "open_jobs": open_jobs,
        "total_resumes": total_resumes, "total_scores": total_scores,
        "avg_score": round(float(avg_score or 0), 1), "scored_resumes": scored_resumes,
        "failed_scores": failed_scores, "uploaded_today": uploaded_today,
        "last_week": last_week, "recent_resumes": recent_resumes,
        "recent_scores": recent_scores, "resume_map": resume_map, "job_map": job_map,
        "statuses": {s.value: s.name for s in ResumeStatus},
        "menu": "dashboard", "admin": admin,
    })


@router.get("/")
def index(request: Request, admin: User = Depends(get_current_user)) -> Response:
    """Redirect the root to the dashboard."""
    from fastapi.responses import RedirectResponse

    return RedirectResponse("/dashboard", status_code=302)

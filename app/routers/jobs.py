"""Job management routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session, col, select

from app.database import get_session
from app.models import Job, JobStatus, Role, User
from app.utils.http import get_client_ip
from app.utils.logging import write_operation_log
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/jobs", tags=["jobs"])
STATUS_NAMES = {s.value: s.name for s in JobStatus}


def require_jobs_manage(user: User = Depends(get_current_user)) -> User:
    """Allow job management for SuperAdmin / Admin."""
    if user.role not in {Role.SuperAdmin.value, Role.Admin.value}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="权限不足")
    return user


def _parse_date(value: str) -> datetime | None:
    """Parse a YYYY-MM-DD form value into a datetime."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None


def _pagination(request: Request) -> tuple[int, int, str, str]:
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = max(5, min(100, int(request.query_params.get("page_size", 20))))
    q = request.query_params.get("q", "").strip()
    dep = request.query_params.get("department", "").strip()
    return page, page_size, q, dep


def _build_context(request: Request, admin: User, db: Session, page: int,
                   page_size: int, q: str, dep: str) -> dict:
    stmt = select(Job)
    if q:
        stmt = stmt.where(col(Job.title).like(f"%{q}%"))
    if dep:
        stmt = stmt.where(Job.department == dep)
    total = len(db.exec(stmt).all())
    jobs = db.exec(
        stmt.order_by(col(Job.created_at).desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    departments = sorted({j.department for j in db.exec(select(Job)).all() if j.department})
    return {
        "jobs": jobs, "q": q, "department": dep, "departments": departments,
        "page": page, "pages": max(1, (total + page_size - 1) // page_size),
        "total": total, "statuses": STATUS_NAMES, "menu": "jobs", "admin": admin,
    }


@router.get("")
def list_jobs(
    request: Request,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """List jobs."""
    page, page_size, q, dep = _pagination(request)
    return render(request, "jobs.html", _build_context(request, admin, db, page, page_size, q, dep))


@router.get("/create")
def job_create_form(
    request: Request,
    admin: User = Depends(require_jobs_manage),
) -> Response:
    """Render the create-job form."""
    return render(request, "job_form.html", {
        "job": None, "is_edit": False, "statuses": STATUS_NAMES,
        "menu": "jobs", "admin": admin, "error": "",
    })


@router.post("")
def job_create(
    request: Request,
    title: str = Form(...),
    department: str = Form(""),
    description: str = Form(""),
    requirements: str = Form(""),
    salary_range: str = Form(""),
    publish_date: str = Form(""),
    deadline: str = Form(""),
    job_status: str = Form(JobStatus.Open.value),
    admin: User = Depends(require_jobs_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Create a job."""
    ip = get_client_ip(request)
    if not title.strip():
        return render(request, "job_form.html", {
            "job": None, "is_edit": False, "statuses": STATUS_NAMES,
            "menu": "jobs", "admin": admin, "error": "岗位名称不能为空",
        })
    job = Job(
        title=title.strip(),
        department=department.strip(),
        description=description,
        requirements=requirements,
        salary_range=salary_range.strip(),
        publish_date=_parse_date(publish_date) or datetime.now(),
        deadline=_parse_date(deadline),
        status=job_status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    write_operation_log(db, user_id=admin.id, username=admin.username, action="job_create",
                        target_id=job.id, detail={"title": job.title}, ip=ip)
    return RedirectResponse("/jobs?msg=created", status_code=302)


@router.get("/{job_id}")
def job_detail(
    request: Request,
    job_id: int,
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Show job detail."""
    job = db.get(Job, job_id)
    if not job:
        return RedirectResponse("/jobs?msg=notfound", status_code=302)
    return render(request, "job_detail.html", {
        "job": job, "statuses": STATUS_NAMES, "menu": "jobs", "admin": admin,
    })


@router.get("/{job_id}/edit")
def job_edit_form(
    request: Request,
    job_id: int,
    admin: User = Depends(require_jobs_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Render the edit-job form."""
    job = db.get(Job, job_id)
    if not job:
        return RedirectResponse("/jobs?msg=notfound", status_code=302)
    return render(request, "job_form.html", {
        "job": job, "is_edit": True, "statuses": STATUS_NAMES,
        "menu": "jobs", "admin": admin, "error": "",
    })


@router.post("/{job_id}")
def job_update(
    request: Request,
    job_id: int,
    title: str = Form(...),
    department: str = Form(""),
    description: str = Form(""),
    requirements: str = Form(""),
    salary_range: str = Form(""),
    publish_date: str = Form(""),
    deadline: str = Form(""),
    job_status: str = Form(JobStatus.Open.value),
    admin: User = Depends(require_jobs_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Update a job."""
    ip = get_client_ip(request)
    job = db.get(Job, job_id)
    if not job:
        return RedirectResponse("/jobs?msg=notfound", status_code=302)
    job.title = title.strip()
    job.department = department.strip()
    job.description = description
    job.requirements = requirements
    job.salary_range = salary_range.strip()
    if publish_date:
        job.publish_date = _parse_date(publish_date)
    job.deadline = _parse_date(deadline)
    job.status = job_status
    db.add(job)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="job_update",
                        target_id=job.id, detail={"title": job.title}, ip=ip)
    return RedirectResponse(f"/jobs/{job_id}?msg=updated", status_code=302)


@router.post("/{job_id}/delete")
def job_delete(
    request: Request,
    job_id: int,
    admin: User = Depends(require_jobs_manage),
    db: Session = Depends(get_session),
) -> Response:
    """Delete a job."""
    ip = get_client_ip(request)
    job = db.get(Job, job_id)
    if not job:
        return RedirectResponse("/jobs?msg=notfound", status_code=302)
    db.delete(job)
    db.commit()
    write_operation_log(db, user_id=admin.id, username=admin.username, action="job_delete",
                        target_id=job_id, detail={"title": job.title}, ip=ip)
    return RedirectResponse("/jobs?msg=deleted", status_code=302)

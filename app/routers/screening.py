"""Screening routes: rank resumes against a job and support CSV export."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse
from sqlmodel import Session, select

from app.database import get_session
from app.models import Job, JobStatus, User
from app.services.score_service import ensure_default_rule, get_active_rule, screen_candidates
from app.utils.rbac import get_current_user
from app.utils.templating import render


router = APIRouter(prefix="/screening", tags=["screening"])


def _pick_job(db: Session, job_id: int | None) -> Job | None:
    """Resolve the target job: explicit id, else first open job, else first job."""
    if job_id:
        job = db.get(Job, job_id)
        if job:
            return job
    open_job = db.exec(
        select(Job).where(Job.status == JobStatus.Open.value).order_by(Job.id)
    ).first()
    return open_job or db.exec(select(Job).order_by(Job.id)).first()


@router.get("")
def screening_page(
    request: Request,
    job_id: int | None = Query(default=None),
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Render the smart screening page with ranked candidates."""
    jobs = db.exec(select(Job).order_by(Job.id)).all()
    rule = get_active_rule(db) or ensure_default_rule(db)
    target = _pick_job(db, job_id)
    if not target:
        return render(request, "screening.html", {
            "jobs": jobs, "target": None, "results": [], "rule": rule,
            "menu": "screening", "admin": admin, "error": "暂无岗位，请先创建并开放岗位。",
        })
    results = screen_candidates(db, target, rule)
    return render(request, "screening.html", {
        "jobs": jobs, "target": target, "results": results, "rule": rule,
        "menu": "screening", "admin": admin, "error": "",
    })


@router.get("/export")
def export_csv(
    request: Request,
    job_id: int | None = Query(default=None),
    admin: User = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> Response:
    """Export the screening shortlist for the selected job as CSV."""
    rule = get_active_rule(db) or ensure_default_rule(db)
    target = _pick_job(db, job_id)
    if not target:
        return Response("没有岗位", status_code=400)
    results = screen_candidates(db, target, rule)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["排名", "姓名", "邮箱", "电话", "技能数", "经历数", "学历数", "总分", "建议"])
    for idx, item in enumerate(results, start=1):
        writer.writerow([
            idx, item["name"], item["email"], item["phone"], item["skills"],
            item["experience"], item["education"], item["score"], item["label"],
        ])
    content = "\ufeff" + buffer.getvalue()  # UTF-8 BOM for Excel
    filename = f"screening_job{target.id}.csv"
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

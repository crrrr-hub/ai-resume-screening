"""Tests for the smart screening page and CSV export."""

from datetime import datetime


def _create_open_job(logged_in_client) -> int:
    from sqlmodel import select

    from app.database import get_session
    from app.models import Job

    logged_in_client.post("/jobs", data={"title": "后端工程师", "job_status": "open"})
    sess = next(get_session())
    job_id = sess.exec(select(Job).order_by(Job.id)).all()[-1].id
    sess.close()
    return job_id


def _insert_resume(db, name: str, raw_text: str) -> None:
    from app.models import Resume, ResumeStatus

    resume = Resume(
        file_name=f"{name}.docx", file_path=f"uploads/{name}.docx", name=name,
        email=f"{name}@example.com", phone="13800000000",
        skills=["python", "mysql", "redis"] if name == "强" else [],
        experience=[{"company": "腾讯科技有限公司", "time": "2020-01 - 2024-06"}] if name == "强" else [],
        education=[{"school": "清华大学", "degree": "博士"}] if name == "强" else [],
        raw_text=raw_text, status=ResumeStatus.Parsed.value, upload_time=datetime.now(),
    )
    db.add(resume)
    db.commit()


def test_screening_requires_login(client):
    assert client.get("/screening").status_code == 401


def test_screening_ranks_candidates(logged_in_client, db):
    _create_open_job(logged_in_client)
    _insert_resume(db, "强", "博士 清华大学 2020-01 - 2024-06 腾讯科技有限公司 Python MySQL Redis Docker 后端开发 项目")
    _insert_resume(db, "弱", "专科 2023-01 - 2023-06 某中心 简单 基础")
    resp = logged_in_client.get("/screening")
    assert resp.status_code == 200
    assert "智能筛选" in resp.text
    assert "强" in resp.text and "弱" in resp.text
    # Strong candidate should be ranked before the weak one.
    assert resp.text.index("强") < resp.text.index("弱")


def test_screening_csv(logged_in_client, db):
    job_id = _create_open_job(logged_in_client)
    _insert_resume(db, "强", "博士 清华大学 2020-01 - 2024-06 腾讯科技有限公司 Python MySQL Redis Docker 后端开发 项目")
    resp = logged_in_client.get(f"/screening/export?job_id={job_id}")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    body = resp.content.decode("utf-8-sig")
    assert "姓名" in body
    assert "强" in body

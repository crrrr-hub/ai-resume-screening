"""Score / rescoring API tests."""

from tests.conftest import make_docx_bytes


def _upload_scored(logged_in_client) -> tuple[int, int]:
    from sqlmodel import select
    from app.database import get_session
    from app.models import Job, Resume

    logged_in_client.post("/jobs", data={
        "title": "后端开发工程师", "department": "技术部", "job_status": "open",
    })
    sess = next(get_session())
    job = sess.exec(select(Job).order_by(Job.id)).first()
    job_id = job.id
    sess.close()
    logged_in_client.post("/resumes/upload", data={"job_id": str(job_id)},
                          files={"file": ("r.docx", make_docx_bytes(),
                                          "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    sess = next(get_session())
    resume = sess.exec(select(Resume).order_by(Resume.id)).first()
    resume_id = resume.id
    sess.close()
    return resume_id, job_id


def test_score_list_and_detail(logged_in_client):
    _upload_scored(logged_in_client)
    resp = logged_in_client.get("/scores")
    assert resp.status_code == 200
    from sqlmodel import select
    from app.database import get_session
    from app.models import Score

    sess = next(get_session())
    score = sess.exec(select(Score).order_by(Score.id)).first()
    score_id = score.id
    sess.close()
    detail = logged_in_client.get(f"/scores/{score_id}")
    assert detail.status_code == 200
    assert "评分详情" in detail.text


def test_manual_rescore(logged_in_client):
    resume_id, job_id = _upload_scored(logged_in_client)
    resp = logged_in_client.post(f"/scores/{resume_id}/rescore",
                                 data={"job_id": str(job_id)}, follow_redirects=False)
    assert resp.status_code == 302
    from app.models import Score, Resume
    from sqlmodel import select, func
    from app.database import get_session

    sess = next(get_session())
    count = sess.exec(select(func.count()).select_from(Score).where(Score.resume_id == resume_id)).one()
    # Auto-score + manual rescore = 2 records (trim keeps up to 5).
    assert count == 2
    resume = sess.get(Resume, resume_id)
    assert resume.status == "scored"
    sess.close()


def test_rescore_requires_job(logged_in_client):
    resume_id, _ = _upload_scored(logged_in_client)
    resp = logged_in_client.post(f"/scores/{resume_id}/rescore", data={"job_id": ""},
                                 follow_redirects=False)
    assert resp.status_code == 302


def test_viewer_cannot_rescore(viewer_client):
    resp = viewer_client.post("/scores/1/rescore", data={"job_id": "1"})
    assert resp.status_code == 403

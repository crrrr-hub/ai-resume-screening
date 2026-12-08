"""Resume upload / list / detail / delete API tests."""

from tests.conftest import CAPTCHA, make_docx_bytes


def _create_job(logged_in_client) -> int:
    from sqlmodel import select
    from app.database import get_session
    from app.models import Job

    logged_in_client.post("/jobs", data={
        "title": "后端开发工程师", "department": "技术部", "job_status": "open",
        "requirements": "Python FastAPI MySQL",
    })
    sess = next(get_session())
    job = sess.exec(select(Job).order_by(Job.id)).first()
    job_id = job.id
    sess.close()
    return job_id


def test_upload_and_parse_and_score(logged_in_client):
    job_id = _create_job(logged_in_client)
    files = {"file": ("resume.docx", make_docx_bytes(),
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    resp = logged_in_client.post("/resumes/upload", data={"job_id": str(job_id)},
                                 files=files, follow_redirects=True)
    assert resp.status_code == 200
    assert "张三" in resp.text

    # List shows the resume.
    lst = logged_in_client.get("/resumes")
    assert "张三" in lst.text

    from sqlmodel import select
    from app.database import get_session
    from app.models import Resume

    sess = next(get_session())
    resume = sess.exec(select(Resume).order_by(Resume.id)).first()
    resume_id = resume.id
    sess.close()
    assert resume_id
    detail = logged_in_client.get(f"/resumes/{resume_id}")
    assert "评分" in detail.text


def test_upload_extension_mismatch(logged_in_client):
    job_id = _create_job(logged_in_client)
    files = {"file": ("resume.docx", b"%PDF-1.4 fake pdf data",
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    resp = logged_in_client.post("/resumes/upload", data={"job_id": str(job_id)},
                                 files=files)
    assert resp.status_code == 200
    assert "文件内容与扩展名不符" in resp.text


def test_upload_invalid_extension(logged_in_client):
    files = {"file": ("resume.exe", b"MZ....", "application/octet-stream")}
    resp = logged_in_client.post("/resumes/upload", files=files)
    assert resp.status_code == 200
    assert "不支持的文件类型" in resp.text


def test_delete_resume(logged_in_client):
    job_id = _create_job(logged_in_client)
    files = {"file": ("resume.docx", make_docx_bytes(),
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    logged_in_client.post("/resumes/upload", data={"job_id": str(job_id)}, files=files)
    from sqlmodel import select
    from app.database import get_session
    from app.models import Resume

    sess = next(get_session())
    resume = sess.exec(select(Resume).order_by(Resume.id)).first()
    resume_id = resume.id
    sess.close()
    resp = logged_in_client.post(f"/resumes/{resume_id}/delete", follow_redirects=False)
    assert resp.status_code == 302
    assert "张三" not in logged_in_client.get("/resumes").text


def test_batch_delete(logged_in_client):
    job_id = _create_job(logged_in_client)
    files = {"file": ("resume.docx", make_docx_bytes(),
                      "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    logged_in_client.post("/resumes/upload", data={"job_id": str(job_id)}, files=files)
    resp = logged_in_client.post("/resumes/batch-delete", data={
        "start": "2026-08-01", "end": "2026-12-31",
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "张三" not in logged_in_client.get("/resumes").text


def test_viewer_cannot_upload(viewer_client):
    resp = viewer_client.get("/resumes/upload")
    assert resp.status_code == 403

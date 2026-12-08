"""Job management API tests."""


def test_job_create_list_detail_edit_delete(logged_in_client):
    data = {
        "title": "后端开发工程师", "department": "技术部", "description": "后端开发",
        "requirements": "3年Python经验", "salary_range": "20k-35k",
        "publish_date": "2026-08-28", "deadline": "2026-09-28", "job_status": "open",
    }
    resp = logged_in_client.post("/jobs", data=data, follow_redirects=False)
    assert resp.status_code == 302
    assert "后端开发工程师" in logged_in_client.get("/jobs").text

    from sqlmodel import select
    from app.database import get_session
    from app.models import Job

    sess = next(get_session())
    job = sess.exec(select(Job).order_by(Job.id)).first()
    job_id = job.id
    sess.close()

    detail = logged_in_client.get(f"/jobs/{job_id}")
    assert detail.status_code == 200
    assert "后端开发工程师" in detail.text

    resp = logged_in_client.post(f"/jobs/{job_id}", data={
        "title": "高级后端工程师", "department": "技术部", "requirements": "5年Python",
        "job_status": "closed",
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "高级后端工程师" in logged_in_client.get("/jobs").text

    resp = logged_in_client.post(f"/jobs/{job_id}/delete", follow_redirects=False)
    assert resp.status_code == 302
    assert "高级后端工程师" not in logged_in_client.get("/jobs").text


def test_job_create_requires_role(viewer_client):
    resp = viewer_client.post("/jobs", data={"title": "x", "job_status": "open"})
    assert resp.status_code == 403


def test_job_empty_title_rejected(logged_in_client):
    resp = logged_in_client.post("/jobs", data={"title": "   ", "job_status": "open"})
    assert resp.status_code == 200
    assert "岗位名称不能为空" in resp.text


def test_job_not_found(logged_in_client):
    assert logged_in_client.get("/jobs/99999", follow_redirects=False).status_code == 302

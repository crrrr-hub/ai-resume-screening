"""Upload the generated 梁晋维 resume to the site and score it end to end.

Runs INSIDE the app container (project deps + real DATABASE_URL available):
    docker cp resume.docx jianli_app:/app/resume.docx
    docker cp upload_and_score_liangjinwei.py jianli_app:/app/upload_and_score.py
    docker exec jianli_app python /app/upload_and_score.py

The captcha is neutralised by patching the generator, so no OCR is needed.
All other logic (create job, upload, parse, score) runs for real against MySQL.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

import app.main as app_main
import app.routers.auth as auth_module
from app.database import engine
from app.models import Job, JobStatus, Resume, Score


RESUME_FILE = Path("/app/resume.docx")

USERNAME = "admin"
PASSWORD = "123456"

JOB_TITLE = "后端架构工程师"
JOB_DEPARTMENT = "技术部"
JOB_DESCRIPTION = "负责交易系统的云原生架构设计、服务治理与高并发性能优化。"
JOB_REQUIREMENTS = (
    "5年以上后端研发经验，熟悉 Python/Go，掌握 MySQL、Redis、Kafka、Docker、Kubernetes，"
    "具备高并发与微服务架构经验，计算机相关专业本科及以上学历。"
)
JOB_SALARY = "40k-70k"


def get_latest_job() -> Job | None:
    with Session(engine) as db:
        jobs = db.exec(select(Job).order_by(Job.id)).all()
        return jobs[-1] if jobs else None


def ensure_open_job(client: TestClient) -> int:
    with Session(engine) as db:
        job = db.exec(
            select(Job).where(Job.status == JobStatus.Open.value).order_by(Job.id)
        ).first()
        if job:
            print(f"复用已有开放岗位：#{job.id} {job.title}")
            return job.id

    resp = client.post(
        "/jobs",
        data={
            "title": JOB_TITLE,
            "department": JOB_DEPARTMENT,
            "description": JOB_DESCRIPTION,
            "requirements": JOB_REQUIREMENTS,
            "salary_range": JOB_SALARY,
            "job_status": JobStatus.Open.value,
        },
        follow_redirects=False,
    )
    print(f"创建岗位：{resp.status_code}")
    job = get_latest_job()
    if not job:
        raise RuntimeError("岗位创建失败")
    print(f"已创建岗位：#{job.id} {job.title}")
    return job.id


def main() -> None:
    print(f"简历文件：{RESUME_FILE} ({RESUME_FILE.stat().st_size} bytes)\n")

    auth_module.generate_captcha_text = lambda length=4: "abcd"

    with TestClient(app_main.app) as client:
        client.get("/auth/captcha")
        login = client.post(
            "/auth/login",
            data={"username": USERNAME, "password": PASSWORD, "captcha": "abcd"},
            follow_redirects=False,
        )
        print(f"登录：{login.status_code}")
        if login.status_code != 302:
            print(login.text[:500])
            raise SystemExit(1)

        job_id = ensure_open_job(client)

        data = RESUME_FILE.read_bytes()
        resp = client.post(
            "/resumes/upload",
            data={"job_id": str(job_id)},
            files={"file": (
                RESUME_FILE.name,
                data,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )},
            follow_redirects=True,
        )
        print(f"上传：{resp.status_code}")
        if resp.status_code != 200:
            print(resp.text[:800])
            raise SystemExit(1)

        with Session(engine) as db:
            resume = db.exec(select(Resume).order_by(col(Resume.id).desc())).first()
            print()
            print("============ 简历记录 ============")
            print(f"ID      ：{resume.id}")
            print(f"姓名    ：{resume.name}")
            print(f"邮箱    ：{resume.email}")
            print(f"电话    ：{resume.phone}")
            print(f"状态    ：{resume.status}")
            print(f"文件    ：{resume.file_name}")
            print(f"技能    ：{len(resume.skills or [])} 项 -> {resume.skills}")
            print(f"教育    ：{len(resume.education or [])} 条")
            print(f"工作经历：{len(resume.experience or [])} 条")

            score = db.exec(
                select(Score).where(Score.resume_id == resume.id).order_by(col(Score.id).desc())
            ).first()

            print()
            print("============ 评分结果 ============")
            if not score:
                print("（暂无评分记录）")
                return
            print(f"总分    ：{score.total_score}")
            print(f"AI状态  ：{score.ai_status}")
            print(f"评分时间：{score.created_at}")
            dims = score.dimension_scores or {}
            if dims:
                print("维度明细：")
                for key, value in dims.items():
                    print(f"  - {key}: {value}")
            for attr in ("ai_comment", "comment", "summary"):
                value = getattr(score, attr, None)
                if value:
                    print(f"{attr}：{value}")


if __name__ == "__main__":
    main()

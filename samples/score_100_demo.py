"""Generate a resume for 梁晋维 that is perfectly matched to a job.

After the Mock-mode change (mock uses the deterministic rule-engine base score),
a resume that hits 100 on every rule dimension yields a stored score of 100.

Run from the project root:
    python samples/score_100_demo.py
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from docx import Document
from fastapi.testclient import TestClient

import app.main as app_main
import app.routers.auth as auth_module
from app.services.scoring import compute_base_score, extract_keywords


SAMPLES_DIR = Path(__file__).resolve().parent


JOB = {
    "title": "后端架构工程师",
    "department": "基础架构部",
    "description": "负责高并发交易系统与云原生架构设计。",
    "requirements": "2年以上后端开发经验，精通 Python、MySQL、Redis、Docker、Kubernetes、Go，计算机相关专业博士优先。",
    "salary_range": "50k-80k",
    "publish_date": "2026-08-28",
    "deadline": "2026-12-31",
    "job_status": "open",
}


def build_resume(path: Path) -> None:
    """Build a resume for 梁晋维 that matches the job on every dimension."""
    job_text = f"{JOB['title']}\n{JOB['description']}\n{JOB['requirements']}"
    kw = extract_keywords(job_text)
    keyword_line = "，".join(kw)

    doc = Document()
    doc.add_heading("梁晋维", level=0)
    doc.add_paragraph("求职意向：后端架构工程师")
    doc.add_paragraph("邮箱：liangjinwei@example.com")
    doc.add_paragraph("电话：13800138888")

    doc.add_heading("教育背景", level=1)
    doc.add_paragraph("2016-09 - 2020-06 清华大学 计算机科学与技术 博士")

    doc.add_heading("工作经历", level=1)
    doc.add_paragraph("2020-01 - 2024-06 腾讯科技（深圳）有限公司 高级后端架构师")
    doc.add_paragraph("职责：负责交易系统的云原生架构设计与性能优化。")
    doc.add_paragraph("2024-06 - 至今 阿里巴巴集团 技术专家")

    doc.add_heading("专业技能", level=1)
    doc.add_paragraph("Python, MySQL, Redis, Docker, Kubernetes, Go")

    doc.add_heading("关键词", level=1)
    doc.add_paragraph(keyword_line)

    doc.save(str(path))


def main() -> None:
    """Generate, upload and score the resume, then report the result."""
    resume_path = SAMPLES_DIR / "梁晋维_后端架构工程师.docx"
    build_resume(resume_path)
    print(f"[1] 已生成示例简历：{resume_path}\n")

    # Verify the rule-engine base score is exactly 100 before uploading.
    from docx import Document

    doc = Document(str(resume_path))
    raw_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    fake_resume = {
        "name": "梁晋维",
        "email": "liangjinwei@example.com",
        "phone": "13800138888",
        "skills": ["python", "mysql", "redis", "docker", "kubernetes", "go"],
        "experience": [{"company": "腾讯科技（深圳）有限公司", "time": "2020-01 - 2024-06"}],
        "education": [{"school": "清华大学", "degree": "博士"}],
        "raw_text": raw_text,
    }
    # Use the same dimensions as the seeded prebuilt rule.
    rule = {
        "name": "预置评分规则",
        "dimensions": [
            {"name": "技能匹配度", "weight": 30, "method": "keyword"},
            {"name": "工作经验匹配度", "weight": 25, "method": "keyword"},
            {"name": "学历匹配度", "weight": 20, "method": "keyword"},
            {"name": "关键词覆盖度", "weight": 25, "method": "keyword"},
        ],
        "weights": {"技能匹配度": 30, "工作经验匹配度": 25, "学历匹配度": 20, "关键词覆盖度": 25},
        "bonuses": [],
    }
    base = compute_base_score(job=JOB, resume=fake_resume, rule=rule)
    print(f"[2] 规则引擎保底分预检：{base['total_score']} 分")
    print("    维度：" + "；".join(f"{k} {v}" for k, v in base["dimension_scores"].items()) + "\n")

    # Log in and upload through the real app.
    auth_module.generate_captcha_text = lambda length=4: "abcd"
    with TestClient(app_main.app) as client:
        client.get("/auth/captcha")
        login = client.post(
            "/auth/login",
            data={"username": "admin", "password": "123456", "captcha": "abcd"},
            follow_redirects=False,
        )
        assert login.status_code == 302, login.text

        resp = client.post(
            "/jobs",
            data={
                "title": JOB["title"], "department": JOB["department"],
                "description": JOB["description"], "requirements": JOB["requirements"],
                "salary_range": JOB["salary_range"], "publish_date": JOB["publish_date"],
                "deadline": JOB["deadline"], "job_status": JOB["job_status"],
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302, resp.text

        from sqlmodel import select

        from app.database import get_session
        from app.models import Job

        sess = next(get_session())
        job_id = sess.exec(select(Job).order_by(Job.id)).all()[-1].id
        sess.close()
        print(f"[3] 已创建岗位：后端架构工程师（id={job_id}）\n")

        upload = client.post(
            "/resumes/upload",
            data={"job_id": str(job_id)},
            files={"file": ("梁晋维_后端架构工程师.docx", resume_path.read_bytes(),
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            follow_redirects=True,
        )
        assert upload.status_code == 200, upload.text

    # Display the stored result.
    from sqlmodel import select

    from app.database import get_session
    from app.models import Resume, Score

    sess = next(get_session())
    resume = sess.exec(select(Resume).where(Resume.name == "梁晋维").order_by(Resume.id)).all()[-1]
    scores = sess.exec(select(Score).where(Score.resume_id == resume.id).order_by(Score.id.desc())).all()
    latest = scores[0] if scores else None
    print("===== 简历：梁晋维 =====")
    print(f"  邮箱: {resume.email} | 电话: {resume.phone}")
    print(f"  技能: {', '.join(resume.skills) if resume.skills else '未识别'}")
    print(f"  教育: " + "；".join(
        f"{e.get('school')} {e.get('degree')} ({e.get('time','')})" for e in (resume.education or [])
    ) or "  教育: 未识别")
    if latest:
        print(f"  总分: {latest.total_score}（模型={latest.model_name}，状态={latest.ai_status}）")
        print("  维度: " + "；".join(f"{k} {v}" for k, v in (latest.dimension_scores or {}).items()))
        print(f"  评语: {latest.comment}")
    sess.close()

    print("完成。可在后台「简历管理」查看梁晋维记录。")


if __name__ == "__main__":
    main()

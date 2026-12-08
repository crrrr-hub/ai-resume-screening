"""Generate sample resumes and run an end-to-end demo against the project.

Run from the project root:
    python samples/run_demo.py

This creates a strong Word resume and a PDF resume under `samples/`, then
exercises login -> create job -> upload/parse -> auto score -> manual rescore.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from docx import Document
from fastapi.testclient import TestClient

import app.main as app_main
import app.routers.auth as auth_module


SAMPLES_DIR = Path(__file__).resolve().parent


def build_word_resume(path: Path) -> None:
    """Build a well-structured senior backend-engineer resume (.docx)."""
    doc = Document()
    doc.add_heading("张伟", level=0)
    doc.add_paragraph("求职意向：高级后端工程师")
    doc.add_paragraph("邮箱：zhangwei@example.com")
    doc.add_paragraph("电话：13800138000")
    doc.add_paragraph("籍贯：北京 ｜ 工作年限：7 年")

    doc.add_heading("教育背景", level=1)
    doc.add_paragraph("2014-09 - 2018-06 清华大学 计算机科学与技术 本科")
    doc.add_paragraph("2018-09 - 2021-06 北京大学 软件工程 硕士")

    doc.add_heading("工作经历", level=1)
    doc.add_paragraph("2021-07 - 至今 腾讯科技有限公司 高级后端开发工程师")
    doc.add_paragraph("职责：负责交易系统的架构与性能优化，主导高并发下单链路重构。")
    doc.add_paragraph("2018-07 - 2021-06 阿里巴巴集团 后端开发工程师")
    doc.add_paragraph("职责：参与电商中台服务的开发与稳定性建设。")

    doc.add_heading("项目经验", level=1)
    doc.add_paragraph("分布式订单系统：基于 MySQL、Redis、Kafka、Docker、Kubernetes 搭建。")
    doc.add_paragraph("智能风控平台：使用 Python、FastAPI、Elasticsearch、机器学习模型。")

    doc.add_heading("专业技能", level=1)
    doc.add_paragraph(
        "Python, Go, FastAPI, Django, MySQL, Redis, MongoDB, Kafka, Elasticsearch, "
        "Docker, Kubernetes, Git, Linux, 机器学习, PyTorch, TensorFlow, 大数据"
    )

    doc.add_heading("证书与荣誉", level=1)
    doc.add_paragraph("AWS 认证解决方案架构师 ｜ 英语六级 ｜ 蓝桥杯程序设计大赛一等奖")
    doc.save(str(path))


def build_pdf_resume(path: Path) -> None:
    """Build a minimal but valid PDF resume with extractable ASCII text."""
    lines = [
        "Li Na",
        "Senior Frontend Engineer",
        "Email lina@example.com",
        "Phone 13900139000",
        "Skills: JavaScript TypeScript React Node.js Docker Git",
        "Experience: 2020-07 - 2023-06 Alibaba Group Frontend Engineer",
        "Education: 2016-09 - 2020-06 Peking University Computer Science Bachelor",
    ]
    content = b"BT\n/F1 12 Tf\n14 TL\n" + b"".join(
        b"(%s) Tj T*\n" % line.encode("latin-1") for line in lines
    ) + b"ET\n"
    objects = {
        1: "<< /Type /Catalog /Pages 2 0 R >>",
        2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        5: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    objects[4] = f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream"

    body = b"%PDF-1.4\n"
    offsets: dict[int, int] = {}
    for num in sorted(objects):
        offsets[num] = len(body)
        obj = objects[num]
        encoded = obj if isinstance(obj, bytes) else obj.encode()
        body += f"{num} 0 obj\n".encode() + encoded + b"\nendobj\n"
    xref_pos = len(body)
    body += b"xref\n" + f"0 {len(objects) + 1}\n".encode()
    body += b"0000000000 65535 f \n"
    for num in sorted(objects):
        body += f"{offsets[num]:010d} 00000 n \n".encode()
    body += b"trailer\n<< /Size " + f"{len(objects) + 1}".encode() + b" /Root 1 0 R >>\n"
    body += b"startxref\n" + f"{xref_pos}".encode() + b"\n%%EOF"
    path.write_bytes(body)


def create_job(client, payload: dict) -> int:
    """Create a job via the UI and return its id."""
    resp = client.post("/jobs", data=payload, follow_redirects=False)
    assert resp.status_code == 302, resp.text
    from sqlmodel import select

    from app.database import get_session
    from app.models import Job

    sess = next(get_session())
    job = sess.exec(select(Job).order_by(Job.id)).all()[-1]
    job_id = job.id
    sess.close()
    return job_id


def upload(client, job_id: int, filename: str, data: bytes, mime: str) -> int:
    """Upload a resume and return the resume id."""
    from sqlmodel import select

    from app.database import get_session
    from app.models import Resume

    sess = next(get_session())
    before = len(sess.exec(select(Resume)).all())
    sess.close()

    resp = client.post(
        "/resumes/upload",
        data={"job_id": str(job_id)},
        files={"file": (filename, data, mime)},
        follow_redirects=True,
    )
    assert resp.status_code == 200, resp.text

    sess = next(get_session())
    after = sess.exec(select(Resume)).all()
    assert len(after) > before, f"上传失败（可能解析失败）：\n{resp.text[:400]}"
    resume = after[-1]
    resume_id = resume.id
    sess.close()
    return resume_id


def main() -> None:
    """Run the demo."""
    # 1. Build sample files.
    word_path = SAMPLES_DIR / "张伟_高级后端工程师.docx"
    pdf_path = SAMPLES_DIR / "李娜_前端工程师.pdf"
    build_word_resume(word_path)
    build_pdf_resume(pdf_path)
    print(f"[1] 已生成示例简历：\n    {word_path}\n    {pdf_path}\n")

    # 2. Log into the running app.
    auth_module.generate_captcha_text = lambda length=4: "abcd"
    with TestClient(app_main.app) as client:
        client.get("/auth/captcha")
        login = client.post(
            "/auth/login",
            data={"username": "admin", "password": "123456", "captcha": "abcd"},
            follow_redirects=False,
        )
        assert login.status_code == 302, login.text
        print("[2] 登录成功（admin / 123456）\n")

        # 3. Create jobs.
        backend_job = create_job(client, {
            "title": "高级后端开发工程师",
            "department": "技术部",
            "description": "负责交易与风控系统的后端架构与开发。",
            "requirements": "5年以上Python/Go经验，熟悉 MySQL、Redis、Kafka、Docker、Kubernetes，本科以上学历。",
            "salary_range": "35k-60k",
            "publish_date": "2026-08-28",
            "deadline": "2026-12-31",
            "job_status": "open",
        })
        frontend_job = create_job(client, {
            "title": "高级前端开发工程师",
            "department": "产品技术部",
            "description": "负责前端界面与工程化建设。",
            "requirements": "3年以上 JavaScript/TypeScript/React 经验，熟悉 Docker、Git。",
            "salary_range": "25k-40k",
            "publish_date": "2026-08-28",
            "deadline": "2026-11-30",
            "job_status": "open",
        })
        print(f"[3] 已创建岗位：\n    后端岗 id={backend_job}\n    前端岗 id={frontend_job}\n")

        # 4. Upload & parse & auto-score the Word resume.
        word_data = word_path.read_bytes()
        resume_id = upload(
            client, backend_job, word_path.name, word_data,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        print(f"[4] 已上传并解析Word简历，resume_id={resume_id}\n")
        detail = client.get(f"/resumes/{resume_id}")
        assert detail.status_code == 200, detail.text

        # 5. Upload the PDF resume.
        pdf_data = pdf_path.read_bytes()
        pdf_resume_id = upload(client, frontend_job, pdf_path.name, pdf_data, "application/pdf")
        print(f"[5] 已上传并解析PDF简历，resume_id={pdf_resume_id}\n")

        # 6. Manual rescore on the Word resume.
        rescore = client.post(
            f"/scores/{resume_id}/rescore",
            data={"job_id": str(backend_job)},
            follow_redirects=False,
        )
        print(f"[6] 手动重新评分：HTTP {rescore.status_code}\n")

        # 7. Capture the latest scores to report.
        from sqlmodel import select

        from app.database import get_session
        from app.models import Resume, Score

        sess = next(get_session())
        resumes = sess.exec(select(Resume).where(Resume.id.in_([resume_id, pdf_resume_id]))).all()
        for r in resumes:
            scores = sess.exec(select(Score).where(Score.resume_id == r.id).order_by(Score.id.desc())).all()
            latest = scores[0] if scores else None
            print(f"===== 简历：{r.name}（{r.file_name}）=====")
            print(f"  邮箱: {r.email or '-'} | 电话: {r.phone or '-'}")
            print(f"  技能: {', '.join(r.skills) if r.skills else '未识别'}")
            print(f"  教育: " + "；".join(
                f"{e.get('school')} {e.get('degree')} ({e.get('time','')})" for e in (r.education or [])
            ) or "  教育: 未识别")
            print(f"  经历: " + "；".join(
                f"{x.get('company')} {x.get('position','')}" for x in (r.experience or [])
            ) or "  经历: 未识别")
            if latest:
                print(f"  总分: {latest.total_score}（{latest.model_name}，状态={latest.ai_status}，耗时{latest.elapsed_time}s）")
                print(f"  评语: {latest.comment}")
                print(f"  维度: " + "；".join(f"{k} {v}" for k, v in (latest.dimension_scores or {}).items()))
            else:
                print("  暂无评分记录")
            print()
        sess.close()

    print("演示结束。可在后台「简历管理 / 评分结果」中查看以上记录。")


if __name__ == "__main__":
    main()

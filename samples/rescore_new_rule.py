"""Verify the rebalanced rule and rescore the demo resumes with it.

Run from the project root:
    python samples/rescore_new_rule.py
"""

from __future__ import annotations

import os

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from fastapi.testclient import TestClient
from sqlmodel import select

import app.main as app_main
import app.routers.auth as auth_module
from app.database import get_session
from app.models import Resume, Score, ScoreRule
from app.services.score_service import get_active_rule


NAMES = ["王晓峰", "陈雨桐", "林思远", "赵梦琪", "孙志强", "刘一诺"]


def main() -> None:
    """Print the active rule dimensions, then rescore each demo resume."""
    sess = next(get_session())
    rule = get_active_rule(sess)
    print("当前启用评分规则：", rule.name, "v", rule.version)
    print("维度：", [d.get("name") for d in (rule.dimensions or [])])
    print("权重：", rule.weights)
    print()
    sess.close()

    auth_module.generate_captcha_text = lambda length=4: "abcd"
    with TestClient(app_main.app) as client:
        client.get("/auth/captcha")
        login = client.post(
            "/auth/login",
            data={"username": "admin", "password": "123456", "captcha": "abcd"},
            follow_redirects=False,
        )
        assert login.status_code == 302, login.text

        rows = []
        for name in NAMES:
            sess = next(get_session())
            resume = sess.exec(select(Resume).where(Resume.name == name).order_by(Resume.id)).all()[-1]
            scores = sess.exec(
                select(Score).where(Score.resume_id == resume.id).order_by(Score.id.desc())
            ).all()
            old_score = scores[0].total_score if scores else 0
            job_id = scores[0].job_id if scores else None
            sess.close()

            if job_id is None:
                rows.append((name, None, old_score, {}, "无岗位"))
                continue

            resp = client.post(
                f"/scores/{resume.id}/rescore",
                data={"job_id": str(job_id)},
                follow_redirects=False,
            )
            assert resp.status_code == 302, resp.text

            sess = next(get_session())
            latest = sess.exec(
                select(Score).where(Score.resume_id == resume.id).order_by(Score.id.desc())
            ).first()
            rows.append((name, old_score, latest.total_score, latest.dimension_scores or {},
                         latest.ai_status))
            sess.close()

    print("================ 新规则重新评分对比 ================")
    for name, old, new, dims, status in rows:
        dim_text = " | ".join(f"{k}:{v}" for k, v in dims.items())
        old_txt = f"{old:.2f}" if old is not None else "-"
        new_txt = f"{new:.2f}" if new is not None else "-"
        print(f"{name}：旧 {old_txt}  →  新 {new_txt}  [{status}]")
        print(f"  维度：{dim_text}")
    print("完成。可在后台「评分结果」查看最新记录。")


if __name__ == "__main__":
    main()

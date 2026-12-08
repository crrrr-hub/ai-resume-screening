"""Generate several realistic, content-rich resumes and score them end to end.

The resumes are written like real CVs (summary, education, multiple jobs with
responsibility bullets, projects with outcomes, skills, certifications,
self-evaluation) rather than keyword-stuffed documents. They are uploaded to
matching open jobs and scored by the existing rule engine (Mock mode).

Run from the project root:
    python samples/generate_multi_resumes.py
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from docx import Document
from fastapi.testclient import TestClient

import app.main as app_main
import app.routers.auth as auth_module


SAMPLES_DIR = Path(__file__).resolve().parent


JOB_ITEMS = {
    "backend": {
        "title": "高级后端开发工程师",
        "department": "技术部",
        "description": "负责交易系统、服务治理与高并发架构，保障系统稳定性。",
        "requirements": "5年以上后端研发经验，熟悉 Python/Go，掌握 MySQL、Redis、Kafka、Docker、Kubernetes，具备高并发与微服务架构经验，本科及以上学历。",
        "salary_range": "35k-60k",
    },
    "data": {
        "title": "高级数据分析师",
        "department": "数据智能部",
        "description": "负责业务指标体系搭建、数据挖掘与策略分析，支撑增长决策。",
        "requirements": "3年以上数据分析经验，精通 SQL、Python、pandas，熟悉机器学习与AB实验，本科及以上学历。",
        "salary_range": "25k-45k",
    },
    "frontend": {
        "title": "资深前端开发工程师",
        "department": "体验技术部",
        "description": "负责前端架构、工程化与性能优化，建设组件库。",
        "requirements": "3年以上前端经验，熟练 JavaScript/TypeScript/React/Vue，掌握工程化与 Node.js，本科及以上学历。",
        "salary_range": "25k-45k",
    },
    "product": {
        "title": "高级产品经理",
        "department": "产品中心",
        "description": "负责B端产品规划、需求分析与版本交付。",
        "requirements": "3年以上产品经验，具备从0到1产品能力，熟悉用户研究与数据分析，沟通协调能力强，本科及以上学历。",
        "salary_range": "30k-50k",
    },
    "sre": {
        "title": "运维开发工程师（SRE）",
        "department": "基础架构部",
        "description": "负责云平台运维、监控告警与自动化平台建设。",
        "requirements": "3年以上运维/运维开发经验，熟练掌握 Linux、Python、Docker、Kubernetes、CI/CD，本科及以上学历。",
        "salary_range": "25k-45k",
    },
    "junior": {
        "title": "初级后端开发工程师",
        "department": "研发部",
        "description": "负责业务模块开发与接口联调。",
        "requirements": "应届或1年以内经验，掌握 Python 或 Java，了解 MySQL、Redis，学习能力强。",
        "salary_range": "12k-20k",
    },
}


CANDIDATES = [
    {
        "name": "王晓峰",
        "role": "backend",
        "intent": "高级后端开发工程师",
        "summary": "7年互联网后端研发经验，主导过日订单千万级的交易系统，喜欢从稳定性与可观测性两个角度推进架构演进。",
        "education": [
            {"time": "2014-09 - 2018-06", "school": "华南理工大学", "major": "计算机科学与技术", "degree": "本科"},
        ],
        "experience": [
            {"time": "2021-07 - 至今", "company": "腾讯科技有限公司", "position": "资深后端开发工程师",
             "bullets": [
                 "负责交易微服务架构升级，拆分订单/支付/库存服务，核心链路P99从120ms降到65ms。",
                 "搭建服务治理与全链路监控平台，故障恢复时长从40分钟降到8分钟。",
                 "主导数据一致性方案（本地消息表+重试），支撑双11大促零资损。",
             ]},
            {"time": "2018-07 - 2021-06", "company": "网易集团", "position": "后端开发工程师",
             "bullets": [
                 "参与电商中台商品/库存服务开发，负责缓存与热点隔离设计。",
                 "推进接口性能优化，单接口QPS提升3倍，上线自动化回归。",
             ]},
        ],
        "projects": [
            {"name": "分布式订单系统", "desc": "面向大促的高可用下单链路", "highlights": ["基于 MySQL 分库分表 + Redis", "Kafka 削峰，Docker/Kubernetes 弹性伸缩"]},
        ],
        "skills": "Python, Go, Java, MySQL, Redis, Kafka, Elasticsearch, Docker, Kubernetes, Git, Linux",
        "certificates": "AWS 解决方案架构师认证 ｜ 英语六级",
        "evaluation": "技术驱动、注重工程化与可观测性，抗压能力强，习惯用数据说话。",
    },
    {
        "name": "陈雨桐",
        "role": "data",
        "intent": "高级数据分析师",
        "summary": "5年数据分析经验，聚焦用户增长与商业决策，擅长指标体系搭建与因果推断。",
        "education": [
            {"time": "2015-09 - 2019-06", "school": "上海财经大学", "major": "统计学", "degree": "本科"},
            {"time": "2019-09 - 2022-06", "school": "复旦大学", "major": "应用统计", "degree": "硕士"},
        ],
        "experience": [
            {"time": "2022-07 - 至今", "company": "字节跳动有限公司", "position": "资深数据分析师",
             "bullets": [
                 "搭建增长指标体系，覆盖拉新/留存/转化，日监控看板上线。",
                 "主导AB实验设计与评估，推动资源配置优化，ROI提升18%。",
                 "利用用户分群与漏斗分析定位流失环节，落地产品优化后次留+5pp。",
             ]},
            {"time": "2020-07 - 2022-06", "company": "美团科技有限公司", "position": "数据分析师",
             "bullets": ["负责到店业务的经营分析，输出月度经营报告。", "构建预测模型辅助定价策略。"]},
        ],
        "projects": [
            {"name": "用户增长看板", "desc": "覆盖核心业务指标的自动化看板", "highlights": ["SQL + Python 定时任务", "机器学习聚类用户分群"]},
        ],
        "skills": "SQL, Python, pandas, NumPy, 机器学习, 数据分析, Excel, 大数据, Spark",
        "certificates": "CDA 数据分析师 ｜ 英语六级",
        "evaluation": "数据敏感度高，善于把业务问题抽象为分析问题，沟通表达清晰。",
    },
    {
        "name": "林思远",
        "role": "frontend",
        "intent": "资深前端开发工程师",
        "summary": "6年前端开发经验，专注前端工程化与性能优化，主导过大型中后台组件库建设。",
        "education": [
            {"time": "2015-09 - 2019-06", "school": "浙江大学", "major": "软件工程", "degree": "本科"},
        ],
        "experience": [
            {"time": "2021-08 - 至今", "company": "阿里巴巴集团", "position": "资深前端工程师",
             "bullets": [
                 "负责中后台组件库与低代码平台建设，组件复用率提升60%。",
                 "推动前端构建与监控升级，首屏时间从2.4s降到1.1s。",
                 "制定前端规范与代码评审流程，带领5人小组。",
             ]},
            {"time": "2019-07 - 2021-07", "company": "哔哩哔哩科技有限公司", "position": "前端开发工程师",
             "bullets": ["负责直播业务前端，优化弹幕渲染性能。", "搭建前端埋点与错误监控体系。"]},
        ],
        "projects": [
            {"name": "中后台组件库", "desc": "统一的设计与开发底座", "highlights": ["TypeScript + React", "Node.js 做打包与发布"]},
        ],
        "skills": "JavaScript, TypeScript, React, Vue, Node.js, Webpack, Docker, Git",
        "certificates": "英语六级",
        "evaluation": "工程化意识强，关注体验与性能，乐于沉淀可复用的前端资产。",
    },
    {
        "name": "赵梦琪",
        "role": "product",
        "intent": "高级产品经理",
        "summary": "5年B端产品经验，擅长从0到1搭建产品并推动落地，具备较强数据与业务思维。",
        "education": [
            {"time": "2014-09 - 2018-06", "school": "武汉大学", "major": "信息管理与信息系统", "degree": "本科"},
        ],
        "experience": [
            {"time": "2021-07 - 至今", "company": "京东科技集团", "position": "高级产品经理",
             "bullets": [
                 "负责企业CRM产品从0到1的规划与落地，首年覆盖200+客户。",
                 "主导需求调研与优先级管理，版本按期交付率95%。",
                 "搭建产品数据看板，用数据驱动迭代，核心功能留存提升22%。",
             ]},
            {"time": "2018-07 - 2021-06", "company": "用友网络科技股份有限公司", "position": "产品经理",
             "bullets": ["负责ERP财务模块需求分析。", "协调研发/测试资源完成多版本交付。"]},
        ],
        "projects": [
            {"name": "企业CRM", "desc": "面向中型企业的客户经营平台", "highlights": ["用户研究 + 竞品分析", "数据分析验证需求"]},
        ],
        "skills": "产品设计, 需求分析, 用户研究, 数据分析, Excel, Axure, 项目管理",
        "certificates": "PMP 认证 ｜ 英语六级",
        "evaluation": "逻辑清晰，善于跨团队协作，能平衡业务价值与技术可行性。",
    },
    {
        "name": "孙志强",
        "role": "sre",
        "intent": "运维开发工程师（SRE）",
        "summary": "4年运维开发经验，主攻云原生与自动化平台，对稳定性与可观测性有深入实践。",
        "education": [
            {"time": "2016-09 - 2020-06", "school": "电子科技大学", "major": "通信工程", "degree": "本科"},
        ],
        "experience": [
            {"time": "2021-06 - 至今", "company": "华为技术有限公司", "position": "运维开发工程师",
             "bullets": [
                 "负责容器化平台与CI/CD流水线建设，发布效率提升50%。",
                 "搭建Prometheus+Grafana监控告警体系，MTTR降低30%。",
                 "推进容量与成本治理，集群资源利用率从40%提升到65%。",
             ]},
            {"time": "2020-07 - 2021-05", "company": "顺丰科技有限公司", "position": "运维工程师",
             "bullets": ["负责线上系统巡检与故障排查。", "参与自动化脚本与发布工具开发。"]},
        ],
        "projects": [
            {"name": "容器化发布平台", "desc": "统一的应用交付平台", "highlights": ["Docker/Kubernetes 部署", "Ansible + CI/CD"]},
        ],
        "skills": "Linux, Python, Docker, Kubernetes, CI/CD, Jenkins, Ansible, Bash, MySQL, Redis",
        "certificates": "RHCE 认证 ｜ 英语四级",
        "evaluation": "稳定性优先，热爱自动化，善于把重复劳动沉淀为工具。",
    },
    {
        "name": "刘一诺",
        "role": "junior",
        "intent": "初级后端开发工程师",
        "summary": "2025届应届毕业生，主修计算机科学与技术，具备扎实的Python/Java基础和良好学习能力。",
        "education": [
            {"time": "2021-09 - 2025-06", "school": "北京邮电大学", "major": "计算机科学与技术", "degree": "本科"},
        ],
        "experience": [
            {"time": "2024-06 - 2024-09", "company": "某互联网科技有限公司", "position": "后端实习生",
             "bullets": ["参与内部运营系统开发，负责接口与联调。", "编写单元测试与接口文档。"]},
        ],
        "projects": [
            {"name": "校园二手交易平台", "desc": "课程设计项目", "highlights": ["Python + Flask", "MySQL 存储，Redis 缓存"]},
        ],
        "skills": "Python, Java, MySQL, Redis, Git, RESTful API",
        "certificates": "英语四级 ｜ 计算机二级",
        "evaluation": "基础扎实，学习主动，愿意从业务模块做起踏实成长。",
    },
]


def build_docx(candidate: dict, path: Path) -> None:
    """Write a realistic multi-section resume into a .docx file."""
    doc = Document()
    doc.add_heading(candidate["name"], level=0)
    doc.add_paragraph(f"求职意向：{candidate['intent']}")
    doc.add_paragraph("个人简介：" + candidate["summary"])

    doc.add_heading("教育背景", level=1)
    for e in candidate["education"]:
        doc.add_paragraph(f"{e['time']} {e['school']} {e['major']} {e['degree']}")

    doc.add_heading("工作经历", level=1)
    for x in candidate["experience"]:
        doc.add_paragraph(f"{x['time']} {x['company']} {x['position']}")
        for bullet in x["bullets"]:
            doc.add_paragraph("• " + bullet, style="List Bullet")

    doc.add_heading("项目经验", level=1)
    for p in candidate["projects"]:
        doc.add_paragraph(f"{p['name']}：{p['desc']}")
        for h in p["highlights"]:
            doc.add_paragraph("• " + h, style="List Bullet")

    doc.add_heading("专业技能", level=1)
    doc.add_paragraph(candidate["skills"])

    doc.add_heading("证书与荣誉", level=1)
    doc.add_paragraph(candidate["certificates"])

    doc.add_heading("自我评价", level=1)
    doc.add_paragraph(candidate["evaluation"])

    doc.save(str(path))


def main() -> None:
    """Build resumes, create jobs, upload and score all candidates."""
    from sqlmodel import select

    from app.database import get_session
    from app.models import Job, Resume, Score

    auth_module.generate_captcha_text = lambda length=4: "abcd"

    print("生成简历并评分中 ...\n")
    with TestClient(app_main.app) as client:
        client.get("/auth/captcha")
        login = client.post(
            "/auth/login",
            data={"username": "admin", "password": "123456", "captcha": "abcd"},
            follow_redirects=False,
        )
        assert login.status_code == 302, login.text

        results = []
        for cand in CANDIDATES:
            job_cfg = JOB_ITEMS[cand["role"]]
            # Create a matching open job.
            resp = client.post(
                "/jobs",
                data={
                    "title": job_cfg["title"], "department": job_cfg["department"],
                    "description": job_cfg["description"], "requirements": job_cfg["requirements"],
                    "salary_range": job_cfg["salary_range"], "job_status": "open",
                },
                follow_redirects=False,
            )
            assert resp.status_code == 302, resp.text
            sess = next(get_session())
            job_id = sess.exec(select(Job).order_by(Job.id)).all()[-1].id
            sess.close()

            # Build and upload the resume.
            path = SAMPLES_DIR / f"{cand['name']}_{job_cfg['title']}.docx"
            build_docx(cand, path)
            up = client.post(
                "/resumes/upload",
                data={"job_id": str(job_id)},
                files={"file": (path.name, path.read_bytes(),
                                "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                follow_redirects=True,
            )
            assert up.status_code == 200, up.text

            sess = next(get_session())
            resume = sess.exec(select(Resume).where(Resume.name == cand["name"]).order_by(Resume.id)).all()[-1]
            score = sess.exec(select(Score).where(Score.resume_id == resume.id).order_by(Score.id.desc())).first()
            results.append({
                "name": cand["name"], "role": job_cfg["title"],
                "skills": len(resume.skills or []), "education": len(resume.education or []),
                "experience": len(resume.experience or []),
                "score": score.total_score if score else 0,
                "dims": score.dimension_scores if score else {},
                "status": score.ai_status if score else "-",
            })
            sess.close()
            print(f"  ✓ {cand['name']} -> {job_cfg['title']}  得分 {score.total_score}")

    print("\n================ 评分汇总 ================")
    for r in results:
        dims = " | ".join(f"{k}:{v}" for k, v in (r["dims"] or {}).items())
        print(f"{r['name']}（{r['role']}）")
        print(f"  技能{r['skills']}项 | 教育{r['education']}条 | 经历{r['experience']}条 | 得分 {r['score']} | 状态 {r['status']}")
        print(f"  维度：{dims}")
    print("\n完成。可在后台「简历管理 / 评分结果」中查看。")


if __name__ == "__main__":
    main()

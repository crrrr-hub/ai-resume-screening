""""Generate a realistic resume document for 梁晋维.

Run from the project root:
    python samples/generate_resume_liangjinwei.py
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt


SAMPLES_DIR = Path(__file__).resolve().parent
OUTPUT = SAMPLES_DIR / "梁晋维_后端架构工程师_20261023.docx"


def _set_cjk_font(run) -> None:
    """Make Chinese glyphs render with a CJK-capable font inside Word."""
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")


def add_heading(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.bold = True
    run.font.size = Pt(13)
    _set_cjk_font(run)


def add_line(document: Document, text: str, *, size: int = 10.5) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.font.size = Pt(size)
    _set_cjk_font(run)


def build() -> Path:
    document = Document()

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run("梁晋维")
    title_run.bold = True
    title_run.font.size = Pt(20)
    _set_cjk_font(title_run)

    add_line(document, "求职意向：后端架构工程师 / 技术专家")
    add_line(document, "邮箱：liangjinwei@example.com")
    add_line(document, "电话：13800138888")
    add_line(document, "所在城市：深圳    期望薪资：55k-80k    工作年限：8年")

    add_heading(document, "个人简介")
    add_line(
        document,
        "8年互联网后端研发与架构经验，长期负责高并发交易链路与云原生基础设施建设。"
        "主导过日均订单千万级系统的微服务拆分与稳定性治理，擅长从可观测性、容量规划、"
        "数据一致性三个维度推进架构演进，具备跨团队技术方案推动与落地能力。",
    )

    add_heading(document, "教育背景")
    add_line(document, "2012-09 - 2016-06    清华大学    计算机科学与技术    本科")
    add_line(document, "2016-09 - 2019-06    清华大学    计算机科学与技术    硕士")

    add_heading(document, "工作经历")
    add_line(document, "2022-03 - 至今    腾讯科技（深圳）有限公司    后端架构师")
    add_line(document, "职责：负责交易中台的架构演进与稳定性建设。")
    add_line(
        document,
        "· 主导订单、支付、库存服务拆分与治理，核心链路 P99 从 140ms 降至 62ms，"
        "大促期间零重大故障。",
    )
    add_line(
        document,
        "· 搭建全链路可观测平台（指标 + 链路追踪 + 日志），平均故障定位时长"
        "从 35 分钟降至 6 分钟。",
    )
    add_line(
        document,
        "· 设计本地消息表 + 定时对账的一致性方案，解决跨服务资损问题，年化止损约 300 万。",
    )

    add_line(document, "2019-07 - 2022-02    美团    高级后端开发工程师")
    add_line(document, "职责：负责营销与结算系统研发。")
    add_line(document, "· 重构优惠券发放链路，通过 Redis 预减库存 + 异步落库支撑百万级 QPS 抢券。")
    add_line(document, "· 建设结算对账任务调度平台，日处理账单 2000 万条，对账准确率 99.99%。")

    add_heading(document, "项目经历")
    add_line(document, "项目名称：分布式订单交易系统")
    add_line(document, "项目描述：面向大促场景的高可用下单与履约链路。")
    add_line(document, "· 采用 MySQL 分库分表 + Redis 多级缓存，下单峰值承载 12 万 TPS。")
    add_line(document, "· 引入 Kafka 削峰填谷，结合 Docker、Kubernetes 实现分钟级弹性扩容。")

    add_line(document, "项目名称：服务治理与灰度发布平台")
    add_line(document, "项目描述：支撑 300+ 微服务的流量治理与无损发布。")
    add_line(document, "· 实现按流量比例灰度与自动回滚，线上回滚耗时从 10 分钟降至 40 秒。")

    add_heading(document, "专业技能")
    add_line(
        document,
        "Python, Go, Java, MySQL, Redis, Kafka, Elasticsearch, MongoDB, "
        "Docker, Kubernetes, Nginx, Linux, Git, CI/CD, Prometheus, Grafana",
    )
    add_line(document, "熟悉微服务架构设计、分布式事务、性能调优与容量规划；")
    add_line(document, "熟练使用 FastAPI、Django、gRPC、Spring Boot 等框架。")

    add_heading(document, "证书与荣誉")
    add_line(document, "· 英语六级（CET-6），可流畅阅读英文技术文档")
    add_line(document, "· 公司年度技术创新奖（2023）")

    add_heading(document, "自我评价")
    add_line(
        document,
        "技术视野开阔，习惯用数据驱动决策；对系统稳定性有敬畏心，乐于沉淀方法论并带动团队成长。",
    )

    document.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print(f"已生成：{path}")

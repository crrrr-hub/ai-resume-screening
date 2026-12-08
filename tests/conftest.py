"""Shared pytest fixtures for the resume screening system tests."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from app.config import settings  # noqa: E402
from app.database import get_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Role, User, UserStatus  # noqa: E402
from app.services.score_service import DEFAULT_PREBUILT_DIMENSIONS, DEFAULT_PREBUILT_WEIGHTS  # noqa: E402
from app.models import ScoreRule, ScoreRuleType  # noqa: E402
from app.routers import auth as _auth_module  # noqa: E402
from app.utils.security import hash_password  # noqa: E402


CAPTCHA = "abcd"
# Speed up retry-dependent tests: no sleeps, single retry.
settings.ai_retry_interval_seconds = 0
settings.ai_max_retries = 1


@pytest.fixture()
def test_engine():
    """Create an isolated in-memory SQLite engine with tables."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    SQLModel.metadata.create_all(engine)
    # Redirect the app's default engine so `get_session()` in tests targets SQLite.
    import app.database as db_module

    db_module.engine = engine
    yield engine
    engine.dispose()


@pytest.fixture()
def db(test_engine) -> Generator[Session, None, None]:
    """Yield a session bound to the test engine."""
    with Session(test_engine) as session:
        yield session


def _override_get_session(test_engine):
    def _gen():
        with Session(test_engine) as session:
            yield session

    return _gen


@pytest.fixture()
def app(test_engine):
    """Build a fresh app with the test database dependency override."""
    app = create_app(run_init=False)
    app.dependency_overrides[get_session] = _override_get_session(test_engine)
    return app


@pytest.fixture()
def client(app):
    """Provide a TestClient without an authenticated session."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_user(db):
    """Create the default super admin in the test database."""
    user = User(
        username="admin",
        password_hash=hash_password("123456"),
        real_name="系统管理员",
        role=Role.SuperAdmin.value,
        department="技术部",
        status=UserStatus.Active.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def default_rule(db):
    """Create the built-in prebuilt score rule."""
    rule = ScoreRule(
        name="预置评分规则",
        rule_type=ScoreRuleType.Prebuilt.value,
        dimensions=DEFAULT_PREBUILT_DIMENSIONS,
        weights=DEFAULT_PREBUILT_WEIGHTS,
        bonuses=[],
        version=1,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@pytest.fixture()
def logged_in_client(app, client, admin_user, default_rule, monkeypatch):
    """A TestClient authenticated as the default super admin."""
    monkeypatch.setattr(_auth_module, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    resp = client.post(
        "/auth/login",
        data={"username": "admin", "password": "123456", "captcha": CAPTCHA},
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.text
    return client


@pytest.fixture()
def viewer_client(app, client, admin_user, default_rule, monkeypatch, db):
    """A TestClient authenticated as a read-only viewer."""
    from app.models import User as U
    from sqlmodel import select as sq_select

    viewer = U(
        username="viewer",
        password_hash=hash_password("123456"),
        real_name="观察员",
        role=Role.Viewer.value,
        status=UserStatus.Active.value,
    )
    db.add(viewer)
    db.commit()
    monkeypatch.setattr(_auth_module, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    resp = client.post(
        "/auth/login",
        data={"username": "viewer", "password": "123456", "captcha": CAPTCHA},
        follow_redirects=False,
    )
    assert resp.status_code == 302, resp.text
    return client


def make_docx_bytes() -> bytes:
    """Build a small in-memory .docx resume for upload tests."""
    import io

    from docx import Document

    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("张三")
    doc.add_paragraph("邮箱：zhangsan@example.com")
    doc.add_paragraph("电话：13812345678")
    doc.add_paragraph("工作经历：2020-06 - 2023-05 腾讯科技有限公司 后端开发工程师")
    doc.add_paragraph("教育背景：2016-09 - 2020-06 北京大学 计算机科学与技术 本科")
    doc.add_paragraph("技能：Python, FastAPI, MySQL, Redis, Docker")
    doc.save(buf)
    return buf.getvalue()


def make_pdf_bytes() -> bytes:
    """Build a minimal but valid PDF with extractable text."""
    text = "李四\n邮箱 lisi@example.com\n电话 13912345678\n技能 Python Go Kubernetes"
    objects = {
        1: "<< /Type /Catalog /Pages 2 0 R >>",
        2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: "<< /Type /Page /Parent 2 0 R /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        5: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    stream = text.encode("latin-1", errors="ignore")
    objects[4] = f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"

    body = b"%PDF-1.4\n"
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(body)
        obj = objects[num]
        if isinstance(obj, bytes):
            body += f"{num} 0 obj\n".encode() + obj + b"\nendobj\n"
        else:
            body += f"{num} 0 obj\n".encode() + obj.encode() + b"\nendobj\n"
    xref_pos = len(body)
    body += b"xref\n"
    body += f"0 {len(objects) + 1}\n".encode()
    body += b"0000000000 65535 f \n"
    for num in sorted(objects):
        body += f"{offsets[num]:010d} 00000 n \n".encode()
    body += b"trailer\n<< /Size " + f"{len(objects) + 1}".encode() + b" /Root 1 0 R >>\n"
    body += b"startxref\n" + f"{xref_pos}".encode() + b"\n%%EOF"
    return body

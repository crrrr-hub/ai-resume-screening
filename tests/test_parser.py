"""Tests for the resume parser."""

import pytest

from app.services.parser import (
    ParserError,
    extract_education,
    extract_email,
    extract_experience,
    extract_name,
    extract_phone,
    extract_skills,
    extract_text,
    parse_resume,
)
from tests.conftest import make_docx_bytes


SAMPLE = """张三
邮箱：zhangsan@example.com
电话：13812345678
工作经历：
2020-06 - 2023-05 腾讯科技有限公司 后端开发工程师
教育背景：
2016-09 - 2020-06 北京大学 计算机科学与技术 本科
技能：Python, FastAPI, MySQL, Redis, Docker
"""


def test_extract_name_email_phone():
    assert extract_name("张三\n工程师") == "张三"
    assert extract_name("John Smith\nEngineer") == "John Smith"
    assert extract_name("姓名：李四") == "李四"
    assert extract_email(SAMPLE) == "zhangsan@example.com"
    assert extract_phone(SAMPLE) == "13812345678"


def test_extract_skills():
    skills = extract_skills(SAMPLE)
    for expected in ("python", "fastapi", "mysql", "redis", "docker"):
        assert expected in skills


def test_extract_experience():
    records = extract_experience(SAMPLE)
    assert records
    assert records[0]["company"].find("腾讯") != -1


def test_extract_education():
    records = extract_education(SAMPLE)
    assert records
    assert records[0]["school"] == "北京大学"
    assert records[0]["degree"] == "本科"


def test_parse_docx():
    structured, raw = parse_resume("resume.docx", make_docx_bytes())
    assert structured["name"] == "张三"
    assert structured["email"] == "zhangsan@example.com"
    assert structured["phone"] == "13812345678"
    assert "python" in [s.lower() for s in structured["skills"]]
    assert unstructured_raw_len(raw)


def unstructured_raw_len(raw: str) -> bool:
    return len(raw) > 10


def test_parse_empty_docx_raises():
    import io

    from docx import Document

    buf = io.BytesIO()
    Document().save(buf)
    with pytest.raises(ParserError):
        parse_resume("empty.docx", buf.getvalue())


def test_extract_pdf_with_monkeypatch(monkeypatch):
    class FakePage:
        def extract_text(self):
            return "lisi@example.com Python Go Kubernetes"

    class FakePDF:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        @property
        def pages(self):
            return [FakePage()]

    monkeypatch.setattr("pdfplumber.open", lambda *a, **k: FakePDF())
    text = extract_text("resume.pdf", b"%PDF-1.4 fake")
    assert "Python" in text


def test_extract_text_unknown_ext():
    with pytest.raises(ParserError):
        extract_text("resume.xyz", b"hello")

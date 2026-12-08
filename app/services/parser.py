"""Resume file parsing and structured-information extraction."""

from __future__ import annotations

import io
import re
from typing import Any

from app.models import ResumeStatus
from app.utils.file_validation import detect_real_type
from app.utils.security import normalize_phone, validate_email, validate_phone


COMMON_SKILLS = [
    "python", "java", "go", "golang", "c++", "c#", "javascript", "typescript",
    "vue", "react", "angular", "node.js", "nodejs", "spring", "springboot",
    "django", "flask", "fastapi", "mysql", "redis", "mongodb", "postgresql",
    "oracle", "sqlserver", "kafka", "rabbitmq", "elasticsearch", "docker",
    "kubernetes", "k8s", "linux", "git", "ci/cd", "jenkins", "nginx",
    "机器学习", "深度学习", "tensorflow", "pytorch", "nlp", "大数据", "hadoop",
    "spark", "flink", "数据分析", "excel", "sql", "photoshop", "axure",
    "ui", "ue", "产品设计", "项目管理", "pmp", "英语六级", "英语四级",
    "爬虫", "scrapy", "selenium", "自动化测试", "pytest", "jmeter",
]

DEGREE_KEYWORDS = ["博士", "硕士", "研究生", "本科", "学士", "大专", "专科", "高中"]


class ParserError(Exception):
    """Raised when a resume cannot be parsed."""


def extract_text(filename: str, data: bytes) -> str:
    """Extract plain text from a .docx or .pdf byte payload.

    Args:
        filename: Original filename (used to infer type).
        data: File bytes.

    Returns:
        Extracted text.

    Raises:
        ParserError: When parsing fails.
    """
    ext = detect_real_type(data) or _ext_from_name(filename)
    try:
        if ext == ".pdf":
            return _extract_pdf(data)
        if ext == ".docx":
            return _extract_docx(data)
    except ParserError:
        raise
    except Exception as exc:  # pragma: no cover
        raise ParserError(f"文件解析失败：{exc}") from exc
    raise ParserError("无法识别的文件格式")


def _ext_from_name(filename: str) -> str:
    """Fall back to filename extension when magic bytes are inconclusive."""
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        return ".pdf"
    if name.endswith(".docx"):
        return ".docx"
    return ""


def _extract_docx(data: bytes) -> str:
    """Extract text from a Word .docx document."""
    from docx import Document

    document = Document(io.BytesIO(data))
    parts: list[str] = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _extract_pdf(data: bytes) -> str:
    """Extract text from a PDF using pdfplumber, falling back to PyPDF2."""
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join((page.extract_text() or "") for page in pdf.pages)
    except Exception:
        pass
    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # pragma: no cover
        raise ParserError(f"PDF 解析失败：{exc}") from exc


def extract_name(text: str) -> str:
    """Extract a candidate name from the resume text."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for line in lines[:8]:
        if _looks_like_name(line):
            return line[:20]
    # Fall back to a pattern such as "姓名：张三".
    for match in re.finditer(r"姓\s*名[:：]\s*([\u4e00-\u9fa5]{2,6})", text):
        return match.group(1)
    return "未知"


def _looks_like_name(line: str) -> bool:
    """Heuristic: a line that is a plausible name (no spaces/numbers/emails)."""
    if len(line) > 12 or not line:
        return False
    if re.search(r"[\d@_.\-]", line):
        return False
    # Pure Chinese name (2-4 chars).
    if re.fullmatch(r"[\u4e00-\u9fa5]{2,4}", line):
        return True
    # English-style name: two words, each alphabetic.
    words = line.split()
    if len(words) in (2, 3) and all(re.fullmatch(r"[A-Za-z]+", w) for w in words):
        return True
    return False


def extract_email(text: str) -> str:
    """Extract an email address, preferring a 邮箱 label."""
    for match in re.finditer(r"邮\s*箱[:：]\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", text):
        if validate_email(match.group(1)):
            return match.group(1)
    for match in re.finditer(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", text):
        if validate_email(match.group(1)):
            return match.group(1)
    return ""


def extract_phone(text: str) -> str:
    """Extract a mainland China mobile phone number."""
    candidates = re.findall(r"1[3-9]\d{9}", normalize_phone(text))
    for num in candidates:
        if validate_phone(num):
            return num
    return ""


def extract_skills(text: str) -> list[str]:
    """Extract known skills that appear in the text (case-insensitive)."""
    lowered = text.lower()
    found: list[str] = []
    for skill in COMMON_SKILLS:
        if skill.lower() in lowered:
            found.append(skill)
    # Deduplicate preserving order.
    return list(dict.fromkeys(found))


def extract_education(text: str) -> list[dict[str, Any]]:
    """Extract education entries (school, major, degree, time)."""
    records: list[dict[str, Any]] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        degree = next((d for d in DEGREE_KEYWORDS if d in line), None)
        if degree is None:
            continue
        # Look for a school name nearby (college/university or 大学/学院).
        school = _find_school(line) or _find_school(lines[i - 1] if i > 0 else "")
        if not school:
            continue
        time_range = _find_time_range(line)
        major = _find_major(line)
        records.append(
            {"school": school, "major": major, "degree": degree, "time": time_range}
        )
    return _dedup_records(records, "school")


def extract_experience(text: str) -> list[dict[str, Any]]:
    """Extract work experience entries (company, position, time, summary)."""
    records: list[dict[str, Any]] = []
    lines = text.splitlines()
    for line in lines:
        # Skip education lines (school/degree keywords) so university names
        # containing "科技"/"学院" are not mistaken for work experience.
        if any(d in line for d in DEGREE_KEYWORDS):
            continue
        if re.search(r"大学|学院|学校", line):
            continue
        time_range = _find_time_range(line)
        if not time_range:
            continue
        # Company names usually contain 公司/科技/集团/有限公司 or similar.
        if not re.search(r"公司|科技|集团|有限|基金|银行|中心|研究院", line):
            continue
        position = _find_position(line)
        records.append(
            {
                "company": _strip_labels(line),
                "position": position,
                "time": time_range,
                "summary": "",
            }
        )
    return _dedup_records(records, "company")


def _find_school(line: str) -> str:
    m = re.search(r"([\u4e00-\u9fa5A-Za-z]{2,20}(?:大学|学院|学校|研究院))", line)
    return m.group(1) if m else ""


def _find_major(line: str) -> str:
    m = re.search(r"(?:专业|主修)[:：]?\s*([\u4e00-\u9fa5A-Za-z]{2,20})", line)
    return m.group(1) if m else ""


def _find_position(line: str) -> str:
    for keyword in ("工程师", "经理", "主管", "总监", "专员", "设计师", "开发", "顾问"):
        m = re.search(f"([\\u4e00-\\u9fa5A-Za-z]{{1,8}}{keyword})", line)
        if m:
            return m.group(1)
    return ""


def _find_time_range(line: str) -> str:
    pattern = r"(\d{4}[年./-]\d{1,2}月?)\s*[-~—到至]\s*(\d{4}[年./-]\d{1,2}月?|今|至今|现在)"
    m = re.search(pattern, line)
    return m.group(0) if m else ""


def _strip_labels(line: str) -> str:
    cleaned = re.sub(r"工作经历|公司名称|职位|时间", "", line)
    return cleaned.strip()[:40]


def _dedup_records(records: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    seen = set()
    out = []
    for rec in records:
        k = rec.get(key, "")
        if k and k not in seen:
            seen.add(k)
            out.append(rec)
    return out


def parse_resume(filename: str, data: bytes) -> tuple[dict[str, Any], str]:
    """Parse a resume file into a structured dict plus raw text.

    Args:
        filename: Original filename.
        data: File bytes.

    Returns:
        (structured_dict, raw_text).

    Raises:
        ParserError: If content cannot be parsed.
    """
    raw = extract_text(filename, data)
    if not raw.strip():
        raise ParserError("未能从文件中提取到文本内容")
    structured = {
        "name": extract_name(raw),
        "email": extract_email(raw),
        "phone": extract_phone(raw),
        "skills": extract_skills(raw),
        "experience": extract_experience(raw),
        "education": extract_education(raw),
        "status": ResumeStatus.Parsed.value,
    }
    return structured, raw

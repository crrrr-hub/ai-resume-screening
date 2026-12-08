"""Upload validation: extension + magic-byte signature checks."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from app.config import settings


class FileValidationError(ValueError):
    """Raised when an uploaded file is invalid."""


def validate_extension(filename: str) -> str:
    """Validate and return the lowercased extension of an uploaded file.

    Args:
        filename: Original filename.

    Returns:
        Lowercased extension including the dot.

    Raises:
        FileValidationError: If extension is not allowed.
    """
    ext = Path(filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise FileValidationError(f"不支持的文件类型：{ext or '未知'}，仅支持 {'/'.join(settings.allowed_extensions)}")
    return ext


def detect_real_type(data: bytes) -> str:
    """Detect actual file type from magic bytes."""
    if data[:5] == b"%PDF-":
        return ".pdf"
    # DOCX / XLSX / PPTX are ZIP containers (PK\x03\x04).
    if data[:2] == b"PK" or data[:4] == b"PK\x03\x04":
        return ".docx"
    return ""


def validate_file(data: bytes, original_name: str) -> str:
    """Validate both extension and magic bytes of an uploaded file.

    Args:
        data: File content bytes.
        original_name: Original filename.

    Returns:
        The validated extension.

    Raises:
        FileValidationError: When the file is not allowed.
    """
    ext = validate_extension(original_name)
    real = detect_real_type(data)
    if real and real != ext:
        raise FileValidationError(f"文件内容与扩展名不符（检测到 {real}，扩展名 {ext}）")
    return ext

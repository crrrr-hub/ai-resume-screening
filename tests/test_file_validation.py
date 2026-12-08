"""Tests for upload validation."""

import pytest

from app.utils.file_validation import (
    FileValidationError,
    detect_real_type,
    validate_extension,
    validate_file,
)


def test_validate_extension_ok():
    assert validate_extension("resume.pdf") == ".pdf"
    assert validate_extension("resume.docx") == ".docx"


def test_validate_extension_invalid():
    with pytest.raises(FileValidationError):
        validate_extension("resume.exe")
    with pytest.raises(FileValidationError):
        validate_extension("resume.txt")


def test_detect_real_type():
    assert detect_real_type(b"%PDF-1.7") == ".pdf"
    assert detect_real_type(b"PK\x03\x04...") == ".docx"
    assert detect_real_type(b"plain text") == ""


def test_validate_file_mismatch_raises():
    with pytest.raises(FileValidationError):
        validate_file(b"%PDF-1.7", "resume.docx")
    # Correct content matches extension.
    assert validate_file(b"%PDF-1.7", "resume.pdf") == ".pdf"


def test_validate_file_unknown_extension():
    with pytest.raises(FileValidationError):
        validate_file(b"PK\x03\x04", "resume.zip")

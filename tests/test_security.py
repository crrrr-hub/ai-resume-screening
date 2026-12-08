"""Tests for the security helper module."""

from datetime import datetime, timedelta

from app.utils.security import (
    decrypt_secret,
    encrypt_secret,
    generate_captcha_text,
    hash_password,
    normalize_phone,
    render_captcha_image,
    session_is_fresh,
    session_touch,
    validate_email,
    validate_phone,
    verify_password,
)


def test_password_hash_and_verify():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_password_too_long_raises():
    try:
        hash_password("x" * 80)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_encrypt_decrypt_roundtrip():
    token = encrypt_secret("sk-abc123")
    assert token != "sk-abc123"
    assert decrypt_secret(token) == "sk-abc123"
    assert decrypt_secret("bad-token") == ""
    assert decrypt_secret("") == ""


def test_captcha_generation():
    text = generate_captcha_text(4)
    assert len(text) == 4
    img = render_captcha_image(text)
    assert img.startswith(b"\x89PNG")


def test_email_phone_validation():
    assert validate_email("a@b.com")
    assert not validate_email("nope")
    assert validate_phone("13812345678")
    assert not validate_phone("12345")
    assert normalize_phone("138 1234 5678") == "13812345678"


def test_session_freshness():
    session = {}
    session_touch(session)
    assert session_is_fresh(session)
    session["last_activity"] = (datetime.utcnow() - timedelta(minutes=31)).isoformat()
    assert not session_is_fresh(session)
    assert not session_is_fresh({"last_activity": "not-a-date"})
    assert not session_is_fresh({})

"""Security helpers: password hashing, secret encryption and captcha."""

from __future__ import annotations

import base64
import hashlib
import io
import random
import re
import string
from datetime import datetime, timedelta

import bcrypt
from cryptography.fernet import Fernet
from PIL import Image, ImageDraw, ImageFont

from app.config import settings


BCRYPT_ROUNDS = 12
_LETTERS = "23456789abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ"


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt (12 rounds).

    Args:
        password: Plaintext password.

    Returns:
        bcrypt hash string.

    Raises:
        ValueError: If password exceeds bcrypt's 72-byte limit.
    """
    pw = password.encode("utf-8")
    if len(pw) > 72:
        raise ValueError("密码长度不能超过 72 字节")
    return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Verify a plaintext password against a bcrypt hash.

    Args:
        password: Plaintext password.
        hashed: Stored bcrypt hash.

    Returns:
        True if password matches the hash.
    """
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _fernet() -> Fernet:
    """Build a Fernet cipher derived from the API key encryption secret."""
    key = base64.urlsafe_b64encode(
        hashlib.sha256(settings.api_key_enc_secret.encode("utf-8")).digest()
    )
    return Fernet(key)


def encrypt_secret(plain: str) -> str:
    """Encrypt a sensitive value (API key) for storage."""
    if not plain:
        return ""
    return _fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    """Decrypt a stored sensitive value."""
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except Exception:
        return ""


def generate_captcha_text(length: int = 4) -> str:
    """Generate a random human-friendly captcha text."""
    return "".join(random.choice(_LETTERS) for _ in range(length))


def _find_font(size: int):
    """Locate a usable TTF font for captcha rendering, falling back to default."""
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_captcha_image(text: str, width: int = 140, height: int = 48) -> bytes:
    """Render a captcha image with noise and distortion.

    Args:
        text: Text to render.
        width: Image width.
        height: Image height.

    Returns:
        PNG image bytes.
    """
    image = Image.new("RGB", (width, height), (245, 247, 250))
    draw = ImageDraw.Draw(image)
    font = _find_font(int(height * 0.7))

    # Draw random interfering lines / dots.
    for _ in range(6):
        x1 = random.randint(0, width)
        y1 = random.randint(0, height)
        x2 = random.randint(0, width)
        y2 = random.randint(0, height)
        color = tuple(random.randint(120, 200) for _ in range(3))
        draw.line((x1, y1, x2, y2), fill=color, width=1)

    # Draw text with slight per-character rotation / offset.
    step = width // (len(text) + 1)
    for idx, ch in enumerate(text):
        color = tuple(random.randint(20, 90) for _ in range(3))
        x = step + idx * step + random.randint(-4, 4)
        y = random.randint(4, height - 24)
        draw.text((x, y), ch, font=font, fill=color)

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def validate_email(value: str) -> bool:
    """Return True if value looks like a valid email address."""
    regex = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    return bool(re.match(regex, value.strip()))


def validate_phone(value: str) -> bool:
    """Return True if value looks like a mainland China phone number."""
    regex = r"^1[3-9]\d{9}$"
    return bool(re.match(regex, value.strip()))


def normalize_phone(value: str) -> str:
    """Strip common phone formatting characters."""
    return re.sub(r"[\s\-+()]", "", value)


def session_touch(session: dict) -> None:
    """Update the current session's last-activity timestamp."""
    session["last_activity"] = datetime.utcnow().isoformat()


def session_is_fresh(session: dict) -> bool:
    """Return True when the session is within the idle timeout window."""
    raw = session.get("last_activity")
    if not raw:
        return False
    try:
        last = datetime.fromisoformat(raw)
    except ValueError:
        return False
    return datetime.utcnow() - last < timedelta(minutes=settings.session_max_age_minutes)

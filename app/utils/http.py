"""HTTP / request helper utilities."""

from __future__ import annotations

from fastapi import Request


def get_client_ip(request: Request) -> str:
    """Return the real client IP, honoring common proxy headers."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real = request.headers.get("x-real-ip")
    if real:
        return real.strip()
    return request.client.host if request.client else ""


def redirect_url(path: str) -> str:
    """Helper to build a simple redirect target."""
    return path

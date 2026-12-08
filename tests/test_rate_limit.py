"""Tests for the upload rate limiter."""

from app.utils.rate_limit import UploadRateLimiter


def test_rate_limiter_allows_and_blocks():
    limiter = UploadRateLimiter(limit=3, window=60)
    assert limiter.allow("1.1.1.1")
    assert limiter.allow("1.1.1.1")
    assert limiter.allow("1.1.1.1")
    assert not limiter.allow("1.1.1.1")
    assert limiter.remaining("1.1.1.1") == 0
    assert limiter.allow("2.2.2.2")


def test_rate_limiter_window_expiry():
    limiter = UploadRateLimiter(limit=1, window=1)
    assert limiter.allow("9.9.9.9")
    assert not limiter.allow("9.9.9.9")

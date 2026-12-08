"""Authentication API tests."""

from tests.conftest import CAPTCHA


def test_login_page_renders(client):
    resp = client.get("/auth/login")
    assert resp.status_code == 200
    assert "登录" in resp.text or "登 录" in resp.text


def test_captcha_returns_image(client):
    resp = client.get("/auth/captcha")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"


def test_login_wrong_captcha(client, monkeypatch):
    from app.routers import auth as m

    monkeypatch.setattr(m, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    resp = client.post("/auth/login", data={
        "username": "admin", "password": "123456", "captcha": "Zzzz",
    }, follow_redirects=False)
    assert resp.status_code == 200
    assert "验证码错误" in resp.text


def test_login_success_and_logout(client, admin_user, default_rule, monkeypatch):
    from app.routers import auth as m

    monkeypatch.setattr(m, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    resp = client.post("/auth/login", data={
        "username": "admin", "password": "123456", "captcha": CAPTCHA,
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/dashboard"
    out = client.get("/auth/logout", follow_redirects=False)
    assert out.status_code == 302
    assert out.headers["location"] == "/auth/login"


def test_login_wrong_password_locks(client, admin_user, default_rule, monkeypatch):
    from app.routers import auth as m

    monkeypatch.setattr(m, "generate_captcha_text", lambda length=4: CAPTCHA)
    for _ in range(5):
        client.get("/auth/captcha")
        resp = client.post("/auth/login", data={
            "username": "admin", "password": "wrong", "captcha": CAPTCHA,
        })
        assert resp.status_code == 200
    # Now the account should be locked even with the correct password.
    client.get("/auth/captcha")
    resp = client.post("/auth/login", data={
        "username": "admin", "password": "123456", "captcha": CAPTCHA,
    })
    assert resp.status_code == 200
    assert "锁定" in resp.text


def test_disabled_account_cannot_login(client, db, default_rule, monkeypatch):
    from app.models import User, UserStatus
    from app.routers import auth as m
    from app.utils.security import hash_password

    user = User(username="off", password_hash=hash_password("123456"),
                role="viewer", status=UserStatus.Disabled.value)
    db.add(user)
    db.commit()
    monkeypatch.setattr(m, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    resp = client.post("/auth/login", data={
        "username": "off", "password": "123456", "captcha": CAPTCHA,
    })
    assert resp.status_code == 200
    assert "禁用" in resp.text


def test_protected_route_redirects_to_login(client, admin_user, default_rule):
    resp = client.get("/dashboard")
    assert resp.status_code == 401 or resp.status_code == 302

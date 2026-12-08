"""User management API tests."""

from tests.conftest import CAPTCHA


def _login(client, username, password, monkeypatch):
    from app.routers import auth as m

    monkeypatch.setattr(m, "generate_captcha_text", lambda length=4: CAPTCHA)
    client.get("/auth/captcha")
    return client.post("/auth/login", data={
        "username": username, "password": password, "captcha": CAPTCHA,
    }, follow_redirects=False)


def test_create_user(logged_in_client):
    resp = logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "real_name": "运营",
        "role": "admin", "department": "技术部", "status": "active",
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "op01" in logged_in_client.get("/users").text


def test_create_user_duplicate(logged_in_client):
    logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    resp = logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    assert "用户名已存在" in resp.text


def test_update_and_toggle_user(logged_in_client):
    logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    user_id = 0
    from sqlmodel import select
    from app.database import get_session
    from app.models import User

    sess = next(get_session())
    user = sess.exec(select(User).where(User.username == "op01")).first()
    user_id = user.id
    sess.close()
    resp = logged_in_client.post(f"/users/{user_id}", data={
        "real_name": "更新", "role": "admin", "department": "市场部", "status": "disabled",
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "禁用" in logged_in_client.get("/users").text
    logged_in_client.post(f"/users/{user_id}/toggle")
    assert "启用" in logged_in_client.get("/users").text


def test_reset_password(logged_in_client):
    logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    from sqlmodel import select
    from app.database import get_session
    from app.models import User

    sess = next(get_session())
    user = sess.exec(select(User).where(User.username == "op01")).first()
    user_id = user.id
    sess.close()
    resp = logged_in_client.post(f"/users/{user_id}/reset-password",
                                 data={"new_password": "newpass123"}, follow_redirects=False)
    assert resp.status_code == 302


def test_delete_user_superadmin(logged_in_client):
    logged_in_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    from sqlmodel import select
    from app.database import get_session
    from app.models import User

    sess = next(get_session())
    user = sess.exec(select(User).where(User.username == "op01")).first()
    user_id = user.id
    sess.close()
    resp = logged_in_client.post(f"/users/{user_id}/delete", follow_redirects=False)
    assert resp.status_code == 302
    assert "op01" not in logged_in_client.get("/users").text


def test_admin_cannot_delete_viewer_access(client, db, default_rule, monkeypatch):
    from app.models import Role, User, UserStatus
    from app.utils.security import hash_password

    admin = User(username="mid", password_hash=hash_password("123456"), role=Role.Admin.value,
                 status=UserStatus.Active.value)
    db.add(admin)
    db.commit()
    _login(client, "mid", "123456", monkeypatch)
    # Admin can reach the users page.
    assert client.get("/users").status_code == 200
    resp = client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    }, follow_redirects=False)
    assert resp.status_code == 302
    from sqlmodel import select
    from app.database import get_session
    from app.models import User

    sess = next(get_session())
    user = sess.exec(select(User).where(User.username == "op01")).first()
    user_id = user.id
    sess.close()
    # Admin cannot delete users.
    resp = client.post(f"/users/{user_id}/delete", follow_redirects=False)
    assert resp.status_code == 403


def test_viewer_cannot_manage_users(viewer_client):
    resp = viewer_client.get("/users")
    assert resp.status_code == 403
    resp = viewer_client.post("/users", data={
        "username": "op01", "password": "123456", "role": "admin", "status": "active",
    })
    assert resp.status_code == 403

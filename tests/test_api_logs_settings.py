"""Logs and settings API tests."""


def test_logs_view_superadmin(logged_in_client):
    logged_in_client.get("/dashboard")
    resp = logged_in_client.get("/logs")
    assert resp.status_code == 200


def test_logs_view_forbidden_for_viewer(viewer_client):
    resp = viewer_client.get("/logs")
    assert resp.status_code == 403


def test_clear_logs_superadmin(logged_in_client):
    logged_in_client.get("/dashboard")
    resp = logged_in_client.post("/logs/clear", follow_redirects=False)
    assert resp.status_code == 302
    assert "cleared" in resp.headers["location"]


def test_settings_superadmin(logged_in_client):
    resp = logged_in_client.get("/settings")
    assert resp.status_code == 200
    resp = logged_in_client.post("/settings", data={"resume_retention_days": "60"},
                                 follow_redirects=False)
    assert resp.status_code == 302
    assert "60" in logged_in_client.get("/settings").text


def test_settings_invalid_value(logged_in_client):
    resp = logged_in_client.post("/settings", data={"resume_retention_days": "999"})
    assert "保留天数仅支持" in resp.text


def test_settings_forbidden_viewer(viewer_client):
    assert viewer_client.get("/settings").status_code == 403

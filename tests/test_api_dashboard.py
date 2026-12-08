"""Dashboard API tests."""


def test_dashboard_renders(logged_in_client):
    resp = logged_in_client.get("/dashboard")
    assert resp.status_code == 200
    assert "仪表盘" in resp.text


def test_root_redirects(logged_in_client):
    resp = logged_in_client.get("/", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/dashboard"


def test_dashboard_stats_viewer(viewer_client):
    resp = viewer_client.get("/dashboard")
    assert resp.status_code == 200
    assert "仪表盘" in resp.text

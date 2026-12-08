"""Score rule configuration API tests."""


def _create_custom_rule(client) -> int:
    from sqlmodel import select
    from app.database import get_session
    from app.models import ScoreRule

    resp = client.post("/rules", data={
        "name": "自定义规则A",
        "dimension_name": ["技能匹配度", "项目经验"],
        "dimension_weight": ["50", "50"],
        "dimension_method": ["keyword", "keyword"],
        "dimension_keywords": ["python", "腾讯"],
        "bonus_name": ["名企加分"],
        "bonus_value": ["5"],
        "bonus_type": ["bonus"],
        "bonus_keywords": ["腾讯"],
    }, follow_redirects=False)
    assert resp.status_code == 302
    sess = next(get_session())
    rule = sess.exec(select(ScoreRule).order_by(ScoreRule.id)).all()[-1]
    rule_id = rule.id
    sess.close()
    return rule_id


def test_list_rules(logged_in_client):
    resp = logged_in_client.get("/rules")
    assert resp.status_code == 200
    assert "预置评分规则" in resp.text


def test_create_custom_rule(logged_in_client):
    rule_id = _create_custom_rule(logged_in_client)
    assert "自定义规则A" in logged_in_client.get("/rules").text
    from sqlmodel import select
    from app.database import get_session
    from app.models import ScoreRule

    sess = next(get_session())
    rule = sess.get(ScoreRule, rule_id)
    assert rule.version == 1
    sess.close()


def test_rule_weight_must_sum_100(logged_in_client):
    resp = logged_in_client.post("/rules", data={
        "name": "bad", "dimension_name": ["a"], "dimension_weight": ["50"],
        "dimension_method": ["keyword"],
    })
    assert "100%" in resp.text


def test_update_rule_bumps_version(logged_in_client):
    rule_id = _create_custom_rule(logged_in_client)
    resp = logged_in_client.post(f"/rules/{rule_id}", data={
        "name": "自定义规则A-2",
        "dimension_name": ["技能匹配度", "项目经验"],
        "dimension_weight": ["60", "40"],
        "dimension_method": ["keyword", "keyword"],
        "dimension_keywords": ["python", "腾讯"],
    }, follow_redirects=False)
    assert resp.status_code == 302
    from sqlmodel import select
    from app.database import get_session
    from app.models import ScoreRule

    sess = next(get_session())
    rule = sess.get(ScoreRule, rule_id)
    assert rule.version >= 2
    assert rule.history
    sess.close()


def test_rollback_rule(logged_in_client):
    rule_id = _create_custom_rule(logged_in_client)
    logged_in_client.post(f"/rules/{rule_id}", data={
        "name": "自定义规则A",
        "dimension_name": ["技能匹配度"],
        "dimension_weight": ["100"],
        "dimension_method": ["keyword"],
    })
    resp = logged_in_client.post(f"/rules/{rule_id}/rollback", data={"version": "1"},
                                 follow_redirects=False)
    assert resp.status_code == 302


def test_delete_prebuilt_protected(logged_in_client):
    from sqlmodel import select
    from app.database import get_session
    from app.models import ScoreRule

    sess = next(get_session())
    rule = sess.exec(select(ScoreRule)).first()
    rule_id = rule.id
    sess.close()
    resp = logged_in_client.post(f"/rules/{rule_id}/delete", follow_redirects=False)
    assert resp.status_code == 302
    assert "prebuilt_protected" in resp.headers["location"]


def test_viewer_cannot_manage_rules(viewer_client):
    resp = viewer_client.post("/rules", data={"name": "x"})
    assert resp.status_code == 403

"""AI model configuration API tests."""


def test_list_ai_models(logged_in_client):
    resp = logged_in_client.get("/ai-models")
    assert resp.status_code == 200


def test_create_and_activate_model(logged_in_client):
    resp = logged_in_client.post("/ai-models", data={
        "name": "deepseek", "display_name": "DeepSeek",
        "api_url": "https://api.deepseek.com/v1/chat/completions",
        "api_key": "sk-test", "timeout": 60, "max_tokens": 4096,
        "is_active": "on", "sort_order": 1,
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "DeepSeek" in logged_in_client.get("/ai-models").text

    from sqlmodel import select
    from app.database import get_session
    from app.models import AIModel

    sess = next(get_session())
    model = sess.exec(select(AIModel)).first()
    model_id = model.id
    assert model.is_active
    # The stored key must be encrypted (not plain text).
    assert model.api_key != "sk-test"
    sess.close()

    # Edit (leave key blank keeps old).
    resp = logged_in_client.post(f"/ai-models/{model_id}", data={
        "display_name": "DeepSeek 2", "api_url": "https://x.com", "api_key": "",
        "timeout": 30, "max_tokens": 2048, "is_active": "on", "sort_order": 2,
    }, follow_redirects=False)
    assert resp.status_code == 302
    assert "DeepSeek 2" in logged_in_client.get("/ai-models").text


def test_toggle_default_and_delete(logged_in_client):
    logged_in_client.post("/ai-models", data={
        "name": "deepseek", "display_name": "D", "api_url": "https://x", "is_active": "on",
    })
    logged_in_client.post("/ai-models", data={
        "name": "qwen", "display_name": "Q", "api_url": "https://y",
    })
    from sqlmodel import select
    from app.database import get_session
    from app.models import AIModel

    sess = next(get_session())
    models = sess.exec(select(AIModel).order_by(AIModel.id)).all()
    deepseek_id = models[0].id
    qwen_id = models[1].id
    sess.close()
    # Toggling qwen should deactivate deepseek (single default).
    logged_in_client.post(f"/ai-models/{qwen_id}/toggle")
    sess = next(get_session())
    active = [m for m in sess.exec(select(AIModel)).all() if m.is_active]
    assert len(active) == 1 and active[0].id == qwen_id
    sess.close()
    resp = logged_in_client.post(f"/ai-models/{deepseek_id}/delete", follow_redirects=False)
    assert resp.status_code == 302


def test_viewer_cannot_manage_ai_models(viewer_client):
    resp = viewer_client.post("/ai-models", data={
        "name": "deepseek", "display_name": "D", "api_url": "https://x",
    })
    assert resp.status_code == 403

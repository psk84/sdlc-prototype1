def test_health_needs_no_header(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "llm_mode": "practice"}


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_unknown_path_uses_error_format(client):
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_health_reports_real_mode_without_model_name(settings):
    # KAN-46 spec 4.8 (AC18-3 API 쪽): 실제 어댑터로 조립하면 real, 모델 이름은 넣지 않는다 (W-14)
    from fastapi.testclient import TestClient

    from app.adapters.outbound.llm.anthropic_llm import AnthropicLlm
    from app.main import create_app

    llm = AnthropicLlm("test-model", "test-key", 10, client=object())
    app = create_app(settings=settings, llm=llm)
    with TestClient(app) as c:
        r = c.get("/health")
    app.state.container.engine.dispose()
    assert r.json() == {"status": "ok", "llm_mode": "real"}
    assert "test-model" not in r.text

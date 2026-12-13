import importlib

from fastapi.testclient import TestClient


def test_lazy_app_uses_file_database(tmp_path, monkeypatch):
    db = tmp_path / "nested" / "app.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    import app.config
    import app.main

    app.config.get_settings.cache_clear()
    module = importlib.reload(app.main)
    try:
        application = module.app
        assert module.app is application  # 한 번만 만든다
        with TestClient(application) as client:
            r = client.post("/v1/conversations", headers={"X-User-Id": "u"}, json={})
            assert r.status_code == 201
        assert db.exists()
        application.state.container.engine.dispose()
    finally:
        app.config.get_settings.cache_clear()
        importlib.reload(app.main)


def test_unknown_module_attribute():
    import app.main

    try:
        app.main.nope  # noqa: B018
    except AttributeError:
        pass
    else:
        raise AssertionError("expected AttributeError")

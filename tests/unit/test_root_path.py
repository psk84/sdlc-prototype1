"""경로 접두사(ROOT_PATH) 뒤에서 서비스할 때 (ALB가 /assistant/* 를 그대로 넘기는 배포)."""

from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm
from app.config import Settings
from app.main import create_app

H = {"X-User-Id": "u"}


def make_client(tmp_path, root_path: str) -> TestClient:
    settings = Settings(database_url=f"sqlite:///{tmp_path}/app.db", root_path=root_path)
    return TestClient(create_app(settings, llm=FakeLlm()))


def test_prefixed_api_and_web(tmp_path):
    with make_client(tmp_path, "/assistant") as c:
        r = c.post("/assistant/v1/conversations", headers=H, json={})
        assert r.status_code == 201
        page = c.get("/assistant/")
        assert page.status_code == 200
        assert 'src="static/app.js"' in page.text
        assert "Content-Security-Policy" in page.headers
        css = c.get("/assistant/static/styles.css")
        assert css.status_code == 200
        assert "Content-Security-Policy" in css.headers


def test_prefix_without_slash_redirects(tmp_path):
    with make_client(tmp_path, "/assistant") as c:
        r = c.get("/assistant", follow_redirects=False)
        assert r.status_code == 308
        assert r.headers["location"] == "/assistant/"


def test_health_without_prefix_for_probes(tmp_path):
    # k8s probe는 파드에 접두사 없이 붙는다
    with make_client(tmp_path, "/assistant/") as c:
        assert c.get("/health").status_code == 200
        assert c.get("/assistant/health").status_code == 200


def test_no_root_path_unchanged(tmp_path):
    with make_client(tmp_path, "") as c:
        assert c.get("/").status_code == 200
        assert c.post("/v1/conversations", headers=H, json={}).status_code == 201

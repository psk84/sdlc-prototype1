"""API p95 측정 (KAN-24 spec 2장). `uv run pytest -m perf`로 돈다.

서버 안에서 잰 시간(요청 로그 duration_ms)으로 경로마다 준비 20번 뒤 200번을 재고
p95가 200ms 이하인지 본다. 결과는 reports/perf.json에 남긴다(spec 3장).
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers
from tests.perf.stats import percentile

pytestmark = pytest.mark.perf

WARMUP = 20
SAMPLES = 200
P95_LIMIT_MS = 200.0
REPORT = Path(__file__).resolve().parents[2] / "reports" / "perf.json"
H = headers("perf-user")


def _git_sha() -> str:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _measure(
    collector, method: str, path: str, request: Callable[[], None], setup=None
) -> list[float]:
    def once() -> None:
        if setup is not None:
            setup()
        request()

    for _ in range(WARMUP):
        once()
    collector.clear()
    for _ in range(SAMPLES):
        once()
    durations = collector.durations(method, path)
    assert len(durations) == SAMPLES, (method, path, len(durations))
    return durations


def _summary(durations: list[float], retried: bool) -> dict[str, object]:
    return {
        "p50": percentile(durations, 0.5),
        "p95": percentile(durations, 0.95),
        "max": max(durations),
        "n": len(durations),
        "retried": retried,
    }


def _add_todos(container, n: int) -> list[str]:
    ids = []
    with container.uow_factory() as uow:
        for i in range(n):
            ids.append(container.todo_service.add(uow, "perf-user", f"할 일 {i}", None).id)
        uow.commit()
    return ids


def test_p95_within_limit(perf_env):
    client, fake_llm, collector, container = perf_env

    def expect(resp, status: int) -> None:
        assert resp.status_code == status, resp.text

    # 준비 데이터 (spec 2.2). 직접 넣은 데이터는 요청 로그를 남기지 않는다.
    for i in range(50):
        expect(client.post("/v1/conversations", json={"title": f"대화 {i}"}, headers=H), 201)
    conv = client.post("/v1/conversations", json={}, headers=H).json()["id"]
    msg_path = f"/v1/conversations/{conv}/messages"
    for i in range(19):  # 이전 메시지 38개
        expect(client.post(msg_path, json={"content": f"준비 {i}"}, headers=H), 201)
    todo_ids = _add_todos(container, 100)

    def queue_tool_round() -> None:
        call = ToolCall(id="call-perf", name="add_todo", arguments={"title": "측정용 할 일"})
        fake_llm.queue(LlmResponse(text=None, tool_calls=[call]), "추가했어요.")

    delete_targets: list[str] = []

    def prepare_delete() -> None:
        delete_targets.append(_add_todos(container, 1)[0])

    routes: dict[str, tuple[str, str, Callable[[], None], Callable[[], None] | None]] = {
        "P1": (
            "POST",
            "/v1/conversations",
            lambda: expect(client.post("/v1/conversations", json={}, headers=H), 201),
            None,
        ),
        "P2": (
            "GET",
            "/v1/conversations",
            lambda: expect(client.get("/v1/conversations?limit=20", headers=H), 200),
            None,
        ),
        "P3": (
            "POST",
            "/v1/conversations/{conversation_id}/messages",
            lambda: expect(client.post(msg_path, json={"content": "안녕"}, headers=H), 201),
            None,
        ),
        "P4": (
            "POST",
            "/v1/conversations/{conversation_id}/messages",
            lambda: expect(client.post(msg_path, json={"content": "추가해줘"}, headers=H), 201),
            queue_tool_round,
        ),
        "P5": (
            "GET",
            "/v1/todos",
            lambda: expect(client.get("/v1/todos", headers=H), 200),
            None,
        ),
        "P6": (
            "PATCH",
            "/v1/todos/{todo_id}",
            lambda: expect(
                client.patch(f"/v1/todos/{todo_ids[0]}", json={"title": "바꾼 제목"}, headers=H),
                200,
            ),
            None,
        ),
        "P7": (
            "DELETE",
            "/v1/todos/{todo_id}",
            lambda: expect(client.delete(f"/v1/todos/{delete_targets.pop()}", headers=H), 204),
            prepare_delete,
        ),
    }

    # 앞 경로가 준비 데이터를 늘리지 않게 순서를 정한다: 대화를 만드는 P1은 P2 뒤,
    # 할 일을 만드는 P4는 P5·P6 뒤 (spec 2.2 준비 데이터 그대로, Review R-1).
    order = ["P2", "P5", "P6", "P7", "P3", "P4", "P1"]
    assert sorted(order) == sorted(routes)
    results: dict[str, dict[str, object]] = {}
    for key in order:
        method, path, request, setup = routes[key]
        if key == "P5":  # spec 2.2: 할 일 100개 위에서 잰다
            assert len(client.get("/v1/todos", headers=H).json()["items"]) == 100
        if key == "P2":  # spec 2.2: 대화 50개 + 메시지용 1개
            listed = client.get("/v1/conversations?limit=100", headers=H).json()["items"]
            assert len(listed) == 51
        durations = _measure(collector, method, path, request, setup)
        retried = False
        if percentile(durations, 0.95) > P95_LIMIT_MS:  # 흔들림 대비 한 번 다시 잰다 (spec 2.3)
            durations = _measure(collector, method, path, request, setup)
            retried = True
        results[key] = _summary(durations, retried)

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        json.dumps(
            {
                "git_sha": _git_sha(),
                "measured_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "python": platform.python_version(),
                "routes": dict(sorted(results.items())),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    over = {k: v["p95"] for k, v in results.items() if v["p95"] > P95_LIMIT_MS}
    assert not over, f"p95가 {P95_LIMIT_MS}ms를 넘음: {over}"

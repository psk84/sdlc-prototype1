"""메시지 전송의 총 마감과 도구 왕복 한도 (spec 5장, Review R-2·R-5).

가상 단조 시계(conftest의 monotonic)로 여러 LLM 호출에 걸친 총 마감을 sleep 없이 재현한다.
"""

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


def _conv(client):
    return client.post("/v1/conversations", headers=headers(), json={}).json()["id"]


def _send(client, cid, text="할 일 정리해줘"):
    return client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": text}
    )


def _add(i: int) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(f"t{i}", "add_todo", {"title": f"일 {i}"})])


def _todos(client):
    return client.get("/v1/todos", headers=headers()).json()["items"]


def _history(client, cid):
    return client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]


def test_total_deadline_spans_several_llm_calls(client, fake_llm):
    # 호출마다 24초: 60초 마감 안에서 두 번은 되지만 세 번째에서 총 72초가 된다.
    cid = _conv(client)
    fake_llm.extend(
        [
            FakeStep(response=_add(1), delay_s=24),
            FakeStep(response=_add(2), delay_s=24),
            FakeStep(response=LlmResponse(text="다 했어요."), delay_s=24),
        ]
    )
    r = _send(client, cid)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "LLM_UNAVAILABLE"
    # 각 호출에는 남은 시간이 넘어간다: 60, 36, 12
    assert [round(c.timeout_s) for c in fake_llm.calls] == [60, 36, 12]
    # 도구로 만든 할 일도, 메시지도 남지 않는다 (POL-8)
    assert _todos(client) == []
    assert _history(client, cid) == []


def test_several_calls_within_deadline_succeed(client, fake_llm):
    cid = _conv(client)
    fake_llm.extend(
        [
            FakeStep(response=_add(1), delay_s=10),
            FakeStep(response=_add(2), delay_s=10),
            FakeStep(response=LlmResponse(text="두 개 추가했어요."), delay_s=9),
        ]
    )
    r = _send(client, cid)
    assert r.status_code == 201, r.text
    # 고정 시계라 created_at이 같으므로 순서 대신 집합으로 본다
    assert sorted(t["title"] for t in _todos(client)) == ["일 1", "일 2"]


def test_five_tool_round_trips_then_answer_is_ok(client, fake_llm):
    # 도구 왕복 5회 = 도구 실행 5번, LLM 호출 6번(마지막은 텍스트)
    cid = _conv(client)
    fake_llm.queue(*[_add(i) for i in range(1, 6)], "다섯 개 추가했어요.")
    r = _send(client, cid)
    assert r.status_code == 201, r.text
    assert len(fake_llm.calls) == 6
    assert len(_todos(client)) == 5


def test_sixth_tool_request_fails_without_running_it(client, fake_llm):
    # 6번째 LLM 응답도 도구 호출이면 그 도구는 실행하지 않고 실패, 전부 롤백
    cid = _conv(client)
    fake_llm.queue(*[_add(i) for i in range(1, 7)], "안 불려야 함")
    r = _send(client, cid)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "LLM_UNAVAILABLE"
    assert len(fake_llm.calls) == 6
    assert _todos(client) == []
    assert _history(client, cid) == []

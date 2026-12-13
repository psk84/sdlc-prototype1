"""H-11 루프 구조의 API 동작 (KAN-23 spec 4장, 8장 H-2~H-7).

동시성 테스트는 파일 SQLite와 스레드 2개, FakeStep(wait=Event)로 한다.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.adapters.outbound.persistence.orm import MessageRow, SendLeaseRow, TodoRow
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from tests.conftest import headers


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/app.db")


def wait_until(cond: Callable[[], bool], limit_s: float = 5.0) -> None:
    end = time.monotonic() + limit_s
    while not cond():
        if time.monotonic() > end:
            raise AssertionError("condition not met in time")
        time.sleep(0.01)


class Background:
    """요청 하나를 다른 스레드에서 보낸다."""

    def __init__(self, fn: Callable[[], object]) -> None:
        self.result: object = None
        self._thread = threading.Thread(target=self._run, args=(fn,), daemon=True)
        self._thread.start()

    def _run(self, fn: Callable[[], object]) -> None:
        self.result = fn()

    def join(self):  # type: ignore[no-untyped-def]
        self._thread.join(timeout=10)
        assert not self._thread.is_alive()
        return self.result


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def new_conversation(client, user: str = "alice") -> str:
    return client.post("/v1/conversations", headers=headers(user), json={}).json()["id"]


def send(client, cid: str, content: str = "안녕", user: str = "alice"):
    return client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(user), json={"content": content}
    )


def count(container, row, **where) -> int:
    with container.uow_factory() as uow:
        q = uow.session.query(row)
        for k, v in where.items():
            q = q.filter(getattr(row, k) == v)
        return q.count()


def tool(name: str, call_id: str = "c1", **arguments) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(call_id, name, arguments)])


def seed_todo(container, title: str, user: str = "alice", due: str | None = None) -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due)
        uow.commit()
    return todo.id


def test_h2_same_user_second_send_gets_409(client, container, fake_llm: FakeLlm):
    cid = new_conversation(client)
    gate = threading.Event()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="첫 답"))])
    first = Background(lambda: send(client, cid, "첫째"))
    wait_until(lambda: len(fake_llm.calls) == 1)

    second = send(client, cid, "둘째")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "SEND_IN_PROGRESS"
    assert (
        second.json()["error"]["message"]
        == "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."
    )

    gate.set()
    assert first.join().status_code == 201
    assert len(fake_llm.calls) == 1
    contents = [
        m["content"]
        for m in client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    ]
    assert contents == ["첫째", "첫 답"]
    assert count(container, MessageRow, role="user", user_id="alice") == 1  # 사용량 1
    assert count(container, SendLeaseRow) == 0
    assert send(client, cid, "셋째").status_code == 201  # 앞 요청이 끝나면 다시 보낼 수 있다


def test_h2_conversation_and_limit_checks_come_before_409(client, container, fake_llm, settings):
    cid = new_conversation(client)
    gate = threading.Event()
    fake_llm.extend([FakeStep(wait=gate)])
    first = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 1)
    assert send(client, "no-such", "x").status_code == 404
    gate.set()
    assert first.join().status_code == 201


def test_h3_different_users_send_at_the_same_time(client, container, fake_llm: FakeLlm):
    a, b = new_conversation(client, "alice"), new_conversation(client, "bob")
    gate = threading.Event()
    fake_llm.extend([FakeStep(wait=gate), FakeStep(wait=gate)])
    first = Background(lambda: send(client, a, user="alice"))
    second = Background(lambda: send(client, b, user="bob"))
    wait_until(lambda: len(fake_llm.calls) == 2)
    gate.set()
    assert first.join().status_code == 201
    assert second.join().status_code == 201


def test_h4_expired_lease_does_not_block(client, container, clock):
    cid = new_conversation(client)
    with container.uow_factory() as uow:
        uow.session.add(
            SendLeaseRow(
                user_id="alice", lease_id="old", expires_at=clock.now() - timedelta(seconds=1)
            )
        )
        uow.commit()
    assert send(client, cid).status_code == 201
    assert count(container, SendLeaseRow) == 0


def test_h4_live_lease_blocks_until_it_expires(client, container, clock):
    cid = new_conversation(client)
    with container.uow_factory() as uow:
        uow.session.add(
            SendLeaseRow(
                user_id="alice", lease_id="stuck", expires_at=clock.now() + timedelta(seconds=60)
            )
        )
        uow.commit()
    assert send(client, cid).status_code == 409
    assert count(container, MessageRow) == 0
    clock.advance(seconds=60)
    assert send(client, cid).status_code == 201


def test_h5_llm_error_after_tool_saves_nothing_and_frees_lease(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue(tool("add_todo", title="우유 사기"))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    r = send(client, cid, "우유 사기 추가해줘")
    assert r.status_code == 503
    assert count(container, TodoRow) == 0
    assert count(container, MessageRow) == 0
    assert count(container, SendLeaseRow) == 0
    assert send(client, cid).status_code == 201  # 표시가 풀려 바로 다시 보낼 수 있다


def test_h6_group_with_missing_target_is_skipped_others_applied(client, container, fake_llm):
    cid = new_conversation(client)
    x = seed_todo(container, "지울 것")
    gate = threading.Event()
    fake_llm.queue(tool("update_todo", "c1", todo_id=x, title="고친 제목"))
    fake_llm.extend([FakeStep(wait=gate, response=tool("add_todo", "c2", title="새 할 일"))])
    fake_llm.queue("고치고 추가했어요.")
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    assert client.delete(f"/v1/todos/{x}", headers=headers()).status_code == 204
    gate.set()
    r = req.join()
    assert r.status_code == 201
    assert r.json()["assistant_message"]["content"] == "고치고 추가했어요."  # 답변은 그대로
    titles = [t["title"] for t in client.get("/v1/todos", headers=headers()).json()["items"]]
    assert titles == ["새 할 일"]


def test_h6_skip_is_logged_without_ids(client, container, fake_llm, caplog):
    cid = new_conversation(client)
    x = seed_todo(container, "지울 것")
    gate = threading.Event()
    fake_llm.queue(tool("complete_todo", "c1", todo_id=x))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="완료했어요."))])
    caplog.set_level("INFO", logger="app.chat")
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    client.delete(f"/v1/todos/{x}", headers=headers())
    gate.set()
    assert req.join().status_code == 201
    lines = [r.getMessage() for r in caplog.records if r.name == "app.chat"]
    assert lines == ["tool group skipped reason=target_missing tool=complete_todo"]
    assert x not in lines[0]


def test_h7_field_level_update_keeps_screen_change(client, container, fake_llm):
    cid = new_conversation(client)
    x = seed_todo(container, "원래 제목")
    gate = threading.Event()
    fake_llm.queue(tool("update_todo", "c1", todo_id=x, due_date="2026-12-24"))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="기한을 바꿨어요."))])
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    r = client.patch(f"/v1/todos/{x}", headers=headers(), json={"title": "화면 제목"})
    assert r.status_code == 200
    gate.set()
    assert req.join().status_code == 201
    (todo,) = client.get("/v1/todos", headers=headers()).json()["items"]
    assert (todo["title"], todo["due_date"]) == ("화면 제목", "2026-12-24")


def test_h1_other_user_write_is_not_blocked_while_llm_waits(client, container, fake_llm):
    cid = new_conversation(client, "alice")
    bobs = seed_todo(container, "밥의 할 일", user="bob")
    gate = threading.Event()
    fake_llm.queue(tool("add_todo", "c1", title="앨리스 할 일"))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="추가했어요."))])
    req = Background(lambda: send(client, cid, user="alice"))
    wait_until(lambda: len(fake_llm.calls) == 2)

    started = time.monotonic()
    r = client.patch(f"/v1/todos/{bobs}", headers=headers("bob"), json={"title": "밥이 고침"})
    assert r.status_code == 200
    assert time.monotonic() - started < 1.0

    gate.set()
    assert req.join().status_code == 201
    items = client.get("/v1/todos", headers=headers("alice")).json()["items"]
    assert [t["title"] for t in items] == ["앨리스 할 일"]

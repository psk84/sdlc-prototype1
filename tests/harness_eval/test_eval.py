"""하네스 평가 세트 (KAN-36 spec 7장, KAN-37, DH-12). 기본 pytest와 CI test 작업에서 돈다."""

from __future__ import annotations

import re
from dataclasses import fields

import pytest

from tests.harness_eval.runner import Run, _reminder_key
from tests.harness_eval.scenarios import PATHS, SCENARIOS, Expect

pytestmark = pytest.mark.eval


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.id for s in SCENARIOS])
def test_eval(scenario, client, container, fake_llm, clock):
    Run(client, container, fake_llm, clock).run(scenario)


def test_eval_set_has_at_least_16_unique_scenarios():
    ids = [s.id for s in SCENARIOS]
    assert len(ids) >= 16
    assert len(set(ids)) == len(ids)
    # Allure story 규칙(`test_eval[E-nn]`)과 같은 형식
    assert all(re.fullmatch(r"E-\d+", i) for i in ids), ids
    # 기대가 하나도 없으면 단계 상태만 보고 통과한다
    empty = [
        s.id for s in SCENARIOS if all(getattr(s.expect, f.name) is None for f in fields(Expect))
    ]
    assert not empty, empty


NEW_PATHS = (
    "stream",
    "reminder",
    pytest.param("brief", marks=pytest.mark.xfail(strict=True, reason="PR 4b")),
    pytest.param("call", marks=pytest.mark.xfail(strict=True, reason="PR 4b")),
)


@pytest.mark.parametrize("path", NEW_PATHS)
def test_ac26_9_each_new_path_has_two_scenarios(path):
    # KAN-55 spec 5.6.2 (Q-45): 새 경로마다 시나리오 2개 이상. 모르는 경로 이름도 막는다
    assert all(s.path in PATHS for s in SCENARIOS), [(s.id, s.path) for s in SCENARIOS]
    assert sum(1 for s in SCENARIOS if s.path == path) >= 2


def test_ac26_9_reminder_key_orders_none_state_and_shared_title_prefixes():
    # QA D-1: 실제값과 기대값을 같은 기준으로 정렬한다. 상태 None과 문자열이 섞여도 오류가 없다
    rows = [("회의 준비", "SENT"), ("회의", None), ("회의", "SENT")]
    assert sorted(rows, key=_reminder_key) == [
        ("회의", None),
        ("회의", "SENT"),
        ("회의 준비", "SENT"),
    ]

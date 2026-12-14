"""하네스 평가 세트 (KAN-36 spec 7장, KAN-37, DH-12). 기본 pytest와 CI test 작업에서 돈다."""

from __future__ import annotations

import re
from dataclasses import fields

import pytest

from tests.harness_eval.runner import Run
from tests.harness_eval.scenarios import SCENARIOS, Expect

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

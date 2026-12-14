"""하네스 평가 세트 (KAN-36 spec 7장, KAN-37, DH-12). 기본 pytest와 CI test 작업에서 돈다."""

from __future__ import annotations

import pytest

from tests.harness_eval.runner import Run
from tests.harness_eval.scenarios import SCENARIOS

pytestmark = pytest.mark.eval


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.id for s in SCENARIOS])
def test_eval(scenario, client, container, fake_llm, clock):
    Run(client, container, fake_llm, clock).run(scenario)


def test_eval_set_has_at_least_16_unique_scenarios():
    ids = [s.id for s in SCENARIOS]
    assert len(ids) >= 16
    assert len(set(ids)) == len(ids)

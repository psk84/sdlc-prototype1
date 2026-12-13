"""p95 측정 도우미 단위 테스트 (KAN-24 AC24-2, AC24-3)."""

import pytest

from app.adapters.inbound.http.logging import format_line
from tests.perf.stats import parse_log_line, percentile


def test_p95_nearest_rank_of_1_to_200_is_190():
    assert percentile(list(range(1, 201)), 0.95) == 190


def test_percentile_of_same_values_is_that_value():
    assert percentile([7.5] * 200, 0.95) == 7.5


def test_percentile_order_does_not_matter():
    assert percentile([5, 1, 4, 2, 3], 0.5) == 3


@pytest.mark.parametrize("q", [0, 1.5])
def test_percentile_rejects_bad_q(q):
    with pytest.raises(ValueError):
        percentile([1.0], q)


def test_percentile_rejects_empty():
    with pytest.raises(ValueError):
        percentile([], 0.95)


def test_parse_log_line_restores_format_line_output():
    line = format_line(
        {
            "method": "PATCH",
            "path": "/v1/todos/{todo_id}",
            "status": 200,
            "duration_ms": 3.4,
            "user_id": "alice",
        }
    )
    fields = parse_log_line(line)
    assert fields["path"] == "/v1/todos/{todo_id}"
    assert float(fields["duration_ms"]) == 3.4
    assert fields["method"] == "PATCH"

"""p95 측정 도우미 (KAN-24 spec 2.1). 요청 로그 한 줄을 읽고 백분위수를 계산한다."""

from __future__ import annotations

import math
from collections.abc import Sequence


def percentile(values: Sequence[float], q: float) -> float:
    """최근접 순위법. n=200, q=0.95 → 정렬한 값의 190번째(1부터 셈)."""
    if not values:
        raise ValueError("values is empty")
    if not 0 < q <= 1:
        raise ValueError("q must be in (0, 1]")
    ordered = sorted(values)
    rank = math.ceil(q * len(ordered))
    return ordered[rank - 1]


def parse_log_line(line: str) -> dict[str, str]:
    """요청 로그(`format_line` 형식, `key=value` 공백 구분)를 사전으로 되돌린다."""
    fields: dict[str, str] = {}
    for part in line.split():
        key, sep, value = part.partition("=")
        if sep:
            fields[key] = value
    return fields

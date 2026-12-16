"""화면 시각 형식 `static/format.js` 단위 테스트 (KAN-48 spec 7.1). Node가 없으면 건너뛴다."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC_DIR = Path(__file__).resolve().parents[2] / "app" / "adapters" / "inbound" / "web" / "static"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node가 없어 format.js를 직접 부를 수 없음")


def reminder_times(values: list[str | None]) -> list[str]:
    script = (
        f"import {{ formatReminderTime }} from {json.dumps((STATIC_DIR / 'format.js').as_uri())};\n"
        f"process.stdout.write(JSON.stringify({json.dumps(values)}.map(formatReminderTime)));"
    )
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_reminder_time_is_kst_month_day_without_zero_padding_or_year():
    assert reminder_times(
        [
            "2026-12-15T00:00:00Z",  # KST 09:00
            "2026-01-04T15:05:00Z",  # KST 다음 날 00:05, 월·일 0 채우지 않음
            "2026-12-31T15:00:00Z",  # KST 다음 해 1월 1일, 연도 없음
            "2026-12-14T23:59:00Z",
        ]
    ) == ["12월 15일 09:00", "1월 5일 00:05", "1월 1일 00:00", "12월 15일 08:59"]


def test_reminder_time_empty_for_missing_value():
    assert reminder_times([None, ""]) == ["", ""]


def call_times(values: list[str | None]) -> list[str]:
    script = (
        f"import {{ formatCallTime }} from {json.dumps((STATIC_DIR / 'format.js').as_uri())};\n"
        f"process.stdout.write(JSON.stringify({json.dumps(values)}.map(formatCallTime)));"
    )
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_call_time_is_kst_month_day_with_am_pm():
    # KAN-56 spec 9.3: 통화 기록 줄의 시각은 한국 시간 "12월 12일 오후 12:00"
    assert call_times(
        [
            "2026-12-12T03:00:00Z",  # KST 정오 (spec 보기)
            "2026-12-12T00:05:00Z",  # KST 09:05, 시는 0을 채우지 않음
            "2026-01-04T11:59:00Z",  # KST 20:59
            "2026-12-31T15:00:00Z",  # KST 다음 해 1월 1일, 연도 없음
        ]
    ) == ["12월 12일 오후 12:00", "12월 12일 오전 9:05", "1월 4일 오후 8:59", "1월 1일 오전 12:00"]


def test_call_time_empty_for_missing_value():
    assert call_times([None, ""]) == ["", ""]

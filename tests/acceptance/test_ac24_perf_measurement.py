"""KAN-24 인수 테스트 (spec docs/specs/KAN-24/spec.md 4장). 설정·문서만 검사한다.

AC24-1(측정 자체)은 `uv run pytest -m perf`로, AC24-2·3은 Dev 단위 테스트로 확인한다
(QA 보고서 docs/qa/KAN-24/qa-report.md).
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_ac24_4_ci_runs_perf_and_uploads_report():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    runs = [m.strip() for m in re.findall(r"- run: (.+)", ci)]
    assert any(r.startswith("uv run pytest -m perf") for r in runs), runs
    # 커버리지 실행은 perf를 섞지 않는다 (spec 1장)
    cov = [r for r in runs if "--cov" in r]
    assert cov and all("not perf" in r for r in cov), cov
    assert "uses: actions/upload-artifact@" in ci
    assert "path: reports/perf.json" in ci


def test_ac24_4_perf_is_excluded_from_default_run():
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    opts = cfg["tool"]["pytest"]["ini_options"]
    assert "not perf" in opts["addopts"]
    assert any(m.startswith("perf:") for m in opts["markers"])


def test_ac24_4_report_dir_is_ignored_by_git():
    assert "reports/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_ac24_5_baseline_table_has_all_routes_under_limit():
    text = (ROOT / "docs/perf/README.md").read_text(encoding="utf-8")
    header = next(line for line in text.splitlines() if line.startswith("| 날짜 |"))
    assert all(f"| P{i} " in header + " " for i in range(1, 8)), header
    rows = [line for line in text.splitlines() if re.match(r"\| \d{4}-\d{2}-\d{2} \|", line)]
    assert rows, "기준값 줄이 없다"
    for row in rows:
        values = [float(v) for v in row.strip("|").split("|")[-7:]]
        assert all(0 < v <= 200 for v in values), row

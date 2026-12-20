"""CI 샤드 배정 스크립트 (KAN-61 spec 3.2, `AC30-3`)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import ci_shard
from tests.unit.test_allure_ci import ROOT

TEST_ROOTS = ["tests/unit", "tests/api", "tests/acceptance", "tests/harness_eval"]
UI_ROOTS = ["tests/ui"]


def _shards(roots: list[str], total: int) -> list[list[Path]]:
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(ROOT)
        return ci_shard.assign(ci_shard.collect(roots), total)


@pytest.mark.parametrize(("roots", "total"), [(TEST_ROOTS, 2), (UI_ROOTS, 3)])
def test_ac30_3_every_file_is_in_exactly_one_shard(roots, total):
    shards = _shards(roots, total)
    flat = [p for s in shards for p in s]
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(ROOT)
        expected = sorted({p for r in roots for p in Path(r).rglob("test_*.py")})
    assert sorted(flat) == expected
    assert len(flat) == len(set(flat))
    assert all(shards), "빈 샤드가 있다"


def test_ac30_3_same_input_gives_same_result():
    assert _shards(TEST_ROOTS, 2) == _shards(TEST_ROOTS, 2)
    assert _shards(UI_ROOTS, 3) == _shards(UI_ROOTS, 3)


def test_ac30_3_shards_are_balanced_by_test_count():
    for roots, total in ((TEST_ROOTS, 2), (UI_ROOTS, 3)):
        loads = [sum(ci_shard.weight(ROOT / p) for p in s) for s in _shards(roots, total)]
        biggest = max(ci_shard.weight(p) for p in ci_shard.collect([str(ROOT / r) for r in roots]))
        # 욕심쟁이 배정: 샤드 차이는 가장 무거운 파일 하나를 넘지 않는다
        assert max(loads) - min(loads) <= biggest, loads


def test_ac30_3_roots_cover_every_test_file_outside_perf():
    """test·ui 샤드 둘이 tests/ 아래 모든 테스트 파일을 덮는다(perf는 perf 작업이 돈다)."""
    covered = {p for r in TEST_ROOTS + UI_ROOTS for p in (ROOT / r).rglob("test_*.py")}
    every = {p for p in (ROOT / "tests").rglob("test_*.py") if "perf" not in p.parts}
    assert every == covered, sorted(str(p.relative_to(ROOT)) for p in every - covered)


def test_ac30_3_no_ui_mark_outside_tests_ui():
    """ui 샤드는 tests/ui만 나누므로 그 밖에 ui 표시가 있으면 어느 CI 작업에서도 돌지 않는다."""
    pattern = re.compile(r"mark\.ui\b")
    found = [
        str(p.relative_to(ROOT))
        for p in (ROOT / "tests").rglob("*.py")
        if p.relative_to(ROOT).parts[1] != "ui"
        and p != Path(__file__)
        and pattern.search(p.read_text("utf-8"))
    ]
    assert found == []


def test_ac30_3_greedy_assignment_on_known_weights(tmp_path):
    for name, n in {"test_a.py": 5, "test_b.py": 3, "test_c.py": 3, "test_d.py": 1}.items():
        (tmp_path / name).write_text("".join(f"def test_{i}():\n    pass\n" for i in range(n)))
    shards = ci_shard.assign(ci_shard.collect([str(tmp_path)]), 2)
    names = [[p.name for p in s] for s in shards]
    assert names == [["test_a.py", "test_d.py"], ["test_b.py", "test_c.py"]]


def test_ac30_3_cli_prints_one_line_and_fails_on_empty_shard(tmp_path):
    (tmp_path / "test_only.py").write_text("def test_x():\n    pass\n")
    script = str(ROOT / "scripts/ci_shard.py")
    run = [sys.executable, script, "--root", str(tmp_path), "--total", "2", "--index"]
    one = subprocess.run([*run, "1"], capture_output=True, text=True, check=False)
    assert one.returncode == 0, one.stderr
    assert one.stdout == f"{tmp_path / 'test_only.py'}\n"
    empty = subprocess.run([*run, "2"], capture_output=True, text=True, check=False)
    assert empty.returncode != 0 and empty.stdout == ""
    bad = subprocess.run([*run, "3"], capture_output=True, text=True, check=False)
    assert bad.returncode != 0

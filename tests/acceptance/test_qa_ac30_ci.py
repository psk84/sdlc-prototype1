"""KAN-61 PR C1 인수 테스트 (QA): `AC30-2` 수동 실행, `AC30-3` 작업 나누기.

기대값은 KAN-61 spec 3.1·3.2·4장·5장·7장(W-1~W-3)에서만 가져온다.
쓰는 것: `.github/workflows/ci.yml`·`deploy.yml`·`pyproject.toml` 글자(YAML 파서 없음, repo 관례),
`manual` 작업의 셸 스크립트를 bash로 직접 돌린 결과(가짜 `uv`), `scripts/ci_shard.py` 실행 결과,
pytest 모으기 결과. Dev의 단위 테스트(`test_ci_shard.py`, `test_ci_dispatch.py`)는 읽지 않았다.
"""

from __future__ import annotations

import re
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
DEPLOY = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
SHARD = ROOT / "scripts/ci_shard.py"
TEST_ROOTS = ["tests/unit", "tests/api", "tests/acceptance", "tests/harness_eval"]
SHARD_JOBS = ["lint", "test-part", "coverage", "perf", "test", "ui-part", "ui"]


def _jobs() -> dict[str, str]:
    body = CI.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


JOBS = _jobs()


def _dispatch_block() -> str:
    header = CI.split("\njobs:\n", 1)[0]
    return header.split("  workflow_dispatch:\n", 1)[1]


def _input(name: str) -> str:
    block = _dispatch_block()
    m = re.search(rf"^      {name}:\n((?:        .*\n)+)", block, re.M)
    assert m, f"입력 {name} 없음"
    return m.group(1)


def _run_blocks(job: str) -> list[str]:
    """작업 안의 `run:` 본문(한 줄이든 `|` 여러 줄이든)."""
    out: list[str] = []
    lines = job.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)(?:- )?run: ?(.*)$", line)
        if not m:
            continue
        if m.group(2).strip() in ("|", ">", "|-", ">-"):
            ind = len(m.group(1))
            body = []
            for nxt in lines[i + 1 :]:
                if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= ind:
                    break
                body.append(nxt)
            out.append("\n".join(body))
        else:
            out.append(m.group(2))
    return out


def _manual_script() -> str:
    job = JOBS["manual"]
    scripts = [b for b in _run_blocks(job) if "\n" in b]
    assert len(scripts) == 1, scripts
    return textwrap.dedent(scripts[0])


# ---------- AC30-2: 워크플로 글자 ----------


def test_ac30_2_dispatch_has_four_inputs_as_spec():
    block = _dispatch_block()
    names = re.findall(r"^      ([a-z_]+):$", block.split("\njobs:")[0], re.M)
    assert names == ["branch", "tests", "marker", "repeat"], names
    assert re.search(r"required: true", _input("branch"))
    assert re.search(r"default: main", _input("branch"))
    tests = _input("tests")
    assert "required: true" in tests and "default:" not in tests
    assert re.search(r'default: "?1"?$', _input("repeat"), re.M)


def test_ac30_2_marker_choices_exclude_live():
    marker = _input("marker")
    assert "type: choice" in marker
    assert re.search(r"default: default$", marker, re.M)
    m = re.search(r"options: \[(.*)\]", marker)
    assert m, marker
    options = [o.strip() for o in m.group(1).split(",")]
    assert options == ["default", "ui", "pg", "perf"]
    assert "live" not in options


def test_ac30_2_only_manual_runs_on_dispatch():
    for name, job in JOBS.items():
        m = re.search(r"^    if: (.+)$", job, re.M)
        assert m, f"{name}에 작업 if 없음"
        cond = m.group(1)
        if name == "manual":
            assert "github.event_name == 'workflow_dispatch'" in cond
        else:
            assert "github.event_name != 'workflow_dispatch'" in cond, (name, cond)
            assert "||" not in cond, (name, cond)


def test_ac30_2_no_inputs_expression_inside_run_scripts():
    for name, job in JOBS.items():
        for body in _run_blocks(job):
            assert "inputs." not in body, (name, body)
            assert "github.event.inputs" not in body, (name, body)
    # inputs는 env·checkout ref·단계 if에서만
    for line in CI.splitlines():
        if "inputs." in line and "${{" in line:
            key = line.strip().split(":", 1)[0]
            assert key in {"TESTS", "MARKER", "REPEAT", "ref"}, line


def test_ac30_2_manual_checkout_service_and_browser():
    job = JOBS["manual"]
    assert re.search(r"ref: \$\{\{ inputs\.branch \}\}", job)
    assert "image: postgres:16" in job
    m = re.search(r"- if: (.+)\n\s+run: uv run playwright install", job)
    assert m and "inputs.marker == 'ui'" in m.group(1), job
    assert "secrets." not in job
    assert "--cov" not in job and "alluredir" not in job


# ---------- AC30-2: manual 셸 스크립트를 실제로 돌림 ----------


def _run_manual(tmp_path: Path, tests: str, marker: str = "default", repeat: str = "1", fail_on=()):
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    log = tmp_path / "uv.log"
    counter = tmp_path / "count"
    uv = bindir / "uv"
    uv.write_text(
        "#!/bin/bash\n"
        f'n=$(( $(cat "{counter}" 2>/dev/null || echo 0) + 1 )); echo $n > "{counter}"\n'
        f'printf "%s|" "$@" >> "{log}"; echo >> "{log}"\n'
        f'for f in {" ".join(str(x) for x in fail_on) or "-"}; do [ "$f" = "$n" ] && exit 1; done\n'
        "exit 0\n"
    )
    uv.chmod(0o755)
    summary = tmp_path / "summary.md"
    script = tmp_path / "manual.sh"
    script.write_text(_manual_script())
    env = {
        "PATH": f"{bindir}:/usr/bin:/bin",
        "TESTS": tests,
        "MARKER": marker,
        "REPEAT": repeat,
        "GITHUB_STEP_SUMMARY": str(summary),
        "LC_ALL": "C",
        "HOME": str(tmp_path),
    }
    # GitHub 기본 셸과 같게 bash -e
    proc = subprocess.run(["bash", "-e", str(script)], env=env, capture_output=True, text=True)
    calls = log.read_text().splitlines() if log.exists() else []
    text = summary.read_text() if summary.exists() else ""
    return proc, calls, text


def test_ac30_2_manual_runs_only_given_tests_and_writes_summary(tmp_path):
    p = "tests/unit/test_call_rules.py"
    proc, calls, summary = _run_manual(tmp_path, p)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert len(calls) == 1
    args = calls[0].split("|")
    assert args[:3] == ["run", "pytest", "-m"]
    # default → pyproject addopts와 같은 식
    addopts = PYPROJECT["tool"]["pytest"]["ini_options"]["addopts"]
    assert args[3] == re.search(r"-m '(.+)'", addopts).group(1)
    assert args[-2] == p and "tests" not in "".join(args[4:-2])
    assert "통과 1/1" in summary


def test_ac30_2_repeat_counts_and_fails_if_any_fails(tmp_path):
    p = "tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only"
    proc, calls, summary = _run_manual(tmp_path, p, repeat="3", fail_on=(2,))
    assert len(calls) == 3
    assert "통과 2/3" in summary
    assert proc.returncode != 0


def test_ac30_2_repeat_20_all_pass(tmp_path):
    proc, calls, summary = _run_manual(
        tmp_path, "tests/ui/test_a.py tests/ui/test_b.py", "ui", "20"
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert len(calls) == 20 and "통과 20/20" in summary
    assert calls[0].split("|")[3] == "ui"


def test_ac30_2_pg_marker_sets_test_pg_url(tmp_path):
    script = _manual_script()
    m = re.search(r"^\s*pg\)(.*)$", script, re.M)
    assert m and "TEST_PG_URL=" in m.group(1) and "export" in m.group(1)
    proc, calls, _ = _run_manual(tmp_path, "tests/unit/test_x.py", "pg")
    assert proc.returncode == 0 and calls[0].split("|")[3] == "pg"


@pytest.mark.parametrize(
    "tests",
    [
        "tests/a.py;rm -rf /",
        "tests/a.py;touch${IFS}/tmp/pwned",
        "$(id)",
        "tests/$(id).py",
        "tests/`id`.py",
        "tests/a.py|cat",
        "tests/a.py&&id",
        "tests/../app/main.py",
        "tests/..",
        "app/main.py",
        "/etc/passwd",
        "tests/a.py --co",
        "-p tests/a.py",
        "tests/a.py::test_x[1]",
        "tests/a.py t2 t3 t4 t5 t6",
        "tests/1.py tests/2.py tests/3.py tests/4.py tests/5.py tests/6.py",
        "",
        "   ",
        "tests/*",
    ],
)
def test_ac30_2_bad_tests_input_fails_before_pytest(tmp_path, tests):
    proc, calls, summary = _run_manual(tmp_path, tests)
    assert proc.returncode != 0
    assert calls == [], calls
    assert "통과" not in summary


@pytest.mark.parametrize(
    "tests",
    [
        "tests/a.py\n$(touch /tmp/x)",
        "tests/a.py\ntests/b.py",
        "tests/a.py\n",
        "\ntests/a.py",
    ],
)
def test_ac30_2_newline_in_tests_fails_before_pytest(tmp_path, tests):
    """C1 리뷰 R-1(C2에서 고침): 줄바꿈이 있으면 첫 줄만 돌리지 않고 바로 실패 (spec 3.1)."""
    proc, calls, summary = _run_manual(tmp_path, tests)
    assert proc.returncode != 0
    assert calls == [], calls
    assert "통과" not in summary
    assert "줄바꿈" in proc.stdout


@pytest.mark.parametrize(
    "repeat", ["0", "21", "05", "-1", "1.5", "abc", "", " 3", "3 ", "1e1", "20;id", "5\n6"]
)
def test_ac30_2_bad_repeat_fails_before_pytest(tmp_path, repeat):
    proc, calls, _ = _run_manual(tmp_path, "tests/unit/test_x.py", repeat=repeat)
    assert proc.returncode != 0 and calls == []


@pytest.mark.parametrize("marker", ["live", "", "not live", "ui or live"])
def test_ac30_2_marker_outside_choices_fails(tmp_path, marker):
    proc, calls, _ = _run_manual(tmp_path, "tests/unit/test_x.py", marker=marker)
    assert proc.returncode != 0 and calls == []


def test_ac30_2_five_paths_and_node_ids_are_allowed(tmp_path):
    tests = " ".join(f"tests/unit/test_{i}.py::test_n_{i}" for i in range(5))
    proc, calls, _ = _run_manual(tmp_path, tests)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls[0].split("|")[-6:-1] == tests.split()


def test_ac30_2_deploy_only_follows_push():
    m = re.search(r"^    if: (.+)$", DEPLOY, re.M)
    assert m
    assert "workflow_run.event == 'push'" in m.group(1)
    assert "conclusion == 'success'" in m.group(1)


# ---------- AC30-3: 작업 나누기 ----------


def test_ac30_3_gate_jobs_need_parts_and_keep_names():
    assert re.search(r"^    needs: \[lint, test-part, coverage, perf\]$", JOBS["test"], re.M)
    assert re.search(r"^    needs: \[ui-part\]$", JOBS["ui"], re.M)
    for name in ("test", "ui"):
        assert "always()" in re.search(r"^    if: (.+)$", JOBS[name], re.M).group(1)
    assert re.search(r"^    needs: \[test, ui, pg\]$", JOBS["allure-report"], re.M)


def _gate_script(name: str) -> str:
    blocks = [b for b in _run_blocks(JOBS[name]) if "\n" in b]
    assert len(blocks) == 1
    assert "RESULTS: ${{ join(needs.*.result, ' ') }}" in JOBS[name]
    return textwrap.dedent(blocks[0])


@pytest.mark.parametrize("name", ["test", "ui"])
@pytest.mark.parametrize(
    ("results", "ok"),
    [
        ("success success success success", True),
        ("success", True),
        ("success failure success success", False),
        ("success success skipped success", False),
        ("cancelled success success success", False),
        ("failure", False),
        ("skipped", False),
    ],
)
def test_ac30_3_gate_fails_unless_all_success(tmp_path, name, results, ok):
    script = tmp_path / "gate.sh"
    script.write_text(_gate_script(name))
    proc = subprocess.run(
        ["bash", "-e", str(script)], env={"RESULTS": results, "PATH": "/usr/bin:/bin"}
    )
    assert (proc.returncode == 0) is ok


def test_ac30_3_timeouts_and_matrix():
    for name in SHARD_JOBS:
        assert re.search(r"^    timeout-minutes: 20$", JOBS[name], re.M), name
    assert re.search(r"shard: \[1, 2\]$", JOBS["test-part"], re.M)
    assert re.search(r"shard: \[1, 2, 3\]$", JOBS["ui-part"], re.M)
    for name in ("test-part", "ui-part"):
        assert "fail-fast: false" in JOBS[name]


def test_ac30_3_part_commands_and_coverage_combine():
    tp = " ".join(_run_blocks(JOBS["test-part"]))
    assert 'pytest -m "not ui and not perf and not pg" --cov --cov-report=' in tp
    assert "ci_shard.py --root " + " ".join(TEST_ROOTS) in tp
    assert "COVERAGE_FILE: .coverage.${{ matrix.shard }}" in JOBS["test-part"]
    assert "include-hidden-files: true" in JOBS["test-part"]
    up = " ".join(_run_blocks(JOBS["ui-part"]))
    assert "playwright install" in up and "pytest -m ui" in up and "--root tests/ui" in up
    cov = _run_blocks(JOBS["coverage"])
    assert "uv run coverage combine" in cov
    assert "uv run coverage report --fail-under=85" in cov
    assert "pattern: coverage-*" in JOBS["coverage"]
    assert PYPROJECT["tool"]["coverage"]["run"]["relative_files"] is True
    perf = _run_blocks(JOBS["perf"])
    assert "uv run pytest -m perf -p no:cacheprovider" in perf
    assert "name: perf-report" in JOBS["perf"]


def test_ac30_3_allure_artifact_names_match_report_pattern():
    assert "pattern: allure-results-*" in JOBS["allure-report"]
    assert "name: allure-results-test-${{ matrix.shard }}" in JOBS["test-part"]
    assert "name: allure-results-ui-${{ matrix.shard }}" in JOBS["ui-part"]
    # 커버리지 아티팩트는 Allure 쪽에 섞이지 않는다
    assert not re.search(r"name: allure-results-.*coverage", CI)


def test_ac30_3_write_permission_only_on_allure_report():
    for name, job in JOBS.items():
        has = re.search(r"^    permissions:", job, re.M)
        assert bool(has) == (name == "allure-report"), name


def _shard(
    roots: list[str], index: int, total: int, cwd: Path = ROOT
) -> subprocess.CompletedProcess:
    cmd = [
        sys.executable,
        str(SHARD),
        "--root",
        *roots,
        "--index",
        str(index),
        "--total",
        str(total),
    ]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


@pytest.mark.parametrize(("roots", "total"), [(TEST_ROOTS, 2), (["tests/ui"], 3)])
def test_ac30_3_every_file_in_exactly_one_shard_and_deterministic(roots, total):
    expected = sorted(
        p.relative_to(ROOT).as_posix() for r in roots for p in (ROOT / r).rglob("test_*.py")
    )
    seen: list[str] = []
    for i in range(1, total + 1):
        a, b = _shard(roots, i, total), _shard(roots, i, total)
        assert a.returncode == 0, a.stderr
        assert a.stdout == b.stdout
        files = a.stdout.split()
        assert files, f"샤드 {i} 비었음"
        seen += files
    assert sorted(seen) == expected
    assert len(seen) == len(set(seen))


def test_ac30_3_heaviest_first_to_lightest_shard(tmp_path):
    root = tmp_path / "t"
    root.mkdir()
    for name, n in {"test_a.py": 2, "test_b.py": 5, "test_c.py": 3, "test_d.py": 2}.items():
        (root / name).write_text("".join(f"def test_{i}():\n    pass\n" for i in range(n)))
    s1 = _shard(["t"], 1, 2, cwd=tmp_path).stdout.split()
    s2 = _shard(["t"], 2, 2, cwd=tmp_path).stdout.split()
    assert sorted(s1 + s2) == ["t/test_a.py", "t/test_b.py", "t/test_c.py", "t/test_d.py"]
    heavy = s1 if "t/test_b.py" in s1 else s2
    other = s2 if heavy is s1 else s1
    assert "t/test_c.py" in other  # 5 다음 3은 가벼운 다른 샤드로
    assert len(heavy) == 2 and len(other) == 2  # 무게 7 / 5


def test_ac30_3_empty_shard_never_prints_empty_list(tmp_path):
    (tmp_path / "t").mkdir()
    (tmp_path / "t/test_only.py").write_text("def test_x():\n    pass\n")
    res = _shard(["t"], 2, 2, cwd=tmp_path)
    # 빈 목록으로 pytest를 부르면 전부 돈다: 성공하면서 빈 줄을 내면 안 된다
    assert res.returncode != 0 or res.stdout.strip()


def test_ac30_3_no_ui_mark_outside_tests_ui():
    for p in (ROOT / "tests").rglob("*.py"):
        if "tests/ui/" in p.as_posix():
            continue
        assert not re.search(r"mark\.ui\b", p.read_text(encoding="utf-8")), p


def test_ac30_3_shard_roots_cover_whole_default_run():
    """나눈 뒤에도 기본 실행과 화면 실행의 테스트 수가 나누기 전(전체 tests)과 같다."""

    def count(marker: str, paths: list[str]) -> str:
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "-m",
            marker,
        ]
        out = subprocess.run(cmd + paths, cwd=ROOT, capture_output=True, text=True).stdout
        return out.strip().splitlines()[-1].split(" ")[0].split("/")[0]

    default = "not ui and not perf and not pg"
    assert count(default, TEST_ROOTS) == count(default, [])
    assert count("ui", ["tests/ui"]) == count("ui", [])
    dirs = {p.relative_to(ROOT / "tests").parts[0] for p in (ROOT / "tests").rglob("test_*.py")}
    assert dirs <= {"unit", "api", "acceptance", "harness_eval", "ui", "perf"}, dirs


def test_ac30_3_env_has_no_secrets_for_shards():
    for name in ("test-part", "ui-part", "coverage", "manual", "test", "ui", "lint", "perf"):
        assert "secrets." not in JOBS[name], name

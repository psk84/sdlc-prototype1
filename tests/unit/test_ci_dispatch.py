"""CI 수동 실행 글자 검사 (KAN-61 spec 3.1·3.2, `AC30-2`·`AC30-3`). YAML 파서 없이 글자로 읽는다."""

from __future__ import annotations

import re

from tests.unit.test_allure_ci import CI, JOBS, _header

MANUAL = JOBS["manual"]
DISPATCH = _header(CI).split("  workflow_dispatch:\n", 1)[1]


def _inputs() -> dict[str, str]:
    body = DISPATCH.split("    inputs:\n", 1)[1]
    parts = re.split(r"^      ([a-z]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def test_ac30_2_dispatch_has_four_inputs():
    inputs = _inputs()
    assert list(inputs) == ["branch", "tests", "marker", "repeat"]
    assert "default: main" in inputs["branch"]
    assert "required: true" in inputs["tests"]
    assert "default:" not in inputs["tests"]
    assert 'default: "1"' in inputs["repeat"]


def test_ac30_2_marker_choices_exclude_live():
    marker = _inputs()["marker"]
    assert "type: choice" in marker
    options = re.search(r"options: \[(.+)\]", marker)
    assert options and [o.strip() for o in options.group(1).split(",")] == [
        "default",
        "ui",
        "pg",
        "perf",
    ]
    assert "live" not in options.group(1)
    assert "live" not in re.findall(r'EXPR="([^"]+)"', MANUAL)[1:]


def test_ac30_2_only_manual_runs_on_dispatch():
    assert re.search(r"^    if: github.event_name == 'workflow_dispatch'$", MANUAL, re.M)
    for name, job in JOBS.items():
        if name == "manual":
            continue
        cond = re.search(r"^    if: (.+)$", job, re.M)
        assert cond, f"{name}: if 없음"
        assert "github.event_name != 'workflow_dispatch'" in cond.group(1), name


def test_ac30_2_inputs_reach_shell_only_through_env():
    for job in JOBS.values():
        for block in re.findall(r"run: \|\n((?:          .*\n|\n)+)", job) + re.findall(
            r"- run: (.+)", job
        ):
            assert "inputs." not in block and "github.event" not in block, block
    env = MANUAL.split("    env:\n", 1)[1].split("    steps:", 1)[0]
    assert "TESTS: ${{ inputs.tests }}" in env
    assert "MARKER: ${{ inputs.marker }}" in env
    assert "REPEAT: ${{ inputs.repeat }}" in env
    assert "ref: ${{ inputs.branch }}" in MANUAL


def test_ac30_2_shell_checks_paths_and_repeat():
    assert r'[[ "$REPEAT" =~ ^([1-9]|1[0-9]|20)$ ]]' in MANUAL
    assert r'[[ "$p" =~ ^tests/[A-Za-z0-9_./-]+(::[A-Za-z0-9_-]+)?$ ]]' in MANUAL
    assert "(( ${#PATHS[@]} >= 1 && ${#PATHS[@]} <= 5 ))" in MANUAL
    assert "$GITHUB_STEP_SUMMARY" in MANUAL and "통과 $passed/$REPEAT" in MANUAL
    assert '[ "$passed" -eq "$REPEAT" ]' in MANUAL


def test_ac30_2_manual_has_no_secrets_coverage_or_allure_and_installs_browser_only_for_ui():
    assert "secrets." not in MANUAL
    assert "--cov" not in MANUAL and "alluredir" not in MANUAL and "upload-artifact" not in MANUAL
    assert "image: postgres:16" in MANUAL
    assert re.search(
        r"- if: inputs.marker == 'ui'\n        run: uv run playwright install --with-deps chromium",
        MANUAL,
    )


def test_ac30_3_shard_and_gate_jobs_have_timeouts_and_gates_need_their_parts():
    for name in ("lint", "test-part", "coverage", "perf", "test", "ui-part", "ui", "pg"):
        assert re.search(r"^    timeout-minutes: 20$", JOBS[name], re.M), name
    assert re.search(r"^    needs: \[lint, test-part, coverage, perf\]$", JOBS["test"], re.M)
    assert re.search(r"^    needs: \[ui-part\]$", JOBS["ui"], re.M)
    for name in ("test", "ui"):
        assert "always()" in JOBS[name]
        assert "RESULTS: ${{ join(needs.*.result, ' ') }}" in JOBS[name]
        assert '[ "$r" != success ]' in JOBS[name]
    assert "shard: [1, 2]" in JOBS["test-part"] and "shard: [1, 2, 3]" in JOBS["ui-part"]
    assert "fail-fast: false" in JOBS["test-part"] and "fail-fast: false" in JOBS["ui-part"]


def test_ac30_3_shard_coverage_is_combined_with_relative_paths():
    part = JOBS["test-part"]
    assert "COVERAGE_FILE: .coverage.${{ matrix.shard }}" in part
    assert "include-hidden-files: true" in part
    assert "pattern: coverage-*" in JOBS["coverage"]
    from tests.unit.test_allure_ci import ROOT

    assert "relative_files = true" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")

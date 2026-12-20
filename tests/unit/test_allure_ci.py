"""KAN-33 CI·로컬 설정 검사 (spec 2.4·2.5, AC33-1·6·7·8·9).

ci.yml은 기존 `test_ac24_4_*`처럼 문자열·정규식으로 읽는다 (SQ-8, YAML 파서 없음).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _jobs(ci: str) -> dict[str, str]:
    """`jobs:` 아래 작업 이름 → 그 작업의 본문."""
    body = ci.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _header(ci: str) -> str:
    return ci.split("\njobs:\n", 1)[0]


def _runs(job: str) -> list[str]:
    return [m.strip() for m in re.findall(r"- run: (.+)", job)]


JOBS = _jobs(CI)


def test_ac33_1_allure_report_job_merges_test_and_ui():
    job = JOBS["allure-report"]
    # 기대 바뀜: pg 결과도 합친다 (KAN-55 spec 5.1.1·11.1)
    assert re.search(r"^    needs: \[test, ui, pg\]$", job, re.M), job
    # 기대 바뀜: 수동 실행 때는 돌지 않는다 (KAN-61 spec 3.1)
    assert re.search(
        r"^    if: \$\{\{ always\(\) && github.event_name != 'workflow_dispatch' \}\}$", job, re.M
    ), job
    assert "uses: actions/download-artifact@v4" in job
    assert "pattern: allure-results-*" in job
    assert "merge-multiple: true" in job
    assert "uses: actions/setup-node@v4" in job
    assert _runs(job)[-2:] == [
        "npm install -g allure@3",
        "allure generate allure-results -o allure-report",
    ]
    assert re.search(r"name: allure-report\n\s+path: allure-report/", job), job
    # 체크아웃 없음: repo 코드를 실행하지 않는다 (spec 3장)
    assert "actions/checkout" not in job


# 기대 바뀜: test·ui는 샤드 작업(test-part·ui-part)이 결과를 올리고, perf도 따로 올린다
# (KAN-61 spec 3.2)
RESULT_JOBS = {
    "test-part": "allure-results-test-${{ matrix.shard }}",
    "ui-part": "allure-results-ui-${{ matrix.shard }}",
    "perf": "allure-results-perf",
    "pg": "allure-results-pg",
}


def test_ac33_1_test_and_ui_upload_allure_results():
    for name, artifact in RESULT_JOBS.items():
        job = JOBS[name]
        assert "--alluredir=allure-results" in job
        assert "--allure-link-pattern=issue:https://psk84.atlassian.net/browse/{}" in job
        assert "--clean-alluredir" not in job
        upload = job.split(f"name: {artifact}\n", 1)
        assert len(upload) == 2, f"{name}: allure-results 업로드 없음"
        assert "if: always()" in upload[0].rsplit("- uses:", 1)[1]
        assert "path: allure-results/" in upload[1]
        assert "if-no-files-found: warn" in upload[1]


def test_ac33_1_artifacts_are_kept_14_days():
    # 기대 바뀜: 3 → 4, allure-results-pg (KAN-55 spec 11.1)
    # 기대 바뀜: 4 → 5, 샤드 둘 + perf + pg + 리포트 (KAN-61 spec 3.2). 샤드 커버리지 파일은 하루
    assert CI.count("retention-days: 14") == 5
    assert CI.count("retention-days: 1\n") == 1


def test_ac33_6_local_default_run_is_unchanged():
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    opts = cfg["tool"]["pytest"]["ini_options"]
    # KAN-46 리뷰 R-3: 기본 실행은 유료 live 테스트도 뺀다 (spec 12장)
    # 기대 바뀜: PostgreSQL 테스트도 뺀다 (KAN-55 spec 5.1.2·11.1, 로컬 기본은 SQLite만)
    assert opts["addopts"] == "-m 'not ui and not perf and not live and not pg'"
    assert "allure" not in opts["addopts"]
    assert not (ROOT / "package.json").exists()
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "allure-results/" in ignored
    assert "allure-report/" in ignored


def test_ac33_6_no_results_written_without_alluredir(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    node = f"{ROOT}/tests/unit/test_allure_screenshot.py::test_ac33_5_no_attachment_without_page"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", node, "-p", "no:cacheprovider", "-q"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert not (tmp_path / "allure-results").exists()
    assert list(tmp_path.iterdir()) == []


def test_ac33_7_existing_run_lines_are_unchanged():
    # 기대 바뀜: 집계 작업 test·ui에는 run 줄이 없고, 같은 명령이
    # lint·test-part·coverage·perf·ui-part에 나뉜다. 커버리지 기준 85는 coverage 작업이
    # 합친 뒤 본다 (KAN-61 spec 3.2)
    assert _runs(JOBS["test"]) == []
    assert _runs(JOBS["ui"]) == []
    assert _runs(JOBS["lint"]) == [
        "uv sync --locked",
        "uv run ruff check .",
        "uv run ruff format --check .",
    ]
    assert _runs(JOBS["test-part"]) == [
        "uv sync --locked",
        "uv run python scripts/ci_shard.py --root tests/unit tests/api tests/acceptance"
        ' tests/harness_eval --index "$SHARD" --total 2 > shard.txt',
        'uv run pytest -m "not ui and not perf and not pg" --cov --cov-report= $(cat shard.txt)',
    ]
    assert _runs(JOBS["coverage"]) == [
        "uv sync --locked",
        "uv run coverage combine",
        "uv run coverage report --fail-under=85",
    ]
    assert _runs(JOBS["perf"]) == ["uv sync --locked", "uv run pytest -m perf -p no:cacheprovider"]
    assert _runs(JOBS["ui-part"]) == [
        "uv sync --locked",
        "uv run playwright install --with-deps chromium",
        'uv run python scripts/ci_shard.py --root tests/ui --index "$SHARD" --total 3 > shard.txt',
        "uv run pytest -m ui $(cat shard.txt)",
    ]


def test_ac33_7_perf_report_upload_is_unchanged():
    assert (
        "      - uses: actions/upload-artifact@v4\n"
        "        if: always()\n"
        "        with:\n"
        "          name: perf-report\n"
        "          path: reports/perf.json\n"
        "          if-no-files-found: warn\n"
    ) in JOBS["perf"]  # 기대 바뀜: perf 작업으로 옮김 (KAN-61 spec 3.2)


def test_ac33_7_new_run_lines_do_not_use_coverage():
    assert all("--cov" not in r for r in _runs(JOBS["allure-report"]))


def test_ac33_8_pr_comment_runs_only_on_same_repo_pull_requests():
    job = JOBS["allure-report"]
    step = job.split("uses: allure-framework/allure-action@v0", 1)
    assert len(step) == 2, "allure-action 단계 없음"
    cond = re.search(r"^\s+if: (.+)$", step[1], re.M)
    assert cond, step[1]
    assert "github.event_name == 'pull_request'" in cond.group(1)
    assert "github.event.pull_request.head.repo.full_name == github.repository" in cond.group(1)
    assert "report-directory: allure-report" in step[1]
    assert "github-token: ${{ secrets.GITHUB_TOKEN }}" in step[1]


def test_ac33_8_write_permissions_only_on_allure_report_job():
    perms = JOBS["allure-report"].split("permissions:\n", 1)[1].split("steps:", 1)[0]
    assert "pull-requests: write" in perms
    assert "checks: write" in perms
    assert "permissions" not in _header(CI)
    # 기대 바뀜: pg 포함 (KAN-55 spec 11.1), 새 작업 모두 (KAN-61 spec 3.2)
    for name in set(JOBS) - {"allure-report"}:
        assert "permissions" not in JOBS[name], name


def test_ac33_9_no_secrets_except_github_token():
    # 기대 바뀜: pg 포함 (KAN-55 spec 11.1), 새 작업 모두 (KAN-61 spec 3.2·5장)
    for name in set(JOBS) - {"allure-report"}:
        assert "secrets." not in JOBS[name], name
    used = set(re.findall(r"secrets\.([A-Za-z0-9_]+)", JOBS["allure-report"]))
    assert used == {"GITHUB_TOKEN"}
    assert "secrets." not in _header(CI)

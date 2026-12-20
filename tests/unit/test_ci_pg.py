"""CI `pg` 잡 글자 검사 (KAN-55 spec 5.1.1·5.1.4, `AC26-1`). SQLite 기본 실행에서 돈다.

YAML 파서 없이 `test_allure_ci.py`처럼 글자로 읽는다.
"""

from __future__ import annotations

import re
import tomllib

from tests.unit.test_allure_ci import CI, JOBS, ROOT, _runs

PG = JOBS["pg"]


def test_ac26_1_pg_job_runs_postgres_16_service_with_health_check():
    assert re.search(r"^    services:\n      postgres:\n        image: postgres:16$", PG, re.M), PG
    assert 'ports: ["5432:5432"]' in PG
    assert '--health-cmd "pg_isready -U postgres"' in PG
    assert "--health-retries 30" in PG


def test_ac26_1_pg_job_runs_only_pg_tests_with_skip_reasons():
    assert _runs(PG) == ["uv sync --locked", "uv run pytest -m pg -rs"]
    assert "--cov" not in PG


def test_ac26_1_pg_job_points_tests_at_the_service():
    assert re.search(
        r"^      TEST_PG_URL: postgresql\+psycopg://postgres:postgres@localhost:5432/postgres$",
        PG,
        re.M,
    ), PG
    assert "--alluredir=allure-results" in PG
    assert "secrets." not in PG


def test_ac26_1_pg_results_join_the_allure_report_and_are_kept_14_days():
    assert re.search(r"^    needs: \[test, ui, pg\]$", JOBS["allure-report"], re.M)
    upload = PG.split("name: allure-results-pg", 1)
    assert len(upload) == 2, "allure-results-pg 업로드 없음"
    assert "if: always()" in upload[0].rsplit("- uses:", 1)[1]
    assert "path: allure-results/" in upload[1]
    assert "retention-days: 14" in upload[1]


def test_ac26_1_sqlite_job_and_local_default_leave_pg_out():
    # 기대 바뀜: SQLite 실행은 test-part 샤드에서 (KAN-61 spec 3.2)
    assert (
        'uv run pytest -m "not ui and not perf and not pg" --cov --cov-report= $(cat shard.txt)'
        in (_runs(JOBS["test-part"]))
    )
    assert "TEST_PG_URL" not in JOBS["test-part"]
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    opts = cfg["tool"]["pytest"]["ini_options"]
    assert "and not pg" in opts["addopts"]
    assert any(m.startswith("pg:") and "TEST_PG_URL" in m for m in opts["markers"])
    # 기대 바뀜: 1 → 2, 수동 실행 marker=pg (KAN-61 spec 3.1)
    assert CI.count("TEST_PG_URL") == 2
    assert "TEST_PG_URL" in JOBS["manual"]

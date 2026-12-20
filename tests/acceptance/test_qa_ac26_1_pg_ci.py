"""KAN-55 PR 1 인수 테스트 (QA): `AC26-1` PostgreSQL CI.

AC26-1 (docs/planning/01-requirements.md S26): Given CI, When PR을 올리면, Then 저장소·마이그레이션·
동시성 테스트가 SQLite와 함께 PostgreSQL(운영과 같은 주 버전)에서도 돌고 통과해야 merge할 수 있다.

기대값은 KAN-55 spec 5.1(5.1.1 CI 잡, 5.1.2 표시, 5.1.3 fixture, 5.1.4 대상 파일), 10장, 12장,
14장(여러 파드), 17장 W-9·W-10, 18장 SQ-1(주 버전 기본 16)에서 가져온다.
쓰는 것: `.github/workflows/ci.yml`·`pyproject.toml` 글자, pytest 모으기 결과(공개 노드 id),
하네스 fixture(`db`, `pg_url`, `pg_admin`, CLAUDE.md "PostgreSQL에서도"), 공개 HTTP API.
애플리케이션 코드와 Dev의 단위 테스트는 읽지 않았다.

`pg` 표시 테스트는 CI `pg` 잡(로컬은 `TEST_PG_URL`이 있을 때)에서, 나머지는 `test` 잡에서 돈다.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm
from app.config import Settings
from app.main import create_app
from tests.acceptance.helpers import add_todo_via_chat, create_conversation, history, send, todos
from tests.conftest import DEFAULT_NOW, headers

ROOT = Path(__file__).resolve().parents[2]
CI_YML = ROOT / ".github" / "workflows" / "ci.yml"
PYPROJECT = ROOT / "pyproject.toml"

# spec 5.1.4 표: PostgreSQL에서도 도는 파일 (저장소 단위 3, 동시성 인수 4)
DB_PARAM_FILES = (
    "tests/unit/test_todo_repository.py",
    "tests/unit/test_reminder_repository.py",
    "tests/unit/test_send_lease_repository.py",
    "tests/acceptance/test_h_harness_concurrency.py",
    "tests/acceptance/test_h_lease_ownership.py",
    "tests/acceptance/test_ac16_concurrency.py",
    "tests/acceptance/test_ac21_concurrency.py",
)
# spec 5.1.4 표: 모두 `pg`인 PostgreSQL 마이그레이션 파일
PG_ONLY_FILE = "tests/unit/test_migrations_pg.py"
REACHABILITY_TEST = "test_ac26_1_pg_url_is_reachable"
# SQ-1 기본값: 운영 주 버전 16 (사람 확인 전까지)
EXPECTED_PG_MAJOR = 16


# ---------------------------------------------------------------- 도우미


def job_block(name: str) -> str:
    """ci.yml `jobs:` 아래 두 칸 들여쓴 잡 하나의 글자(다음 잡 앞까지). PyYAML 없이."""
    lines = CI_YML.read_text(encoding="utf-8").splitlines()
    start = None
    for i, line in enumerate(lines):
        if line == f"  {name}:":
            start = i
            break
    assert start is not None, f"ci.yml에 잡 {name}이 없다"
    out = [lines[start]]
    for line in lines[start + 1 :]:
        if re.match(r"^  [A-Za-z0-9_-]+:", line) or re.match(r"^\S", line):
            break
        out.append(line)
    return "\n".join(out)


def run_lines(block: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^\s*- run:\s*(.+)$", block, re.M)]


def clean_env(**extra: str) -> dict[str, str]:
    """하위 pytest에 CI 잡의 allure 설정·커버리지·PostgreSQL URL을 넘기지 않는다."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"PYTEST_ADDOPTS", "TEST_PG_URL"} and not k.startswith("COV_CORE")
    }
    env.update(extra)
    return env


def collect(*args: str) -> set[str]:
    """`pytest --collect-only -q`로 모은 노드 id."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
        cwd=ROOT,
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    return {line.strip() for line in proc.stdout.splitlines() if "::" in line}


def swap_param(nodeid: str, old: str, new: str) -> str | None:
    """`name[a-pg-b]`의 매개변수 토큰 `old`를 `new`로. 없으면 None."""
    m = re.match(r"^(.*)\[(.*)\]$", nodeid)
    if not m:
        return None
    parts = m.group(2).split("-")
    if old not in parts:
        return None
    return f"{m.group(1)}[{'-'.join(new if p == old else p for p in parts)}]"


@pytest.fixture(scope="module")
def collected() -> dict[str, set[str]]:
    return {"default": collect(), "pg": collect("-m", "pg")}


# ---------------------------------------------------------------- CI 글자 (test 잡에서 돈다)


def test_ac26_1_ci_has_pg_job_with_postgres_service_of_production_major() -> None:
    """5.1.1: 새 잡 `pg`, 서비스 컨테이너 `postgres:16`(SQ-1), 준비 검사, 관리 URL은 env로."""
    pg = job_block("pg")
    images = re.findall(r"^\s*image:\s*(\S+)\s*$", pg, re.M)
    assert images == [f"postgres:{EXPECTED_PG_MAJOR}"], images
    assert "pg_isready" in pg
    url = re.search(r"^\s*TEST_PG_URL:\s*(\S+)\s*$", pg, re.M)
    assert url, "pg 잡 env에 TEST_PG_URL이 없다"
    parsed = make_url(url.group(1))
    assert parsed.get_backend_name() == "postgresql"
    assert parsed.get_driver_name() == "psycopg"
    assert (parsed.host, parsed.port) == ("localhost", 5432)
    assert re.search(r'^\s*ports:\s*\[\s*"5432:5432"\s*\]', pg, re.M)


def test_ac26_1_pg_job_runs_pg_marked_tests_and_reports_skips() -> None:
    """5.1.1·5.1.4: 같은 단계(uv sync --locked)로 `uv run pytest -m pg -rs`.
    실패를 숨기지 않는다."""
    pg = job_block("pg")
    runs = run_lines(pg)
    assert "uv sync --locked" in runs, runs
    pytest_runs = [r for r in runs if r.startswith("uv run pytest")]
    assert len(pytest_runs) == 1, runs
    cmd = pytest_runs[0]
    assert re.search(r"(^|\s)-m pg(\s|$)", cmd), cmd
    assert re.search(r"(^|\s)-rs(\s|$)", cmd), cmd
    # merge를 막으려면 실패가 잡 실패여야 한다(AC26-1 "통과해야 merge")
    assert "||" not in cmd and "continue-on-error" not in pg
    # 기대 바뀜(I-28): 수동 실행 때만 건너뛰는 조건 하나는 허용 (KAN-61 spec 3.1).
    # PR·push에선 늘 돈다
    conds = re.findall(r"^    if:\s*(.+)$", pg, re.M)
    assert conds in ([], ["github.event_name != 'workflow_dispatch'"]), conds


def test_ac26_1_pg_job_keeps_allure_results_14_days_and_report_waits_for_it() -> None:
    """5.1.1: 결과 `allure-results-pg` 14일 보관(if: always()), `allure-report`의 needs에 `pg`."""
    pg = job_block("pg")
    assert re.search(r"^\s*PYTEST_ADDOPTS:.*--alluredir=allure-results", pg, re.M)
    assert re.search(r"^\s*name:\s*allure-results-pg\s*$", pg, re.M)
    assert re.search(r"^\s*retention-days:\s*14\s*$", pg, re.M)
    assert re.search(r"^\s*if:\s*always\(\)\s*$", pg, re.M)
    needs = re.search(r"^\s*needs:\s*\[([^\]]*)\]", job_block("allure-report"), re.M)
    assert needs, "allure-report에 needs가 없다"
    assert {n.strip() for n in needs.group(1).split(",")} == {"test", "ui", "pg"}


def test_ac26_1_test_job_still_runs_sqlite_without_pg_marked_tests() -> None:
    """5.1.1: `test` 잡 실행 줄은 `not pg`가 붙은 채 SQLite로(커버리지 기준 그대로)."""
    # 기대 바뀜(I-28): 실행은 test-part 샤드, 기준 85는 coverage 작업이 합친 뒤 본다
    # (KAN-61 spec 3.2)
    runs = run_lines(job_block("test-part"))
    main = [r for r in runs if r.startswith("uv run pytest") and "--cov" in r]
    assert main == [
        'uv run pytest -m "not ui and not perf and not pg" --cov --cov-report= $(cat shard.txt)'
    ]
    assert "uv run coverage report --fail-under=85" in run_lines(job_block("coverage"))
    assert "TEST_PG_URL" not in job_block("test-part")


def test_ac26_1_pg_marker_is_registered_and_excluded_by_default() -> None:
    """5.1.2: `markers`에 `pg`, `addopts`에 `not pg`(로컬 기본은 SQLite만, DS-6)."""
    cfg = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
    assert any(m.split(":", 1)[0].strip() == "pg" for m in cfg["markers"]), cfg["markers"]
    expr = re.fullmatch(r"-m '(.*)'", cfg["addopts"].strip())
    assert expr, cfg["addopts"]
    terms = {t.strip() for t in expr.group(1).split(" and ")}
    assert {"not ui", "not perf", "not live", "not pg"} <= terms, terms


# ---------------------------------------------------------------- 모으기 (test 잡에서 돈다)


def test_ac26_1_default_run_collects_no_pg_tests(collected) -> None:
    """5.1.2: 기본 실행에는 `pg` 표시 테스트가 하나도 없다. `-m pg`가 addopts를 덮는다."""
    assert collected["pg"], "-m pg로 모은 테스트가 없다"
    assert not (collected["pg"] & collected["default"])
    assert not [n for n in collected["default"] if swap_param(n, "pg", "pg")]


def test_ac26_1_storage_and_concurrency_tests_run_on_both_databases(collected) -> None:
    """5.1.4: 저장소 단위 3개·동시성 인수 4개 파일의 테스트가 `[sqlite]`·`[pg]` 둘로 돈다."""
    for path in DB_PARAM_FILES:
        pg_ids = {n for n in collected["pg"] if n.startswith(path + "::")}
        sqlite_ids = {
            n
            for n in collected["default"]
            if n.startswith(path + "::") and swap_param(n, "sqlite", "pg")
        }
        assert pg_ids, f"{path}: PostgreSQL에서 도는 테스트가 없다"
        assert sqlite_ids, f"{path}: [sqlite] 테스트가 없다"
        twins_of_sqlite = {swap_param(n, "sqlite", "pg") for n in sqlite_ids}
        # [sqlite]마다 같은 테스트의 [pg]가 있다
        assert twins_of_sqlite <= pg_ids, sorted(twins_of_sqlite - pg_ids)[:5]
        # [pg]마다 같은 테스트의 [sqlite]가 있거나, PostgreSQL에서만 도는 두 세션 판이다
        unmatched = [n for n in pg_ids if swap_param(n, "pg", "sqlite") not in collected["default"]]
        assert all(swap_param(n, "pg", "sqlite") is None for n in unmatched), unmatched


def test_ac26_1_migration_tests_run_only_on_pg_and_include_reachability(collected) -> None:
    """5.1.4: `test_migrations_pg.py`는 모두 `pg`이고 도달 검사
    `test_ac26_1_pg_url_is_reachable`을 포함한다."""
    mig = {n for n in collected["pg"] if n.startswith(PG_ONLY_FILE + "::")}
    names = {n.split("::")[-1].split("[")[0] for n in mig}
    assert REACHABILITY_TEST in names, names
    assert all(n.startswith("test_ac26_1_") for n in names), names
    assert len(names) >= 4, names  # 메타데이터 비교, 왕복, 두 번 실행, 동시 실행 + 도달
    assert not [n for n in collected["default"] if n.startswith(PG_ONLY_FILE + "::")]
    # 기존 SQLite 마이그레이션 테스트는 그대로 기본 실행에 남는다
    assert [n for n in collected["default"] if n.startswith("tests/unit/test_migrations.py::")]


def test_ac26_1_without_test_pg_url_pg_tests_skip_but_reachability_fails() -> None:
    """5.1.2·5.1.4·W-10: `TEST_PG_URL` 없이 `-m pg`면 건너뛰되,
    도달 검사만은 실패해 CI 오타를 막는다."""
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-m",
            "pg",
            "-rfs",
            "-q",
            "-p",
            "no:cacheprovider",
            PG_ONLY_FILE,
            "tests/unit/test_todo_repository.py",
        ],
        cwd=ROOT,
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=300,
    )
    out = proc.stdout
    assert proc.returncode == 1, out[-3000:]
    summary = out.strip().splitlines()[-1]
    assert re.search(r"\b1 failed\b", summary), summary
    assert "passed" not in summary, summary
    assert re.search(r"\b\d+ skipped\b", summary), summary
    assert re.search(rf"FAILED .*{REACHABILITY_TEST}", out), out[-3000:]
    assert "TEST_PG_URL 없음" in out


# ---------------------------------------------------------------- PostgreSQL (pg 잡에서 돈다)


@pytest.mark.pg
def test_ac26_1_pg_server_major_matches_ci_image(pg_admin: Engine) -> None:
    """AC26-1 "운영과 같은 주 버전": pg 테스트가 붙는 서버의 주 버전이
    CI 이미지와 같다(SQ-1 기본 16)."""
    with pg_admin.connect() as conn:
        num = int(conn.execute(text("SHOW server_version_num")).scalar_one())
    assert num // 10000 == EXPECTED_PG_MAJOR, num


_seen_databases: list[str] = []


@pytest.mark.pg
@pytest.mark.parametrize("round_", [1, 2])
def test_ac26_1_each_pg_test_gets_its_own_fresh_database(
    round_: int, pg_url: str, pg_admin: Engine
) -> None:
    """5.1.3·W-9·12장: 테스트마다 새 데이터베이스 `t_<hex 12>`(사용자 정보 없음), 끝나면 지운다."""
    name = make_url(pg_url).database
    assert re.fullmatch(r"t_[0-9a-f]{12}", name or ""), name
    assert make_url(pg_url).get_backend_name() == "postgresql"
    engine = create_engine(pg_url)
    try:
        with engine.connect() as conn:
            tables = conn.execute(
                text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
            ).scalar_one()
        assert tables == 0, "새 데이터베이스가 비어 있지 않다"
    finally:
        engine.dispose()
    if round_ == 2:
        assert _seen_databases and _seen_databases[-1] != name
        with pg_admin.connect() as conn:
            left = conn.execute(
                text("SELECT count(*) FROM pg_database WHERE datname = :d"),
                {"d": _seen_databases[-1]},
            ).scalar_one()
        assert left == 0, "앞 테스트의 데이터베이스가 남아 있다"
    _seen_databases.append(name)


@pytest.fixture
def settings(db: str) -> Settings:
    # CLAUDE.md "PostgreSQL에서도 (KAN-55)": settings를 db로 덮으면 [sqlite]·[pg] 둘로 돈다
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def test_ac26_1_app_runs_on_each_database_through_public_api(client, fake_llm, db: str) -> None:
    """5.1.3: `db` fixture로 만든 앱이 SQLite·PostgreSQL 어느 쪽에서도 공개 API로 쓰고 읽고,
    쓴 것이 실제로 그 데이터베이스에 있다(I-28 "준비만 바뀜")."""
    conv = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv, "보고서")
    assert send(client, conv, "고마워").status_code == 201
    assert [t["title"] for t in todos(client)] == ["보고서"]
    assert len(history(client, conv)) >= 4
    patched = client.patch(
        f"/v1/todos/{todo['id']}", json={"title": "보고서 v2"}, headers=headers()
    )
    assert patched.status_code == 200, patched.text

    backend = make_url(db).get_backend_name()
    assert backend == ("postgresql" if db.startswith("postgresql") else "sqlite")
    engine = create_engine(db)
    try:
        with engine.connect() as conn:
            titles = (
                conn.execute(text("SELECT title FROM todos WHERE user_id = 'alice'"))
                .scalars()
                .all()
            )
    finally:
        engine.dispose()
    assert titles == ["보고서 v2"]


@pytest.mark.pg
def test_ac26_1_two_pods_starting_at_once_on_one_pg_database_both_serve(pg_url: str) -> None:
    """14장 "여러 파드"·5.1.4: 같은 빈 PostgreSQL에 앱 둘이 동시에 시작해도(시작 때 마이그레이션)
    둘 다 예외 없이 뜨고, 스키마는 한 번만 적용되어 둘 다 같은 데이터를 본다."""
    barrier = threading.Barrier(2)
    results: dict[int, object] = {}
    apps: list = []

    def start(i: int) -> None:
        try:
            barrier.wait(10)
            application = create_app(
                settings=Settings(_env_file=None, database_url=pg_url, llm_provider="fake"),
                llm=FakeLlm(monotonic=VirtualMonotonic()),
                clock=FixedClock(DEFAULT_NOW),
                monotonic=VirtualMonotonic(),
            )
            apps.append(application)
            with TestClient(application, raise_server_exceptions=False) as c:
                results[i] = c.get("/health").status_code
        except Exception as exc:  # noqa: BLE001 - 스레드 예외를 결과로 모은다
            results[i] = exc

    threads = [threading.Thread(target=start, args=(i,)) for i in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    try:
        assert results == {1: 200, 2: 200}, results
        with TestClient(apps[0]) as c1, TestClient(apps[1]) as c2:
            conv = create_conversation(c1)
            assert send(c1, conv, "안녕").status_code == 201
            assert [m["content"] for m in history(c2, conv)][0] == "안녕"
        engine = create_engine(pg_url)
        try:
            with engine.connect() as conn:
                versions = conn.execute(text("SELECT count(*) FROM alembic_version")).scalar_one()
        finally:
            engine.dispose()
        assert versions == 1
    finally:
        for application in apps:
            application.state.container.engine.dispose()

# KAN-55 QA 보고서 (스프린트 6, 품질 트랙: S26 품질 보강)

기준: spec `docs/specs/KAN-55/spec.md`(G2 위임 검토 반영본, `docs/specs/sprint6-g2-review.md` G-4·G-6), 기획서 S26 `AC26-1`부터 `AC26-9`까지, 계획서 DS-6. KAN-55의 Dev PR(1, 2, 3, 4a, 4b, 그리고 KAN-54 소유 PR 11의 6장 부분)을 PR마다 절로 더한다.

## PR 1 KAN-55 PR #56 (PostgreSQL CI 잡, `pg` 표시, `db` fixture)

대상 브랜치 `agent/dev-KAN-55-1`, Dev 마지막 커밋 `bc4e9b7`. spec 16장 표에서 PR 1이 가진 AC는 **`AC26-1` 하나**다(11장 매핑: `test_ci_pg.py`, `test_migrations_pg.py`, 도달 검사, 5.1.4 파일들의 `[pg]`). `AC26-2`부터 `AC26-9`까지는 PR 2·3·4a·4b·11이 가진다(3장).

QA는 애플리케이션 코드(`app/**`)와 Dev의 단위 테스트(`tests/unit/test_ci_pg.py`, `test_migrations_pg.py`, `test_pg_helpers.py`, 저장소 단위 테스트)를 읽지 않았다. 앱 코드 변경이 0줄인 PR이지만 테스트만 바꾸는 PR(I-36)이 아니라 하네스·CI를 더하는 PR이라 변이 검사 대상이 아니다. 대신 QA 테스트가 CI 설정 변화를 잡는지 `ci.yml`·`pyproject.toml`을 잠시 바꿔 확인했다(4장, 커밋하지 않음). 쓴 것: spec, 기획서, PR 본문 "QA에 넘길 것", `CLAUDE.md` "가짜 어댑터 사용법"의 "PostgreSQL에서도 (KAN-55)" 행, 하네스 `tests/conftest.py`·`tests/pg.py`(fixture), `tests/acceptance/helpers.py`, `.github/workflows/ci.yml`·`pyproject.toml` 글자, pytest 모으기 결과(노드 id).

### 1. 결론

**`AC26-1` 통과(QA 인수 테스트 15개: SQLite 잡 10, `pg` 잡 5). 코드 결함 0, spec 질문 0, 하네스 요청 0.** QA 커밋 `e5a5a87`의 CI는 `test`·`pg`·`ui`·`allure-report`·`build` 모두 통과(7장). "통과해야 merge할 수 있다"의 저장소 필수 검사 설정은 사람 확인 사항(SQ-5)으로 남는다(5장).

### 2. AC별 결과

테스트 파일: `tests/acceptance/test_qa_ac26_1_pg_ci.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC26-1` (PostgreSQL 잡) | `test_ac26_1_ci_has_pg_job_with_postgres_service_of_production_major` | 통과 | 5.1.1: 잡 `pg`, 서비스 이미지 정확히 `postgres:16`(SQ-1 기본값), `pg_isready` 준비 검사, `5432:5432`, `TEST_PG_URL`은 `postgresql+psycopg://…@localhost:5432/…`. 잡 블록 안에서만 본다(PyYAML 없음) |
| `AC26-1` (실패가 잡 실패) | `test_ac26_1_pg_job_runs_pg_marked_tests_and_reports_skips` | 통과 | `uv sync --locked` 뒤 pytest 실행 줄 하나 `uv run pytest -m pg -rs`. `\|\|`, `continue-on-error`, 잡 단위 `if:` 없음(실패를 숨기거나 잡을 건너뛸 길이 없음, "통과해야 merge") |
| `AC26-1` (리포트) | `test_ac26_1_pg_job_keeps_allure_results_14_days_and_report_waits_for_it` | 통과 | `--alluredir=allure-results`, 결과 `allure-results-pg`·14일·`if: always()`, `allure-report`의 `needs`가 정확히 `{test, ui, pg}` |
| `AC26-1` (SQLite와 함께) | `test_ac26_1_test_job_still_runs_sqlite_without_pg_marked_tests` | 통과 | `test` 잡 실행 줄이 정확히 `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`, `test` 잡에 `TEST_PG_URL` 없음 |
| `AC26-1` (표시) | `test_ac26_1_pg_marker_is_registered_and_excluded_by_default` | 통과 | 5.1.2: `markers`에 `pg`, `addopts` 식이 `not ui`·`not perf`·`not live`·`not pg`를 모두 가짐(`tomllib`로 읽음) |
| `AC26-1` (기본 실행) | `test_ac26_1_default_run_collects_no_pg_tests` | 통과 | 하위 pytest로 모음: 기본 실행에 `pg` 표시 테스트·`[pg]` 매개변수 0개, `-m pg`가 addopts를 덮어 따로 모임(DS-6) |
| `AC26-1` (저장소·동시성 둘로) | `test_ac26_1_storage_and_concurrency_tests_run_on_both_databases` | 통과 | 5.1.4의 7개 파일(저장소 단위 3, 동시성 인수 4) 모두: `[sqlite]` 테스트마다 같은 테스트의 `[pg]`가 `-m pg`에 있음. `[pg]` 중 짝이 없는 것은 매개변수 없는 PostgreSQL 전용 테스트뿐(두 세션 스레드 판) |
| `AC26-1` (마이그레이션) | `test_ac26_1_migration_tests_run_only_on_pg_and_include_reachability` | 통과 | `test_migrations_pg.py`는 모두 `pg`이고 모두 `test_ac26_1_` 이름, 4개 이상, 도달 검사 `test_ac26_1_pg_url_is_reachable` 포함. 기존 `test_migrations.py`는 기본 실행에 그대로 |
| `AC26-1` (건너뜀 막기) | `test_ac26_1_without_test_pg_url_pg_tests_skip_but_reachability_fails` | 통과 | 5.1.2·5.1.4·W-10: `TEST_PG_URL` 없이 `-m pg -rfs`(마이그레이션·할 일 저장소 파일)면 종료 1, 요약 `1 failed, 20 skipped`, 실패는 도달 검사, 건너뜀 사유 "TEST_PG_URL 없음", `passed` 없음 |
| `AC26-1` (주 버전, `pg`) | `test_ac26_1_pg_server_major_matches_ci_image` | 통과 | `pg` 테스트가 붙는 서버의 `server_version_num` 주 버전 = 16 = CI 이미지(로컬 16.15, CI `postgres:16`) |
| `AC26-1` (격리, `pg`) | `test_ac26_1_each_pg_test_gets_its_own_fresh_database[1]`, `[2]` | 통과 | 5.1.3·W-9·12장: `pg_url`이 테스트마다 새 데이터베이스 `t_<hex 12>`(사용자 정보 없음), 처음엔 public 테이블 0개, 앞 테스트의 데이터베이스는 끝난 뒤 지워짐, 이름이 다름 |
| `AC26-1` (하네스로 앱, 둘로) | `test_ac26_1_app_runs_on_each_database_through_public_api[sqlite]`, `[pg]` | 통과 | CLAUDE.md 표대로 `settings`를 `db`로 덮은 앱: 대화 만들기, 대화로 할 일 추가, 메시지, `PATCH /v1/todos/{id}`, 목록·대화 기록 읽기가 둘 다 됨. 쓴 할 일이 실제로 그 DB(`postgresql`/`sqlite`)의 `todos`에 있음 |
| `AC26-1` (여러 파드, `pg`) | `test_ac26_1_two_pods_starting_at_once_on_one_pg_database_both_serve` | 통과 | 14장 "여러 파드": 빈 PostgreSQL 하나에 앱 둘을 `Barrier`로 동시에 시작(시작 때 마이그레이션) → 둘 다 예외 없이 `/health` 200, 한쪽에서 쓴 메시지를 다른 쪽이 읽음, `alembic_version` 한 줄 |
| `AC26-1` (Dev 테스트) | 5.1.4 파일들의 `[pg]`, `test_migrations_pg.py`, `test_ci_pg.py`, `test_pg_helpers.py` | 통과 | 전체 실행에서 통과(6장). 로컬 `-m pg` 82 passed(Dev 77 + QA 5), 건너뜀 0 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC26-2`·`AC26-3` 분석 높음 2건 재현, 승인 결정 다시 하기 | KAN-55 PR 2 |
| `AC26-4` 51개 한도 경합, `AC26-5` 폴링 로그, `AC26-6` 조회 좁히기·인덱스 | KAN-55 PR 3 |
| `AC26-7`·`AC26-8` 화면 후속(R-7, 본 알림 정리) | KAN-54 PR 11(11b) |
| `AC26-9` 평가 세트 | KAN-55 PR 4a·4b |

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음(이 PR의 `app/` 변경 0줄. 기존 테스트 중 PostgreSQL에서 실패한 것 없음).
- spec 질문: 없음. PR 본문 "다르게 한 점" 검토:
  1. `pyproject.toml`을 작업 순서 ①로 당김: 결과(표시·addopts)는 5.1.2와 같다. 순서만 다름. 리드 ①로 기록돼 있음.
  2. 저장소 경합 2개를 SQLite 전용으로 나누지 않음: spec 5.1.3의 조건은 "한 스레드에서 두 세션을 번갈아 쓰는" 테스트일 때다. Dev 설명대로 한 세션 재현이면 조건에 들지 않고, QA 모으기 검사에서 그 파일들의 `[pg]`가 모두 PostgreSQL에서 통과했으며 두 세션 스레드 판 `pg` 테스트가 따로 있다(짝 없는 `[pg]` 없음, 매개변수 없는 `pg` 전용 테스트). spec 뜻과 맞는다. 리드 ①로 기록돼 있음.
  3. `test_pg_helpers.py` 추가, 4. `pg` 잡 `PYTEST_ADDOPTS`에 Jira 링크 패턴: 테스트·CI만, AC와 어긋나지 않음.
- 하네스 요청: 없음. CLAUDE.md "PostgreSQL에서도 (KAN-55)" 행만으로 `settings(db)`, `pg_url`, `pg_admin`을 쓸 수 있었다. 막힌 곳 메모: 로컬 PostgreSQL이 꺼져 있어 `pg_ctlcluster 16 main start`로 켜고 `postgres` 사용자 암호를 `postgres`로 맞춘 뒤 `TEST_PG_URL`로 돌렸다(15장 명령은 docker 기준).
- QA 테스트가 CI 설정 변화를 잡는지 확인(커밋하지 않음): `ci.yml` 이미지를 `postgres:15`로, `allure-report` needs에서 `pg`를 빼고, `-rs`를 지우고, addopts에서 `not pg`를 빼면 QA 테스트 6개가 실패한다. 되돌린 뒤 모두 통과.

### 5. 남은 위험

- **"통과해야 merge할 수 있다"의 강제**는 G3 규칙("모든 CI 잡 통과")과 저장소 필수 검사 설정에 달렸다. 필수 검사에 `pg`를 넣는 것은 사람 설정이고(SQ-5, G2 검토 G-21 권고), QA 세션 권한으로는 브랜치 보호 설정을 읽지 못했다(403). QA는 `pg` 잡이 실패를 숨기지 않고 `allure-report`가 기다린다는 것까지 확인했다.
- **운영 주 버전**: CI·QA 테스트는 16을 기준으로 한다(SQ-1 기본값). 운영 RDS 주 버전은 사람 확인 전이다. 다르면 `ci.yml` 이미지 한 줄과 QA 테스트의 `EXPECTED_PG_MAJOR`를 같이 바꾼다.
- 두 파드 동시 시작 테스트는 `Barrier`로 시작을 맞출 뿐 마이그레이션 잠금 경합이 매번 실제로 생긴다고 보장하지 않는다. 잠금 자체의 확인은 Dev `test_ac26_1_concurrent_run_migrations`(PR 본문: 권고 잠금 줄을 빼면 실패함을 확인)에 기댄다.
- `docs/HANDOFF.md` 테스트 명령 줄에 `not pg`가 없음(Dev 기록할 것, 리드 ①). 기본 실행은 addopts로 `pg`를 빼므로 동작 문제는 아니다.

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_qa_ac26_1_pg_ci.py              # 10 passed, 5 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs -q tests/acceptance/test_qa_ac26_1_pg_ci.py  # 5 passed
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85   # 1804 passed, 3 skipped (live), 490 deselected, 커버리지 99.43% (Dev 1794 + QA 10)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs                                              # 82 passed, 건너뜀 0 (Dev 77 + QA 5), 로컬 PostgreSQL 16.15
uv run pytest                                                          # 1804 passed, 493 deselected
uv run ruff check . && uv run ruff format --check .                    # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/56 |
| CI (QA 커밋 `e5a5a87`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49549699997 : `test` success(1804 passed, 3 skipped live, 커버리지 99.43%, perf 1 passed), `pg` success(82 passed, 건너뜀 0), `ui` success(407 passed), `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49549700037 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC26` → KAN-55 링크(`tests/allure_support.py`). `pg` 잡 결과는 `allure-results-pg`로 합쳐짐 |

### 8. 운영 환경 점검 (spec 14장)

| 항목 | 이 PR에서 | 비고 |
| --- | --- | --- |
| DB (운영 RDS PostgreSQL, 주 버전) | `test_ac26_1_ci_has_pg_job_with_postgres_service_of_production_major`, `test_ac26_1_pg_server_major_matches_ci_image` | CI와 테스트 서버는 16. 운영 주 버전은 확인 못 함(사람 확인 SQ-1) |
| 트랜잭션 격리 (READ COMMITTED 경합) | 기존 동시성 인수 테스트 `[pg]`(5.1.4 파일들, 통과) | 이 spec의 새 경합(5.3.1 B·C, 순번 충돌)은 PR 2·3의 `pg` 테스트에서. 이 PR은 하네스만 |
| 한도 잠금 (권고 잠금) | 확인 못 함 | PR 3 범위 |
| 여러 파드 | `test_ac26_1_two_pods_starting_at_once_on_one_pg_database_both_serve` | 마이그레이션 잠금 자체는 Dev `test_ac26_1_concurrent_run_migrations` |
| 로그 (폴링 성공 DEBUG) | 확인 못 함 | PR 3 범위 |
| 접근 로그 경로 (`ROOT_PATH`) | 확인 못 함 | PR 3 범위 |
| 인덱스 만들기 | 확인 못 함 | PR 3 범위(0008) |
| 비용 (외부 호출 없음) | `pg` 잡은 서비스 컨테이너만 쓰고 키를 받지 않음(QA 테스트가 잡 env의 `TEST_PG_URL`·실행 줄을 봄). QA `pg` 테스트는 가짜 LLM만 씀 | 추가 비용 없음 |

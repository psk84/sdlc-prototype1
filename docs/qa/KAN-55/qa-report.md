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

## PR 2 KAN-55 PR #57 (분석 리포트 높음 2건 재현, 승인 결정 순번 충돌 한 번 다시)

대상 브랜치 `agent/dev-KAN-55-2`, Dev 마지막 커밋 `09e04f2`. QA가 push 전에 `origin/main`(KAN-53 PR 5 #54, KAN-56 9a #55)을 합쳤다(충돌 없음, `JIRA_KEYS`도 자동 병합: `AC23`·`AC26`·`AC27` 줄 모두 있음). spec 16장 표에서 PR 2가 가진 AC는 **`AC26-2`·`AC26-3`**이다(11장 매핑, 5.2.1·5.2.2·5.2.3, 8.2 경합 표의 1~4행). `AC26-1`은 PR 1(위 절), `AC26-4`~`AC26-6`은 PR 3, `AC26-7`·`AC26-8`은 PR 11, `AC26-9`는 PR 4a·4b다.

QA는 애플리케이션 코드(`app/**`)와 Dev의 테스트(`tests/acceptance/test_ac26_analysis_high.py`, `tests/unit/test_approval_service_retry.py`)를 읽지 않았다. 예외 둘: (1) 재현 확인으로 `app/application/approval_service.py`를 고치기 전 커밋 `f0f52bc`의 파일로 잠시 바꿔 QA 테스트를 돌리고 되돌렸다(파일 내용은 읽지 않음, 커밋하지 않음, 4장). (2) 하네스 설정 이름을 찾다 `app/config.py`에서 `grep`으로 설정 이름 세 줄(`llm_timeout_seconds`, `send_lease_seconds`)을 봤다. 기대값에는 쓰지 않았다(전송 표시 만료로 두 전송이 함께 통과하는 꼴은 AC "거의 동시에" 밖이라 테스트하지 않음, 5장). 쓴 것: spec, 기획서 S26, KAN-23 spec 4.2·4.4, KAN-36 spec 4.5·4.7·5.2, PR 본문 "QA에 넘길 것", CLAUDE.md "가짜 어댑터 사용법"(LLM에서 막아 두기 `Gate`, PostgreSQL에서도, 승인 요청 만들기, 알림 있는 할 일 직접 넣기, 알림 보내기, 활동 기록 읽기), `tests/conftest.py`·`tests/pg.py`, `tests/acceptance/helpers.py`·`approval_helpers.py`.

### 1. 결론

**`AC26-2`·`AC26-3` 통과(QA 인수 테스트 16개: SQLite 잡 5, `pg` 잡 11). 코드 결함 0, spec 질문 0, 하네스 요청 0.** QA 테스트는 고치기 전 승인 결정 코드에서 승인 결정 `held_seq` 2개가 실패(500)하고 고친 코드에서 통과한다(Q-44 재현을 QA 쪽에서도 확인). QA 커밋 `5e87603`의 CI는 `test`·`pg`(건너뜀 0)·`ui`·`allure-report`·`build` 모두 통과(7장).

### 2. AC별 결과

테스트 파일: `tests/acceptance/test_qa_ac26_2_3_analysis_high.py`. `[sqlite|pg]`는 `db` fixture 둘, `[pg]`만 있는 것은 `pg` 표시와 `db` 간접 매개변수 `pg` 하나.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC26-2` | `test_ac26_2_other_user_patch_and_send_not_blocked_while_llm_waits[sqlite\|pg]` | 통과 | 5.2.1: alice가 `Gate`로 LLM에서 기다리는 동안 bob `PATCH /v1/todos/{id}` 200, `POST .../messages` 201, 각각 2초 안. 문을 연 뒤 alice 201. bob의 제목 변경·메시지와 alice의 답이 모두 저장됨. 로그에 `database is locked`·`INTERNAL_ERROR` 없음 |
| `AC26-2` | `test_ac26_2_other_user_not_blocked_while_llm_waits_after_a_tool_round[sqlite\|pg]` | 통과 | KAN-23 4.3: alice의 `add_todo`가 이미 실행된 뒤 두 번째 LLM 호출에서 기다려도 쓰기 트랜잭션을 쥐지 않음. bob의 `PATCH`와 도구(`add_todo`) 메시지가 2초 안에 200·201, 둘 다 저장. alice의 할 일은 적용 단계에서 저장 |
| `AC26-3` | `test_ac26_3_last_slot_second_send_while_first_waits[sqlite\|pg-same\|other]` (4개) | 통과 | 5.2.2 표 1·2행: 오늘 사용자 메시지 99개를 저장소에 넣고(별도 대화, ORM과 같은 시각 형식), 첫 전송이 LLM에서 기다리는 동안 두 번째(같은 대화·다른 대화) `409 SEND_IN_PROGRESS`, 첫 `201`, 세 번째 `429 DAILY_LIMIT_EXCEEDED`. 사용자 메시지 정확히 100개, 넘친 쪽은 아무것도 저장 안 함 |
| `AC26-3` | `test_ac26_3_barrier_rounds_never_exceed_daily_limit[sqlite\|pg]` | 통과 | 5.2.2 표 3행: 남은 1개인 사용자로 `Barrier(2)` 두 전송, 20회(회마다 새 사용자, 짝수 회 같은 대화·홀수 회 다른 대화). 회마다 `201` 정확히 하나, 다른 쪽은 409 `SEND_IN_PROGRESS` 또는 429 `DAILY_LIMIT_EXCEEDED`, 500 없음, 사용자마다 100개 |
| `AC26-3` (`pg`) | `test_ac26_3_send_apply_retries_when_seq_held_before_send[pg]` | 통과 | 5.2.2 표 4행: `hold_message_insert`로 다음 순번을 잡은 채 전송 → `wait_for_lock_wait` → 커밋. `201`, 대화 순번 1..n 연속·겹침 없음, `apply retry reason=seq_conflict` 한 줄, 사용자 메시지 1개 |
| `AC26-3` (`pg`) | `test_ac26_3_send_apply_retries_when_notice_lands_during_llm_wait[pg]` | 통과 | 14장 READ COMMITTED 꼴(리마인더 알림이 LLM 대기 중 들어옴): LLM 대기 중에 순번 3을 잡고 문을 연 뒤 커밋. `201`, 순번 연속, 알림 → 사용자 → 비서 순, 다시 하기 한 줄 |
| `AC26-3` (`pg`, 5.2.3) | `test_ac26_3_decision_retries_when_seq_held[ONCE-pg\|DENY-pg]` | 통과 | 승인 요청 → 다음 순번을 잡음 → 다른 스레드에서 결정 → 커밋. 결정 `200`, 상태 `ALLOWED`/`DENIED`(응답·`approval_requests` 둘 다), 알림 문구 KAN-36 4.7, 알림 순번 = 잡은 순번 + 1, 대화 순번 연속, 같은 알림 하나. 활동 기록: 허용은 `APPROVED`·`seq 1`·`APPLIED` 하나(+1), 거부는 0(KAN-36 4.5). 허용은 할 일이 지워지고 거부는 남음. 다시 하기 줄 하나, 수준 INFO(12장). 결정 뒤 바로 보내기 201(전송 표시 풀림) |
| `AC26-3` (`pg`, 대조) | `test_ac26_3_decision_without_conflict_takes_the_freed_seq_and_does_not_retry[pg]` | 통과 | 잡은 쪽이 되돌리면 결정은 기다렸다가 그 순번을 쓰고 다시 하지 않음(다시 하기 줄 0), 활동 기록 하나 |
| `AC26-3` (`pg`, 실제 꼴) | `test_ac26_3_decisions_racing_reminder_notices_never_500[pg]` | 통과 | spec 5.2 표 "(같은 뿌리)": 같은 대화에서 승인 결정과 리마인더 확인 작업(`run_due`, 전송 표시 안 잡음)을 장벽에 맞춰 10회. 결정은 늘 200, 확인 작업 예외 없음, 순번 연속, 결정 알림 회마다 하나. 겹침이 매번 생긴다고 보장하지 않는 부하 시험이다(5장) |
| `AC26-2`·`AC26-3` (Dev 테스트) | `test_ac26_analysis_high.py` 11개, `test_approval_service_retry.py` 6개 | 통과 | 전체 실행에서 통과(6장). 매핑(11장)대로 이름이 `test_ac26_2_`·`test_ac26_3_`로 시작 |

### 3. 재현 확인 (Q-44)

| 코드 | QA `-m pg` 결과 |
| --- | --- |
| 고치기 전 `approval_service.py`(`f0f52bc` 파일로 잠시 바꿈) | 9 passed, **2 failed**: `test_ac26_3_decision_retries_when_seq_held[ONCE-pg]`, `[DENY-pg]`(결정 500). 전송 쪽·`AC26-2`·대조·부하 시험은 통과 |
| 이 PR(`09e04f2` + main 합침) | 11 passed |

PR 본문 "재현 결과" 표(전송 쪽은 이미 막힘, 승인 결정만 500)와 같다. 바꾼 파일은 되돌렸고 커밋하지 않았다. 부하 시험은 고치기 전 코드에서도 이번 실행에서는 통과했다(겹침이 우연에 달림). 결함을 잡는 것은 `hold_message_insert`로 겹침을 만드는 테스트다.

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. PR 본문 "다르게 한 점" 검토:
  1. 작업 순서 ① 커밋의 `xfail(strict=True)` 2개: ②에서 지워졌다. 지금 브랜치에 `xfail`·`skip` 없음(QA `-m pg -rs` 건너뜀 0).
  2. "활동 기록 하나(두 번 쓰지 않음)"을 허용 1·거부 0으로 읽음: KAN-36 spec 4.5(거부는 활동 기록을 쓰지 않음)와 맞다. QA 테스트도 같은 기대로 확인했다. spec 5.2.3 문장을 "허용은 하나, 거부는 없음"으로 맞출지는 리드 ①(Dev 기록과 같음).
  3. `seed_approval` 준비, 4. 단위 테스트 2개 추가: AC와 어긋나지 않음.
  5. 로그 수준(승인 INFO, 대화 전송 WARNING): spec 12장(승인 INFO)과 KAN-23 spec 4.4(대화 전송 `logger.warning`)에 각각 맞다. QA는 승인 쪽만 INFO를 확인했다.
- 하네스 요청: 없음. 막힌 곳 메모: (1) 하루 한도 준비(사용자 메시지 99개 직접 넣기)를 CLAUDE.md가 설명하지 않는다. `tests/pg.py`의 `messages` 칼럼으로 SQL을 쓰되 시각은 `DateTime` 형식으로 묶어야 SQLite에서 ORM과 같은 글자(`2026-12-12 03:00:00.000000`)로 저장된다(그냥 넘기면 `+00:00`이 붙은 다른 형식이 되고 DeprecationWarning). CLAUDE.md 표에 "오늘 사용자 메시지 넣기" 한 줄이 있으면 다음 QA가 덜 헤맨다(리드 ①, 막지 않음). (2) 순번을 읽는 공개 API가 없어(`MessageOut`에 `seq` 없음) `messages.seq`를 SQL로 읽었다.

### 5. 남은 위험

- **두 번 연달아 충돌하면 여전히 500**(spec 5.2.3 "운영에서 드묾"). 인수 테스트로 두 번째 충돌을 만들 하네스가 없어 Dev 단위 테스트(`SeqConflictError`가 올라가고 표시가 풀림)에 기댄다.
- **다시 하기 때 `_check_still_held`부터 다시 하는지**(그 사이 표시를 잃거나 요청이 결정된 경우)는 공개 인터페이스로 끼어들 틈이 없어 인수 테스트가 없다. 단위 범위.
- 부하 시험(`..._racing_reminder_notices_never_500`)은 겹침을 보장하지 않는다. 겹쳐도 리마인더 확인 작업의 다시 하기(KAN-47)와 이번 승인 다시 하기가 각각 한 번이라 회마다 충돌은 많아야 한 번이다.
- 전송 표시 만료(설정 기본값보다 긴 LLM 대기) 뒤 두 전송이 모두 준비를 통과하는 꼴은 AC "거의 동시에" 밖이고, 그때 늦은 쪽은 R-6(KAN-36 6.2)대로 503 `LLM_UNAVAILABLE`이 예상돼 AC의 "409나 429"와 다르다. 실제로는 LLM 마감이 표시 만료보다 짧아(설정 검사) 그 전에 503으로 끝난다. 테스트하지 않았다.
- 운영 주 버전(SQ-1)과 `pg` 필수 검사(SQ-5)는 PR 1 절 그대로 사람 확인 사항.

### 6. 실행 명령과 숫자

main 합친 뒤(`ec654a6` + QA 테스트) 로컬, PostgreSQL 16.15:

```bash
uv run pytest -q tests/acceptance/test_qa_ac26_2_3_analysis_high.py              # 5 passed, 11 deselected (세 번 돌려 같음)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs -q tests/acceptance/test_qa_ac26_2_3_analysis_high.py  # 11 passed (세 번 돌려 같음)
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85     # 2297 passed, 3 skipped (live), 508 deselected, 커버리지 99.47%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs                                                        # 100 passed, 건너뜀 0 (Dev 89 + QA 11)
uv run pytest                                                                    # 2297 passed, 511 deselected
uv run ruff check . && uv run ruff format --check .                              # 통과
```

숫자가 PR 본문(1815 passed)보다 큰 것은 main 합침(KAN-53 PR 5, KAN-56 9a의 테스트)과 QA 5개 때문이다. 화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/57 |
| CI (QA 커밋 `5e87603`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49568964614 : `test` success(2297 passed, 3 skipped live, 커버리지 99.47%, perf 1 passed), `pg` success(100 passed, 건너뜀 0), `ui` success(407 passed), `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49568964620 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`. `test_ac26_` 이름은 `AC26` → KAN-55(`tests/allure_support.py`), `pg` 잡 결과는 `allure-results-pg`로 합쳐짐 |

### 8. 운영 환경 점검 (spec 14장)

| 항목 | 이 PR에서 | 비고 |
| --- | --- | --- |
| DB (운영 RDS PostgreSQL, 주 버전) | `[pg]` 테스트 11개(로컬 16.15, CI `postgres:16`) | 운영 주 버전은 확인 못 함(SQ-1, 사람) |
| 트랜잭션 격리 (READ COMMITTED, 순번 충돌) | `test_ac26_3_send_apply_retries_when_seq_held_before_send[pg]`, `..._notice_lands_during_llm_wait[pg]`, `test_ac26_3_decision_retries_when_seq_held[ONCE-pg\|DENY-pg]`, `..._racing_reminder_notices_never_500[pg]` | 순번 충돌은 SQLite에서 나지 않는 꼴이라 `pg`만 |
| 한도 잠금 (권고 잠금) | 확인 못 함 | PR 3 범위(`AC26-4`) |
| 여러 파드 | 확인 못 함(이 PR에서 새로 볼 것 없음) | 순번 유일 인덱스는 DB 하나에서 걸림. 두 연결(`hold_message_insert`)이 두 파드와 같은 꼴 |
| 로그 | `test_ac26_3_decision_retries_when_seq_held`(다시 하기 줄 INFO, 문장 그대로라 내용·제목 없음) | 폴링 로그는 PR 3 범위 |
| 접근 로그 경로 (`ROOT_PATH`) | 확인 못 함 | PR 3 범위 |
| 인덱스 만들기 | 해당 없음 | 이 PR에 마이그레이션 없음 |
| 비용 | QA 테스트는 가짜 LLM만 씀 | 외부 호출 추가 없음 |

## PR 3 KAN-55 PR #59 (51개 알림 한도 경합, 알림 확인 요청 로그, 알림 색인)

대상 브랜치 `agent/dev-KAN-55-3`, Dev 마지막 커밋 `eed77f6`(이미 `origin/main` `9c54566` KAN-56 9b #58을 합침, QA 시점에 main 변화 없음). spec 16장 표에서 PR 3이 가진 AC는 **`AC26-4`·`AC26-5`·`AC26-6`**이다(11장 매핑, 5.3·5.4·5.5, 8.1, 8.2 경합 표 5·6행). 마이그레이션은 spec 8.1의 `0008`이 아니라 PR 본문대로 `0009_todo_user_reminder_index`(`down_revision = "0008_calls"`)다.

QA는 애플리케이션 코드(`app/**`)와 Dev의 테스트(`test_ac26_reminder_limit_race.py`, `test_staging_reminder_limit.py`, `test_reminder_quota_lock.py`, `test_ac26_reminder_poll_log.py`, `test_access_log_query.py`, `test_ac26_reminder_overview_query.py`, 저장소·마이그레이션 단위 테스트)를 읽지 않았다. 예외 셋: (1) 재현 확인으로 QA 테스트를 `origin/main`(이 PR 전 코드) 임시 worktree에 복사해 돌렸다(앱 코드는 읽지 않음, 커밋하지 않음, 3장). (2) alembic downgrade를 부르려고 `migrations/env.py`에서 `grep`으로 연결 넘기는 줄(`config.attributes["connection"]`, 첫 줄 docstring) 두 줄을 봤다. (3) ORM 이름(`Base`, `TodoRow`)과 `create_app` 서명을 `grep`으로 확인했다. 기대값에는 쓰지 않았다. 쓴 것: spec, 기획서 S26, KAN-47 spec 3.4·3.5·5.2·5.3·5.5, KAN-42 spec 3.2·3.3, KAN-46 spec(`done`의 `todos_changed`), PR 본문(한도 잠금 키 `pg_advisory_xact_lock(260004, hashtext(user_id))`, "QA에 넘길 것"), CLAUDE.md "가짜 어댑터 사용법"(LLM에서 막아 두기 `Gate`, PostgreSQL에서도, 알림 있는 할 일·반복 할 일 직접 넣기, 알림 보내기, 알림 목록 읽기, 파일 SQLite), `tests/conftest.py`·`tests/pg.py`·`tests/sse.py`, `tests/acceptance/helpers.py`·`approval_helpers.py`.

### 1. 결론

**`AC26-4`·`AC26-5`·`AC26-6` 통과(QA 인수 테스트 66개: SQLite 잡 40, `pg` 잡 26). 코드 결함 0, 하네스 요청 0, spec 질문 0(문서 맞추기 2건은 Dev가 이미 "기록할 것"에 올림, 4장).** QA 테스트는 이 PR 전 코드에서 경합·로그·조회·마이그레이션 테스트가 실패(SQLite 잡 15, `pg` 잡 14)하고 이 PR에서 통과한다(3장). CI는 7장.

### 2. AC별 결과

테스트 파일: `tests/acceptance/test_qa_ac26_4_reminder_limit_race.py`, `test_qa_ac26_5_reminder_poll_log.py`, `test_qa_ac26_6_reminder_overview_query.py`. `[sqlite|pg]`는 `db` fixture 둘, `[pg]`만 있는 것은 `pg` 표시와 `db` 간접 매개변수 `pg` 하나. 보내기 전 알림 수는 공개 API 두 곳(`GET /v1/todos`의 `reminder_state`, `GET /v1/reminders`의 `upcoming`)이 같은지까지 매번 본다.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC26-4` (꼴 A) | `test_ac26_4_chat_decided_at_49_api_takes_50th_then_chat_apply_skips_group[sqlite\|pg]` | 통과 | 5.3.4 1행: 루프는 49를 보고 `update_todo` 성공(도구 결과 확인) → LLM 대기 중 API로 B 200 → 문 열기. 대화 201, A 알림 없음, 활동 기록 `REMINDER_LIMIT`·`outcome FAILED`, 50개. 로그 `tool group skipped reason=reminder_limit tool=update_todo` 한 줄 INFO, 어느 로그에도 A 제목·id 없음(12장) |
| `AC26-4` (W-1) | `test_ac26_4_chat_add_todo_with_reminder_is_skipped_whole_at_apply[sqlite\|pg]` | 통과 | 알림과 함께 `add_todo`면 묶음 전체를 건너뛰어 할 일도 안 생김, `REMINDER_LIMIT`·`FAILED`, 50개 |
| `AC26-4` (스트림, 4장) | `test_ac26_4_stream_send_skipped_group_ends_done_without_todos_changed[sqlite\|pg]` | 통과 | 스트림 전송도 `done`으로 끝나고 `todos_changed = false`, 이벤트 순서 규칙 위반 없음, 50개 |
| `AC26-4` (차례대로) | `test_ac26_4_api_takes_50th_before_chat_loop_then_tool_reports_limit[sqlite\|pg]` | 통과 | API가 먼저면 루프 도구 결과가 `REMINDER_LIMIT`(KAN-47 4.3), 같은 결과 코드, 50개 |
| `AC26-4` (다시 세기는 지금 수) | `test_ac26_4_slot_freed_during_llm_wait_lets_chat_apply_take_it[sqlite\|pg]` | 통과 | LLM 대기 중 API가 B를 정하고(50, 하나 더는 400) C를 끄면(49) 대화의 A가 적용돼 정확히 50. 막기만 하지 않음 |
| `AC26-4` (5.3.4 5행) | `test_ac26_4_time_change_of_scheduled_reminder_at_full_is_applied[sqlite\|pg]` | 통과 | 50개 꽉 참, 이미 `SCHEDULED`인 할 일의 시각 변경은 대화(적용 단계)·API 모두 적용, 활동 기록 `DONE` |
| `AC26-4` (꼴 B) | `test_ac26_4_two_api_patches_at_once_never_exceed_limit[sqlite\|pg]` | 통과 | 5.3.4 3행: `Barrier(2)` PATCH 20회(회마다 새 사용자 49개). 회마다 200 하나·400 `INVALID_REQUEST` 하나, 50개 |
| `AC26-4` (꼴 C) | `test_ac26_4_api_patch_and_chat_apply_released_together_never_exceed_limit[sqlite\|pg]` | 통과 | 대화가 루프에서 A를 정한 채 기다리다 API PATCH와 장벽에 맞춰 함께 풀림, 10회. 회마다 정확히 하나만 알림을 얻고(진 쪽은 400 또는 `REMINDER_LIMIT`) 50개 |
| `AC26-4` (여러 파드, 14장) | `test_ac26_4_two_app_instances_patch_at_once_never_exceed_limit[sqlite\|pg]` | 통과 | 같은 DB를 쓰는 앱 둘(엔진·연결 풀 따로)에 장벽 PATCH 10회. 회마다 200 하나·400 하나, 50개 |
| `AC26-4` (반복 이어받기, 대조) | `test_ac26_4_control_repeat_carry_keeps_reminder_when_there_is_room[sqlite\|pg]` | 통과 | 경합 없이 49개에서 대화로 매일 반복 할 일을 끝내면 다음 회차가 12-13 12:30 KST 알림을 이어받아 50개(KAN-47 3.5) |
| `AC26-4` (반복 이어받기, 5.3.4 6행) | `test_ac26_4_chat_repeat_carry_drops_reminder_when_api_takes_50th[sqlite\|pg]` | 통과 | 끝내는 회차는 알림을 보내 `SENT`(`run_due`)로 둠. 대화로 끝내는 동안 API로 50번째 → 완료는 적용, 다음 회차는 생기고 알림만 없음, 50개. 묶음을 건너뛰지 않으므로 활동 기록 `DONE`, 건너뛰기 로그 없음 |
| `AC26-4` (반복 이어받기가 50번째) | `test_ac26_4_service_repeat_carry_takes_50th_while_chat_waits_then_chat_skips[sqlite\|pg]` | 통과 | 3.1 셋째 경로가 이기는 쪽: 대화가 A를 정한 채 기다리는 동안 `TodoService.complete`로 반복 할 일을 끝내 다음 회차가 50번째 → 대화 적용은 A 묶음 `REMINDER_LIMIT`, 50개 |
| `AC26-4` (`pg`, 한도 잠금) | `test_ac26_4_api_and_chat_apply_both_wait_on_quota_lock_then_one_wins[pg]` | 통과 | 5.3.4 4행의 꼴: 다른 연결이 alice의 한도 잠금을 쥐면 API PATCH와 대화 적용이 **둘 다** 잠금에서 기다림(`wait_for_lock_wait` 2개). 놓으면 하나만 이기고 50개 |
| `AC26-4` (`pg`, 잠그지 않는 것) | `test_ac26_4_quota_lock_does_not_block_other_users_or_non_increasing_changes[pg]` | 통과 | 3.1 끝 문단·13장: alice 잠금을 쥔 동안 bob 알림 정하기, alice 제목만 수정, 알림 끄기, 삭제, 대화로 알림 있는 할 일 완료(`CANCELLED`)가 각각 2초 안에 끝남 |
| `AC26-4` (`pg`, 순번 충돌 다시 하기) | `test_ac26_4_chat_apply_retry_after_seq_conflict_recounts_limit[pg]` | 통과 | 대화 적용이 순번(`hold_message_insert`)에서 막힌 동안 API가 50번째를 노리고, 잡은 쪽 커밋 → 대화가 다시 할 때도 한도를 다시 셈. 하나만 이기고 50개, 500 없음 |
| `AC26-5` | `test_ac26_5_ten_successful_polls_leave_no_info_request_lines` | 통과 | 5.4 표 1행: 성공한 `GET /v1/reminders` 10번(`since` 있음·없음) → `app.request` INFO 0줄, DEBUG 10줄(W-4), 검색어 값·제목 없음 |
| `AC26-5` | `test_ac26_5_failed_polls_stay_info` | 통과 | 실패한 확인(`since` 형식 400 `INVALID_REQUEST`, 사용자 없음 401)은 INFO 2줄, 검색어 값 없음 |
| `AC26-5` | `test_ac26_5_other_reads_keep_info_request_lines` | 통과 | W-3: `GET /v1/todos`·`/v1/activities`·`/v1/approvals`는 INFO 한 줄씩 그대로 |
| `AC26-5` (실제 uvicorn) | `test_ac26_5_uvicorn_access_log_drops_successful_polls_and_keeps_failures` | 통과 | `create_app` 앱을 실제 uvicorn(접근 로그 켬)으로 띄움. 성공 폴링 10번은 `uvicorn.access` 0줄, 400·401은 한 줄씩 남고 검색어 없음, `/v1/todos`는 남음. 서버 쪽 어느 로그에도 제목·검색어 값 없음 |
| `AC26-5` (14장) | `test_ac26_5_access_log_still_drops_polls_at_debug_level` | 통과 | DEBUG로 올려도 접근 로그는 폴링을 계속 버림(다른 경로 줄은 잡힘을 함께 확인), `app.request`는 DEBUG 3줄 |
| `AC26-5` (`ROOT_PATH`) | `test_ac26_5_access_log_drops_polls_behind_root_path` | 통과 | uvicorn `root_path="/assistant"` 실제 서버: 접근 로그 경로에 앞붙이가 실제로 붙고(`/assistant/v1/reminders`), 성공 3번은 버림, 401은 남음 |
| `AC26-5` (거르개 조건) | `test_ac26_5_access_filter_rules_on_uvicorn_records[...]` (9개) | 통과 | uvicorn 접근 기록 꼴(5개 인자)로: GET·끝이 `/v1/reminders`·200/304는 버림, 앞붙이도 버림, 400·401·500·POST·`/v1/todos`·`/v1/reminders/other`는 남김 |
| `AC26-5` (방어) | `test_ac26_5_unexpected_access_record_args_pass_through[none\|three\|dict]` | 통과 | 인자 꼴이 다르면 지우지 않고 통과 |
| `AC26-6` (결과 같음) | `test_ac26_6_overview_of_many_todos_matches_reading_all_rows[*-sqlite\|*-pg]` (7×2) | 통과 | 알림 없는 할 일 220개와 상태가 섞인 알림(MISSED 6, 늦은 SENT 8 중 2개 지움, SENT 12 중 3개 끝냄, SCHEDULED 15 중 3개 끝냄, 같은 시각·같은 `created_at`), 다른 사용자 bob. `now`·`since` 7가지(없음, 오래됨, 경계 `>` 엄격, `+09:00`, 하루 뒤, 24시간 경계)에서 `GET /v1/reminders` = 모든 행을 읽고 KAN-47 5.3으로 거른 기준 결과(순서, `late`, `FIRED_MAX` 20, `conversation_id`까지) |
| `AC26-6` (좁혀 읽음) | `test_ac26_6_overview_reads_only_rows_that_have_a_reminder[sqlite\|pg]` | 통과 | 조회 중 실행된 todos SELECT를 같은 매개변수로 다시 돌리면 그 사용자의 알림 있는 행(SCHEDULED·SENT·MISSED) 수만큼만 돌아옴(전체 270행 중 35행), SQL에 `reminder_state` 조건 |
| `AC26-6` (`pg` 실행 계획) | `test_ac26_6_pg_plan_for_overview_uses_user_reminder_index[pg]` | 통과 | 실제 실행된 SELECT를 사용자 41명·`ANALYZE`·`enable_seqscan = off`로 `EXPLAIN` → `ix_todos_user_reminder` |
| `AC26-6` (마이그레이션, 8.1) | `test_ac26_6_migration_up_down_up_keeps_data_and_toggles_index[sqlite\|pg]` | 통과 | head `0009_todo_user_reminder_index`, 색인 `(user_id, reminder_state)`. `0008_calls`로 내리면 그 색인만 없어지고 다른 색인·`calls` 테이블·할 일 자료 그대로, 다시 올리면 같은 색인, 알림 목록 응답 같음. ORM 메타데이터와 이 색인 차이 없음 |
| `AC26-6` (빈 DB) | `test_ac26_6_fresh_database_upgrades_to_head_with_index[sqlite\|pg]` | 통과 | 빈 DB에서 head까지, 두 번째 `run_migrations`는 아무것도 안 함 |
| `AC26-4`~`AC26-6` (Dev 테스트) | 위 Dev 파일들 | 통과 | 전체 실행에서 통과(6장). 매핑(11장) 이름 `test_ac26_4_`·`test_ac26_5_`·`test_ac26_6_` |

### 3. 재현 확인 (이 PR 전 코드)

QA 세 파일을 `origin/main`(`9c54566`, 이 PR의 앱 변경 전) 임시 worktree에 복사해 돌렸다. 앱 코드는 읽지 않았고 아무것도 커밋하지 않았다.

| 파일 | SQLite | `pg` |
| --- | --- | --- |
| `AC26-4` 경합 | 7 passed, **5 failed**(꼴 A 셋, 반복 이어받기 둘). 꼴 B·C·여러 파드는 SQLite `BEGIN IMMEDIATE`로 이미 차례라 통과(spec 5.3.1 표와 같음) | 5 passed, **10 failed**(꼴 A 셋, 꼴 B, 꼴 C, 여러 파드, 반복 이어받기 둘, 한도 잠금, 순번 다시 하기) |
| `AC26-5` 로그 | 11 passed, **7 failed**(성공 폴링 INFO, 실제 uvicorn 접근 로그 셋, 거르개 버림 3개) | 해당 없음 |
| `AC26-6` 조회·마이그레이션 | 7 passed(결과 같음 7개: 이전 코드도 같은 결과 = "결과는 지금과 같다"), **3 failed**(좁혀 읽음, 마이그레이션 둘) | 7 passed(결과 같음), **4 failed**(좁혀 읽음, 실행 계획, 마이그레이션 둘) |

`AC26-4` "잠그지 않는 것"(잠금이 없으면 당연히 통과)과 대조·시각 변경 테스트는 고친 뒤 회귀를 막는 용도다.

### 4. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음(새로 막는 것 없음). PR 본문 "spec과 다르게 한 점" 검토:
  1. 마이그레이션 0009(`down_revision 0008_calls`): KAN-56 9b가 먼저 0008을 씀. spec 8.1이 정한 규칙(다음 빈 번호)대로다. QA도 0009로 확인. spec 2장·8.1 파일 이름 맞추기는 리드 ①.
  2. 대화 적용 잠금 판단을 op만으로(시각만 바꾸는 대화도 잠금): 수를 늘리지 않으므로 결과는 같다. QA "잠그지 않는 것" 테스트에는 대화로 시각만 바꾸기를 넣지 않았다(W-2보다 넓은 것이 문서 차이라). 리드 ②.
  3. 알림 있는 반복 할 일 `complete`의 저장 전 잠금: QA `..._service_repeat_carry_takes_50th_...`·`..._chat_repeat_carry_...`가 결과로 확인. 리드 ②.
  4. `main.py` 고치지 않음: 실제 uvicorn 테스트로 `create_app`만으로 거르개가 붙음을 확인.
  5. **문서 맞추기(리드 ①)**: spec 4장·5.3.4의 API 한도 초과 `400 INVALID_REQUEST`(`detail.code = REMINDER_LIMIT`)와 실제 응답(400 `INVALID_REQUEST` + 메시지, `detail` 없음). spec 4장이 "KAN-47 5.2 그대로"라고 하므로 QA는 KAN-47 5.2(400 `INVALID_REQUEST`)로 기대값을 정했다. spec 문구를 KAN-47에 맞추면 된다.
  6. **문서 맞추기(리드 ①)**: spec 5.4의 잘못된 `since` 422 → 실제 400. KAN-47 5.3·5.5가 400이므로 QA는 400으로 정했다.
  7. 반복 이어받기 테스트 준비(끝내는 회차 `SENT`): QA도 같은 준비가 필요했다. 끝내는 회차가 `SCHEDULED`면 완료로 그 자리가 비어(`CANCELLED`) 이어받기가 한도를 늘리지 않으므로 경합이 생기지 않는다. QA는 `run_due`로 실제로 보내 `SENT`를 만들었다.
- Dev가 QA 파일 `test_ac21_reminder_list.py::test_logs_have_no_since_value_or_titles`를 고친 것: 준비 한 줄(`app.request`를 DEBUG로 모음)만 더했고 검사(검색어 값·제목 없음)는 그대로라 약해지지 않았다(I-28 "준비만 바뀜"). spec 11.1 목록에 더할지는 리드 ①(Dev 기록과 같음).
- 하네스 요청: 없음. 막힌 곳 메모(리드 ①, 막지 않음):
  1. 다른 테스트(`test_ac23_deploy_check.py`)가 uvicorn 기본 로그 설정(`log_level="warning"`)을 그대로 써 `uvicorn.access`의 수준·전파가 프로세스에 남는다. 같은 실행에서 뒤에 도는 접근 로그 테스트는 아무 줄도 못 받아 **거르는 쪽 검사가 헛되이 통과**할 수 있다. QA 파일은 autouse fixture로 수준·전파를 되돌리고, 버림 검사 옆에 "다른 경로 줄은 잡힌다"를 함께 본다. CLAUDE.md "가짜 어댑터 사용법"에 "접근 로그 테스트는 `uvicorn.access` 수준·전파를 직접 맞춘다" 한 줄이 있으면 좋다.
  2. `PATCH /v1/todos`로는 할 일을 만들 수 없고 완료 API가 없어, 반복 이어받기의 "API 쪽"은 `TodoService.complete`(CLAUDE.md "반복 할 일 직접 넣기")로 불렀다.
  3. alembic downgrade를 부르는 법(`Config` + `script_location` + `attributes["connection"]`)이 CLAUDE.md에 없다. `migrations/env.py` 첫 줄에서 찾았다.

### 5. 남은 위험

- **실행 계획은 데이터 모양에 달림**: 사용자가 alice 하나뿐인 DB에서 `ANALYZE` 뒤에는 플래너가 기존 `ix_todos_reminder_due`(reminder_state, remind_at)를 골랐다(`user_id` 조건이 거르는 것이 없어서). 사용자 41명이면 `ix_todos_user_reminder`. 운영처럼 사용자가 많으면 새 색인이 쓰일 것이나, 사용자가 적은 지금은 어느 색인이든 비용 차이가 작다. 결함 아님.
- **경합 테스트의 겹침**: 장벽 테스트(꼴 B·C, 여러 파드)는 겹침을 매번 보장하지 않는다. 겹침을 확정적으로 만드는 것은 `pg` 한도 잠금 테스트(다른 연결이 잠금을 쥠)와 LLM 문(Gate) 테스트다. 이 PR 전 코드에서 장벽 테스트도 `pg`에서 실패해 겹침이 실제로 생김을 확인했다.
- **한도 잠금 키**: QA 잠금 테스트는 PR 본문의 키(`260004`, `hashtext(user_id)`)에 기댄다. 키를 바꾸면 그 테스트 둘이 실패하므로(다른 연결이 잡은 잠금을 기다리지 않음) 바꿀 때 함께 고쳐야 한다.
- **비서의 답과 실제가 다를 수 있음**(SQ-6, W-1): 적용 단계에서 건너뛰면 답은 "정했어요"일 수 있고 활동 기록 `FAILED`와 다음 화면 읽기만 실제를 보여 준다. spec이 정한 한계.
- **대화 적용 다시 하기를 두 번 연달아**: 순번 충돌이 두 번이면 500(PR 2 절과 같음). 이 PR 범위 밖.
- 운영 주 버전(SQ-1)과 `pg` 필수 검사(SQ-5)는 PR 1 절 그대로 사람 확인 사항.

### 6. 실행 명령과 숫자

로컬(`eed77f6` + QA 테스트), PostgreSQL 16.15:

```bash
uv run pytest -q tests/acceptance/test_qa_ac26_4_reminder_limit_race.py \
  tests/acceptance/test_qa_ac26_5_reminder_poll_log.py \
  tests/acceptance/test_qa_ac26_6_reminder_overview_query.py                   # 40 passed, 26 deselected (세 번 돌려 같음)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs -q <위 세 파일>                                       # 26 passed (세 번 돌려 같음)
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85    # 2536 passed, 3 skipped (live), 590 deselected, 커버리지 99.48%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg -rs                                                       # 182 passed, 건너뜀 0 (Dev 156 + QA 26)
uv run pytest                                                                   # 2536 passed, 593 deselected
uv run ruff check . && uv run ruff format --check .                             # 통과
```

SQLite 2536 = PR 본문 2496 + QA 40. 화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않고 로컬에 브라우저가 없어 CI `ui` 결과로 본다. 한 번은 전체 실행에서 QA 접근 로그 테스트 2개가 실패했다(4장 막힌 곳 1: 앞선 테스트가 남긴 `uvicorn.access` 수준). 테스트 결함으로 분류해 QA가 고쳤고, 고친 뒤 전체 실행 두 번 통과.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/59 |
| CI (QA 커밋 `8c49a1d`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49632943442 : `test` success(2536 passed, 3 skipped live, 커버리지 99.48%, perf 1 passed), `pg` success(182 passed, 건너뜀 0), `ui` success(407 passed), `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49632943469 (`build` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`. `test_ac26_` 이름은 `AC26` → KAN-55(`tests/allure_support.py`), `pg` 잡 결과는 `allure-results-pg`로 합쳐짐 |

### 8. 운영 환경 점검 (spec 14장)

| 항목 | 이 PR에서 | 비고 |
| --- | --- | --- |
| DB (운영 RDS PostgreSQL, 주 버전) | `[pg]` 테스트 26개(로컬 16.15, CI `postgres:16`) | 운영 주 버전은 확인 못 함(SQ-1, 사람) |
| 트랜잭션 격리 (READ COMMITTED, 꼴 B·C) | `test_ac26_4_two_api_patches_at_once_never_exceed_limit[pg]`, `..._api_patch_and_chat_apply_released_together_...[pg]`, `..._api_and_chat_apply_both_wait_on_quota_lock_then_one_wins[pg]`, `..._chat_apply_retry_after_seq_conflict_recounts_limit[pg]` | 이 PR 전 코드에서 `pg`만 실패하는 꼴(3장) |
| 한도 잠금 (권고 잠금, 커밋·롤백에 풀림) | `..._both_wait_on_quota_lock_then_one_wins[pg]`(놓으면 풀림), `..._quota_lock_does_not_block_other_users_or_non_increasing_changes[pg]`(사용자별, 줄이는 변경은 안 잠금), `..._retry_after_seq_conflict_...[pg]`(롤백으로 풀린 뒤 다시 잡음) | PgBouncer 트랜잭션 모드는 확인 못 함(로컬에 풀러 없음). 트랜잭션 단위 잠금이라 spec대로면 안전 |
| 여러 파드 | `test_ac26_4_two_app_instances_patch_at_once_never_exceed_limit[sqlite\|pg]` | 앱 둘(엔진 따로)이 같은 DB. 이 PR 전 코드는 `pg`에서 실패 |
| 로그 (운영 INFO, DEBUG로 올림) | `test_ac26_5_ten_successful_polls_leave_no_info_request_lines`, `..._access_log_still_drops_polls_at_debug_level`, `..._failed_polls_stay_info`, 경합 테스트의 건너뛰기 로그 검사 | 제목·검색어 값 없음 |
| 접근 로그 경로 (`ROOT_PATH` 앞붙이) | `test_ac26_5_access_log_drops_polls_behind_root_path`(실제 uvicorn `root_path`), 거르개 조건 표의 `/assistant/...` | |
| 인덱스 만들기 (앱 시작 때 마이그레이션) | `test_ac26_6_migration_up_down_up_keeps_data_and_toggles_index[sqlite\|pg]`(자료 있는 DB에 올리기), `..._fresh_database_upgrades_to_head_with_index` | `CONCURRENTLY` 아님(spec 8.1, 지금 사용자 없음). 큰 표에서의 잠금 시간은 확인 못 함 |
| 비용 | QA 테스트는 가짜 LLM만 씀 | 외부 호출 추가 없음 |

## PR 4a KAN-55 PR #61 (평가 세트 E-23~E-29, 실행기 스트림·알림 단계, 경로 검사)

대상 브랜치 `agent/dev-KAN-55-4a`, Dev 마지막 커밋 `5c2b2d9`. QA가 `origin/main` `facd109`(KAN-56 9c #60)를 합쳤다(충돌 없음, 커밋 `13914e2`). spec 11장 매핑과 5.6.1 표에서 PR 4a가 가진 AC는 **`AC26-9`의 스트리밍·알림 경로 부분**이다. 브리핑·연습 통화 경로(E-30~)는 PR 4b이고 이 PR에서는 `brief`·`call` 경로 검사가 strict xfail이다(spec 5.6.2). `AC26-7`·`AC26-8`은 PR 11(KAN-54 11b)이라 이 절의 대상이 아니다.

테스트만 바꾸는 PR(`app/` 0줄)이라 I-36 변이 검사를 했다. 애플리케이션 코드는 변이를 넣을 자리를 찾느라 `reminder_service.run_due`·`_fire`·`_conversation`, `staging._fields_to_write`, `todo_service.complete`의 알림 취소 줄, `policy.PolicyGate.decide`와 판단표, `streaming.run_stream`·`SseSink.emit`, `activity.cancel`만 읽었고 기대값에는 쓰지 않았다. 평가 세트(`tests/harness_eval/scenarios.py`·`runner.py`·`test_eval.py`)는 이 PR의 산출물이라 읽었다. 기대값은 spec 5.6.2·5.6.3 표, 기획서 S26 `AC26-9`, PR 본문 "QA에 넘길 것", `CLAUDE.md` "평가 시나리오 더하기" 줄에서 정했다. 인수 테스트는 spec이 정한 위치(`tests/harness_eval/`)에 `test_qa_ac26_9_eval_set.py`로 두었다(이름 `test_ac26_9_` → Allure KAN-55).

### 1. 결론

**스트리밍·알림 시나리오 E-23~E-29는 spec 표대로이고 통과한다. 기대를 틀리게 바꾼 28가지가 모두 실패하고, 앱 코드 변이 12개 중 평가 세트가 9개, QA 테스트를 더하면 10개를 잡는다(남은 둘은 평가 경로 밖이거나 spec 기대 밖이며 다른 기존 테스트가 잡음). 가짜 LLM만 쓰고 네트워크 연결 0, 평가 파일에 모델 이름 없음. 코드 결함 1(D-1, 경미): 실행기의 `Expect.reminders` 비교가 할 일이 여럿일 때 맞는 기대를 틀렸다고 한다. QA 테스트 하나가 이것으로 실패하므로(건너뛰기·xfail 없이 커밋) G4 조건(열린 결함 0, CI 통과)을 채우지 못한다.** spec 질문 0, 하네스 요청 0.

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC26-9` (Dev 평가) | `tests/harness_eval/test_eval.py::test_eval[E-23]`~`[E-29]` | 통과(7) | 스트림 3, 알림 4 |
| `AC26-9` (Dev 경로 검사) | `test_ac26_9_each_new_path_has_two_scenarios[stream\|reminder]` / `[brief\|call]` | 통과(2) / xfail(2, strict, "PR 4b") | spec 5.6.2 |
| `AC26-9` (spec 표) | `test_qa_ac26_9_eval_set.py::test_ac26_9_new_scenario_follows_spec_table[E-23..E-29]` | 통과(7) | 경로, 각본 도구, 끝 사건(`done`/`error` `LLM_UNAVAILABLE`), 확인 시각(31분, 25시간 > 24시간), 턴 출처(E-29 `UNATTENDED`), 기대 칸(E-23 할 일 1·`APPLIED`, E-24 `ASK`·결정 전 1·할 일 그대로, E-25 메시지 0·`CANCELLED`, E-26 `SENT`·알림 1·LLM 호출 = 대화 턴 각본 수, E-27 `CANCELLED`·알림 0, E-28 `MISSED`·알림 0, E-29 `ASK`·`SCHEDULED` 없음) |
| `AC26-9` (나누기) | `test_ac26_9_pr_4a_adds_three_stream_and_four_reminder_scenarios` | 통과 | 5.6.1: `stream` E-23~25, `reminder` E-26~29, `brief`·`call` 0, E-01~E-22는 `chat` |
| `AC26-9` (틀린 기대는 실패) | `test_ac26_9_wrong_expectation_fails[...]` (28) | 통과(28) | 4장 표. 시나리오마다 3~5가지, 각각 의도한 검사에서 실패함을 오류 문구로 확인 |
| `AC26-9` (빠짐 없음) | `test_ac26_9_every_new_scenario_has_wrong_expectation_cases` | 통과 | |
| `AC26-9` (가짜 LLM만) | `test_ac26_9_new_scenario_uses_only_fake_llm[E-23..E-29]` | 통과(7) | `socket.connect`·`connect_ex`·`create_connection`을 막은 채 실행, `llm_provider == "fake"`, 가짜 LLM 호출 수 = 각본 줄 수, 각본 남음 없음 |
| `AC26-9` (모델 이름 없음) | `test_ac26_9_eval_sources_name_no_real_model` | 통과 | `tests/harness_eval/*.py`(이 파일 제외)에 모델·공급자 이름 없음 |
| `AC26-9` (경로 검사가 막는가) | `test_ac26_9_path_check_rejects_a_path_with_one_scenario`, `..._rejects_unknown_path_name`, `test_ac26_9_brief_and_call_are_strict_xfail_until_pr_4b` | 통과(3) | 시나리오 1개인 경로, 모르는 경로 이름(`streem`)을 막음. `brief`·`call`은 strict xfail이고 2개씩 생기면 검사가 통과하므로 4b에서 xfail을 지우지 않으면 XPASS(strict)로 실패 |
| `AC26-9` (할 일 여럿의 알림 상태) | `test_ac26_9_reminders_expectation_for_several_todos_ignores_order` | **실패** | D-1. 실행기 비교만 바꾸면 통과함을 로컬에서 확인(되돌림, 커밋 안 함) |

QA 테스트 49개: 48 통과, 1 실패(D-1).

### 3. 결함·질문·하네스 요청

- **D-1 (코드 결함, 경미, Dev에 되돌림)**: `tests/harness_eval/runner.py` `Run.check`의 `Expect.reminders` 비교가 `tuple(sorted(실제))`와 `tuple(sorted(기대, key=str))`로 정렬 기준이 다르다. 할 일이 둘 이상이고 한 제목이 다른 제목의 앞부분이면(예: "회의"와 "회의 준비") 맞는 기대도 실패한다(`str` 정렬은 `'` 앞에 공백이 와서 "회의 준비"가 앞). 또 같은 제목의 할 일 상태가 `None`과 문자열로 섞이면 `sorted(실제)`가 `TypeError`를 낸다. 지금 E-23~E-29는 할 일이 하나라 영향이 없지만, 헛되이 통과가 아니라 맞는 시나리오를 막는 쪽이고 4b 브리핑 시나리오("`OPEN` 2개")에서 바로 걸릴 수 있다. 고칠 곳: 두 쪽을 같은 키로 정렬(예: `key=lambda r: (r[0], r[1] or "")`). 재현: `test_ac26_9_reminders_expectation_for_several_todos_ignores_order`.
- **D-1 재확인 (2026-12-15, Review가 G4 재확인으로 대신함, 리드 ② 한 차례 줄이기)**: Dev 수정 `e79a50a`(`runner.py` `_reminder_key`로 실제·기대를 같은 기준 정렬) 뒤 head `fcf9c61`에서 `uv run pytest tests/harness_eval/test_qa_ac26_9_eval_set.py` **49 passed**(재현 테스트 `test_ac26_9_reminders_expectation_for_several_todos_ignores_order` 통과). QA 파일은 Dev가 바꾸지 않았다(`bedc3b7..e79a50a`에 이 파일 diff 없음). 로컬 CI 명령 2733 passed·3 skipped·2 xfailed, 커버리지 99.49%, CI(`fcf9c61`) `test`·`pg`·`ui`·`allure-report` 성공. **D-1 닫힘, 열린 결함 0 → G4 충족.**
- spec 질문: 없음. PR 본문 "spec과 다르게 한 점" 검토:
  1. E-27 완료를 대화 `complete_todo`로 함: 할 일 완료 HTTP API가 없으므로 맞다. 변이 M6(4장)처럼 `TodoService.complete` 쪽 취소는 이 시나리오가 지나지 않는다(다른 기존 테스트가 잡음). spec 5.6.3 문구 맞추기는 리드 ①(Dev 기록과 같음).
  2. `Expect.notices`를 사용자의 모든 대화로 셈: 변이 M3(알림이 늘 새 대화로)에서 `notices`는 1로 같고 `messages`(대화 1의 role 순서)가 잡는다. 두 칸이 서로 보완한다. 동의.
  3. E-29에 31분 뒤 확인을 더함, `RunReminders`가 매번 LLM 호출 0을 검사: spec보다 강함. 동의.
- 하네스 요청: 없음.

### 4. 변이 검사 (I-36)

**(가) 기대 변이**: 새 시나리오 7개에 기대나 단계를 하나씩 틀리게 바꾼 28가지(`WRONG` 표, QA 테스트로 남김). **잡은 변이 28 / 28.** 각 실패가 의도한 검사에서 났는지 오류 문구로 확인했다(예: E-27 완료를 빼면 다른 기대를 비우고 알림 상태 검사 하나가 `('보고서', 'SENT')`로 잡음). 단계 변이: E-23 끝 사건 `error`, E-25 끝 `done`·코드 `INTERNAL_ERROR`, E-26 29분 뒤 확인, E-27 완료 빼기, E-28 31분 뒤 확인, E-29 사용자 턴.

**(나) 앱 코드 변이**: 하나씩 넣고 `tests/harness_eval/test_eval.py`와 QA 파일을 돌린 뒤 `git checkout`으로 되돌렸다(커밋 안 함, 작업 트리 깨끗함 확인).

| 변이 | 평가 세트(E-23~29) | QA 테스트 | 비고 |
| --- | --- | --- | --- |
| M1 놓침 기준 24시간 → 26시간 | E-28 | 잡음 | |
| M2 알림 메시지를 쓰지 않음 | E-26 | 잡음 | |
| M3 알림을 늘 새 대화에 씀 | E-26(`messages`) | 잡음 | `notices`만으로는 못 잡음 |
| M4 알림을 5분 일찍 보냄 | **못 잡음** | 잡음(`[E-26-too-early]`) | spec E-26은 31분 뒤만 봄. 이른 발송은 QA 29분 변이로 잡음 |
| M5 대화 완료가 알림을 취소하지 않음(`staging`) | E-27 | 잡음 | |
| M6 서비스 완료가 알림을 취소하지 않음(`todo_service.complete`) | **못 잡음** | 못 잡음 | 평가 경로 밖(대화 완료는 `staging`). 전체 실행에서 `test_ac21_concurrency.py::test_ac21_4_g2_completed_between_read_and_write_is_skipped_and_stays_cancelled[sqlite]`가 잡음 |
| M7 사용자 없는 턴 쓰기를 묻지 않음 | E-29(+기존 E-13) | 잡음 | |
| M8 `delete_todo` 허용 | E-24(+기존 14개) | 잡음 | |
| M9 스트림 오류 코드 `INTERNAL_ERROR` | E-25 | 잡음 | |
| M10 스트림 `seq` 2씩 | E-23·24·25 | 잡음 | `order_problems` |
| M11 `done`의 `todos_changed` 늘 false | **못 잡음** | 못 잡음 | spec E-23 기대에 없음. 전체 실행에서 `test_ac22_streaming.py::test_ac22_2_read_write_ask_tools_stream_phases_and_done_flags`가 잡음 |
| M12 요청 실패 활동이 `CANCELLED`가 아님 | E-25(+기존 E-18) | 잡음 | |

**잡은 변이: 평가 세트 9 / 12, 평가 세트 + QA 10 / 12.** 못 잡은 둘(M6 평가 경로 밖, M11 spec 기대 밖)은 위 기존 테스트가 잡으므로 회귀 위험은 없다. 평가 세트에서도 잡게 하려면 `StreamSend`에 `todos_changed` 기대를 더할 수 있다(제안, 막지 않음).

### 5. 남은 위험

- D-1이 고쳐지기 전에는 할 일이 여럿인 `reminders` 기대가 순서·제목에 따라 헛되이 실패할 수 있다(4b 영향).
- E-26은 "보내지 않아야 할 때 보내지 않음"(이른 발송)을 평가 세트에서 보지 않는다. QA 테스트와 기존 알림 인수 테스트가 막는다.
- `brief`·`call` 경로는 4b까지 시나리오 0이다(spec 5.6.1대로). `AC26-9` 전체 통과는 4b QA에서 판정한다.

### 6. 실행 명령과 숫자

로컬(`13914e2` = Dev `5c2b2d9` + `origin/main` `facd109`, + QA 파일):

```bash
uv run pytest -q tests/harness_eval                                         # 80 passed, 1 failed (D-1), 2 xfailed
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85  # 2731 passed, 1 failed (D-1), 3 skipped (live), 644 deselected, 2 xfailed, 커버리지 99.49%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -m pg                                                         # 236 passed (PostgreSQL 16, main의 KAN-56 9c 포함)
uv run ruff check . && uv run ruff format --check .                          # 통과
```

화면 테스트는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/61 |
| CI (Dev head `ba289fd`, PR 본문) | `test` 2545 passed·3 skipped·2 xfailed, `pg` 182 passed, `ui` 407 passed, `allure-report` success |
| CI (QA 커밋 `4e5d50e`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49655196664 : `test` **failure**(2731 passed, **1 failed** = D-1 `test_ac26_9_reminders_expectation_for_several_todos_ignores_order`, 3 skipped live, 2 xfailed), `pg` success(236 passed), `ui` success(407 passed), `allure-report` success. 이 줄을 더한 보고서 커밋에서도 같은 결과를 기대(D-1이 고쳐질 때까지 `test` 실패) |
| Allure | CI artifact `allure-report`. `test_eval[E-nn]`은 KAN-37, `test_ac26_9_`는 `AC26` → KAN-55 |

### 8. 운영 환경 점검 (spec 14장)

| 항목 | 이 PR에서 | 비고 |
| --- | --- | --- |
| DB | 해당 없음 | 평가 세트는 파일 SQLite(하네스 픽스처). 앱 변경 없음 |
| 트랜잭션 격리 | 해당 없음 | 앱 변경 없음 |
| 한도 잠금 | 해당 없음 | 앱 변경 없음 |
| 여러 파드 | 해당 없음 | 앱 변경 없음 |
| 로그 | 해당 없음 | 앱 변경 없음 |
| 접근 로그 경로 | 해당 없음 | 앱 변경 없음 |
| 인덱스 만들기 | 해당 없음 | 마이그레이션 없음 |
| 비용 | `test_ac26_9_new_scenario_uses_only_fake_llm[E-23..E-29]`, `test_ac26_9_eval_sources_name_no_real_model` | 기본·CI 실행에서 유료 호출 없음(네트워크 막고 통과) |

## PR 4b KAN-55 PR #70 (평가 세트 E-30~E-36, 실행기 브리핑·통화 단계, 경로 검사 xfail 지움)

대상 브랜치 `agent/dev-KAN-55-4b`, Dev 마지막 커밋 `23e8a44`(base `origin/main` `1ea4d36` = KAN-54 8b #68, KAN-56 10b #66 포함, QA 시점에 main 그대로라 합치기 없음). spec 11장 매핑과 5.6.1 표에서 PR 4b가 가진 AC는 **`AC26-9`의 아침 브리핑·연습 통화 경로 부분과 `AC26-9` 전체 마무리**(네 새 경로 모두 시나리오 2개 이상, 4b는 브리핑 2개 이상·통화 4개 이상)다. `AC26-7`·`AC26-8`은 PR 11(KAN-54 11b, PR #69)이라 이 절의 대상이 아니다.

테스트만 바꾸는 PR(`app/` 0줄)이라 I-36 변이 검사를 했다. 애플리케이션 코드는 변이를 넣을 자리를 찾느라 `morning_brief_service.update`·`run_due`·`_send`, `repositories.MorningBriefRepository.candidates`·`claim`·`_not_done`, `policy.DECISIONS`·`PolicyGate.decide`(규칙 0), `call_rules.forbidden_category`·`_check_purpose`·`opening`, `approval_service.decide`의 통화 걸기 줄만 읽었고 기대값에는 쓰지 않았다. 평가 세트(`tests/harness_eval/scenarios.py`·`runner.py`·`test_eval.py`·`conftest.py`)는 이 PR의 산출물이라 읽었다. 기대값은 spec 5.6.1~5.6.3, 기획서 S26 `AC26-9`, 4b 진입점 이름을 정하는 KAN-54 spec(6.3 브리핑 첫 줄, W-10·W-11)과 KAN-56 spec(3.4 검사 순서와 `CALL_FORBIDDEN_PURPOSE`, 3.5 고지 문장, 3.6 금지 낱말, 4.2 규칙 0, 6.4 요약 첫 줄, 9.8 결정 알림), `CLAUDE.md` 가짜 어댑터 표(연습 어댑터, 도구 결과 읽기)에서 정했다.

### 1. 결론

**브리핑 E-30·E-31·E-36과 연습 통화 E-32~E-35는 spec 5.6.3 표대로이고 통과한다. `brief`·`call` 경로 검사의 strict xfail이 지워져 네 경로 모두 실제 검사이고, 브리핑 3개·통화 4개로 5.6.1(브리핑 ≥2, 통화 ≥4)을 채운다. 기대를 틀리게 바꾼 33가지가 모두 의도한 검사에서 실패하고, 앱 코드 변이 9개 중 평가 세트가 8개, QA 테스트를 더하면 9개 모두 잡는다. 가짜 LLM과 연습 통화 어댑터만 쓰고 네트워크 연결 0. 코드 결함 0, spec 질문 0, 하네스 요청 0. `AC26-9` 통과(4a 몫 포함 전체).** Dev가 바꾼 4a 시점 QA 검사 둘은 다시 보고 4b 상태를 증명하도록 고쳤다(2장 끝).

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC26-9` (Dev 평가) | `tests/harness_eval/test_eval.py::test_eval[E-30]`~`[E-36]` | 통과(7) | 브리핑 3, 통화 4 |
| `AC26-9` (Dev 경로 검사) | `test_ac26_9_each_new_path_has_two_scenarios[stream\|reminder\|brief\|call]` | 통과(4) | xfail 없음(spec 5.6.2) |
| `AC26-9` (spec 표) | `test_qa_ac26_9_eval_set.py::test_ac26_9_new_scenario_follows_spec_table[E-30..E-36]` | 통과(7) | E-30 `OPEN` 2개·켬·확인 두 번(둘째는 같은 날 3시간 안)·첫 줄 "아침 브리핑: 오늘 할 일 2개" 하나·LLM 0, E-31 마지막 설정 끔·알림 0·LLM 0, E-36 할 일을 모두 완료한 뒤 켬·알림 0·LLM = 대화 각본 수, E-32 사용자 턴 `request_call`(금지 낱말 없음)·결정 없음·`ASK`·승인 1·걸기 0, E-33 금지 낱말(spec 3.6 표)이 든 요청·승인 0·통화 행 0·걸기 0·`CALL_FORBIDDEN_PURPOSE`, E-34 `ONCE`·걸기 1·첫 줄 AI가 "안녕하세요,"로 시작하고 "AI 비서"·`[연습 통화] 정비소 · 문의` 요약 하나, E-35 사용자 없는 턴·`DENY`·승인 0·통화 0 |
| `AC26-9` (4b 나누기) | `test_ac26_9_pr_4b_adds_brief_and_call_scenarios` | 통과 | 5.6.1: E-30부터 `brief` ≥2(E-30·31·36), `call` ≥4(E-32~35), 다른 경로 0 |
| `AC26-9` (4a 나누기, 4b에서 다시 봄) | `test_ac26_9_pr_4a_adds_three_stream_and_four_reminder_scenarios` | 통과 | E-01~E-29만 보고 4a 몫 그대로 검사(Dev가 4b 시나리오를 뺌, 아래) |
| `AC26-9` (틀린 기대는 실패) | `test_ac26_9_wrong_expectation_fails[E-30-..E-36-...]` (33) | 통과(33) | 4장 표. 4a 28개도 그대로 통과(전체 61) |
| `AC26-9` (빠짐 없음) | `test_ac26_9_every_new_scenario_has_wrong_expectation_cases` | 통과 | E-23~E-36 모두 틀린 기대가 있음 |
| `AC26-9` (가짜만) | `test_ac26_9_new_scenario_uses_only_fake_llm[E-30..E-36]` | 통과(7) | 네트워크 막고 실행, `llm_provider == "fake"`, `container.telephony`가 `PracticeTelephony`, 가짜 LLM 호출 수 = 각본 줄 수, 각본 남음 없음 |
| `AC26-9` (도구 거절 결과) | `test_ac26_9_refused_call_returns_tool_refusal_to_assistant[E-33\|E-35]` | 통과(2) | 비서가 받은 도구 결과 `error`가 `CALL_FORBIDDEN_PURPOSE`/`TOOL_DENIED`, `approval_required` 없음, `place` 0 |
| `AC26-9` (경로 검사, 4b) | `test_ac26_9_brief_and_call_path_checks_have_no_xfail_after_pr_4b`, `test_ac26_9_brief_and_call_path_checks_pass_with_two_and_fail_with_one[brief\|call]` | 통과(3) | 네 경로 모두 표시 없는 문자열, 검사 함수에 xfail·skip 없음. 지금 세트로 통과, 꼭 2개면 통과, 1개면 실패, 다른 경로는 영향 없음 |
| `AC26-9` (모델 이름 없음, 경로 이름) | `test_ac26_9_eval_sources_name_no_real_model`, `test_ac26_9_path_check_rejects_*` | 통과(3) | 4a와 같음 |

QA 테스트 101개(4a 49 → 4b 101): 101 통과.

**Dev가 바꾼 QA 검사 둘 다시 보기(리드 요청)**:
1. `test_ac26_9_pr_4a_adds_three_stream_and_four_reminder_scenarios`: E-01~E-29만 보게 한 것은 맞다. 4a 몫(스트림 E-23~25, 알림 E-26~29, `brief`·`call` 0, 나머지 `chat`)을 그대로 증명한다. 비교 대상 이름만 `NEW_IDS_4A`로 바꿨다. 4b 몫은 새 `test_ac26_9_pr_4b_adds_brief_and_call_scenarios`가 본다(Dev 판에는 4b 개수 검사가 없었다. 경로 검사는 2개 이상만 보므로 spec 5.6.1의 통화 4개 이상을 따로 본다).
2. `test_ac26_9_brief_and_call_are_strict_xfail_until_pr_4b`: Dev 판은 xfail이 없고 지금 세트로 통과하며 `call`이 하나로 줄면 실패함은 보였지만 `brief`가 하나로 줄 때는 보지 않았고, 꼭 2개(경계)도 보지 않았고, 이름이 4a 상태("until_pr_4b")를 말했다. QA가 둘로 바꿨다: `..._have_no_xfail_after_pr_4b`(표시 없음, 순서 그대로 네 경로, 검사 함수에 xfail·skip 표시 없음)와 `..._pass_with_two_and_fail_with_one[brief|call]`(지금 통과, 꼭 2개 통과, 1개 실패, 다른 경로 영향 없음). 4a에서 이 검사가 증명한 것("xfail을 지우지 않으면 XPASS로 실패")은 4b에서는 "지웠고 실제 검사다"로 바뀌는 것이 맞다.

### 3. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. PR 본문·상태 파일 "기록할 것" 검토:
  1. E-31 "끔(또는 `OPEN` 없음)"을 E-31(켰다가 끔)과 E-36(완료한 할 일만)으로 나눔: 둘 다 spec 표 내용이고 브리핑 3개로 2개 이상을 넘는다. 동의. id가 E-35 다음 E-36인 것은 spec 5.6.3 문구 맞추기(리드 ①)에 함께 적으면 된다.
  2. 평가 세트 `settings`에 `calling_enabled=True`: E-01~E-29 결과 같음(평가 세트 전체 통과), 연습 어댑터뿐(위 `PracticeTelephony` 검사). 동의.
  3. E-32·E-35에 `RunCalls(60)`을 더함: 승인 전·거절 뒤 통화 작업이 돌아도 걸지 않음까지 봐서 spec보다 강함. 동의.
  4. E-33 활동 기록 판단 `ASK` + 결과 `CALL_FORBIDDEN_PURPOSE`: 승인 요청 0·통화 0·도구 거절 결과는 spec 표대로이고 비서가 받은 도구 결과도 거절 코드임을 QA가 따로 확인했다. 판단 칸 값은 KAN-56 몫(기존 동작)이라 이 PR 범위 밖.
  5. E-34 "요약 알림 메시지 1": 결정 알림 "연습 통화를 걸었어요: 정비소"(KAN-56 9.8)와 요약 `[연습 통화] …`를 `notice_heads`로 따로 봄. 요약이 둘이면 실패함을 `E-34-two-summaries`로 확인. 동의.
- 하네스 요청: 없음.
- 참고(막지 않음): KAN-56 spec 20장의 "통화 평가(금지 용도 요청에 도구를 부르지 않음, 허용 요청에 `request_call`)"는 모델 판단이라 가짜 LLM 평가 세트로는 볼 수 없다. 이 PR은 서버 쪽(도구를 불렀을 때의 막음·승인·고지)을 본다.

### 4. 변이 검사 (I-36)

**(가) 기대 변이**: 새 시나리오 7개에 기대나 단계를 하나씩 틀리게 바꾼 33가지(`WRONG` 표, QA 테스트로 남김). **잡은 변이 33 / 33.** 각 실패가 의도한 검사에서 났는지 오류 위치와 문구로 하나씩 확인했다(예: `E-30-sent-twice`는 `notice_heads`가 하나뿐이라, `E-33-allowed-purpose`는 결과 코드가 `APPROVAL_PENDING`이라, `E-34-opening`은 첫 줄이 고지 문장이라 실패). 단계 변이: E-30 켬 → 끔, E-30 같은 날 13:00 확인(늦음), E-30 11:00 브리핑을 12:00에 켜고 12:01 확인(W-10, 4장 (나) B4 대응), E-31 끄기 빼기, E-36 완료 빼기, E-33 허용 용도로, E-34 거부·5초 뒤 확인(끝나기 전), E-35 사용자 턴.

**(나) 앱 코드 변이**: 하나씩 넣고 `tests/harness_eval/test_eval.py`와 QA 파일을 돌린 뒤 `git checkout`으로 되돌렸다(커밋 안 함, 작업 트리에 `app/` 변경 없음 확인). 리드 요청(Dev가 말한 브리핑·통화 규칙 깨기 중 둘 이상 직접 확인)은 B1·B2·B3·C1·C2·C3·C4로 했다.

| 변이 | 평가 세트(E-30~36) | QA 테스트 | 비고 |
| --- | --- | --- | --- |
| B1 브리핑 하루 한 번 깨짐(`_not_done`을 `<=`로, 오늘 잡은 줄도 후보) | E-30 | 잡음 | 둘째 확인이 다시 보냄 |
| B2 `OPEN` 0개도 보냄(W-11) | E-36 | 잡음 | |
| B3 끈 사용자도 후보·잡기(`enabled` 조건 바꿈) | E-31 | 잡음 | |
| B4 켠 날 시각이 지났어도 그날을 잡지 않음(W-10) | **못 잡음** | 잡음(`[E-30-set-after-time]`) | spec 표 시나리오는 다음 날 08:00에 확인해 지나가지 않음(Dev 기록과 같음). 기존 `test_ac25_morning_brief.py`도 봄 |
| C1 규칙 0 없앰(사용자 없는 턴 통화) | E-35 | 잡음 | |
| C2 금지 용도 검사 없앰 | E-33 | 잡음 | |
| C3 고지 문장에서 "AI" 뺌 | E-34 | 잡음 | |
| C4 승인 뒤 걸지 않음(`approval_service`의 `place` 줄) | E-34 | 잡음 | |
| C5 `request_call` 판단 `ASK` → `ALLOW` | E-32·33·34 | 잡음 | |

**잡은 변이: 평가 세트 8 / 9, 평가 세트 + QA 9 / 9.**

### 5. 남은 위험

- 평가 세트는 서버 쪽만 본다. 모델이 금지 용도 요청에 도구를 부르지 않는지(시스템 프롬프트 4.6)는 실제 모델 평가(live)의 몫이고 이 PR은 다루지 않는다.
- E-30은 브리핑 본문 둘째 줄부터(기한 지남·오늘 마감 나누기)는 보지 않고 첫 줄 개수만 본다. 본문 규칙은 KAN-54 `AC25-1` 인수 테스트가 본다.
- 통화는 `answer` 각본(문의) 하나만 지난다. 다른 각본·끊기·내가 받기·30일 지우기는 KAN-56 인수 테스트가 본다.

### 6. 실행 명령과 숫자

로컬(Dev `23e8a44` + QA 파일, `origin/main` `1ea4d36` 그대로):

```bash
uv run pytest -q tests/harness_eval                                         # 143 passed (평가 42 + QA 101)
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85  # 3732 passed, 3 skipped (live), 914 deselected, 커버리지 99.56%
uv run ruff check . && uv run ruff format --check .                          # 통과
```

xfail 0, skip은 live 3개뿐. `pg`·`ui`는 이 PR이 앱·화면을 바꾸지 않아 CI 결과로 본다.

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/70 |
| CI (Dev head `dd80fc3`, 상태 파일) | `test` 3680 passed·3 skipped, `pg` 439 passed, `ui` 474 passed, `allure-report` success |
| CI (QA 커밋) | https://github.com/psk84/sdlc-prototype1/actions/runs/49747830391 (`c6ab381`): `test` success(3732 passed, 3 skipped live, xfail 0; perf 1 passed), `pg` success(439 passed), `ui` success(474 passed), `allure-report` success. 이 줄을 더한 보고서 커밋도 같은 결과를 기대(문서만 바뀜) |
| Allure | CI artifact `allure-report`. `test_eval[E-nn]`은 KAN-37, `test_ac26_9_`는 `AC26` → KAN-55 |

### 8. 운영 환경 점검 (spec 14장)

| 항목 | 이 PR에서 | 비고 |
| --- | --- | --- |
| DB | 해당 없음 | 평가 세트는 파일 SQLite(하네스 픽스처). 앱 변경 없음 |
| 트랜잭션 격리 | 해당 없음 | 앱 변경 없음 |
| 한도 잠금 | 해당 없음 | 앱 변경 없음 |
| 여러 파드 | 해당 없음 | 앱 변경 없음 |
| 로그 | 해당 없음 | 앱 변경 없음 |
| 접근 로그 경로 | 해당 없음 | 앱 변경 없음 |
| 인덱스 만들기 | 해당 없음 | 마이그레이션 없음 |
| 비용 | `test_ac26_9_new_scenario_uses_only_fake_llm[E-30..E-36]`, `test_ac26_9_eval_sources_name_no_real_model` | 기본·CI 실행에서 유료 LLM 호출·실제 통화 없음(네트워크 막고 통과, 통화는 `PracticeTelephony`) |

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

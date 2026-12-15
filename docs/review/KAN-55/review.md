# KAN-55 리뷰 (스프린트 6, 품질 트랙: S26 품질 보강)

작성: Review Agent · skill reviewer 0.8.3 · 기준: `docs/specs/KAN-55/spec.md`(G2 위임 검토 반영본), `docs/specs/sprint6-g2-review.md`(G-4·G-6·G-20·G-21), `docs/planning/01-requirements.md` S26 `AC26-1`, 계획서 DS-6, `CLAUDE.md` 규칙, `docs/qa/KAN-55/qa-report.md` "PR 1" 절. KAN-55의 PR마다 절로 더한다.

## PR 1 KAN-55 PostgreSQL CI 잡, `pg` 표시, `db` fixture, 테스트 도우미 (PR #56, `agent/dev-KAN-55-1`, 중간 PR)

리뷰 시작 커밋 `8b0e43c`(Dev `bc4e9b7` + QA 2커밋). 시작 시점 CI `test`·`pg`·`ui`·`allure-report`·`build` 모두 성공, PR은 충돌 없이 합칠 수 있음(`mergeable: true`, base `main`). 리뷰한 diff는 `git diff origin/main...HEAD`.

### 1. 결론

**merge 가능.** spec 5.1(5.1.1 CI 잡, 5.1.2 표시, 5.1.3 fixture·도우미, 5.1.4 대상 파일)과 11.1 기존 테스트 기대 변경대로다. `app/` 변경 0줄, 비밀값 없음(`ci.yml`에는 서비스 컨테이너 안에서만 쓰는 버리는 암호 `postgres`뿐). 경미 2건은 이 PR에서 고쳤다: R-1(`pg` 실행에서 `TEST_PG_URL` 없음 말고 다른 사유의 건너뜀은 잡을 실패시키지 않아 spec 5.1.2 "건너뜀 0"이 반만 강제됨), R-2(`docs/HANDOFF.md` 테스트 명령 두 줄에 `not pg` 없음). 차단 0, 주요 0, 사람 결정 항목 없음(SQ-1 운영 주 버전, SQ-5 필수 검사는 막지 않는 사람 확인). Dev 해석으로 spec을 고친 수 **0**. D-4 중간 PR 조건을 채운다(merge는 리드).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `tests/conftest.py` (없던 훅), `tests/pg.py` | spec 5.1.2 "CI `pg` 잡에서는 건너뜀이 0개여야 한다", 5.1.4 | 건너뜀 막기가 도달 검사(`test_ac26_1_pg_url_is_reachable`) 하나라 `TEST_PG_URL`이 없을 때만 잡이 실패했다. `TEST_PG_URL`이 있는데 `pg` 테스트가 다른 사유로 건너뛰면(나중에 들어올 `skipif`·`importorskip` 등) `-rs` 로그에만 남고 잡은 초록이었다. 임시 `pg` 테스트에 `pytest.skip`을 넣어 `5 passed, 1 skipped`·종료 0을 확인했다. 지금은 그런 건너뜀이 없다(CI·로컬 0) | `tests.pg.skips_fail_pg_run` + `tests/conftest.py` `pytest_sessionfinish`: 표시 식이 정확히 `pg`이고 `TEST_PG_URL`이 있는 실행에서 건너뜀이 1개 이상이면 종료 코드 1과 한 줄 안내. URL이 없을 때(W-10, 도달 검사가 실패를 맡음)와 기본·`live` 실행은 그대로. 단위 테스트 `test_ac26_1_skips_fail_only_a_pg_run_with_test_pg_url`. 같은 임시 테스트로 종료 1, 없는 URL 종료 1(도달 검사), `-m live` 3 skipped 종료 0을 확인(`c85ebeb`) |
| R-2 | 경미 | `docs/HANDOFF.md:129`, `:141` | spec 5.1.1·5.1.2, PR "기록할 것" | 테스트 명령 줄이 `-m "not ui and not perf"`, addopts 설명이 `not ui and not perf and not live`로 옛 문장이었다 | 129행을 CI `test` 잡 명령으로 고치고 `-m pg` 명령을 더함, 141행에 `and not pg`(`4a91c6d`). 다른 문서에 같은 옛 명령은 없음(검색) |
| R-3 | 제안 | `tests/unit/test_send_lease_repository.py:162-166` | 없음 | `_race`가 `join(10)` 뒤 스레드가 살아 있는지 보지 않는다. 멈추면 결과 수가 모자라 단언이 실패하므로 거짓 통과는 아니지만, 실패 문구가 원인을 가린다 | 기록 |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 1. 결정 요약 (PostgreSQL CI, 대상 테스트) | 맞음 | 새 잡 `pg`, `postgres:16`, `test` 잡은 `not pg`로 SQLite. 저장소 단위 3개 파일(G-6), 마이그레이션, 동시성 인수 4개 파일이 `[sqlite]`·`[pg]` 둘로 돈다 |
| 2. 바뀌는 파일 (PR 1 몫) | 맞음 | `ci.yml`, `pyproject.toml`, `tests/pg.py`, `tests/conftest.py`, `tests/allure_support.py`. 표 밖 `tests/unit/test_pg_helpers.py`(테스트만)는 PR 본문 "다르게 한 점" 3 |
| 5.1.1 CI 잡 | 맞음 | 서비스 `postgres:16`, `POSTGRES_PASSWORD: postgres`(버리는 값, `secrets.` 없음), `pg_isready` 준비 검사, `TEST_PG_URL` 잡 env, `uv sync --locked` → `uv run pytest -m pg -rs`, `allure-results-pg` 14일 `if: always()`, `allure-report` `needs: [test, ui, pg]`. `test` 잡 실행 줄 `-m "not ui and not perf and not pg" --cov --cov-fail-under=85`. 잡에 `if:`·`continue-on-error`·`\|\|` 없음(실패를 숨길 길 없음). `PYTEST_ADDOPTS`에 Jira 링크 패턴을 더한 것은 `test_ac33_1_*` 규칙(세 잡 같음)을 따른 것(PR 본문 4) |
| 5.1.2 표시 | 맞음 (R-1 보강) | `markers`에 `pg`, `addopts`에 `not pg`. 명령줄 `-m pg`가 addopts를 덮어 82개를 모은다. URL 없으면 `pytest.skip("TEST_PG_URL 없음")`. "건너뜀 0"은 R-1로 모든 사유에 강제 |
| 5.1.3 fixture와 도우미 | 맞음 | `db`: `[sqlite]` 임시 파일, `[pg]` `pg_url`(`pg` 표시). `pg_url`: AUTOCOMMIT 관리 엔진으로 `CREATE DATABASE t_<hex12>`, 끝나면 `DROP DATABASE IF EXISTS ... WITH (FORCE)`(finally라 테스트 실패에도 지움). 앱 엔진은 `app` fixture 정리(`dispose`)가 `db`보다 먼저 돌고, 남은 연결은 FORCE가 끊는다. `pg` 전체 실행 뒤 남은 `t_` 데이터베이스 0개를 확인. `memory_or_pg`: sqlite는 이전처럼 메모리, 둘 다 `run_migrations`. `wait_for_lock_wait`: `pg_stat_activity` `wait_event_type='Lock'` 폴링(고정 sleep 없음, 5초 상한). `hold_message_insert`: 다음 `seq`로 `notice`를 넣고 커밋 안 함, `commit`·`rollback`, 그냥 나가면 롤백. 도우미 테스트가 커밋(상대 `SeqConflictError`)·롤백(상대 성공)·열린 채 나감·시간 초과를 본다. 인수 테스트는 `Settings(..., database_url=db)`만 바꿈(I-28 "준비만 바뀜") |
| 5.1.3 끝 (한 스레드 두 세션 테스트) | 맞음 | Dev는 `test_insert_race_...`·`test_takeover_race_...`가 한 세션 재현이라 SQLite 전용으로 나누지 않고 PostgreSQL에서도 돌렸다. 조건("한 스레드에서 두 세션을 번갈아 쓰는")에 들지 않으므로 spec 뜻과 맞다. 스레드 판 `pg` 테스트 2개(각 10회, 둘 중 하나만 이김)도 있다(리드 ①로 기록됨) |
| 5.1.4 대상 테스트 | 맞음 | 7개 파일 모두 `[sqlite]`마다 `[pg]` 짝(QA 모으기 검사). `test_migrations.py` 그대로. `test_migrations_pg.py`: 메타데이터 비교(칼럼·인덱스 이름), `downgrade base`→`upgrade head` 왕복, 두 번 실행(데이터 유지), 두 스레드 동시 `run_migrations`(`alembic_version` 한 줄, 둘 다 예외 없음, 권고 잠금 `23_0001`은 `migrate.py:32`의 `pg_advisory_xact_lock`), 도달 검사. `test_ci_pg.py` 글자 검사 5개. PostgreSQL에서 실패한 기존 테스트 없음 → 앱 수정·xfail 없음(5.1.4 끝 문단) |
| 7. 포트 | 해당 없음 | PR 3 |
| 8.1 마이그레이션 | 해당 없음 | PR 3. `test_migrations.py` HEAD 상수 그대로 |
| 8.2 경합 표 | 맞음 (PR 1 행) | "마이그레이션 동시 실행" `test_ac26_1_concurrent_run_migrations`, "기존 경합" 같은 테스트 `[pg]`. 나머지 행은 PR 2·3 |
| 10. 환경 변수 | 맞음 | `TEST_PG_URL`은 테스트·CI만(`tests/pg.py`, `pg` 잡 env). 앱 `Settings`·`.env.example` 변경 없음 |
| 11. AC 매핑 (`AC26-1`) | 맞음 | `test_ci_pg.py::test_ac26_1_*`, `test_migrations_pg.py::test_ac26_1_*`, 도달 검사, 5.1.4 파일들의 `[pg]`, QA `test_qa_ac26_1_pg_ci.py` 15개. `JIRA_KEYS`에 `"AC26": "KAN-55"`, 라벨 테스트에 `[pg]` 매개변수를 떼는 경우 포함 |
| 11.1 기존 테스트 영향 | 맞음 | `test_allure_ci.py` 5곳 모두 "기대 바뀜" 주석과 함께 spec 표대로(`needs`, 14일 4개, addopts, `test` 실행 줄, `("test","ui","pg")`). 5.1.4 파일은 준비만 바뀜. 나머지 행은 PR 3·11 |
| 12. 로그 | 맞음 | 새 앱 로그 없음. 데이터베이스 이름 `t_<hex12>`에 사용자 정보 없음 |
| 13. 비기능 (CI 시간) | 맞음 | `pg` 잡 43초(`8b0e43c` 실행, 13:30:01~13:30:44), `test`와 병렬. 5분 기준(W-9) 안 |
| 15. 실행 명령 | 맞음 (R-2) | `CLAUDE.md` 6장, `README.md`, 이제 `docs/HANDOFF.md`도 같은 명령 |
| 16. PR 분할 (PR 1) | 맞음 | 작업 순서 ①~⑥. `pyproject.toml`을 ①로 당긴 것은 커밋마다 전체 통과 규칙 때문(리드 ①로 기록됨). 다른 트랙과 파일 겹침 없음 |
| 17. W-9·W-10 | 맞음 | 테스트마다 새 데이터베이스, 로컬은 URL 없으면 건너뜀 |
| 18.1 SQ-1·SQ-5 | 사람 확인 (막지 않음) | 운영 RDS 주 버전, `pg` 필수 검사 설정. G2 검토 G-20·G-21 |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **0줄**(`git diff --numstat origin/main...HEAD -- app/` 빈 결과). spec 16장 PR 1 예상 0줄, 예상 대비 배수 **해당 없음(0 ÷ 0, 둘 다 0)**. D-9 400 안. 참고: 테스트·CI 약 1,000줄 추가(spec 예상 약 350의 약 2.9배, QA 383줄·도우미 검사·두 세션 경합 포함, D-9 기준 밖) |
| **14. 운영 환경에서 달라지는 것: DB** | 사람 확인 | CI·테스트 서버 16(QA `test_ac26_1_pg_server_major_matches_ci_image`, 로컬 16.15). 운영 RDS 주 버전 미확인(SQ-1). 다르면 `ci.yml` 이미지 한 줄과 QA `EXPECTED_PG_MAJOR` |
| **14: 트랜잭션 격리** | 맞음 (PR 1 범위) | 기존 동시성 인수 테스트 `[pg]`(READ COMMITTED)와 두 세션 경합 테스트 통과. 새 경합(5.3.1 B·C, 순번 충돌)은 PR 2·3 |
| **14: 한도 잠금** | 해당 없음 | PR 3 |
| **14: 여러 파드** | 맞음 | `test_ac26_1_concurrent_run_migrations`(Dev, 잠금 줄을 빼면 실패함을 PR 본문에 확인), QA 두 앱 동시 시작 |
| **14: 로그, 접근 로그 경로, 인덱스 만들기** | 해당 없음 | PR 3 |
| **14: 비용** | 맞음 | `pg` 잡은 서비스 컨테이너만, 키·외부 호출 없음 |

#### 지시 초점 확인

- **`pg` 잡이 조용히 통과하지 못하는가**: (가) `TEST_PG_URL` 없음/오타 → 도달 검사 실패(없음) 또는 fixture 연결 오류(오타)로 실패. (나) `-m pg`로 모인 테스트가 0개 → pytest 종료 5로 실패. (다) 모음 오류 → 종료 2. (라) 다른 사유의 건너뜀 → 리뷰 전에는 통과, R-1로 실패. (마) 잡 단위 `if:`·`continue-on-error`·`||` 없음(QA·Dev 글자 검사). (바) xfail: spec 5.1.4는 `xfail(strict=True)`만 허용하고 지금 0개. strict가 아닌 xfail은 막지 않으므로 PR 2·3 리뷰에서 본다.
- **테스트마다 DB 정리**: 위 5.1.3 행. finally의 `DROP ... WITH (FORCE)`, 전체 실행 뒤 남은 `t_` 0개.
- **두 백엔드에서 fixture가 맞는가**: `[sqlite]` 인수 테스트는 이전과 같은 임시 파일 URL, 저장소 단위는 이전과 같은 메모리 SQLite. `[pg]`는 마이그레이션된 빈 데이터베이스(QA가 public 테이블 0개에서 시작, 앞 테스트 데이터베이스가 지워짐을 확인). `db`를 쓰는 테스트는 `[pg]`가 `pg` 표시라 기본 실행에 0개.
- **비밀값**: `ci.yml` 새 줄에 `secrets.` 없음, 암호는 버리는 값 `postgres` 하나(spec 5.1.1·10장, 주석으로 표시). 모델 이름·키 없음.
- **I-31**: 새 코드에 uuid `id`로 순서를 정하는 정렬 없음(`ORDER BY seq`만).

#### 정책서 확인

| POL | 결과 |
| --- | --- |
| POL-16·17 (로그·개인정보) | 새 앱 로그 없음. 테스트 데이터베이스 이름에 사용자 정보 없음 |
| POL-50·51·52·54 | 이 PR 범위 밖(앱 변경 없음). PR 3·4에서 |

### 4. QA spec 질문·하네스 요청 처리

QA spec 질문 0, 하네스 요청 0. QA가 적은 막힌 곳(로컬 PostgreSQL을 직접 켜고 암호를 맞춤)은 `CLAUDE.md` 6장 docker 명령으로 이미 안내돼 있어 고칠 것 없음. QA 남은 위험 중 `docs/HANDOFF.md`는 R-2로 처리.

### 5. 남은 위험, merge 전에 사람이 볼 것

- **SQ-5**: `AC26-1` "통과해야 merge할 수 있다"는 GitHub 필수 검사에 `pg`를 넣어야 저장소가 강제한다. G3 규칙("모든 CI 잡 통과")으로 agent merge는 막히지만, 사람의 직접 merge는 설정에 달림(QA는 권한이 없어 확인 못 함).
- **SQ-1**: 운영 RDS 주 버전이 16이 아니면 이미지 한 줄을 바꾼다.
- R-1 훅은 표시 식이 정확히 `pg`일 때만 건너뜀을 실패로 본다(CI 실행 줄과 같음). `-m "pg and ..."`처럼 바꿔 돌리면 이전처럼 도달 검사만 남는다. CI 줄을 바꿀 때 `test_ci_pg.py`가 먼저 실패하므로 놓치지 않는다.

### 6. G5 보고

결론 merge 가능. 고친 지적 2(경미), 남은 지적 0(제안 1 기록), 사람 결정 0, 사람 확인 2(SQ-1·SQ-5, 막지 않음). merge 방법 squash(`KAN-55: PostgreSQL CI 잡, pg 표시, db fixture (#56)`). 중간 PR이라 D-4 조건(결론 merge 가능, 사람 결정 없음, CI 통과, 충돌 없음)을 채운다. merge 뒤: 리드가 상태 파일의 "기록할 것"을 공용 표로 모음, KAN-55 PR 2·3이 이 도우미(`hold_message_insert`, `wait_for_lock_wait`, `db`)를 쓴다. 리드 수정 커밋 없음(I-44). main 최근 워크플로: `CI`·`deploy` `80c5ea4` 성공(그 앞 `f498f33` CI 실패는 다음 커밋에서 회복).

### 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/56 |
| 리뷰 시작 CI (`8b0e43c`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49551462465 : `test`·`pg`·`ui`·`allure-report` 성공 |
| 리뷰 수정 CI (`4a91c6d`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49555986012 : `test` 성공(1805 passed, 3 skipped live, perf 1 passed), `pg` 성공(82 passed, 건너뜀 0, 49초), `ui` 성공(407 passed), `allure-report` 성공. `image-build` 성공. 이 보고서 커밋의 CI도 다시 확인 |
| 로컬 (리뷰 수정 뒤) | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 1805 passed, 3 skipped(live), 490 deselected, 커버리지 99.43%. `TEST_PG_URL=... uv run pytest -m pg -rs`(PostgreSQL 16.15): 82 passed, 건너뜀 0. `uv run pytest`: 1805 passed. ruff 통과 |
| Allure | 위 실행의 artifact `allure-report`(`allure-results-pg` 포함), `AC26` → KAN-55 |
| 흔들린 테스트 (I-42) | 없음. 이 브랜치의 CI 실행 모두 1회차 성공 |

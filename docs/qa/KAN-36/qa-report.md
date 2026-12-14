# QA 보고서: KAN-36 spec (KAN-36·KAN-37·KAN-38)

이 spec(`docs/specs/KAN-36/spec.md`)은 PR 6개로 나뉜다(spec 9장 분할 계획). PR마다 아래에 절을 하나씩 더한다.

## PR 1/6 KAN-38 (PR #28)

작성: QA Agent · 2026-12-14 · 대상: PR #28 (`agent/dev-KAN-38`, PR 1/6, 중간 PR) · Jira: KAN-38 · 기준: spec `docs/specs/KAN-36/spec.md` 6장(6.1 R-5, 6.2 R-6), 8장 R-5·R-6 행, 정책서 POL-8·POL-39, `docs/specs/KAN-23/spec.md`(전송 표시 만료 60초)

### 1. 결론

PR 1 범위 항목 **2개 중 2개 통과**(R-5, R-6). 새 인수 테스트 4개(R-6 3개, R-5 1개) 모두 통과. 코드 결함 0건, spec 질문 0건(참고 1건), 하네스 요청 0건(참고 2건).

QA는 애플리케이션 코드(`app/`)와 Dev의 단위·API 테스트 코드를 읽지 않았다. 기대값은 위 문서에서만 가져왔고, 하네스는 `tests/conftest.py`, `tests/acceptance/helpers.py`, CLAUDE.md 7장 "가짜 어댑터 사용법"(파일 SQLite `settings` 덮기, `FakeStep(wait=threading.Event())`, `SendLeaseRow`, `ActivityRecordRow`), PR #28 본문 "QA에 넘길 것"에 적힌 방법만 썼다. Dev 테스트는 `pytest -k`로 이름만 골라 실행했다.

새 테스트가 이 PR의 변경을 실제로 가르는지 보려고, 같은 테스트 파일을 main(`f6fcd6a`, 이 PR 전) 작업 트리에 복사해 돌렸다. 4개 모두 실패했다(첫 요청이 표시를 잃어도 201로 저장됨, R-5에서는 활동 기록 저장 실패 대신 `send lease release failed`가 나고 표시가 남음). PR 브랜치에서는 4개 모두 통과한다.

### 2. 항목별 결과

새 테스트 파일: `tests/acceptance/test_h_lease_ownership.py`(4개). 공통: 파일 SQLite(임시 경로), 모든 스레드·조건 대기 상한 5초(FakeStep 자체 상한 10초보다 짧음), 만료는 `clock.advance(seconds=61)`(만료 60초 + 1).

| 항목 | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| R-6 (spec 6.2, 8장 R-6 행) | `test_r6_first_request_that_lost_its_lease_saves_nothing_and_returns_503` | 통과 | 첫 요청: 각본 `add_todo("우유 사기")` → 두 번째 LLM 호출에서 `FakeStep(wait)`로 막음. `clock.advance(seconds=61)` 뒤 같은 사용자 두 번째 요청(각본 `add_todo("빵 사기")` → 텍스트) 201. 첫 요청을 놓으면 503 `LLM_UNAVAILABLE`. 할 일은 "빵 사기" 하나, 사용자 메시지는 두 번째 것만, 비서 메시지도 두 번째 것만(POL-8). 활동 기록은 요청 2개: 우유 사기 `CANCELLED`, 빵 사기 `APPLIED`(대상 id = 저장된 할 일). 로그 `apply aborted reason=lease_lost`(spec 6.2). 끝나면 전송 표시 0개, 다시 보내면 201 |
| R-6 (6.2 "lease_id가 다르면 아무것도 지우지 않는다") | `test_r6_failed_first_request_does_not_release_the_second_requests_lease` | 통과 | 두 번째 요청도 LLM에서 막아 둔 채 첫 요청을 놓음 → 첫 요청 503, 전송 표시 1개 남음, 같은 사용자 세 번째 요청 409 `SEND_IN_PROGRESS`(POL-39). 두 번째 요청을 놓으면 201, 할 일 "빵 사기" 하나, 표시 0개 |
| R-6 (6.2 `holds`의 `expires_at > now`) | `test_r6_request_whose_lease_expired_without_takeover_also_returns_503` | 통과 | 표시가 만료됐지만 아무도 가져가지 않은 경우도 소유가 아니다 → 503, 할 일 0개, 메시지 0개, 활동 기록 1건 `CANCELLED`, 표시 0개, 다시 보내면 201 |
| R-5 (spec 6.1, 8장 R-5 행) | `test_r5_activity_save_failure_still_releases_lease_so_next_send_is_201` | 통과 | 각본 `add_todo` → `FakeStep(wait, error=TimeoutError())`. 첫 요청이 LLM에서 기다리는 동안 문서에 적힌 `ActivityRecordRow`의 테이블을 지워 활동 기록 저장을 실패시키고, 응답 뒤 테이블을 다시 만듦. 응답 503 `LLM_UNAVAILABLE`, 경고 로그 `activity save failed`(6.1-2, 저장이 실제로 실패했다는 확인), 전송 표시 0개, 할 일 0개, 시계를 움직이지 않은 다음 전송 201(409 아님) |
| R-5 (Dev) | Dev `tests/unit/test_chat_service_stages.py::test_r5_lease_released_even_when_activity_save_fails` | 통과 | 이름으로만 실행 |
| R-6 (Dev) | Dev `tests/unit/test_chat_service_stages.py::test_r6_apply_aborts_when_lease_was_taken_over`, `tests/unit/test_send_lease_repository.py::test_holds_only_own_unexpired_lease` | 통과 | 이름으로만 실행 |
| 회귀 | 기존 인수 테스트 181개, 전체 `uv run pytest -q` | 통과 | 기존 인수 테스트 파일은 이 PR에서 바뀌지 않았다 |

### 3. 결함과 질문

- 코드 결함: 없음.
- spec 질문: 없음. 참고 1건(G4 조건 아님):
  - spec 8장 R-5 행은 테스트 위치를 `tests/unit/test_chat_failure_release.py`로 적었지만 그 파일은 없고, Dev 테스트는 `tests/unit/test_chat_service_stages.py::test_r5_*`에 있다(PR 본문 "새 테스트"에 적힘). 위치만 다르고 검증 내용(503 뒤 바로 다음 전송 201)은 QA 인수 테스트로도 확인했다. Review가 spec 결정 기록에 남길지 판단한다.
- 하네스 요청: 없음. 아래는 막히지 않은 참고 사항이다(G4 조건 아님).
  - R-5의 "활동 기록 저장 실패"는 spec이 Dev 단위 테스트(저장소 `add_many` monkeypatch)로 매핑했다. QA는 앱 내부를 보지 않고 재현하려고 `ActivityRecordRow.__table__`을 `container.engine`에서 잠시 지우는 방법을 썼다. 이 방법은 테이블 이름·ORM이 바뀌면 같이 고쳐야 한다. 실패 주입용 하네스(예: 활동 기록 저장소를 실패하게 하는 픽스처)가 생기면 그쪽으로 바꾸는 편이 낫다.
  - Allure 분류(`tests/allure_support.py`)는 테스트 이름 `test_acN_M_`, `test_hN_`만 story로 잡는다. `test_r5_`, `test_r6_`는 story·Jira 링크 없이 `QA 인수` 층에만 들어간다(I-25 새 스토리 → 리포트 매핑 표). KAN-38을 리포트에 묶으려면 매핑에 한 줄이 필요하다.

### 4. 남은 위험

- 동시성은 SQLite 파일 DB, 한 프로세스 안의 스레드로만 확인했다. 운영 PostgreSQL·여러 파드에서 표시가 넘어가는 경쟁은 CI에 PostgreSQL이 없어 확인하지 않았다.
- R-6에서 첫 요청이 503이 된 원인이 "표시를 잃음"인지 "다른 이유의 실패"인지는 공개 인터페이스로 가를 수 없어, spec 6.2의 로그 줄 `apply aborted reason=lease_lost`로 확인했다(첫 테스트).
- R-5의 실패 주입은 테이블을 지우는 방식이라, 적용·실패 처리 외의 단계(준비 단계)가 활동 기록 테이블을 읽게 바뀌면 이 테스트는 다른 이유로 실패할 수 있다. 그때는 위 하네스 참고처럼 실패 주입 방법을 바꾼다.
- 로컬에서 새 파일과 기존 동시성 파일(15개)을 15번 반복 실행해 15번 모두 통과했다(흔들림 없음). 실행 시간은 파일당 0.5초 안팎이다.

### 5. 실행 명령과 숫자

- `uv run pytest -q tests/acceptance/test_h_lease_ownership.py` → 4 passed (0.43s)
- 위 파일 + `tests/acceptance/test_h_harness_concurrency.py` 15번 반복 → 15번 모두 15 passed
- 같은 파일을 main(`f6fcd6a`) 작업 트리에서 테스트별로 실행 → 4개 모두 failed (이 PR 전 동작을 가른다는 확인)
- `uv run pytest -q -k "test_r5 or test_r6 or test_holds_only_own_unexpired_lease" tests/unit tests/api` → 3 passed, 444 deselected (Dev 테스트, 이름으로만)
- `uv run pytest -q tests/acceptance` → 185 passed
- `uv run pytest -q` → 631 passed, 1 skipped, 85 deselected (Dev 627 + QA 4)
- `uv run ruff check . && uv run ruff format --check .` → 통과

### 6. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/28 |
| CI 실행 (QA 커밋 `5ca4c9d`) | CI https://github.com/psk84/sdlc-prototype1/actions/runs/49200703125 (`test`, `ui`, `allure-report` 모두 success), image-build https://github.com/psk84/sdlc-prototype1/actions/runs/49200703218 (success). PR #28의 Checks 탭에서도 본다 |
| Allure 리포트 | 위 CI 실행의 artifact `allure-report`(14일, `gh run download 49200703125 -n allure-report`), PR 요약 댓글 |

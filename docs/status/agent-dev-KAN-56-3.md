# agent/dev-KAN-56-3 (KAN-56, PR 9c)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-15), PR 열림. CI 확인 뒤 G3 |
| 담은 것 | spec 5.1(`ApprovalOut`의 `kind`·`choices`·`call`), 5.2(통화 승인 결정 표), 6.1(다시 검사 → 잡기·막기, 거부, `_apply_with_retry` 재사용, 한 통 색인 충돌이면 새 트랜잭션에서 한 번 더), 6.2(같은 요청 안에서 걸기 1~4), 6.7 알림 일부(걸었어요·거부·막힘), 7.2 연습 어댑터 `place` 뼈대(`queue`, `place_should_fail`, 표식 `practice:{각본}:{call_id}`), 10.4 경합 #1~#3·#6 |
| 커밋 | 스키마 `89e9a99` → 승인 분기 `fe269f8` → 걸기 `44e5f00` (spec 18장 커밋 단위) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 2536 passed, 3 skipped(실제 API 키 없는 live 3개, 원래부터), 595 deselected, 커버리지 99.50%. `-m pg`(로컬 PostgreSQL 16, `TEST_PG_URL`): 187 passed, 건너뜀 0. 새 테스트 파일: `tests/api/test_call_approval_card.py`, `test_call_approval_decision.py`, `test_call_approval_races.py`, `test_call_approval_races_pg.py`, `tests/unit/test_practice_telephony.py`, `test_call_notices.py`, `test_approval_service_calls.py`, `test_call_place.py` |
| 크기 | `app/` 614줄 추가, 36줄 삭제 (spec 예상 약 250, 2.5배, 400 넘음). 빈 줄 84·docstring 약 63·주석 7을 빼면 약 460. 커밋 경계: 스키마 187 / 승인 분기 180 / 걸기 256 |
| 마이그레이션 | 없음 (spec대로 9c는 새 칼럼·테이블 없음) |
| 남은 일 | 10a: 6.2의 5(`advance` 한 번), 6.3 통화 작업, 6.4 `_end` 일반화(받아쓰기·요약 표 전체), 7.2 각본 줄(`events`). 10b: 끊기·내가 받기 API(지금은 경합 #6을 저장소로 상태를 바꿔 시험) |
| QA | 2026-12-15 QA 끝(Dev `81b6201` 기준, `origin/main` `9c54566`은 이미 들어 있음). 인수 테스트 64개 더함: `tests/acceptance/test_ac27_call_request.py` 9c 절(로컬 48 + `pg` 3), 새 `tests/acceptance/test_ac27_call_races.py`(로컬 6 + `pg` 7, 10.4 #1~#3). 9c 범위 `AC27-1`(카드)·`AC27-2`(허용·거부·만료·`CONVERSATION` 400·걸기 실패 `PLACE_FAILED` 200)·`AC27-4`(승인 때)·`AC27-8`(승인 때)와 경합 #1~#3 모두 통과. 코드 결함 0, 하네스 요청 0, spec 질문 0. `uv run pytest -q`: 2590 passed, 608 deselected. `-m pg -rs`(로컬 PostgreSQL 16): 197 passed, 건너뜀 0. CI(QA 커밋 `a87a4e7`): https://github.com/psk84/sdlc-prototype1/actions/runs/49626474852 `test`·`pg`·`ui`·`allure-report` success, `build` success. 보고서 `docs/qa/KAN-56/qa-report-9c.md` |
| 리뷰 | 2026-12-15 리뷰 끝(`e62a4a4` 기준, main `9c54566` 그대로라 merge 없음). 결론 **merge 가능**. 차단 0, 주요 0, 경미 2(R-1 spec 16.1 행 빠짐, R-2 spec 18장 9c·10a 경계, 둘 다 리뷰 커밋에서 고침), 제안 3. Dev 해석으로 spec을 고친 수 1(R-2). 리뷰 실행: `not ui and not perf and not pg` 2590 passed, 3 skipped, 605 deselected, 커버리지 99.50%. `-m pg`(로컬 PostgreSQL 16) 197 passed, 건너뜀 0. ruff 통과. 보고서 `docs/review/KAN-56/review-9c.md`. 리뷰 커밋 `6ccd8e8` CI: https://github.com/psk84/sdlc-prototype1/actions/runs/49638670980 `test`·`pg`·`ui`·`allure-report` success, `build` success. G5 대기(중간 PR, D-4 조건 충족) |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | `app/` 614줄(예상 250의 2.5배, 400 넘음). 예상보다 큰 곳: `call_service` 189(예상 70, 다시 검사·걸기·걸기 실패 끝내기·`CallView`), `approval_service` 108(예상 60, 선택지 검사·`_commit_call`·`_commit_deny`·색인 충돌 재시작·걸기 호출), 저장소 74(예상 10, `claim`·`block`·`deny`·`set_placed`·`end`·`set_summary`), `practice.py` 68(예상 25), `notices` 63(예상 25, 요약 꼴 포함), `ports` 30(예상 0). spec 18장에 9c 나눌 곳이 없음. 나눈다면 커밋 경계 스키마+승인 분기(367) / 걸기(256) | ③ | D-9, spec 18장 |
| 2026-12-15 | 6.2의 2 "`TelephonyError`면 `_end(PLACE_FAILED)`(6.4)"를 위해 6.4 `_end`(PR 10a)의 최소판을 9c에 둠: 조건부 끝내기 + 요약 알림(받아쓰기 없음, `상대 답: 없음`) + 알림 순번 충돌 한 번 다시. `notices.call_summary`와 9.8 끝 까닭 문장 표도 9c에 둠. 10a가 일반화 | ① | spec 6.2·6.4 |
| 2026-12-15 | 6.2의 5 `advance(call_id)`는 10a(6.3이 10a)로 미룸 | ① | spec 6.2·6.3 |
| 2026-12-15 | `CallService.place(user_id, call_id)`: 사용자 범위로 읽음(spec은 인자 미정). 승인 서비스는 걸기를 `try/except`로 감싸 뜻밖의 예외도 응답을 바꾸지 않음(로그는 예외 이름만) | ② | spec 6.1의 4, 5.2 "응답 전에" |
| 2026-12-15 | 6.1 3-4(한 통 색인 충돌 → 새 트랜잭션에서 `BLOCKED`)는 실제로는 전송 표시가 사용자별 결정을 한 줄로 세워, 표시를 잃은 뒤에만 생김. 그때 재시작은 표시 확인에서 503 `LLM_UNAVAILABLE`(기존 표시 잃음 처리, 모두 롤백, 통화 `REQUESTED`, 승인 `PENDING`)로 끝나고 다시 누르면 `BLOCKED`. 표시가 있는 채 충돌하는 경우(다른 세션이 진행 중 통화를 넣음)는 `test_pg_active_index_conflict_restarts_and_blocks`가 200 `CALL_IN_PROGRESS`·`BLOCKED`를 확인 | ① (QA 참고) | spec 6.1, 10.4 #2 |
| 2026-12-15 | 9b 리뷰 이월: 스위치가 켜진 채 통화 승인을 허용해도 `CALLING_DISABLED`가 나오지 않음(`test_approving_with_switch_on_no_longer_gives_calling_disabled`). `request_call`의 `run`은 이제 부르면 `RuntimeError`(승인 분기만 걸기 경로) | ① | review-9b, spec 18장 |
| 2026-12-15 | spec 16.1의 기대 바뀜: `tests/api/test_approvals.py`(응답 키에 `kind`·`choices`·`call`), `tests/api/test_call_request_api.py::test_approval_list_and_messages_hold_no_number`(승인 목록의 `call.phone_number`는 5.1대로 보이는 꼴 번호, 그 밖에는 번호 없음) | ① (I-28) | spec 5.1·16.1 |
| 2026-12-15 | 경합 깊은 길(조건부 UPDATE·한 통 색인)은 PostgreSQL만(`tests/api/test_call_approval_races_pg.py`, `pg` 표시). SQLite는 쓰기 트랜잭션이 하나라 만들 수 없음. 전송 표시 길은 `[sqlite]`·`[pg]` 둘 | ② | spec 10.4 |
| 2026-12-15 | 9a H-1(`caller_name` 금지 낱말 미검사)은 그대로 둠 | 사람 결정(막지 않음) | 리드 지시 |
| 2026-12-15 | 리뷰 R-1: spec 16.1에 9c가 기대를 바꾼 9b 테스트 셋(`test_approval_list_and_messages_hold_no_number`, `test_approving_before_9c_places_no_call` → 이름 바뀜, `test_run_without_approval_branch_does_not_call` → 이름 바뀜)과 생성자 준비 행을 더함 | ① (I-28) | review-9c R-1 |
| 2026-12-15 | 리뷰 R-2: spec 18장 9c 줄 "6.2의 1~4, 6.4 `_end` 걸기 실패 최소판", 10a 줄 "6.2의 5 `advance`, `_end` 일반화" (Dev 해석 1, 동작 바뀜 없음) | ① | review-9c R-2, spec 6.2·6.4 |
| 2026-12-15 | 걸기 실패여도 승인 `result_code = OK`·활동 기록 `APPLIED`(QA 남은 위험 1)는 9c에서 받아들임(spec 6.1의 4). 실제 어댑터 spec(7.4)에서 활동 기록 상태·표시를 다시 정할 후속 | 후속(다음 스프린트) | review-9c 4장 |
| 2026-12-15 | 9c~10b 사이에는 `CALLING_ENABLED`를 켜지 않음: 걸린 통화를 끝낼 작업(10a)·끊기(10b)가 없어 `IN_PROGRESS`에 머물고 다음 승인은 모두 `CALL_IN_PROGRESS` | 운영 메모 | review-9c 7장 2 |
| 2026-12-15 | 크기 ③ 예외에 대한 리뷰 판단: 커밋이 18장 단위를 따르고 안전 핵심이 약 120줄이라 크기가 리뷰를 크게 해치지 않음. 품은 두 겹 다시 하기와 테스트 양에서 듦 | ③ (리뷰 의견) | review-9c 3장 |

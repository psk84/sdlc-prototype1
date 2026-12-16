# agent/dev-KAN-56-10a (KAN-56, PR #63, PR 10a)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-15), PR #63 열림 (https://github.com/psk84/sdlc-prototype1/pull/63). CI 확인 뒤 G3 |
| 담은 것 | spec 6.2의 5(걸기 끝에 `advance` 한 번, 9c에서 넘어옴), 6.3 통화 작업 한 번(`CallService.run_due`·`advance`: 스위치 꺼짐 `DISABLED`, 연결 표식 없이 60초 `DIAL_TIMEOUT`, 내가 받은 통화는 사건을 읽지 않음, 사건 읽기 3번 이어 실패 `ADAPTER_ERROR`, 조건부 `event_seq` 옮기기, 끝 사건, 5분 `TIME_LIMIT`), 6.4 `_end` 일반화(마무리 줄, 받아쓰기로 만든 요약 표 전체, 이긴 쪽만 알림 한 번, 순번 충돌 한 번 다시), 7.2 각본 다섯(`answer`·`counter_offer`·`asks_private`·`declines_ai`·`long_talk`), 7.3 서비스 가드, 10.1 `call_lines`, 통화 작업 lifespan(`ReminderJob(call_service, CALL_TICK_SECONDS)`), `tests/conftest.py` `CALL_TICK_SECONDS=0`, 10.4 #4(작업끼리)·#5. 9c 리뷰 이월 S-1(`call.approval_id == approval.id` 대조), S-3(연습 어댑터 호출 기록 최근 100개, 모든 기록을 잠금 안에서) |
| 커밋 | 줄 저장 `555ebb5` → 각본 `8ef93e7` → 작업·끝·요약 `7743a49` → S-1 `8fa2927` → 가장자리 테스트·상태 파일 (spec 18장 커밋 단위) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 2726 passed, 3 skipped(실제 API 키 없는 live 3개, 원래부터), 680 deselected, 커버리지 99.51%. `-m pg -rs`(로컬 PostgreSQL 16, `TEST_PG_URL`): 272 passed, 건너뜀 0. 새 테스트 파일: `tests/unit/test_call_progress.py`, `tests/api/test_call_progress_api.py`. 늘린 파일: `test_call_repository.py`, `test_practice_telephony.py`, `test_approval_service_calls.py`, `test_migrations.py` |
| 크기 | `app/` 453줄 추가, 26줄 삭제 (spec 예상 약 365, 1.24배, 400 넘음). 커밋 경계: 줄 저장 128 / 각본 103 / 작업·끝·요약 220 / S-1 2 |
| 마이그레이션 | merge 때 리드가 `0011_call_lines`(down_revision `0010_push_subscriptions`)로 바꿈. 처음엔 `0012_call_lines` (리드 배정 번호). PR을 올릴 때 main의 head가 `0009_todo_user_reminder_index`라 `down_revision = "0009_todo_user_reminder_index"`. 0010(7a #62)·0011(8a)이 먼저 merge되면 리드가 merge 때 사슬을 고친다(그때 `test_migrations.py`의 0012 테스트가 내리는 곳 `0009…`도 바뀐다) |
| 남은 일 | 10b: 끊기·내가 받기 API(경합 #4의 끊기·받기 쪽), 기록 목록·한 건(`GET /v1/calls/{id}`로 줄·요약 보기, 열람 기록), 30일 지우기(`run_due` 끝 10분마다) |
| 리뷰 | 2026-12-15 리뷰 끝: **merge 가능**. 차단 0, 주요 0, 경미 1(R-1 확인 스크립트 앱의 통화 작업 끔, 고침 `4e33d40`), 제안 3(S-1~S-3, 10b에서 검토). 리드 결정 반영: ① Dev 해석 둘을 spec 6.3의 1·9와 변경 이력에, ② G-8 통화 작업 스레드 `call-job`·예외 로그 `call job error`(`4d11bc8`). Dev 해석으로 spec을 고친 수 2. `app/` 472줄(Dev 453 + G-8 19, 예상 365의 1.29배, ③). `uv run pytest -m "not ui and not perf and not pg" --cov`: 2778 passed, 3 skipped, 커버리지 99.52%. `-m pg`: 279 passed, 건너뜀 0. 보고서 `docs/review/KAN-56/review-10a.md`. CI(리뷰 커밋 `7ab394e`): https://github.com/psk84/sdlc-prototype1/actions/runs/49672013937 success. 승인·merge 안 함(G5 대기, D-4 중간 PR) |
| QA | 2026-12-15 QA 끝(Dev `4b28cb5` 기준, `origin/main` `facd109`은 이미 들어 있음). 인수 테스트 54개 더함: 새 `tests/acceptance/test_ac27_call_run.py`(로컬 48 + `pg` 6). 10a 범위 `AC27-2`(첫 문장·끝·요약·각본)·`AC27-5`(5분)·`AC27-6`(허용 정보·가드)·`AC27-8`(진행 중 스위치), 끝난 까닭 7개(`COMPLETED`·`CALLEE_DECLINED_AI`·`TIME_LIMIT`·`DISABLED`·`POLICY_STOP`·`DIAL_TIMEOUT`·`ADAPTER_ERROR`), 경합 10.4 #4(작업끼리)·#5, 9c 리뷰 S-1 모두 통과. 코드 결함 0, 하네스 요청 0, QA spec 질문 0. `uv run pytest -q`: 2774 passed, 689 deselected. `-m pg -rs`(로컬 PostgreSQL 16): 278 passed, 건너뜀 0. CI(QA 커밋 `f74ac6a`): https://github.com/psk84/sdlc-prototype1/actions/runs/49665835510 `test`·`pg`·`ui`·`allure-report` success, `build` success. 보고서 `docs/qa/KAN-56/qa-report-10a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | `app/` 453줄(예상 365의 1.24배, 400 넘음). 예상보다 큰 곳: `call_service` 213(예상 170+10: 가드·줄 저장·서비스 끊기 `_stop`·요약 만들기 분리), 저장소·ORM·마이그레이션 112(예상 65). spec 18장의 나눌 곳(요약 표·`declines_ai`·`long_talk`를 10b로)은 쓰지 않음: 5분 끝(`AC27-5`)과 각본이 같은 작업 코드를 써서 나누면 10b가 커진다. 나눈다면 커밋 경계 줄 저장+각본(231) / 작업·끝·요약(222) | ③ | D-9, spec 18장 |
| 2026-12-15 | spec 질문(보수적 해석): 6.3의 1 스위치 꺼짐 AI 줄과 6.3의 8 5분 AI 줄은 AI가 말하는 중(`IN_PROGRESS`)일 때만 더함. 내가 받은 뒤(6.3의 3 "AI는 더 말하지 않음")·연결 전에는 줄 없이 끝냄 | ① | spec 6.3의 1·3·8 |
| 2026-12-15 | spec 질문(보수적 해석): 서비스가 끊는 `DISABLED`·`POLICY_STOP`·`ADAPTER_ERROR`도 연결된 통화면 `TIME_LIMIT`처럼 포트 `hang_up`을 먼저 부름(1장 "즉시 끊음"). `hang_up` 실패는 예외 이름만 남기고 그대로 끝냄. 상대가 끝낸 `COMPLETED`·`CALLEE_DECLINED_AI`와 `DIAL_TIMEOUT`(표식 없음)은 부르지 않음 | ① | spec 1장, 6.3의 8 |
| 2026-12-15 | 포트 끝 사건의 모르는 `end_reason`은 `ADAPTER_ERROR`로, 말한 이가 `AI`·`CALLEE`·`SYSTEM` 밖이면 가드 위반(`POLICY_STOP`)으로 봄. `needs_user_check`는 칼럼 길이 200자로 자름 | ② | spec 7.3, 10.1 |
| 2026-12-15 | 통화 작업 한 번은 진행 중 통화를 최대 100개(`TICK_CALLS_MAX`) 보고, 한 통의 뜻밖의 오류는 예외 이름만 남기고 다음 통화로 넘어감. 작업 회차 로그 `call tick active= advanced= ended=`는 1초마다라 DEBUG | ② | spec 6.3, 13장, 14장 |
| 2026-12-15 | ~~통화 작업 스레드 이름·예외 로그는 리마인더와 같은 `reminder-job`·`reminder job error`~~ → 리드 ② 결정으로 리뷰가 `call-job`·`call job error reason=<예외 이름>`으로 바꿈(`ReminderJob` `name`·`label`, spec 2장·6.3·13장) | ② | sprint6-g2-review G-8, review-10a |
| 2026-12-15 | 리뷰: Dev 해석 둘(위 둘째·셋째 줄)을 spec 6.3의 1·9와 변경 이력에 기록 | ① | review-10a |
| 2026-12-15 | 리뷰 R-1: `scripts/check_llm.py` 앱에서 통화 작업도 끔(메모리 SQLite 연결 하나, KAN-49 리뷰 R-1과 같은 종류) | 경미, 고침 | review-10a R-1 |
| 2026-12-15 | 리뷰 제안 S-1(마무리 줄을 스냅숏 상태로 고름 — 10b 내가 받기와 함께), S-2(`_failures` 정리), S-3(작업 로거 이름)은 10b에서 검토 | 제안 | review-10a |
| 2026-12-15 | 9c 리뷰 S-1 반영: `ApprovalService._requested_call`이 `call.approval_id != approval.id`면 409 `APPROVAL_ALREADY_DECIDED`(걸지 않음, 승인은 `PENDING` 그대로). 거부 경로(`calls.deny`)는 걸기 문이 아니라 그대로 둠 | ① | review-9c S-1 |
| 2026-12-15 | 9c 리뷰 S-3 반영: `PracticeTelephony.calls`는 최근 100개(`CALLS_KEPT`)만 두는 사본 목록. `place`·`hang_up`·`take_over` 기록이 모두 잠금 안. 테스트 비교(`== [...]`)는 그대로 | ① | review-9c S-3 |
| 2026-12-15 | 기존 테스트 기대 바뀜(I-28): `tests/unit/test_migrations.py` `HEAD` 0009 → 0012, QA `tests/acceptance/test_qa_ac26_6_reminder_overview_query.py` `HEAD` 0009 → 0012(머리 상수만, 내리는 곳 `0008_calls`는 그대로 통과), `test_practice_telephony.py::test_events_are_empty_until_scripts_arrive` → `test_events_before_10a_were_empty_now_the_first_line_is_the_opening` | ① (I-28) | spec 16.1 |
| 2026-12-15 | 10a~10b 사이 운영 메모: 스위치를 켜면 통화가 작업으로 끝나지만 끊기·내가 받기·기록 API는 아직 없음(10b). 계속 `CALLING_ENABLED=false` 권장 | 운영 메모 | spec 18장 |

| 2026-12-16 | 리드 merge 정리: main(7a #62, `0010_push_subscriptions`)을 merge, 마이그레이션 0012 → `0011_call_lines`(0010 뒤). 8a는 0012, 10b는 0013. 테스트 HEAD 상수 셋(test_migrations, QA ac26_6, QA ac24) 0011로(I-28) | ① | spec 10.2 |

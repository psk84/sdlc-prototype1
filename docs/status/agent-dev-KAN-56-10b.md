# agent/dev-KAN-56-10b (KAN-56, PR 10b)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-16). PR을 올린 뒤 CI 확인, G3 |
| 담은 것 | spec 5.3 `GET /v1/calls`(걸기 시작한 통화, `placed_at`·`id` 내림차순, 커서), 5.4 `GET /v1/calls/{id}?after_seq=`(폴링, 200마다 `call_access_logs` 한 줄), 5.5 `POST /v1/calls/{id}/hangup`, 5.6 `POST /v1/calls/{id}/takeover`, 5.7 새 에러 코드 셋(`CALL_NOT_FOUND` 404, `CALL_ALREADY_ENDED` 409, `CALL_CONTROL_FAILED` 503)과 정책서 8장 세 행, 6.5 끊기·내가 받기, 6.6 30일 지우기(`run_due` 끝 10분마다, 100개씩, 걸지 않은 요청 행 30일 뒤 삭제 W-15, 요약 알림 본문 바꿈), 10.1 `call_access_logs`, 10.3 저장소 메서드(`take_over`, `list_placed`, `log_access`, `purge_content`, `delete_unplaced`, `SqlMessageRepository.replace_content`), 10.4 #4 끊기·받기 쪽(`pg`)·#6 순서 고정. 10a 리뷰 제안 S-1·S-2·S-3 |
| 커밋 | 제어 API `b546d93` → 목록·한 건·열람 기록 `dff87ca` → 지우기 `d0b1a55` → 상태 파일 (spec 18장 커밋 단위) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3135 passed, 3 skipped(실제 API 키 없는 live 3개, 원래부터), 753 deselected, 2 xfailed, 커버리지 99.55%. `TEST_PG_URL=… uv run pytest -m pg -rs`(로컬 PostgreSQL 16): 345 passed, 건너뜀 0. 새 테스트 파일: `tests/unit/test_call_control.py`, `tests/api/test_call_control_api.py`, `tests/unit/test_call_records.py`, `tests/api/test_call_records_api.py`, `tests/unit/test_call_purge.py`. 늘린 파일: `tests/unit/test_migrations.py`, `tests/unit/test_reminder_job.py`. 경합 테스트(#4 끊기·받기·5분 동시, 두 파드 지우기)는 `[sqlite]` 파일·`[pg]` 각 10번 더 돌려 모두 통과 |
| 크기 | `app/` 613줄 추가, 25줄 삭제 (spec 예상 약 295, 2.08배, 400 넘음). 아래 "기록할 것" ③ |
| 마이그레이션 | `0013_call_access_logs`(리드 배정 번호), `down_revision = "0011_call_lines"`(지금 main head). 8a(0012)가 먼저 merge되면 리드가 merge 때 `0012…`로 고친다. HEAD 상수 셋(`tests/unit/test_migrations.py`, QA `test_qa_ac26_6_reminder_overview_query.py`, QA `test_qa_ac24_push_storage.py`, 마지막 것은 `LATER_TABLES`에 `call_access_logs`)을 0013으로 |
| 남은 일 | QA(`AC27-5` 끊기·받기, `AC27-7`), 리뷰. 화면은 12a·12b |
| QA | 2026-12-16 QA 끝(Dev `7c57e77` 기준). 인수 테스트 90개 더함: 새 `tests/acceptance/test_ac27_call_control.py`(로컬 38 + `pg` 8), `tests/acceptance/test_ac27_call_records.py`(로컬 40 + `pg` 4). `AC27-5` 끊기·받기(200·409·404·503, W-12·W-13), `AC27-7`(목록·한 건·열람 기록·30일 지우기·W-15·녹음 없음·로그), 경합 10.4 #4(끊기·받기·두 파드 작업 동시, 작업 도중 받기·끊기)·#6 모두 통과, `[sqlite]` 파일·`[pg]` 경합 20개 × 11번 흔들림 없음. 받기 대 작업(6.3의 9 바뀐 순서): 받은 통화에 포트 `hang_up` 0번, AI 마무리 줄 없음 확인. I-28: Dev가 좁힌 `test_ac27_3_there_is_no_api_to_create_an_approval`은 맞다고 판단, QA가 강화(POST 집합 정확히 둘, 제어 경로로 통화·승인 0, 걸지 않은 통화 404). 코드 결함 0, 하네스 요청 0, QA spec 질문 3(막지 않음, 아래 "기록할 것"). `uv run pytest -m "not ui and not perf and not pg" --cov`: 3213 passed, 3 skipped(live), 765 deselected, 2 xfailed, 99.55%. `-m pg -rs`(로컬 PostgreSQL 16): 357 passed, 건너뜀 0. CI(QA 커밋): 아래 줄. 보고서 `docs/qa/KAN-56/qa-report-10b.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | `app/` 613줄(예상 295의 2.08배, 400 넘음). 큰 곳: `call_service` 221(예상 120: 리뷰 S-1의 읽은 상태로 끝내기·다시 고르기, 끊기·받기의 경합 갈래 W-12·W-14, 지우기 반복·S-2), 스키마 119(예상 35: 5.4의 20칸 한 건 응답·줄·목록·쪽), 저장소·ORM·마이그레이션 142(예상 70), 포트 46(예상 5, 메서드마다 계약 설명). 줄의 상당수는 spec 절을 가리키는 docstring. 나눈다면 커밋 경계: 제어 API 231 / 목록·한 건·열람 기록 248 / 지우기 136 (앞 둘을 10b-1, 지우기를 10b-2) | ③ | D-9, spec 18장 |
| 2026-12-16 | 리뷰 10a S-1 반영(spec 6.3의 9를 바꿈): 작업이 끝내는 길(`DISABLED`·`DIAL_TIMEOUT`·끝 사건·`TIME_LIMIT`·`POLICY_STOP`·`ADAPTER_ERROR`)은 읽은 상태일 때만 끝내고(`calls.end(..., from_status)`), 0행인데 아직 진행 중(내가 받기가 먼저 커밋)이면 새로 읽은 통화로 한 번만 다시 고른다(받은 통화면 SYSTEM 줄, AI 줄·`hang_up` 없음). 또 바뀌면 다음 회차. 서비스가 끊는 끝의 포트 `hang_up`은 6.3의 9("`_end` 전에 먼저")와 달리 **끝내기 커밋 뒤, 이긴 경우만** 부른다: 먼저 부르면 그 사이 받은 통화를 끊을 수 있다. 사용자의 끊기(6.5)는 spec대로 포트가 먼저(실패면 503, 상태 그대로) | ① (spec 6.3의 9 문장 고침 요청) | review-10a S-1, spec 6.3·6.5 |
| 2026-12-16 | 리뷰 10a S-2 반영: 30일 지우기 회차(10분마다)에 진행 중이 아닌 통화의 읽기 실패 수(`_failures`)를 치움. 진행 중 목록이 상한(100)에 닿아 덜 읽힌 회차에는 치우지 않음 | ② | review-10a S-2 |
| 2026-12-16 | 리뷰 10a S-3 반영: `ReminderJob`에 `logger_name`(기본 `app.reminder`)을 더하고 통화 작업은 `app.call`. 리마인더 작업 로그는 그대로 | ② | review-10a S-3 |
| 2026-12-16 | spec 질문(보수적 해석): 5.4 "30일 지우기 뒤 `last_seq`는 그대로". 줄을 지우면 마지막 줄 번호를 둘 칼럼이 10.1에 없어, `last_seq` = 돌려준 마지막 줄 번호, 새 줄이 없으면 받은 `after_seq` 그대로로 정함. 폴링하던 화면(`after_seq = 앞 last_seq`)에는 값이 그대로지만, 지운 뒤 `after_seq` 없이 처음 보면 0이다. 지운 뒤에도 원래 번호가 필요하면 `calls`에 칼럼을 더해야 함(스키마 바뀜이라 하지 않음) | ① | spec 5.4, 10.1 |
| 2026-12-16 | 정책서 8장 새 행 셋의 화면 문구 칸은 화면이 12a라 `(`로 시작하고 spec 9.8 문구를 괄호 안에 둠(`test_screen_texts_match_policy_table`이 `(` 행을 뺌, 7a와 같은 방식). 12a가 `messages.js`에 넣으며 괄호를 벗기고 그 테스트의 코드 집합에 셋을 더한다 | ① | DS-7, spec 5.7·9.8 |
| 2026-12-16 | 기존 인수 테스트 기대 바뀜(I-28): `tests/acceptance/test_ac27_call_request.py::test_ac27_3_there_is_no_api_to_create_an_approval`의 "`/v1/calls`로 시작하는 POST가 없다"를 "끊기·내가 받기 두 경로 말고는 없다"로 좁힘(spec 5.5·5.6이 POST를 더함, 통화를 만드는 길은 여전히 없음). HEAD 상수 셋 0011 → 0013 | ① (I-28) | spec 5.5·5.6, 16.1 |
| 2026-12-16 | 끊기·내가 받기 응답 모양: 둘 다 5.3 목록 한 줄 모양(5.6은 모양을 정하지 않아 5.5와 맞춤). 끊기 뒤 요약 알림 저장이 두 번 다 순번 충돌로 실패해 통화가 진행 중 그대로면 503 `CALL_CONTROL_FAILED`(다시 누를 수 있음). 포트 오류는 예외 종류와 상관없이 503, 로그는 `call adapter error type=<이름>`만 | ② | spec 5.5·5.6·6.4의 3 |
| 2026-12-16 | 30일 지우기는 작업이 처음 도는 회차에 바로 한 번, 그 뒤 파드마다 10분에 한 번(마지막 실행 시각은 지우기가 실패해도 갱신 — 실패 때 매초 다시 하지 않음, 예외는 `call job error`로 남음). 한 회차는 100개씩 트랜잭션을 나눠 남은 것이 없을 때까지. 경계는 `ended_at < now − 30일`(꼭 30일은 그대로) | ② | spec 6.3 끝, 6.6, 14장 |
| 2026-12-16 | 10b 뒤 운영 메모: 끊기·내가 받기·기록 API가 생겼지만 화면은 12a·12b. 계속 `CALLING_ENABLED=false` 권장 | 운영 메모 | spec 18장 |
| 2026-12-16 | QA spec 질문 1: 6.3의 9·10.4 #4에 "작업이 `ADAPTER_ERROR`·`POLICY_STOP`·`DISABLED`·`TIME_LIMIT`로 끝내려는 사이 받은 통화는 끊지 않는다(포트 `hang_up` 없음, `TAKEN_OVER`로 남거나 5분이면 SYSTEM 줄 + `TIME_LIMIT`)" 한 줄. Dev ① 요청과 같은 건, QA는 그대로 기대값으로 삼음 | ① | qa-report-10b 4장 |
| 2026-12-16 | QA spec 질문 2: 5.6 응답 모양을 "5.5와 같은 모양(5.3 항목)"으로, "이미 `TAKEN_OVER`면 그대로 200"은 SYSTEM 줄·`taken_over_at`을 더하지 않음으로 적기 | ① | spec 5.5·5.6, W-12 |
| 2026-12-16 | QA spec 질문 3: 5.4 "지운 뒤 `last_seq` 그대로"는 Dev 질문과 같은 건. QA는 폴링 꼴(`after_seq` = 앞 `last_seq`)만 테스트 | ① | spec 5.4, 10.1 |

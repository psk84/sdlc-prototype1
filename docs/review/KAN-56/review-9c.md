# KAN-56 리뷰 — PR 9c (통화 승인·연습 통화 걸기)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` G-2·G-12 반영)의 9c 부분(3.2·3.4, 5.1·5.2, 6.1·6.2, 6.4의 걸기 실패, 6.7, 7.1·7.2 `place`, 9.8 끝난 까닭 문구, 10.1 `ux_calls_user_active`, 10.3, 10.4 #1~#3·#6, 11장, 13장, 15장, 16장 9c 행, 18장 순서 3), KAN-55 spec 5.2.3(`_apply_with_retry`), 기획서 S27 `AC27-1`·`AC27-2`·`AC27-4`·`AC27-8`, 정책서 POL-55·56·57·58·60·62·64·65, QA 보고서 `docs/qa/KAN-56/qa-report-9c.md`, 9b 리뷰 `review-9b.md`의 S-2.

## PR 9c KAN-56 PR #60 (`agent/dev-KAN-56-3`, 중간 PR)

대상: Dev 커밋 4개(`89e9a99` 승인 응답 칸, `fe269f8` 승인 분기, `44e5f00` 걸기, `81b6201` 상태 파일·CLAUDE.md 가짜 어댑터 줄), QA 커밋 2개(`a87a4e7` 인수 테스트·보고서, `e62a4a4` CI 링크), 리뷰 커밋(spec 정리와 이 보고서). base main `9c54566`, 쌓인 PR 아님. 리뷰 시작 때 main이 움직이지 않아(KAN-55 PR 3 #59는 아직 열림) merge할 것이 없었다. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): `advance`·통화 작업·각본 줄·가드(10a), 끊기·내가 받기·기록 API·30일 지우기(10b), 화면(12a·12b).

### 1. 결론

**merge 가능.** 통화 승인 분기(spec 6.1), 같은 요청 안의 걸기(6.2의 1~4), 승인 응답 칸(5.1), 결정 표(5.2), 알림 문장(6.7)이 spec대로다. 리드가 짚은 안전 조건 6가지를 코드로 모두 확인했다(5장). 차단 0, 주요 0, 경미 2(R-1·R-2, 둘 다 spec 문서, 이 PR에서 고침), 제안 3(기록만). 크기는 `app/` 614줄(예상의 2.46배)로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다(나누지 않음). QA spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 1** (R-2). Dev가 6.2의 5(`advance`)를 10a로 미루고 6.4 `_end`의 걸기 실패 최소판을 9c에 둔 PR 경계를 18장 9c·10a 줄에 적었다. 동작은 바뀌지 않는다. Dev가 적은 다른 점(`place(user_id, call_id)` 사용자 범위, 걸기의 뜻밖의 예외도 응답을 바꾸지 않음, 경합 깊은 길은 `pg`만)은 spec이 예시로 둔 시그니처이거나 spec 문장 안의 선택이라 고치지 않았다(I-34).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-56/spec.md` 16.1 표 | I-28, spec 16.1 | 9c가 기대를 바꾼 기존 테스트 셋이 16.1에 없다: `test_call_request_api.py::test_approval_list_and_messages_hold_no_number`(목록의 `call.phone_number`), `test_approving_before_9c_places_no_call`(→ `test_approving_with_switch_on_no_longer_gives_calling_disabled`, 기대 뒤집힘), `test_call_tools.py::test_run_without_approval_branch_does_not_call`(→ `test_run_is_never_a_way_to_place_a_call`, `RuntimeError`). 생성자 준비 바뀜(`CallService(..., PracticeTelephony())`)도 없다. PR 본문 "기존 테스트 기대 바뀜"에는 앞의 하나와 생성자만 있었다 | 고침(리뷰 커밋): 16.1에 네 행, 변경 이력 행 |
| R-2 | 경미 | `docs/specs/KAN-56/spec.md` 18장 9c·10a 줄 | spec 6.2·6.4·18장 | 18장 9c 줄은 "6.1·6.2"를 담는다고 했지만 6.2의 5 `advance`는 10a로 갔고, 10a 몫인 6.4 `_end`가 걸기 실패 최소판으로 9c에 들어왔다. 10a Dev가 `place` 끝에 `advance`를 더하는 일을 놓치지 않게 경계를 적는다 | 고침(리뷰 커밋): 9c 줄 "6.2의 1~4, 6.4 `_end` 최소판", 10a 줄 "6.2의 5, `_end` 일반화", 변경 이력 행 |

#### 제안 (문서 근거 없음, 기록만)

- S-1: `ApprovalService._requested_call`(`app/application/approval_service.py:301`)은 `tool_input`의 `call_id`로 통화를 사용자 범위에서 읽지만 `call.approval_id == approval.id`를 다시 맞춰 보지 않는다. `tool_input`은 서버가 `CallCard`로 만들고(모델 인자에 `call_id` 칸 없음, 모르는 키는 버림) 사용자 범위로 읽어 지금은 뚫을 길이 없다. 걸기를 여는 유일한 문이라 한 줄 대조(다르면 `ApprovalAlreadyDecidedError`)를 10a에서 더할 만하다.
- S-2: `_commit_call_once_more`(`approval_service.py:265-274`)의 두 번째 시도도 `ActiveCallConflictError`면 도메인 에러가 아니라 처리 안 된 예외(500, 로그는 예외 이름만)로 끝난다. 모두 롤백되고 표시도 풀려(`decide`의 `except`) 다시 누를 수 있다. 첫 충돌은 다른 통화의 커밋 뒤에만 나고(PostgreSQL 유일 색인은 상대가 커밋해야 위반), 두 번째 시도의 다시 검사가 그 통화를 보므로 실제로는 닿기 어렵다.
- S-3: `PracticeTelephony.calls`(`app/adapters/outbound/telephony/practice.py:32`)는 테스트용 호출 기록이지만 운영 프로세스에서도 걸기마다 늘어나고 지워지지 않는다(번호는 없고 통화 id·표식만). `hang_up`·`take_over`(64-68행)는 잠금 밖에서 붙인다. 10a가 각본을 더할 때 상한을 두거나 테스트 조립에서만 켜는 것을 검토할 만하다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (9c 줄) | 맞음 | `schemas.py`·`routers.py`, `approval_service.py`, `call_service.py`, `notices.py`, `ports.py`(`CallRepository` 메서드 6개, `ActiveCallConflictError`), `repositories.py`, `telephony/practice.py`(새), `container.py`, `call_rules.py`(`CALL_TOOL`), `call_tools.py`. 마이그레이션 없음(spec대로 9c는 새 칼럼 없음) |
| 3.2 상태 | 맞음 | `REQUESTED → DENIED`(`deny`), `→ BLOCKED`(`block`, `end_reason` 없음, 코드는 승인 `result_code`에만), `→ DIALING`(`claim`, `placed_at = now`), `DIALING → IN_PROGRESS`(`set_placed`), 진행 중 → `ENDED`(`end`). 모두 상태 조건부 UPDATE. `PLACE_FAILED`도 `placed_at`이 남아 하루 5통에 셈(W-4, QA) |
| 3.4 다시 검사 (승인 때 1, 3~8) | 맞음 | `CallService.recheck` = `check_saved`(스위치 → 번호 정리·긴급 → 허용 꼴 → 금지 낱말) → 같은 작업 단위의 `active`·`count_placed`, `now`는 3단계 트랜잭션의 `_check_still_held` 시각 → `check_state`(진행 중 → 5통 → 시간대). 첫 실패 코드 |
| 5.1 승인 응답 칸 | 맞음 | `kind`(`tool_name == "request_call"`), `choices`(`CALL`은 `["ONCE","DENY"]`, `TOOL`은 기존 셋), `call`(12칸, `CALL`일 때만, 번호는 `format_number` 표시 꼴, `estimated_cost_won`은 포트 값 0). 목록·결정 응답 모두 `calls.views`가 사용자 범위로 읽음. 열람 기록 없음(W-9) |
| 5.2 결정 표 | 맞음 | `CONVERSATION`·그 밖 → 400 `INVALID_REQUEST` 기존 문구, `_hold`에서 표시를 잡기 전에 거름(400 뒤 `ONCE`가 됨, QA). 만료·이미 결정 409, 표시 409 `SEND_IN_PROGRESS`, `DENY` 200, `ONCE` 막힘 200 `BLOCKED`, `ONCE` 통과 200 + 응답 전에 `place`. 응답 `call.status`는 걸기 뒤 다시 읽어 `IN_PROGRESS`(실패면 `ENDED`) |
| 6.1 승인 → 걸기 | 맞음 | 1 `_hold` 기존 + 선택지 검사. 2 `execute_approved`를 부르지 않음(`_apply_call`, `run`은 `RuntimeError`). 3-1 `_check_still_held`. 3-2 다시 검사 실패 → `block` + `ALLOWED` + 코드. 3-3 `claim` 영향 0행 → 409(`block`도 같음). 3-4 `ActiveCallConflictError` → 새 트랜잭션에서 한 번 더(2부터). 3-5 `_approved_record`(`OK`면 `APPLIED`, 막힘은 `NOT_APPLICABLE`), 알림, 표시 풀기. 3-6 `_apply_with_retry` 그대로 씀. 4 커밋 뒤 `_place`(성공 커밋의 `OK`일 때만 한 번). 5 `_commit_deny` + `calls.deny`. 6 롤백 범위: 모든 시도가 `with` 작업 단위라 예외면 `__exit__` 롤백 |
| 6.2 걸기 1~4 | 맞음 | 1 짧은 읽기, `DIALING` 아니면 아무것도 안 함. 2 트랜잭션 밖 `port.place`, `TelephonyError` → `_end(PLACE_FAILED)`. 3 `set_placed` UPDATE 한 번(`COALESCE`, `CASE`). 4 다시 읽어 `ENDED`면 `hang_up`, `TAKEN_OVER`면 `take_over`(10.4 #6 단위 테스트) |
| 6.2의 5 `advance` | 다름 → 10a로 (R-2) | 6.3이 10a라 Dev가 미룸. 18장에 적음 |
| 6.4 `_end` (걸기 실패만) | 맞음 (최소판) | 조건부 `end` → 0행이면 멈춤(이긴 쪽만 알림), 같은 트랜잭션에서 요약 알림(`role = notice`)·`summary`·`summary_message_id`. `SeqConflictError` 한 번 다시, 두 번째는 롤백하고 예외 이름만 로그(단위 테스트 둘). 요약 꼴 4줄, `상대 답: 없음`. 10a가 줄·`outcome`·확인 필요를 더해 일반화 |
| 6.7 알림 문장 | 맞음 | 걸었어요·거부·막힘 다섯 문장이 spec과 글자까지 같음(`test_call_notices.py`, QA). 걸기 실패는 요약의 `결과: 연습 통화를 걸지 못했어요.` |
| 7.1 포트 | 맞음 | 응용 계층(`call_service.py`)은 `TelephonyPort`만 앎. `CallBrief`는 허용 정보(share)와 첫 문장만 담음(POL-58, `test_brief_carries_only_allowed_info_and_the_opening`) |
| 7.2 연습 어댑터 `place` | 맞음 | 표식 `practice:{각본}:{call_id}`, 큐 → 없으면 용건 기본 각본, 모르는 각본 이름은 `ValueError`, `place_should_fail` → `TelephonyError`, 비용 0, 끊기·이어받기는 기록만. 표준 라이브러리와 `ports`만 가져옴: 네트워크·LLM·공급자 키 없음. 각본 줄(`events`)은 10a |
| 9.8 끝난 까닭 문구 | 맞음 | `notices.CALL_END_RESULTS` 9개가 9.8 표와 같음. `messages.js` 대조 테스트는 12a(16.1) |
| 10.1 `ux_calls_user_active` | 맞음 | `claim`의 `IntegrityError`만 `ActiveCallConflictError`로 바꿈(바꾸는 칸 중 유일 색인은 이것뿐). PostgreSQL에서 다른 세션과 실제 충돌 → 200 `CALL_IN_PROGRESS`·`BLOCKED`(`test_pg_active_index_conflict_restarts_and_blocks`) |
| 10.3 저장소 메서드 | 맞음 | `claim`·`block`·`deny`·`set_placed`·`end`·`set_summary`, `-> bool`은 영향 1행 |
| 10.4 #1~#3 | 맞음 | 6장 |
| 10.4 #6 | 맞음 | `test_hang_up_during_place_keeps_ended_and_tells_the_port`, `..._take_over_during_place_...` (SQLite, 순서 고정) |
| 11장 시계 | 맞음 | 다시 검사의 시각은 주입한 시계, 20:00 정각 막힘·19:59:59 걸림(QA) |
| 12장 환경 변수 | 해당 없음 | 9c는 새 변수 없음. `CALLING_ENABLED`는 9a |
| 13장 로그 | 맞음 | 새 로그 줄: `call place error type=…`, `call place failed type=TelephonyError`, `call ended reason=…`, `call end retry/failed reason=…`, `call claim retry reason=active_call`, 기존 `approval decided approval=<id> …`. 번호·이름·용건·요약·표식 없음(Dev `test_decision_logs_hold_no_number_name_or_task`, QA DEBUG 전체 검사) |
| 14장 비기능 | 맞음 | 새 라이브러리 없음. `call_service.py`는 `fastapi`·`sqlalchemy`를 가져오지 않음(`test_architecture.py` 통과) |
| 16장 9c 행 | 맞음 | `AC27-1` 카드, `AC27-2` 거부·만료·400, `AC27-4`·`AC27-8` 승인 때, 경합 #1~#3: 인수 테스트(`test_ac27_call_request.py` 9c 절, `test_ac27_call_races.py`) |
| 16.1 기존 테스트 영향 | 다름 → 고침 (R-1) | |
| 18장 PR 경계 | 다름 → 고침 (R-2) | 먼저 merge될 것(9b, KAN-55 PR 1·PR 2) 모두 main에 있음 |
| 크기 (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` **614줄 추가, 36줄 삭제**. spec 예상 약 250 → **2.46배**. PR 본문에 이유와 커밋 경계(스키마 187 / 승인 분기 180 / 걸기 256, 나눈다면 367 / 256)가 있음. 아래 "크기와 읽기" |

#### 크기와 읽기 (리드 질문)

크기가 리뷰를 크게 해치지 않았다. 세 커밋이 18장 커밋 단위(스키마 → 승인 분기 → 걸기)를 그대로 따라 커밋별로 읽을 수 있었고, 안전에 걸린 코드는 약 120줄(`approval_service`의 `decide`·`_hold`·`_place`·`_apply_call`·`_commit_call_once_more`·`_commit_call`, `call_service`의 `recheck`·`place`, 저장소 `claim`·`_move`)에 모여 한 번에 따라갈 수 있다. 줄이 불어난 곳은 대부분 응답 스키마·`CallView` 옮겨 담기, 알림·요약 문장 표, 10a 몫이던 `_end` 최소판으로 위험이 낮다. 읽기에 든 품은 줄 수보다 (가) 두 겹 다시 하기(`_apply_with_retry` 안의 `_commit_call_once_more`, 최대 4번의 `_commit_call`)를 따라가는 일과 (나) 테스트 약 2,500줄(Dev + QA 64개)이었다. 367 / 256으로 나눴어도 둘 다 첫 PR에 남아 줄지 않았을 것이다. 다음 스프린트 어림에는 "포트 뼈대·문장 표·다음 PR 몫의 최소판"을 따로 세는 것을 권한다(예상 대비 큰 곳: `call_service` 189/70, 저장소 74/10, `practice.py` 68/25, `notices` 63/25).

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 9c에서 | 결과 |
| --- | --- | --- |
| 스위치 | 요청과 승인 사이에 끄면 `BLOCKED`·`CALLING_DISABLED`·걸지 않음(SQLite 파일·PostgreSQL, QA `two_apps`), 순서 1이 먼저. 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 남은 위험 1 |
| 통화 작업 | 10a | 해당 없음 (남은 위험 2) |
| 한 통 규칙 | PostgreSQL 부분 유일 색인으로 경합 #2·#3과 다른 세션 충돌을 `pg`로 확인(리뷰도 `-m pg` 다시 돌림) | 맞음 |
| 30일 지우기 | 10b | 해당 없음 |
| `place` 실패 | 연습 어댑터 테스트 스위치로 `ENDED`·`PLACE_FAILED`·요약 알림·200. 운영 연습 어댑터는 실패하지 않음. 실제 어댑터는 다음 스프린트 | 맞음 / 남은 위험 3 |
| 시간대 | 서버 UTC·판단 KST, 승인 때 20:00 정각 막힘 | 맞음 |
| 진행 폴링 | 10b·12a | 해당 없음 |

### 4. QA spec 질문 처리

QA spec 질문 없음. QA 하네스 요청 없음. Dev가 쓴 CLAUDE.md "통화 승인·걸기 (KAN-56 9c)" 줄을 코드와 대조했다(`container.telephony`의 `queue`·`place_should_fail`·`calls`, 표식 꼴, `container.calls.place(user, call_id)`, `CONVERSATION` 400, 경합용 `_apply_call`·`recheck` 감싸기). 맞음.

#### QA 남은 위험 1 판단: 걸기 실패여도 승인 `result_code = OK`, 활동 기록 `APPLIED`

**9c에서는 받아들일 수 있다.** 근거: (1) spec 6.1의 4와 5.2가 그렇게 정했다 — 승인 결과는 3단계에서 커밋되는 "승인 관문을 지나 `DIALING`이 됐다"는 결과이고, `place`는 커밋 뒤라 "실패는 HTTP 응답을 바꾸지 않는다(통화가 `ENDED`·`PLACE_FAILED`가 되고 알림이 남음)". (2) 실패는 사용자에게 숨지 않는다: 같은 응답의 `call.status`가 `ENDED`(걸기 뒤 다시 읽음, 화면은 통화 창을 열지 않음), 같은 대화에 요약 알림 "결과: 연습 통화를 걸지 못했어요.", 통화 행 `PLACE_FAILED`(10b 기록 목록에 보임). (3) 운영의 연습 어댑터는 실패하지 않는다(15장). (4) 하루 5통 셈과 다시 결정 막기는 통화 행 기준이라 어긋나지 않는다.
**실제 어댑터(7.4, 다음 스프린트) 전에는 다시 정해야 한다.** 실제 망에서는 걸기 실패가 흔하고, 활동 기록만 보는 사용자에게 "걸었어요" 알림과 `APPLIED`가 남는다. 후속: 실제 어댑터 spec에서 (가) 걸기 실패 때 활동 기록 상태를 바꿀지, (나) 활동 기록 화면이 통화 끝난 까닭을 보여 줄지 정한다. 리드 기록 대상(아래 9장).

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 (코드) |
| --- | --- | --- |
| 사용자의 명시적 `ONCE` 없이는 걸 수 없음 | 맞음 | 포트 `place`를 부르는 곳은 `CallService.place` 하나, 그것을 부르는 곳은 `ApprovalService._place` 하나(`grep`). `_place`는 `decide`가 결정을 커밋한 뒤 `kind == CALL`이고 `result_code == OK`일 때만 부른다. `OK`는 `_commit_call`에서만 생기고, `_commit_call`은 `choice == ONCE`이고 종류 `CALL`일 때만 간다(`DENY`는 `result_code`를 쓰지 않음, `CONVERSATION`은 `_hold`에서 400). `CallService.place`는 `DIALING`인 통화만 걸고, `DIALING`으로 바꾸는 곳은 `claim` 하나(`_commit_call` 안, 다시 검사 `OK`일 때만). 결정은 `approvals.get(approval_id, user_id)`·`calls.get(user_id, …)`로 본인 범위. 실행기 경로(`execute_approved` → `run`)는 `RuntimeError`, 도구 판단은 늘 `ASK`/`DENY`(9b). 사용자 없는 턴·만료·다른 사용자·`REQUESTED`/`DENIED`에 `place` 직접 호출 모두 포트 0번(QA) |
| 승인 때 트랜잭션 안에서 다시 검사 (스위치, 시간대, 하루 5통, 진행 중, 번호, 용도) | 맞음 | `_commit_call`: 쓰기 작업 단위 하나 안에서 `_check_still_held` → 통화 읽기 → `recheck`(스위치·번호 정리·긴급·허용 꼴·금지 낱말·진행 중·5통·시간대, 3.4 순서) → `claim`/`block` → 승인·기록·알림·표시 풀기 → `commit`. 저장된 행 기준이라 요청 뒤 바뀐 상태·시각·스위치를 본다(QA가 SQL로 번호·용건을 바꿔 재현). 다시 하기는 늘 새 트랜잭션에서 처음부터 |
| 두 번 허용해도 한 번만 걸림 | 맞음 | 세 겹: 사용자 전송 표시(동시 결정은 409 `SEND_IN_PROGRESS`), `_check_still_held`의 `PENDING` 확인(순차는 409), `claim`의 `WHERE status = 'REQUESTED'`(표시를 잃은 경합도 영향 0행 → 409). `place`는 성공 커밋 하나에서만 한 번. PostgreSQL 두 스레드 `test_race1_pg_claim_lets_only_one_decision_win`, 장벽 4개 동시 클릭(QA) 모두 `place` 1번 |
| `place()`는 연습 어댑터에만 닿음 (네트워크·실제 공급자·키 없음) | 맞음 | 조립(`container.py`)이 `PracticeTelephony()`를 늘 넣고 바꾸는 설정이 없음. `practice.py`는 `threading`·`collections`·`datetime`·`ports`만 가져옴. `TELEPHONY_PROVIDER`·`KAI_*` 같은 이름은 코드·`.env.example`·`config.py`에 없음(7.4 "이번 PR에는 하나도 넣지 않는다") |
| 번호가 모델·메시지·알림·승인·활동 기록·로그에 가지 않음 | 맞음 | 번호는 `calls.callee_number`에만 저장. 승인 `tool_input = {"call_id"}`, `target_title` = 상대 이름. 알림 문장 넷과 요약은 상대 이름·용건 이름만. 활동 기록은 대상 제목(상대 이름, SQ-8)과 코드뿐. 응답에는 본인 승인 목록·결정 응답의 `call.phone_number`(표시 꼴, 5.1이 허용, 저장 아님)만. `CallBrief.number`는 포트에만 가고 연습 어댑터는 `call_id`만 기록. 새 로그 줄은 까닭·예외 이름·승인 id뿐, `TelephonyError` 문구에도 번호 없음. 처리 안 된 예외는 기존 로그가 예외 이름만 남김. QA가 모든 LLM 호출, 대화 메시지 전체, `approval_requests`·활동 기록 행 전체, DEBUG 로그 전체를 검사 |
| `_apply_with_retry` 재사용 | 맞음 | KAN-55 PR 2의 같은 함수(`APPLY_ATTEMPTS = 2`)를 `_apply_call`·`_apply_deny`가 감싼다. 롤백 뒤 다시 할 때 `_check_still_held`부터, 통화 `claim`도 다시(첫 시도의 `claim`은 롤백됨). 두 번째 충돌은 통화 `REQUESTED`·`placed_at` 없음·승인 `PENDING`·알림 0·표시 풀림·포트 0번, 그 뒤 다시 결정 가능(`test_second_seq_conflict_rolls_back_call_and_approval`). 실패한 시도가 바꾼 `held.approval`의 메모리 값은 다음 시도가 덮어쓰고, 모두 실패하면 예외라 돌려지지 않음 |
| 색인 충돌 재시작 길 | 맞음 | `claim`의 `IntegrityError` → `ActiveCallConflictError` → `with`가 롤백 → `_commit_call` 새 트랜잭션 한 번 더. 표시를 쥐고 있으면 다시 검사가 커밋된 진행 중 통화를 봐 200 `BLOCKED` + `CALL_IN_PROGRESS`, 알림 하나, 포트 0번(`pg` 다른 세션 충돌, 단위 테스트). 표시를 잃었으면 `_check_still_held`가 503 `LLM_UNAVAILABLE`, 모두 롤백, 다시 누르면 `BLOCKED`(Dev 기록 ①, `test_race2_pg_active_index_keeps_one_call`이 200·503 둘 다 받음). 두 번째도 충돌이면 S-2 |
| 9b S-2 이월 | 해결 | 켠 스위치의 허용이 더는 `CALLING_DISABLED`가 아님(`test_approving_with_switch_on_no_longer_gives_calling_disabled`) |
| 9a H-1 | 그대로 | `call_rules._check_purpose`는 `caller_name`을 보지 않음(사람 결정, 막지 않음). 이 PR은 `check_saved`가 같은 검사를 승인 때 다시 돌릴 뿐 범위를 바꾸지 않음 |

### 6. 테스트 숫자 (리뷰가 직접 실행, 리뷰 커밋 전 `e62a4a4`)

```bash
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                   # 2590 passed, 3 skipped, 605 deselected, 커버리지 99.50%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs                       # 197 passed, 3001 deselected, 건너뜀 0 (로컬 PostgreSQL 16)
uv run ruff check . && uv run ruff format --check .   # 통과
```

건너뜀 3개는 원래부터 있는 실제 API 키 없는 `live` 테스트. 새 테스트에 skip·xfail 없음(`-m pg`는 건너뜀이 있으면 실패하는 conftest 규칙). 커버리지에서 빠진 새 줄은 `approval_service.py:285`(`claim` 영향 0행 → 409) 하나로, `pg` 테스트 `test_race1_pg_claim_lets_only_one_decision_win`이 덮는다. 리뷰가 고친 것은 spec 문서뿐이라 테스트를 더하지 않았다. 화면은 바뀌지 않아 CI `ui`로 본다.

AC 밖 spec 동작의 테스트: 3-3 영향 0행 409(`pg`), 통화 행 없음 409·승인 `PENDING`(`test_missing_call_row_is_409_and_leaves_approval_pending`), 걸기 중 끊기·내가 받기(#6), `_end` 이긴 쪽만 알림, `_end` 순번 충돌 한 번·두 번, 걸기의 뜻밖의 예외(응답 200·`DIALING`·예외 이름 로그), 결정이 하루 메시지 한도에 안 셈, `TOOL` 승인은 `CONVERSATION` 그대로 — 모두 Dev 단위·API 테스트에 있다. I-31(uuid `id`로 순서 정하기): 새 앱 코드·테스트에 없음. 흔들린 테스트(I-42): 없음(QA가 경합 테스트를 `[sqlite]`·`[pg]` 각 8번 더 돌림).

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인은 운영 환경이 없어 확인 못 함(15장).
2. **9c~10a·10b 사이에는 `CALLING_ENABLED`를 켜지 않는다.** 걸기에 성공한 통화는 통화 작업(10a)과 끊기 API(10b)가 없어 `IN_PROGRESS`에 머물고, 그 사용자의 다음 통화 승인은 모두 `CALL_IN_PROGRESS`로 막힌다. 걸기의 뜻밖의 예외(`TelephonyError` 밖)는 통화를 `DIALING`에 남긴다(`DIAL_TIMEOUT`은 10a). 스위치 기본 꺼짐이라 배포 영향은 없다(중간 PR, D-4).
3. 걸기 실패의 승인 `OK`·활동 기록 `APPLIED`(4장 판단): 9c는 받아들임, 실제 어댑터 전에 다시 정함.
4. 9a·9b 남은 것(사람 결정 H-1 `caller_name` 금지 낱말 미검사, 결합 문자 우회, 활동 기록 대상 제목에 상대 이름)은 그대로(막지 않음).
5. D-4: 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 리뷰 커밋의 CI 결과는 8장.

merge 방법: squash 권장(`KAN-56: … (#60)`). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"(R-1·R-2, 아래 9장 포함)을 공용 표에 모으고 KAN-56 spec wiki 사본(16.1 네 행, 18장 9c·10a 줄, 변경 이력)을 고친다. 10a는 이 merge 뒤 main에서 자른다. 마이그레이션 번호: 9c는 없음. KAN-55 PR 3(#59, `0009`)과 겹치지 않는다.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 전 head `e62a4a4`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49628172740 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49628172930 (`build` success) |
| CI (리뷰 커밋 `6ccd8e8`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49638670980 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49638670925 (`build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| main 워크플로 최근 결과 (I-27) | `CI`·`deploy` `9c54566` success. `image-build`는 main에서 돈 기록 없음(PR에서만) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

### 9. 리드가 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| R-1 spec 16.1 네 행, R-2 spec 18장 9c·10a 경계(Dev 해석 1) | ① 문서 맞춤 | I-28, spec 6.2·6.4·18장 |
| 크기: `app/` 614줄, 예상 250의 2.46배, ③ 예외. 리뷰 판단: 크기가 리뷰를 크게 해치지 않음(3장 "크기와 읽기") | ③ | D-9, I-41 |
| 걸기 실패의 승인 `OK`·활동 기록 `APPLIED`는 9c에서 받아들임. 실제 어댑터 spec(7.4)에서 다시 정할 후속 | 후속(다음 스프린트) | spec 6.1의 4, QA 남은 위험 1 |
| 9c~10b 사이 `CALLING_ENABLED`를 켜지 않는다(걸린 통화가 끝나지 않음) | 운영 메모 | 7장 2 |
| 제안 S-1(통화 `approval_id` 대조), S-3(연습 어댑터 호출 기록 상한)은 10a에서 검토 | 제안 | — |

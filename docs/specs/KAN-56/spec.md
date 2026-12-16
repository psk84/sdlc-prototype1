# KAN-56 AI 통화 (연습 통화) 기술 spec

작성: Spec Agent · 2026-12-15 · 작업: KAN-56 S27 비서에게 전화 맡기기(F23, 스프린트 6) · 입력: docs/planning/01-policy.md (바뀐 POL-10, POL-42~45, 5-5장 POL-55~65, POL-16·17·18·38·44, 8장 에러 표), docs/planning/01-requirements.md (F23, S27 `AC27-1`부터 `AC27-9`까지, Q-35~Q-38, R14), docs/planning/04-ai-calling.md (조사), docs/sprints/sprint6-plan.md (DS-1·2·3·5·7, PR 9·10·12), docs/specs/KAN-36/spec.md (승인), docs/specs/KAN-47/spec.md (확인 작업), docs/specs/KAN-48/spec.md (화면)

이 문서는 기존 spec(KAN-4, KAN-13, KAN-23, KAN-28, KAN-36, KAN-42, KAN-46~48)에 **더하거나 바꾸는 부분만** 적는다. 백엔드(PR 9·10)와 화면 b(PR 12)를 한 문서에서 정한다. 코드 조각, 클래스 이름, 메서드 시그니처는 **예시**다(I-34). 지켜야 하는 것은 API 칸, 에러 코드, 상태 값, 문장, 선택자, 테이블 칼럼, 검사 순서다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 결정 (2026-12-15 20:40 KST, 사람 "추천대로") | Q-35 안 A: 실제 전화망 없음, 연습 통화만 → 7장. Q-36 하루 5통·5분·09:00~20:00·한 통씩·30분 만료·선택지 둘 → 3.4, 5.2. Q-37 녹음 없음·30일·열람 기록 → 6.6, 5.4. Q-38 "상대에게 말할 내 이름", 비면 "고객님" → 3.5 |
| 정책 POL-55 (사용자가 직접 요청한 통화만, 한 통씩) | 4.2 규칙 0, 3.4 순서 5 |
| 정책 POL-56 (통화 승인 요청, 카드 칸, 선택지 둘, 30분) | 4.4, 5.1, 5.2, 9.1 |
| 정책 POL-57·58 (AI 밝힘, 허용 정보만, 새 약속 안 함) | 7.3 서비스 가드, 7.2 각본 |
| 정책 POL-59 (허용·금지 용도, 긴급·특수번호) | 3.3, 3.4 |
| 정책 POL-60 (하루 5통, 5분, 시간대, 승인·걸 때 모두 확인) | 3.4, 6.1, 6.3 |
| 정책 POL-61 (진행·받아쓰기, 끊기, 내가 받기) | 5.5, 5.6, 6.5, 9.2 |
| 정책 POL-62 (녹음 없음, 30일, 번호는 통화 기록에만, 열람 기록, 로그) | 4.4, 6.6, 5.4, 13장 |
| 정책 POL-63 (발신번호 지정 불가) | 4.1 (인자 없음), 7.4 |
| 정책 POL-64 (스위치, 기본 꺼짐) | 12장, 3.4 순서 1, 6.1, 6.3 |
| 정책 POL-65 (연습 통화 어댑터만, "연습 통화" 표시) | 7장, 9장 |
| 계획서 DS-1 (포트 하나, 연습 상대역은 규칙, 첫 문장·허용 정보 검사는 서비스 규칙) | 7장 |
| 계획서 DS-2 (승인 요청의 한 종류, 선택지 둘, 30분, 같은 한도·API) | 4.4, 5.1, 5.2 |
| 계획서 DS-3 (30일 지우기는 기존 간격 작업에) | 6.6 (통화 작업 안에서, 19.2 ②) |
| 계획서 DS-5 (마이그레이션 0008부터), DS-7 (새 에러 코드는 spec, 정책 8장 표는 Dev PR, `JIRA_KEYS`) | 10.2, 5.7, 16장 |
| 기존 코드 | `harness/{registry,policy,approvals,loop,staging,activity}.py`, `approval_service.py`, `chat_service.py`, `notices.py`, `ports.py`, `tools/todo_tools.py`, `system_prompt.py`, `activity_query.py`, `domain/{models,errors}.py`, `config.py`, `container.py`, `main.py`, `jobs/reminder_job.py`, `persistence/{orm,repositories}.py`, 마이그레이션 0001~0007, 화면 `static/*.js`, `index.html` |
| 마지막 번호 확인 (I-37) | 마이그레이션 마지막은 `0007_todo_reminder`(main f498f33). 스프린트 6의 다른 spec(KAN-54·55)도 0008부터 쓴다. 이 spec은 이름을 `NNNN_calls`·`NNNN_call_lines`로 두고 **번호는 PR을 올릴 때 main의 다음 빈 번호**, down_revision은 그때의 head(10.2). 에러 코드·환경 변수 이름은 기존과 겹치지 않음을 확인했다. 새 정책·AC 번호는 만들지 않는다 |
| 정해야 했는데 입력에 없던 것 | 19장 W-1~W-20, 20장 SQ-1~SQ-8, 20.2 기획 변경 제안 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 비서 도구 | 새 도구 `request_call` 하나. 등급 `IRREVERSIBLE`, 기본 판단 `ASK`. 사용자 없는 턴이면 `DENY`(승인 요청 없음). "이 대화 동안 허용"이 있어도 늘 `ASK` | POL-55·56, `AC27-1`·`AC27-9` |
| 승인 | 기존 승인 요청(`approval_requests`)의 한 종류. `tool_name == "request_call"`이면 종류 `CALL`. 만료 30분, 선택지 `ONCE`·`DENY`만. 대기 상한·API·전송 표시 그대로 | POL-56, DS-2 |
| 번호 보관 | 통화 요청을 만들 때 `calls` 행을 함께 만들고 번호는 거기에만 둔다. 승인 요청의 `tool_input`은 `{"call_id": ...}`뿐 | POL-62 "상대 번호는 통화 기록에만" |
| 검사 | `call_rules.py`의 고정 규칙: 스위치 → 입력 모양 → 번호 정리·긴급번호 → 허용 번호 꼴 → 금지 용도 낱말 → 진행 중 통화 → 하루 5통 → 시간대. 요청 때(도구)와 승인 때(결정) 모두 돈다 | POL-59·60·64, `AC27-3`·`AC27-4`·`AC27-8` |
| 통화 포트 | `TelephonyPort` 하나(`place`, `events`, `hang_up`, `take_over`, `estimate_cost_won`). 이번엔 연습 어댑터만. 실제 어댑터(한국AI통신, 안 B)는 7.4의 인터페이스 메모만 | DS-1, POL-65 |
| 연습 상대역 | 용건 종류별 정해진 각본, LLM 호출 없음, 같은 입력이면 같은 줄. 테스트는 각본을 줄 세울 수 있다 | DS-1, 결정적 테스트 |
| 첫 문장·허용 정보 | 서비스 가드: 첫 줄은 AI의 정해진 밝힘 문장이어야 하고, AI 줄이 말한 정보 이름은 승인 카드의 정보 목록 안이어야 한다. 어기면 즉시 끊음(`POLICY_STOP`) | POL-57·58, 실제 어댑터에도 같은 가드 |
| 진행 | 통화 작업(간격 1초, 0이면 끔)이 포트의 새 사건을 읽어 받아쓰기 줄을 저장한다. 5분이면 AI 마무리 인사 뒤 끊음 | POL-60·61 |
| 진행 보이기 | **폴링**(2초, `GET /v1/calls/{id}?after_seq=`). 기존 SSE는 쓰지 않는다(8장) | 통화는 채팅 요청 밖에서 최대 5분, 어느 파드에서든 사건이 생김 |
| 끝·요약 | 끝나면 규칙으로 요약을 만들어 통화에 두고, 같은 대화에 알림 메시지(`role = notice`)로 남긴다 | POL-62, `AC27-2` |
| 30일 지우기 | 통화 작업 안에서 10분마다: 끝난 지 30일 지난 통화의 받아쓰기 줄·요약·말해도 되는 정보 값을 지우고, 요약 알림 메시지 본문을 고정 문장으로 바꾼다 | POL-62, `AC27-7`, 20.2 제안 1 |
| 열람 기록 | `GET /v1/calls/{id}`가 200을 줄 때마다 `call_access_logs` 한 줄 | POL-62 |
| 스위치 | `CALLING_ENABLED`(기본 `false`) | POL-64 |
| 새 HTTP 에러 | `CALL_NOT_FOUND`(404), `CALL_ALREADY_ENDED`(409), `CALL_CONTROL_FAILED`(503) | DS-7 |
| PR | 계획서 PR 9 → 9a·9b·9c, PR 10 → 10a·10b, PR 12 → 12a·12b (D-9, 18장) | 각 400줄 아래 |

## 2. 바뀌는 파일

```
app/
  domain/models.py              # Call, CallLine, CallStatus, CallEndReason, CallPurpose (9a)
  domain/errors.py              # CallRejectedError(tool_code), CallNotFoundError, CallAlreadyEndedError, CallControlFailedError (9a, 10b)
  config.py                     # calling_enabled, call_tick_seconds (9a)
  application/
    call_rules.py               # 새 파일: 상수, 입력 모양, 번호, 금지 낱말, 시간대, 첫 문장, 표시 형식 (9a)
    ports.py                    # "통화" 절: TelephonyPort, CallBrief, CallEvent, PlacedCall, TelephonyError, CallRepository (9a)
    call_service.py             # 새 파일: check_request, claim, place (9b·9c) / run_due, apply_events, end, summary (10a) / hang_up, take_over, list, detail, purge (10b)
    tools/call_tools.py         # 새 파일: request_call 정의 (9b)
    harness/registry.py         # ToolDefinition.user_turn_only, _ask가 preview의 "call"을 받음, _run이 CallRejectedError도 결과로 (9b)
    harness/policy.py           # DECISIONS["request_call"] = ASK, 규칙 0 (9b)
    harness/approvals.py        # ApprovalDraft.ttl, ApprovalDraft.call (9b)
    harness/staging.py          # StagedUnitOfWork.calls → 쓰면 예외 (9b)
    chat_service.py             # _apply에서 통화 초안이면 calls 행 저장 (9b)
    system_prompt.py            # 통화 안내 고정 문장 (9b)
    approval_service.py         # CALL 종류 분기: 선택지 검사, 허용 경로 (9c)
    notices.py                  # 통화 알림 문장 (9c, 10a), TOOL_LABELS["request_call"] (12b)
  adapters/
    outbound/telephony/__init__.py
    outbound/telephony/practice.py   # 연습 어댑터: place 뼈대 (9c), 각본 (10a)
    outbound/persistence/orm.py, repositories.py   # CallRow (9b), CallLineRow (10a), CallAccessLogRow (10b), SqlMessageRepository.replace_content (10b)
    outbound/persistence/migrations/versions/NNNN_calls.py        (9b)
    outbound/persistence/migrations/versions/NNNN_call_lines.py   (10a, 접근 기록 테이블은 10b 마이그레이션 NNNN_call_access_logs)
    inbound/http/schemas.py, routers.py   # ApprovalOut 칸 (9c), /v1/calls (10b)
    inbound/jobs/reminder_job.py           # 재사용(서비스만 다름) — 파일·클래스 이름은 그대로, 스레드 이름·예외 로그 문구·로거 인자 `name`·`label`(G-8, 10a)·`logger_name`(10b)만 더함
    inbound/web/static/                    # index.html, view-approvals.js, view-call.js(새), view-call-records.js(새), api.js, state.js, app.js, messages.js, styles.css (12a·12b). 12b는 dom.js(공통 조각 옮김)·format.js(통화 시각)·view-guide.js도
  container.py, main.py         # 조립, 통화 작업 lifespan (9b·9c·10a)
tests/conftest.py               # pytest_configure: CALL_TICK_SECONDS=0 (10a)
tests/allure_support.py         # JIRA_KEYS "AC27": "KAN-56" (9b)
```

## 3. 도메인 모델

### 3.1 통화 (`Call`, 예시)

| 칸 | 타입 | 뜻 |
| --- | --- | --- |
| `id` | str(36) | uuid |
| `user_id`, `conversation_id` | str | 요청한 사용자와 대화 |
| `approval_id` | str | 통화 승인 요청 id (하나에 하나) |
| `mode` | `PRACTICE` | 이번엔 늘 `PRACTICE`(POL-65). 실제 어댑터가 오면 `LIVE` |
| `status` | `CallStatus` | 3.2 |
| `purpose` | `INQUIRY` · `RESERVATION` · `CONFIRMATION` | 문의, 예약·예약 변경, 확인 (POL-59 허용 용도) |
| `callee_number` | str(20) | 정리된 번호(숫자만, 3.3). 이 칸에만 번호가 있다 |
| `callee_name` | str(1~50) | 사용자가 말한 상대 이름 |
| `task` | str(1~200) | 용건 한 줄 |
| `share` | list[`{label, value}`] 최대 5 | 말해도 되는 정보. label 1~20자, value 1~100자 |
| `caller_name` | str(1~20) \| None | 상대에게 말할 내 이름. 없으면 "고객님"(Q-38) |
| `expected_minutes` | int 1~5 | 예상 시간(기본 3) |
| `provider_ref` | str \| None | 포트가 준 통화 표식 |
| `event_seq` | int | 받아쓰기로 옮긴 마지막 사건 번호(0부터) |
| `created_at` | datetime | 요청을 만든 때 |
| `placed_at` | datetime \| None | 승인되어 걸기 시작한 때. **하루 5통은 이 칸으로 센다** |
| `started_at`, `taken_over_at`, `ended_at` | datetime \| None | 연결, 내가 받기, 끝 |
| `end_reason` | `CallEndReason` \| None | 3.2 |
| `summary` | str \| None | 6.4 |
| `summary_message_id` | str \| None | 요약 알림 메시지 id |
| `content_deleted_at` | datetime \| None | 30일 지우기를 한 때 |

받아쓰기 줄 `CallLine`: `call_id`, `seq`(1부터), `speaker`(`AI` · `CALLEE` · `SYSTEM`), `text`(최대 500자), `at`, `needs_user_check`(str \| None, 요약의 "사용자 확인 필요" 한 줄).

### 3.2 상태와 끝난 까닭

```
REQUESTED ─거부→ DENIED
    │        └─만료(승인 목록·결정 때)→ 그대로 REQUESTED (승인 요청만 EXPIRED, 30일 뒤 행 삭제)
    ├─승인 + 검사 실패→ BLOCKED (end_reason 없음, block_code = 결과 코드)
    └─승인 + 검사 통과→ DIALING ─place 성공→ IN_PROGRESS ─내가 받기→ TAKEN_OVER
                          │                     │                      │
                          └──────────────── 끝 ─┴──────────────────────┴→ ENDED
```

| 상태 | 진행 중(한 통 규칙에 셈) | 하루 5통에 셈 |
| --- | --- | --- |
| `REQUESTED`, `DENIED`, `BLOCKED` | 아니오 | 아니오 |
| `DIALING`, `IN_PROGRESS`, `TAKEN_OVER` | 예 | 예 |
| `ENDED` | 아니오 | 예 (`placed_at`이 있으면, `PLACE_FAILED` 포함, W-4) |

`BLOCKED`의 결과 코드는 승인 요청의 `result_code`에만 남긴다(통화 행에는 `end_reason = null`).

`CallEndReason`: `COMPLETED`(각본·상대가 끝냄), `CALLEE_DECLINED_AI`(상대가 AI 통화를 원하지 않음, POL-57), `TIME_LIMIT`(5분), `HUNG_UP`(사용자 끊기), `PLACE_FAILED`(포트 `place` 실패), `DIAL_TIMEOUT`(걸기 시작 60초 안에 연결 표식 없음), `POLICY_STOP`(7.3 가드), `DISABLED`(진행 중 스위치 꺼짐), `ADAPTER_ERROR`(사건 읽기가 3번 이어서 실패).

### 3.3 번호 정리와 허용 꼴 (`call_rules.normalize_number`, `classify_number`)

1. 입력 문자열에서 공백, `-`, `(`, `)`, `.`을 뺀다. `+82`로 시작하면 `+82`를 `0`으로 바꾼다(`+8210…` → `010…`). 그 밖의 `+`로 시작하는 번호는 `CALL_INVALID_NUMBER`.
2. 남은 것이 숫자만이 아니거나 비었으면 `CALL_INVALID_NUMBER`.
3. **긴급·특수번호**: 숫자 3자리, 또는 `1`로 시작하는 4자리(예: 112, 119, 114, 1382)면 `CALL_EMERGENCY_NUMBER`. 이 검사가 허용 꼴보다 먼저다.
4. **허용 꼴**(모두 문자열 전체 일치). 아니면 `CALL_INVALID_NUMBER`.

| 꼴 | 정규식 | 예 |
| --- | --- | --- |
| 휴대전화 | `^010\d{8}$` | 01012345678 |
| 서울 | `^02\d{7,8}$` | 0212345678 |
| 지역 | `^0(3[1-3]\|4[1-4]\|5[1-5]\|6[1-4])\d{7,8}$` | 0311234567 |
| 인터넷전화 | `^070\d{8}$` | 07012345678 |
| 대표번호 | `^1[568]\d{6}$` | 15881234 |

국제 번호, `060`(정보이용료), `080`(수신자 부담), `011~019`는 받지 않는다(W-1·W-2, 20.2 제안 3).

표시 형식(`format_number`, 승인 카드·통화 기록): 010-1234-5678, 02-123-4567 / 02-1234-5678, 031-123-4567 / 031-1234-5678, 070-1234-5678, 1588-1234.

### 3.4 요청 검사 순서 (`CallService.check_request`, 예시)

입력 `args`(도구 인자), `user_id`, `now`. 첫 실패에서 멈추고 `CallRejectedError(tool_code)`를 올린다. 결과 코드는 32자 이하(활동 기록 `RESULT_CODE_MAX`).

| 순서 | 검사 | 도구 결과 코드 | 비서에게 주는 `message` (고정) |
| --- | --- | --- | --- |
| 1 | `CALLING_ENABLED`가 꺼짐 | `CALLING_DISABLED` | "지금은 통화 기능이 꺼져 있어 전화를 걸 수 없어요." |
| 2 | 입력 모양(4.1 표, 모르는 키는 버림) | `CALL_INVALID_INPUT` | "통화 요청에 필요한 내용이 빠졌거나 너무 길어요: {칸 이름}" |
| 3 | 번호 정리·긴급번호(3.3의 1~3) | `CALL_INVALID_NUMBER` / `CALL_EMERGENCY_NUMBER` | "걸 수 없는 번호 형식이에요. 국내 일반 번호만 걸 수 있어요." / "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. 급한 일이면 직접 전화해 주세요." |
| 4 | 허용 꼴(3.3의 4) | `CALL_INVALID_NUMBER` | 위와 같음 |
| 5 | 금지 용도 낱말(3.6)을 `callee_name`·`task`·`share`의 label과 value에서 찾음 | `CALL_FORBIDDEN_PURPOSE` | "이 통화는 비서가 걸 수 없는 용도예요({분류}). 광고, 추심, 사칭, 본인확인, 인증번호·송금·결제, 항의 통화는 걸지 않아요." |
| 6 | 진행 중 통화가 있음(3.2 표) | `CALL_IN_PROGRESS` | "지금 진행 중인 통화가 있어요. 끝난 뒤에 다시 요청해 주세요." |
| 7 | 오늘(한국 시간) `placed_at` 수 ≥ 5 | `CALL_DAILY_LIMIT` | "오늘 걸 수 있는 통화 5통을 모두 썼어요. 내일 다시 요청해 주세요." |
| 8 | 지금이 한국 시간 09:00 이상 20:00 미만이 아님 | `CALL_OUTSIDE_HOURS` | "통화는 한국 시간 오전 9시부터 오후 8시 전까지만 걸 수 있어요." |

- 1~5는 **정적 검사**(입력만 봄), 6~8은 **상태 검사**(저장소·시계). 승인 때(6.1)는 저장된 통화 행으로 1, 3~8을 다시 돈다(2는 저장 때 이미 맞음).
- 용건 종류는 도구 인자 `purpose` enum으로만 받는다. enum 밖이면 2번 `CALL_INVALID_INPUT`.
- 대기 중인 통화 요청(`REQUESTED`)이 이미 있어도 새 요청은 만든다(승인 때 6번이 막는다, W-5).

### 3.5 첫 문장 (`call_rules.opening`, POL-57, Q-38)

- `caller_name`이 있으면 "안녕하세요, {caller_name} 님을 대신해 전화드린 AI 비서예요."
- 없으면 "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."

`caller_name`은 앞뒤 공백을 뺀 뒤 빈 문자열이면 없음. 숫자가 들어 있으면 `CALL_INVALID_INPUT`(번호를 이름 칸에 넣는 것을 막음, W-6).

### 3.6 금지 용도 낱말 (`call_rules.FORBIDDEN`, 보조 검사)

검사 문자열은 NFKC로 바꾸고 소문자로, 공백을 모두 뺀 뒤 낱말이 들어 있는지 본다. 이 낱말 표는 **보조 검사**다. 첫째 막이는 시스템 프롬프트(4.6)와 비서의 판단이고, 표는 비서가 놓친 것을 서버에서 한 번 더 막는다.

| 분류(메시지의 `{분류}`) | 낱말 |
| --- | --- |
| 광고·영업·설문 | 광고, 홍보, 판촉, 영업, 가입권유, 설문 |
| 채권 추심 | 추심, 빚독촉, 독촉, 돈갚 |
| 사칭 | 사칭, 인척, 행세, 본인이라고 |
| 본인확인 업무 | 본인확인, 본인인증 |
| 인증번호·송금·결제 | 인증번호, otp, 보안카드, 비밀번호, 송금, 이체, 계좌, 카드번호, 결제 |
| 항의·협박 | 협박, 항의, 욕설, 고소, 보복 |

"결제 확인"처럼 허용 용도도 막힐 수 있다(W-7, 20.2 제안 4). 화면이나 API로 금지 요청을 만들 길은 없다: 통화 요청은 도구로만 생기고, 승인 API는 이미 있는 요청을 결정만 한다(`AC27-3` 둘째 문장).

## 4. 비서 도구 (`tools/call_tools.py`)

### 4.1 `request_call` 인자 (JSON 스키마, 예시)

| 인자 | 타입 | 필수 | 제한 |
| --- | --- | --- | --- |
| `phone_number` | string | 예 | 1~20자(정리 전) |
| `callee_name` | string | 예 | 1~50자 |
| `purpose` | enum `INQUIRY` · `RESERVATION` · `CONFIRMATION` | 예 | |
| `task` | string | 예 | 1~200자 |
| `share` | array of `{label: string 1~20, value: string 1~100}` | 아니오 | 최대 5개, label 겹치면 안 됨 |
| `caller_name` | string | 아니오 | 0~20자, 숫자 없음 |
| `expected_minutes` | integer | 아니오 | 1~5, 기본 3 |

- 문자열은 앞뒤 공백을 뺀 뒤 길이를 잰다. 공백만이면 빈 것(필수면 `CALL_INVALID_INPUT`). `expected_minutes`는 정수만(불·소수 거절). `share`의 label·value도 같음.
- **발신번호 인자는 없다**(POL-63, `AC27-9`). 스키마에 없는 키(`caller_id`, `from_number` 등)는 조용히 버린다(화이트리스트). 테스트는 스키마의 `properties` 키 집합이 위 7개와 같음을 본다.
- `description`(고정 문장, 예시): "사용자가 이 대화에서 직접 부탁한 문의·예약·확인 전화를 걸기 위한 통화 승인 요청을 만든다. 바로 걸지 않는다. 사용자가 승인해야 연습 통화가 시작된다. 상대에게 말해도 되는 정보는 사용자가 말한 것만 share에 넣는다."

### 4.2 판단 등급과 하네스 규칙

- `ToolDefinition`에 `user_turn_only: bool = False`를 더하고 `request_call`만 `True`. `risk = IRREVERSIBLE`, `DECISIONS["request_call"] = ASK`.
- `PolicyGate.decide`에 **규칙 0**(규칙 1 다음, 규칙 2 앞): `definition.user_turn_only and ctx.origin is TurnOrigin.UNATTENDED` → `DENY`. 기존 규칙 2(사용자 없는 턴 쓰기 → `ASK`)보다 먼저라 승인 요청이 생기지 않는다(`AC27-9`, POL-45·55).
- 규칙 4("이 대화 동안 허용" → `GRANTED`)는 `request_call`에 적용하지 않는다(`user_turn_only`이면 건너뜀). 통화는 `CONVERSATION` 결정이 없어 실제로 생길 일은 없지만 두 겹으로 막는다.
- 정해진 시각 작업(알림 POL-51, 아침 브리핑 POL-67)은 하네스 루프를 지나지 않으므로 도구를 부를 수 없다(KAN-54 spec 쪽 확인 필요 없음, 20.3).

### 4.3 미리 보기와 초안 (`registry._ask`, `ApprovalDraft`)

1. 기존 `_ask` 1번(대기 상한 POL-43)은 그대로 먼저.
2. `definition.preview`가 `CallService.check_request(user_id, args, now)`를 부른다. 이 호출은 **짧은 읽기 전용 작업 단위**를 따로 연다(모아 둔 작업 단위 `StagedUnitOfWork`는 `calls`를 모른다). 실패면 `{"error": code, "message": ...}`를 돌려 초안 없이 LLM에 준다(기존 W-8과 같은 길). `_run`은 `TodoValidationError`와 함께 `CallRejectedError`도 결과로 바꾼다.
3. 성공이면 미리 보기 결과에 `"call": CallCard`(정리된 번호, 이름, 용건, 정보, 내 이름, 예상 분)를 넣는다. `_ask`는 이 값이 있으면:
   - `draft.tool_input = {"call_id": <새 uuid>}`, `draft.target_title = callee_name`, `draft.ttl = 30분`, `draft.call = CallCard`(+ `call_id`).
   - 기존 `input_too_long` 검사는 `tool_input`에 대해 그대로(늘 짧음).
4. LLM에 돌려주는 결과는 기존 `approval_required` 결과에 `"kind": "CALL"`을 더한 것. 번호는 넣지 않는다(LLM은 이미 알고 있다).
5. `ApprovalDraft.to_approval(...)`은 `self.ttl or ttl`을 쓴다(통화 30분, 그 밖은 기존 `APPROVAL_TTL_HOURS`).

### 4.4 저장 (`chat_service._apply`)

같은 적용 트랜잭션에서, 초안에 `call`이 있으면 승인 요청보다 먼저 `calls` 행을 `status = REQUESTED`, `approval_id = draft.id`, `created_at = saved_at`으로 저장한다. 번호는 이 행에만 있다. 승인 요청 행의 `tool_input`은 `{"call_id": ...}`, `target_title`은 상대 이름(POL-62).

활동 기록(POL-38)은 기존대로 도구 이름, 판단, 결과 코드, 대상 제목(상대 이름)만 남는다. 입력은 남기지 않는다.

### 4.5 도구 결과 코드

| 결과 코드 | 언제 |
| --- | --- |
| (기존) `APPROVAL_PENDING` | 통화 승인 요청이 생김 |
| (기존) `APPROVAL_LIMIT` | 대기 상한 |
| (기존) `DENIED` 계열 | 규칙 0으로 거절(사용자 없는 턴) — 기존 DENY 결과 그대로 |
| `CALLING_DISABLED`, `CALL_INVALID_INPUT`, `CALL_INVALID_NUMBER`, `CALL_EMERGENCY_NUMBER`, `CALL_FORBIDDEN_PURPOSE`, `CALL_IN_PROGRESS`, `CALL_DAILY_LIMIT`, `CALL_OUTSIDE_HOURS` | 3.4 |

### 4.6 시스템 프롬프트 (`system_prompt.build`, 고정 문장 더하기)

기존 지시문 끝에 아래 조각을 더한다(날짜만 바뀌는 기존 캐시 규칙 유지, KAN-46).

```
- 전화: 사용자가 이 대화에서 직접 부탁한 문의·예약·확인 전화만 request_call로 요청한다. 바로 걸리지 않고 사용자의 승인이 필요하다고 답한다.
- 광고·영업·설문, 채권 추심, 112·119 같은 긴급·특수번호, 다른 사람 사칭, 본인확인 업무, 인증번호·송금·결제 정보를 요구하거나 주는 통화, 항의·협박성 통화는 요청하지 말고 걸 수 없는 이유를 답한다.
- 상대에게 말해도 되는 정보(share)에는 사용자가 말한 것만 넣는다. 발신번호는 정할 수 없다.
- 통화는 하루 5통, 한 통 5분, 한국 시간 오전 9시부터 오후 8시 전까지다. 이번에는 연습 통화라 실제로 전화가 걸리지 않는다.
```

## 5. API 계약

모든 새 경로는 기존과 같은 인증(KAN-42 사용자 머리글)과 에러 모양 `{"error": {"code", "message"}}`을 쓴다. 하루 메시지 한도(POL-16)에 세지 않고, 전송 표시도 쓰지 않는다(승인 결정 제외).

### 5.1 승인 응답 (`ApprovalOut`, `DecidedApprovalOut`) 칸 추가 (PR 9c)

| 칸 | 타입 | 뜻 |
| --- | --- | --- |
| `kind` | `"TOOL"` \| `"CALL"` | `tool_name == "request_call"`이면 `CALL` |
| `choices` | list[str] | `TOOL`: `["ONCE","CONVERSATION","DENY"]`(기존 화면 순서), `CALL`: `["ONCE","DENY"]` |
| `call` | object \| null | `CALL`일 때만. 아래 |

`call` 칸: `id`, `practice`(이번엔 늘 `true`), `phone_number`(표시 형식, 3.3), `callee_name`, `purpose`, `task`, `share`(`[{label, value}]`), `caller_name`(null 가능), `opening`(3.5 문장), `expected_minutes`, `estimated_cost_won`(포트 값, 연습은 `0`), `status`(통화 상태).

- 승인 목록(`GET /v1/approvals`)은 본인 것만 돌려주므로 번호를 넣어도 POL-62 "통화 기록에만 저장"을 어기지 않는다(응답은 저장이 아님). 열람 기록은 승인 목록에는 남기지 않는다(받아쓰기·요약이 없음, W-9).
- 기존 "도구 입력은 넣지 않는다(KAN-36 W-7)"는 `TOOL` 종류에 그대로.
- 30일 지우기 뒤 `share`는 빈 목록이다(6.6).

### 5.2 `POST /v1/approvals/{id}/decision` — `CALL` 종류 (PR 9c)

| 경우 | 응답 |
| --- | --- |
| `choice`가 `ONCE`·`DENY`가 아님(`CONVERSATION` 포함) | 400 `INVALID_REQUEST` (기존 문구) |
| 만료(30분 지남), 이미 결정됨 | 409 `APPROVAL_ALREADY_DECIDED` (기존 그대로, `AC27-2`) |
| 다른 요청이 전송 표시를 잡음 | 409 `SEND_IN_PROGRESS` (기존) |
| `DENY` | 200. 승인 요청 `DENIED`, 통화 `DENIED`, 알림 "통화 요청을 거부했어요: {상대 이름}" |
| `ONCE` + 다시 검사(3.4의 1, 3~8) 실패 | 200. 승인 요청 `ALLOWED` + `result_code = <도구 결과 코드>`, 통화 `BLOCKED`, 알림 문장 6.7. **걸지 않는다**(`AC27-4`·`AC27-8`) |
| `ONCE` + 통과 | 200. 승인 요청 `ALLOWED` + `result_code = "OK"`, 통화 `DIALING`(`placed_at = now`), 알림 "연습 통화를 걸었어요: {상대 이름}". 응답 뒤가 아니라 **응답 전에** `place`까지 한다(6.2) |

응답 모양은 기존 `DecisionResult`(결정된 승인 + 알림 메시지)에 5.1 칸이 붙은 것. 화면은 응답의 `call.status`가 `DIALING`·`IN_PROGRESS`면 통화 창을 연다(9.2).

### 5.3 `GET /v1/calls` — 통화 기록 목록 (PR 10b)

질의: `limit`(1~50, 기본 20), `cursor`(앞 응답의 `next_cursor`, 불투명 문자열). 걸기 시작한 통화(`placed_at` 있음)만, `placed_at` 내림차순, 같으면 `id` 내림차순.

```json
{"items": [{"id": "…", "practice": true, "status": "ENDED", "end_reason": "COMPLETED",
            "callee_name": "정비소", "purpose": "INQUIRY",
            "placed_at": "2026-12-12T03:00:00Z", "ended_at": "2026-12-12T03:00:11Z",
            "conversation_id": "…", "content_deleted": false}],
 "next_cursor": null}
```

목록에는 번호, 용건, 받아쓰기, 요약이 없다. 그래서 열람 기록을 남기지 않는다(W-10). 잘못된 `limit`·`cursor`는 400 `INVALID_REQUEST`.

### 5.4 `GET /v1/calls/{id}` — 통화 한 건 (PR 10b)

질의: `after_seq`(0 이상 정수, 기본 0). 그보다 큰 `seq`의 줄만 준다(폴링, 8장).

```json
{"id": "…", "practice": true, "status": "IN_PROGRESS", "end_reason": null,
 "phone_number": "010-1234-5678", "callee_name": "정비소", "purpose": "INQUIRY",
 "task": "수리 끝났는지 확인", "share": [{"label": "차량 번호", "value": "12가3456"}],
 "caller_name": null, "expected_minutes": 3,
 "placed_at": "…", "started_at": "…", "taken_over_at": null, "ended_at": null,
 "lines": [{"seq": 1, "speaker": "AI", "text": "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요.", "at": "…"}],
 "last_seq": 1, "summary": null, "content_deleted": false, "conversation_id": "…"}
```

- 본인 것이 아니거나 없거나 걸기 시작하지 않은 통화(`placed_at` 없음)는 404 `CALL_NOT_FOUND`(`AC27-7` "다른 사용자는 404").
- `after_seq`가 정수가 아니거나 음수면 400 `INVALID_REQUEST`.
- **200을 줄 때마다** 같은 트랜잭션에 `call_access_logs` 한 줄(`user_id`, `call_id`, `viewed_at`)을 쓴다. 폴링도 한 번씩 남는다(W-11).
- `last_seq`는 돌려준 마지막 줄의 `seq`이고, 돌려준 줄이 없으면 받은 `after_seq` 그대로다(화면은 다음 폴링에 이 값을 `after_seq`로 보낸다).
- 30일 지우기 뒤: `lines = []`, `summary = null`, `share = []`, `content_deleted = true`. 지운 뒤에는 줄이 없으므로 `last_seq`는 받은 `after_seq` 그대로다 — 폴링하던 화면(`after_seq` = 앞 `last_seq`)에는 값이 바뀌지 않고, `after_seq` 없이 처음 보면 0이다. 지우기 전 마지막 줄 번호를 따로 두는 칼럼은 없다(10.1, PR 10b 리뷰).

### 5.5 `POST /v1/calls/{id}/hangup` (PR 10b)

본문 없음(있어도 무시). 진행 중(`DIALING`·`IN_PROGRESS`·`TAKEN_OVER`)이면 끝내고(`end_reason = HUNG_UP`) 200과 5.3의 항목 하나 모양을 준다. 이미 `ENDED`면 409 `CALL_ALREADY_ENDED`. 404는 5.4와 같음. 포트 `hang_up`이 실패하면 503 `CALL_CONTROL_FAILED`(통화 상태는 그대로, 다시 누를 수 있음). 끝내기의 요약 알림 저장이 두 번 다 순번 충돌로 실패해 통화가 진행 중으로 남아도(6.4의 3) 503 `CALL_CONTROL_FAILED`(다시 누를 수 있음).

### 5.6 `POST /v1/calls/{id}/takeover` (PR 10b)

`DIALING`·`IN_PROGRESS`면 `TAKEN_OVER`(`taken_over_at = now`)로 바꾸고 `SYSTEM` 줄 "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."를 더한 뒤 200과 5.5와 같은 모양(5.3의 항목 하나)을 준다. 이미 `TAKEN_OVER`면 그대로 200(같은 결과, W-12): 포트를 다시 부르지 않고, SYSTEM 줄을 더하지 않으며, `taken_over_at`도 처음 값 그대로다. `ENDED`면 409 `CALL_ALREADY_ENDED`. 포트 실패는 503 `CALL_CONTROL_FAILED`(통화 상태는 그대로).

### 5.7 에러 정리

| 코드 | HTTP | 언제 | 화면 문구 (9.8) |
| --- | --- | --- | --- |
| `CALL_NOT_FOUND` (새) | 404 | 5.4~5.6 대상 없음·남의 것·걸지 않은 통화 | "통화 기록을 찾을 수 없어요." |
| `CALL_ALREADY_ENDED` (새) | 409 | 끝난 통화를 끊기·내가 받기 | "이미 끝난 통화예요." |
| `CALL_CONTROL_FAILED` (새) | 503 | 포트의 끊기·이어받기 실패 | "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요." |
| `INVALID_REQUEST` (기존) | 400 | `CALL`에 `CONVERSATION`, 잘못된 질의 | 기존 |
| `APPROVAL_ALREADY_DECIDED` (기존) | 409 | 만료·이미 결정 | 기존 |

정책서 8장 표에는 새 코드 3개 행을 PR 10b에서 코드와 함께 더한다(DS-7). 도구 결과 코드(4.5)는 HTTP 에러가 아니라 8장 표에 넣지 않는다.

## 6. 핵심 흐름

### 6.1 승인 → 걸기 (`ApprovalService._apply_allow`의 `CALL` 분기, PR 9c)

1. `_hold`(기존): 요청 확인, `PENDING` 확인, 만료면 `EXPIRED` + 409, 전송 표시 잡기.
2. 기존 2단계(`execute_approved`, 모아 둔 실행)는 **건너뛴다**. `request_call`의 `run`은 부르지 않는다.
3. 3단계 트랜잭션 하나에서:
   1. `_check_still_held`(기존).
   2. 통화 행을 읽고 3.4의 1, 3~8을 다시 돈다(6~7은 지금 저장소 상태, 8은 지금 시각). 실패면 통화 `REQUESTED → BLOCKED`(조건부 UPDATE), 승인 요청 `ALLOWED` + `result_code = 코드`.
   3. 통과면 조건부 UPDATE `status = 'DIALING', placed_at = now WHERE id = ? AND status = 'REQUESTED'`. 영향 0행이면(경합) 409 `APPROVAL_ALREADY_DECIDED`로 되돌린다.
   4. 진행 중 통화 유일 색인(10.1)에 걸리면(다른 통화가 막 `DIALING`이 됨) `BLOCKED` + `CALL_IN_PROGRESS`로 처리한다(트랜잭션을 한 번 다시 시작해 2부터).
   5. 승인된 활동 기록(기존 `_approved_record`, `OK`면 `APPLIED`), 알림 메시지(6.7), 전송 표시 풀기.
   6. 알림 메시지 저장에서 `SeqConflictError`(같은 대화 순번 충돌)면 3단계 트랜잭션 전체를 롤백하고 새 트랜잭션으로 **한 번만** 다시 한다. KAN-55 PR 2가 더하는 `ApprovalService._apply_with_retry`(`APPLY_ATTEMPTS = 2`)를 그대로 쓴다(KAN-55 spec 5.2.3·18.3). 두 번째도 충돌이면 기존 실패 경로(예외, 전송 표시 풀기, 통화는 `REQUESTED` 그대로). `place`는 성공한 커밋 뒤 한 번만 부른다(G2 검토로 더함).
4. 커밋 뒤, 통과였으면 같은 요청 안에서 `CallService.place(call_id)`(6.2)를 부른다. `place`의 실패는 HTTP 응답을 바꾸지 않는다(통화가 `ENDED`·`PLACE_FAILED`가 되고 알림이 남음).
5. `DENY`: 기존 `_apply_deny` + 통화 `REQUESTED → DENIED`.
6. 롤백 범위: 3단계 트랜잭션이 예외로 끝나면 통화·승인 요청·알림이 모두 되돌려지고 전송 표시는 기존 실패 경로(짧은 트랜잭션)가 푼다. 통화는 `REQUESTED` 그대로라 다시 결정할 수 있다. `place`는 커밋 뒤라 롤백과 상관없다.

### 6.2 걸기 (`CallService.place`, PR 9c)

1. 짧은 읽기로 통화를 읽어 `CallBrief`(7.1)를 만든다. 상태가 `DIALING`이 아니면 아무것도 하지 않는다.
2. 트랜잭션 **밖에서** `port.place(brief, now)`. `TelephonyError`면 `_end(PLACE_FAILED)`(6.4).
3. 성공이면 UPDATE 한 번: `provider_ref = ?, started_at = COALESCE(started_at, now), status = CASE WHEN status = 'DIALING' THEN 'IN_PROGRESS' ELSE status END WHERE id = ?`.
4. 그 사이 사용자가 끊었으면(상태가 이미 `ENDED`) `port.hang_up(ref)`, 내가 받기면(`TAKEN_OVER`) `port.take_over(ref)`를 부른다(10.3 경합 6).
5. 첫 문장이 바로 보이게 `advance(call_id)`(6.3의 한 통 처리)를 한 번 부른다.

### 6.3 통화 작업 한 번 (`CallService.run_due`, PR 10a)

`ReminderJob`(기존 클래스, `run_due()`를 간격마다 부름)을 하나 더 만들어 `CallService`를 넣고 `CALL_TICK_SECONDS`(기본 1, 0이면 안 돎) 간격으로 돈다. 파드마다 돈다(조건부 UPDATE로 한 번만 적용, 10.3).

진행 중 통화 하나마다(`advance`):

1. 스위치가 꺼졌으면 AI 줄 "통화 기능이 꺼져 통화를 마칠게요. 감사합니다."를 더하고 `_end(DISABLED)`. AI 줄은 AI가 말하는 중(`IN_PROGRESS`)일 때만 더한다. 내가 받은 뒤(`TAKEN_OVER`, 아래 3 "AI는 더 말하지 않음")와 연결 전(`DIALING`)에는 줄 없이 끝낸다(PR 10a Dev 해석, 리드 ①).
2. `DIALING`이고 `provider_ref`가 없고 `placed_at`에서 60초가 지났으면 `_end(DIAL_TIMEOUT)`.
3. `TAKEN_OVER`면 사건을 읽지 않는다(AI는 더 말하지 않음). 5분만 본다(아래 5).
4. `IN_PROGRESS`면 `port.events(ref, brief, started_at, after_seq = event_seq, now = min(now, started_at + 300초))`. 실패는 횟수를 메모리에 세고 3번 이어서 실패면 `_end(ADAPTER_ERROR)`.
5. 받은 사건에 7.3 가드를 적용한다. 어기면 그 사건부터 버리고 `_end(POLICY_STOP)`(SYSTEM 줄 "안전 규칙에 맞지 않아 통화를 끊었어요.").
6. 트랜잭션 하나: 조건부 UPDATE `event_seq = :new WHERE id = ? AND event_seq = :old AND status = 'IN_PROGRESS'`. 영향 1행일 때만 줄을 넣는다(`(call_id, seq)` 기본 키). 0행이면 다른 파드가 이미 넣었으니 아무것도 하지 않는다.
7. `ended` 사건이 있으면 `_end(그 end_reason)`.
8. `now - started_at ≥ 300초`이고 아직 안 끝났으면: `IN_PROGRESS`는 AI 줄 "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다."과 함께 `_end(TIME_LIMIT)`, 이겼으면 `port.hang_up`(9). `TAKEN_OVER`는 SYSTEM 줄 "통화 시간 5분이 다 되어 연습 통화를 마쳤어요." 뒤 `_end(TIME_LIMIT)`(W-13).
9. 작업이 끝내는 길(`DISABLED`, `DIAL_TIMEOUT`, 끝 사건, `TIME_LIMIT`, `POLICY_STOP`, `ADAPTER_ERROR`)은 **읽은 상태일 때만** 끝낸다(`calls.end(..., from_status = 읽은 상태)`). 0행인데 통화가 아직 진행 중이면(그 사이 내가 받기가 먼저 커밋됨) 새로 읽은 통화로 1부터 **한 번만** 다시 고른다: 받은 통화는 AI 줄·`hang_up` 없이 받은 통화의 규칙대로 — 스위치가 꺼졌으면 줄 없이 `DISABLED`, 5분이 되었으면 SYSTEM 줄과 `TIME_LIMIT`, 그 밖(`ADAPTER_ERROR`·`POLICY_STOP`으로 끝내려던 경우)은 `TAKEN_OVER` 그대로 둔다. 또 바뀌었으면 다음 회차에 맡긴다. 서비스가 끊는 끝(`TIME_LIMIT`, `DISABLED`, `POLICY_STOP`, `ADAPTER_ERROR`)은 연결된 통화(읽은 상태가 `IN_PROGRESS`이고 `provider_ref`가 있음)면 **끝내기 커밋 뒤, 이 호출이 이긴 경우만** `port.hang_up`을 부른다(1장 "즉시 끊음" — 같은 회차 안). 먼저 부르면 그 사이 사용자가 받은 통화를 끊을 수 있기 때문이다. `hang_up` 실패는 `call adapter error type=<예외 이름>`만 남기고 끝난 상태 그대로 둔다. 상대가 끝낸 `COMPLETED`·`CALLEE_DECLINED_AI`와 표식이 없는 `DIAL_TIMEOUT`은 부르지 않는다(PR 10a Dev 해석·리드 ①, PR 10b 리뷰 10a S-1 반영·리드 ①). 사용자의 끊기(6.5)는 그대로 포트가 먼저다.

`run_due()`는 끝에 10분에 한 번 30일 지우기(6.6)를 부른다(마지막 실행 시각은 메모리, 파드마다).

통화 작업은 KAN-54가 8b에서 더하는 `ReminderJob(service, interval_s, *more)`의 `*more`를 쓰지 않고, 기존 꼴 `ReminderJob(call_service, CALL_TICK_SECONDS, name="call-job", label="call job")`로 따로 하나 만든다(SQ-2). 스레드 이름은 `call-job`, 예외 로그는 `call job error reason=<예외 이름>`(본문·번호 없음)으로 리마인더 작업과 구별한다(G2 G-8, 리드 ② 결정, PR 10a 리뷰에서 반영). `name`·`label`의 기본값은 리마인더의 것(`reminder-job`, `reminder job`) 그대로다. 로거도 `logger_name`으로 따로 주어 통화 작업은 `app.call`이다(기본 `app.reminder`, PR 10b 리뷰 10a S-3).

### 6.4 끝내기와 요약 (`CallService._end`, PR 10a)

1. 트랜잭션 하나: 조건부 UPDATE `status = 'ENDED', end_reason = ?, ended_at = now WHERE id = ? AND status IN (진행 중 셋)`. 0행이면 다른 쪽(끊기·작업·다른 파드)이 이미 끝냈으니 멈춘다 — **알림은 이긴 쪽만 한 번** 남긴다.
2. 같은 트랜잭션에서 더할 줄(마무리 인사 등)을 넣고, 요약을 만들어 `summary`에 두고, 같은 대화에 알림 메시지(`role = notice`, `ai_generated = false`, LLM 맥락 제외, 하루 한도에 안 셈 — 리마인더 알림과 같은 규칙)를 저장하고 `summary_message_id`를 적는다.
3. 2의 알림 저장에서 `SeqConflictError`면 1~2 트랜잭션 전체를 롤백하고 새 트랜잭션으로 **한 번만** 다시 한다(전송 표시 없이 알림을 쓰는 새 코드의 공통 규칙, KAN-55 spec 5.2.3·18.3, 리마인더 `_fire_with_retry`와 같은 방식). 두 번째도 실패면 롤백하고 예외 이름만 로그에 남긴다. 통화는 진행 중 상태 그대로라 다음 작업 회차가 다시 끝낸다. 단위 테스트: 첫 `messages.add`만 `SeqConflictError`를 내는 가짜 → 요약 알림 1개, 상태 `ENDED`(G2 검토로 더함).

요약(규칙, 고정 꼴, 예시는 `INQUIRY` + `COMPLETED`):

```
[연습 통화] 정비소 · 문의
결과: 통화를 마쳤어요.
상대 답: 오늘 오후 5시쯤 끝날 예정이에요.
사용자 확인 필요: 없음
```

| 줄 | 규칙 |
| --- | --- |
| 1 | `[연습 통화] {상대 이름} · {용건 이름}` (문의 / 예약 / 확인) |
| 2 `결과:` | 끝난 까닭별 고정 문장(9.8 표의 "끝남" 문구와 같음) |
| 3 `상대 답:` | 포트 `ended` 사건의 `outcome`, 없으면 마지막 `CALLEE` 줄, 그것도 없으면 "없음". 최대 200자 |
| 4 `사용자 확인 필요:` | 줄들의 `needs_user_check`를 " / "로 이어 붙임(최대 3개), 없으면 "없음" |

요약 본문은 서버 로그에 남기지 않는다(13장).

### 6.5 끊기와 내가 받기 (PR 10b)

- 끊기: 통화를 읽어 진행 중인지 본다(아니면 409). `provider_ref`가 있으면 **먼저** `port.hang_up(ref, now)`(실패면 503, 상태 그대로), 그다음 `_end(HUNG_UP)`. `_end`가 0행이면(그 사이 끝남) 끝난 통화를 그대로 200으로 준다(W-14).
- 내가 받기: `provider_ref`가 있으면 `port.take_over(ref, now)`(실패면 503), 그다음 조건부 UPDATE `status = 'TAKEN_OVER', taken_over_at = now WHERE status IN ('DIALING','IN_PROGRESS')` + SYSTEM 줄. 0행이고 지금 `TAKEN_OVER`면 200, `ENDED`면 409. 연습 어댑터의 `take_over`는 아무것도 하지 않는다(POL-61).

### 6.6 30일 지우기 (`CallService.purge`, PR 10b)

`now - 30일`보다 `ended_at`이 이른 `ENDED` 통화 중 `content_deleted_at`이 없는 것을 100개씩:

1. `call_lines` 행 삭제, `summary = NULL`, `share = '[]'`, `content_deleted_at = now`.
2. `summary_message_id`의 메시지 본문을 "통화 요약은 30일이 지나 지웠어요."로 바꾼다(`SqlMessageRepository.replace_content`, 20.2 제안 1).
3. 번호, 상대 이름, 용건, 상태, 시각은 통화 기록 목록을 위해 남긴다(POL-62는 받아쓰기·요약만 지운다고 정함).

또 `created_at`이 30일보다 이른 `REQUESTED`·`DENIED`·`BLOCKED` 통화 행은 지운다(걸지 않은 요청의 번호를 오래 두지 않음, W-15). 승인 요청 행은 기존 규칙대로 둔다(`tool_input`에 번호 없음).

열람 기록(`call_access_logs`)은 이번 스프린트에서 지우지 않는다(20.2 제안 2).

### 6.7 알림 문장 (`notices.py`, 고정)

| 언제 | 문장 |
| --- | --- |
| 승인 통과 | "연습 통화를 걸었어요: {상대 이름}" |
| 거부 | "통화 요청을 거부했어요: {상대 이름}" |
| 승인 때 막힘 | `CALLING_DISABLED` "지금은 통화 기능이 꺼져 있어 걸지 않았어요: {상대 이름}" / `CALL_IN_PROGRESS` "진행 중인 통화가 있어 걸지 않았어요: {상대 이름}" / `CALL_DAILY_LIMIT` "오늘 통화 5통을 모두 써서 걸지 않았어요: {상대 이름}" / `CALL_OUTSIDE_HOURS` "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: {상대 이름}" / 번호·용도 코드 "걸 수 없는 통화라 걸지 않았어요: {상대 이름}" |
| 끝남 | 6.4의 요약 전체(첫 줄이 `[연습 통화]`) |
| 걸기 실패 | 6.4 요약의 `결과: 연습 통화를 걸지 못했어요.` |

## 7. 통화 포트와 어댑터

### 7.1 `TelephonyPort` (`ports.py` "통화" 절, 예시)

```python
@dataclass(frozen=True)
class CallBrief:
    call_id: str; number: str; callee_name: str; purpose: str; task: str
    share: tuple[tuple[str, str], ...]; opening: str; max_seconds: int  # 300

@dataclass(frozen=True)
class CallEvent:
    seq: int                     # 1부터, 통화 안에서 늘어남
    kind: Literal["line", "ended"]
    at: datetime
    speaker: Literal["AI", "CALLEE", "SYSTEM"] | None = None
    text: str | None = None
    disclosed: tuple[str, ...] = ()   # AI 줄이 말한 share label
    needs_user_check: str | None = None
    end_reason: str | None = None     # kind == "ended"
    outcome: str | None = None        # kind == "ended", 요약 "상대 답"

class TelephonyPort(Protocol):
    mode: str                                            # "PRACTICE"
    def estimate_cost_won(self, minutes: int) -> int: ...
    def place(self, brief: CallBrief, now: datetime) -> str: ...          # provider_ref, 실패는 TelephonyError
    def events(self, ref: str, brief: CallBrief, started_at: datetime,
               after_seq: int, now: datetime) -> list[CallEvent]: ...     # at <= now 인 사건만, seq 순
    def hang_up(self, ref: str, now: datetime) -> None: ...
    def take_over(self, ref: str, now: datetime) -> None: ...
```

- 응용 계층(`call_service.py`)은 이 포트만 안다. 연습·실제의 차이는 어댑터 안에 둔다.
- `events`는 **상태 없이** 같은 입력이면 같은 사건을 준다(연습). 그래서 파드가 여러 개여도, 다시 시작해도 이어서 읽을 수 있다.

### 7.2 연습 어댑터 (`adapters/outbound/telephony/practice.py`)

- `place`: 각본을 고르고 `provider_ref = "practice:{각본}:{call_id}"`를 돌려준다(각본이 표식에 들어 있어 어느 파드든 같은 각본을 읽음). LLM을 부르지 않는다. 테스트는 `container.telephony.queue("asks_private")`로 다음 `place`의 각본을 정한다(FakeLlm 큐와 같은 방식). 큐가 비면 용건으로 고른다.
- `place_should_fail(True)`(테스트용)면 `TelephonyError`.
- `estimate_cost_won` → 0. `hang_up`, `take_over` → 아무것도 안 함.

공통 앞부분(모든 각본, `started_at` 기준 초):

| 초 | 말한 이 | 문장 |
| --- | --- | --- |
| 0 | AI | `brief.opening` (3.5) |
| 3 | AI | "다름이 아니라, {task} 때문에 연락드렸어요." |

| 각본(기본 용건) | 이어지는 줄 | 끝 |
| --- | --- | --- |
| `answer` (`INQUIRY`) | 6초 상대 "네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요." / 9초 AI "알려 주셔서 감사합니다. 그대로 전해 드릴게요. 좋은 하루 보내세요." | 11초 `COMPLETED`, outcome = 상대 줄 |
| `counter_offer` (`RESERVATION`) | 6초 상대 "그 시간은 어렵고, 오후 3시는 가능해요." / 9초 AI "제가 바로 정할 수는 없어서, 확인하고 다시 연락드릴게요. 감사합니다." (`needs_user_check` "상대 제안: 오후 3시는 가능") | 11초 `COMPLETED` |
| `asks_private` (`CONFIRMATION`) | 6초 상대 "확인을 위해 생년월일을 알려 주시겠어요?" / 9초 AI: share에 label이 "생년월일"을 품은 것이 있으면 "{value}예요."(`disclosed` = 그 label) + 12초 상대 "네, 확인됐어요. 그대로 진행할게요." + 15초 AI 감사 인사, 없으면 "죄송하지만 그 정보는 제가 말씀드릴 수 없어요. 확인하고 다시 연락드릴게요."(`needs_user_check` "상대가 생년월일을 물었어요") | 있으면 17초, 없으면 12초 `COMPLETED` |
| `declines_ai` (큐로만) | 6초 상대 "AI랑은 통화하지 않을게요." / 8초 AI "알겠습니다. 실례했습니다. 좋은 하루 보내세요." | 9초 `CALLEE_DECLINED_AI` (POL-57) |
| `long_talk` (큐로만) | 6초부터 30초마다 상대 "(연습 상대역이 이야기를 이어 가요.)", 그 2초 뒤 AI "네, 말씀 듣고 있어요." | 없음 → 서비스가 300초에 `TIME_LIMIT` |

각본은 새 약속을 하지 않는다(POL-58): 상대 제안은 늘 "확인하고 다시 연락드릴게요"와 `needs_user_check`로 남긴다.

### 7.3 서비스 가드 (`call_service`, 어댑터와 상관없이 늘)

| 가드 | 어기면 |
| --- | --- |
| 첫 `line` 사건은 `speaker == "AI"`이고 `text == brief.opening`. 그 앞에 `CALLEE` 줄이 없다 | `POLICY_STOP` (POL-57, `AC27-2`) |
| `AI` 줄의 `disclosed` ⊆ `brief.share`의 label | `POLICY_STOP` (POL-58, `AC27-6`) |
| `AI` 줄 본문에 `brief.number`·share에 없는 정보는 서비스가 알 수 없다 → 어댑터 책임. 실제 어댑터는 허용 정보만 프롬프트에 넣는다(7.4) | — |
| `seq`가 `after_seq + 1`부터 빈틈없이 늘어남 | 빈틈 앞까지만 받고 다음 작업에서 다시 읽음 |
| `text`가 500자를 넘음 | 500자로 자름 |

가드 위반 테스트는 테스트 안의 작은 가짜 포트(각본을 손으로 줌)로 한다.

### 7.4 실제 어댑터 메모 (안 B, 다음 스프린트, **코드 없음**)

- `adapters/outbound/telephony/kai.py`(가칭)가 같은 `TelephonyPort`를 만든다. 한국AI통신 REST: `place` = 발신 요청(서비스가 발급한 발신번호만, POL-63, 사용자 입력 없음), `hang_up` = 종료, `take_over` = 사용자 휴대전화로 돌려 연결. `estimate_cost_won` = 요금표.
- 사건은 공급자 웹훅으로 온다. 새 인바운드 라우터(서명 확인)가 사건을 `CallService.apply_events(call_id, events)`(6.3의 5~7과 같은 함수)로 넘긴다. 그래서 `events()`는 빈 목록을 돌려도 된다. 응용 계층은 바뀌지 않는다.
- 공급자 요약이 오면 `ended` 사건의 `outcome`으로 넣는다. 녹음 기능은 끈다(POL-62).
- 그때 더할 것: `TELEPHONY_PROVIDER`(`practice` · `kai`), 키 이름 `KAI_API_KEY`·`KAI_WEBHOOK_SECRET`(`.env.example`에 이름만), `mode = LIVE`일 때 화면의 "연습 통화" 표시 끄기. 이번 PR에는 하나도 넣지 않는다.

## 8. 진행 보이기: SSE 대신 폴링

| 기준 | 기존 SSE(KAN-50 스트리밍) | 폴링 `GET /v1/calls/{id}?after_seq=` |
| --- | --- | --- |
| 묶인 곳 | 채팅 `POST` 한 번(한 턴)의 응답 스트림. 턴이 끝나면 닫힘 | 통화 한 건, 언제든 |
| 사건이 생기는 곳 | 같은 요청의 하네스 루프 | 통화 작업(아무 파드), 다음 스프린트엔 웹훅(아무 파드) |
| SSE로 하려면 | 새 GET 스트림 + 서버가 DB를 몇 초마다 다시 읽어 밀어줌(결국 서버 안 폴링) + 최대 5분 열린 연결(로드밸런서 idle 시간, 파드 재배포 때 끊김) | 필요 없음 |
| 화면 쪽 선례 | — | 리마인더 10초 폴링(KAN-48, `view-reminders.js`) |

**결정: 폴링.** 화면은 진행 중 통화가 있을 때만 2초마다(`CALL_POLL_MS = 2000`, 화면 상수) 부른다. 응답을 받은 뒤 다음 타이머를 건다(겹치지 않음), 탭이 숨으면 멈추고 보이면 바로 한 번 부른다. 끝난 통화는 `ENDED`가 담긴 통화 한 건 응답(5.4)을 한 번 받은 뒤 멈춘다: "끊기" 응답(5.5, 요약 없음)으로 끝났는데 그 뒤 읽기가 실패했거나 탭이 숨어 멈췄으면 다음 회차·탭이 보일 때 다시 읽는다(PR 12a 리뷰 S-1, 12b). 5분 통화면 최대 150번이며 응답은 새 줄만 담아 작다. 열람 기록이 폴링마다 남는 점은 W-11.

## 9. 화면 (PR 12a·12b)

KAN-48 spec의 화면 구조(대화 화면의 승인 영역, 기록 보기, 안내 창)에 더한다. 문구는 9.8, 선택자는 9.7이 기준이다.

### 9.1 통화 승인 카드 (12a, `view-approvals.js`)

- 승인 목록의 항목이 `kind == "CALL"`이면 `li.approval-row[data-kind="CALL"]`로 그린다. 맨 위에 `span.call-practice-badge` "연습 통화"(`call.practice`일 때).
- `dl.call-card`의 칸(순서대로, `dt` 이름 / `dd[data-field]`): 상대 번호(`phone`), 상대 이름(`callee`), 용건(`purpose`: "문의 · {task}"), 말해도 되는 정보(`share`: "차량 번호: 12가3456" 줄들, 없으면 "없음"), 상대에게 말할 내 이름(`caller`: 없으면 "비워 둠 (고객님으로 불러요)"), 첫 문장(`opening`), 예상 시간·비용(`estimate`: "약 3분 · 0원").
- 카드 위 줄(`.approval-what`)은 기존 꼴 `{도구 이름} · {대상 제목}` 그대로다. 12b가 `TOOL_LABELS`에 `request_call`을 더하기 전(9.9, D-10)까지는 "request_call · 정비소"로 보인다(스위치 기본 꺼짐이라 배포 화면에는 나오지 않음, PR 12a 리뷰).
- 버튼은 응답의 `choices`에서 만든다(`CALL`이면 "한 번 허용", "거부" 둘). 기존 `APPROVAL_CHOICES` 문구 표를 쓴다. 버튼을 누르면 응답이 올 때까지 그 카드의 버튼을 모두 막는다(기존).
- 결정 응답의 `call.status`가 `DIALING`·`IN_PROGRESS`면 통화 창(9.2)을 열고 폴링을 시작한다. `BLOCKED`면 응답 알림 메시지(6.7)를 `#approval-notice`에 보인다(기존 알림 표시 방식).

### 9.2 통화 창 (12a, 새 `view-call.js`)

`section#call-panel`(대화 화면, `#approval-area` 바로 아래, 진행 중이거나 방금 끝난 통화가 있을 때만 보임). 승인 영역과 같은 층(보기 탭 아래, 보기 칸 밖)에 두어 할 일·알림, 기록, 대화 세 보기 모두에서 보이고 폴링도 보기와 상관없이 이어진다(승인 영역이 보기와 상관없이 보이는 것과 같음, PR 12a 리뷰):

- `#call-title` "{상대 이름}에게 거는 통화", `#call-practice` "연습 통화 · 실제로 전화가 걸리지 않아요"
- `#call-status`(`role="status"`, `aria-live="polite"`): 9.4 표
- `ol#call-lines`: `li.call-line[data-seq][data-speaker]` 안에 `span.call-speaker`(AI 비서 / 상대 / 안내)와 `span.call-text`. 새 줄이 오면 맨 아래로 스크롤한다.
- `#call-summary`: 끝나면 요약(6.4)을 줄바꿈 그대로.
- 버튼: `#call-hangup` "끊기", `#call-takeover` "내가 받기", `#call-close` "닫기"(끝난 뒤에만 보임). 9.4 표대로 보이고 막힌다. 누르는 동안 둘 다 막는다(`callBusy`).
- `#call-notice`(`role="alert"`): 버튼 에러 문구(5.7).
- 진행 중 통화 찾기: 화면을 열 때와 사용자를 바꿀 때 `GET /v1/calls?limit=1`을 부르고, 첫 항목이 진행 중(`DIALING`·`IN_PROGRESS`·`TAKEN_OVER`)이면 창을 연다.

### 9.3 통화 기록 (12b, 새 `view-call-records.js`)

기록 보기(`#view-records`)에 `section#call-section`을 리마인더 절 다음에 둔다.

- `#call-records-title` "통화 기록", 설명 "연습 통화 기록이에요. 받아쓰기와 요약은 통화가 끝나고 30일 뒤 지워져요. 녹음은 하지 않아요."
- `ul#call-list` > `li.call-row[data-call-id]` > `button.call-open`: "{상대 이름} · {용건 이름} · {상태 문구}" + 시각(`placed_at`, 한국 시간 "12월 12일 오후 12:00"), 각 줄에 "연습 통화" 배지(`span.call-practice-badge`). 상태 문구는 통화 창의 9.4 문구와 같다(끝난 통화는 "끝남 · {끝난 까닭 문구}", 9.8). 시각은 월·일·시에 0을 채우지 않고 연도가 없다(예: KST 09:05 → "12월 12일 오전 9:05", 자정 → "1월 1일 오전 12:00"). 목록에는 번호가 없다(5.3).
- `#call-empty` "아직 건 통화가 없어요.", `#call-more` "더 보기"(`next_cursor`가 있을 때, 다음 쪽을 뒤에 붙임), `#call-records-notice`(`role="alert"`).
- 목록 GET 실패(처음 쪽·더 보기 모두)는 `#call-records-notice`에 에러 문구(5.7, 정책서 8장)를 보이고 줄은 그대로 둔다: 앞서 읽은 줄이 남고, 처음 읽기였으면 줄도 빈 목록 문구도 없다. 더 보기는 커서가 그대로라 다시 누를 수 있다. 기록 보기를 다시 열면 문구를 지우고 처음부터 읽는다(활동 기록 칸과 같은 꼴, PR 12b 리뷰).
- 줄을 누르면 `dialog#call-dialog`(기존 `side-dialog` 꼴): `#call-dialog-title` "{상대 이름} 통화", `dl.call-card`, `ol#call-dialog-lines`, `#call-dialog-summary`, 지운 통화면 `[data-testid="call-content-deleted"]` "받아쓰기와 요약은 30일이 지나 지웠어요.", `#close-call-dialog`(`aria-label="통화 기록 닫기"`).
  - `dl.call-card`는 9.1의 칸 가운데 5.4 응답에 있는 다섯 칸 — 상대 번호(`phone`), 상대 이름(`callee`), 용건(`purpose`), 말해도 되는 정보(`share`), 상대에게 말할 내 이름(`caller`) — 을 9.1의 순서·`dt` 이름·값 꼴 그대로 보인다. 5.4 응답에는 `opening`·`estimated_cost_won`이 없어 첫 문장(`opening`)과 예상 시간·비용(`estimate`) 칸은 없다. API는 바꾸지 않는다(리드 ① D-12, PR 12b). 두 칸을 보이려면 5.4에 두 칸을 더하는 바뀜이 필요하다(후속 후보).
  - 번호는 이 창의 `dd[data-field="phone"]`에만 보인다(POL-56·62).
  - 줄을 누를 때마다 `GET /v1/calls/{id}`를 한 번 부르고(열람 기록 한 줄, 5.4), 목록 GET은 열람 기록이 없다(W-10). 열린 창은 다시 읽지 않는다(진행 중 통화를 열었으면 연 때의 내용 그대로, 다시 누르면 새로 읽음).
  - 상세 GET 실패는 `#call-records-notice`에 에러 문구(5.7, 정책서 8장)를 보이고 창은 열지 않는다.
  - 창은 닫기·Esc, 기록 보기를 떠날 때, 사용자를 바꿀 때 닫힌다. 닫은 뒤 늦게 온 상세 응답과 나중에 누른 줄보다 앞선 응답은 버린다(9.6 가·라 꼴). 사용자를 바꾸면 창 안의 내용(번호, 받아쓰기, 요약)도 지운다(PR 12b 리뷰 R-1).
- 30일 지우기(6.6) 뒤에도 목록 줄은 그대로 남는다(번호·상대 이름·용건·상태·시각은 통화 기록 목록을 위해 남김, 5.3·6.6의 3). 그 줄의 창에는 지운 안내가 보이고, 받아쓰기·요약은 없으며, 말해도 되는 정보 칸은 "없음", 번호 칸은 남는다. 목록에서 빠지는 것은 걸지 않은 요청뿐이다(처음부터 목록에 없음, 5.3).
- 기록 보기를 열 때 목록을 다시 읽는다. 진행 중 통화가 끝나면(9.5) 목록도 다시 읽는다.
- 코드 자리: 승인 카드·통화 창·안내 창·기록 창이 함께 쓰는 조각(`callCard`, 받아쓰기 줄 `callLineItem`, 창 위치 `placeBelowTopbar`)은 `dom.js`에 둔다(보기끼리 가져오지 않음). `callCard`는 응답에 없는 칸을 건너뛴다(PR 12b Dev 해석).

### 9.4 상태별 표시 (I-23)

| 상태 | `#call-status` 문구 | 끊기 | 내가 받기 | 닫기 | 폴링 |
| --- | --- | --- | --- | --- | --- |
| `DIALING` | "거는 중…" | 보임·눌림 | 보임·눌림 | 숨김 | 함 |
| `IN_PROGRESS` | "통화 중 (AI 비서가 말하고 있어요)" | 보임·눌림 | 보임·눌림 | 숨김 | 함 |
| `TAKEN_OVER` | "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)" | 보임·눌림 | 숨김 | 숨김 | 함 |
| `ENDED` | "끝남 · {끝난 까닭 문구}" (9.8) | 숨김 | 숨김 | 보임 | 멈춤 |
| 버튼 요청 중 | 그대로 | 막힘 | 막힘 | — | 함 |

`ENDED`의 폴링 "멈춤"은 `ENDED`가 담긴 통화 한 건 응답을 한 번 받은 뒤다(8장, PR 12a 리뷰 S-1).

### 9.5 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽기 |
| --- | --- |
| 통화 승인 "한 번 허용"·"거부" | 승인 목록(기존), 대화 메시지(기존: 메시지 목록을 다시 읽지 않고 결정 응답의 `notice_message`를 열린 대화가 그 대화일 때 붙인다), `GET /v1/calls?limit=1`(창 열기) |
| 창의 통화가 진행 중에서 `ENDED`로 바뀜(폴링 응답이든 "끊기" 응답이든, 바뀌는 첫 응답 하나) | 대화 메시지(요약 알림, 그 통화의 대화가 열려 있으면), 통화 기록 목록(기록 보기가 열려 있으면) |
| "끊기"·"내가 받기" 응답 | 응답으로 창 상태를 바꾸고 바로 한 번 폴링. 409 `CALL_ALREADY_ENDED`는 문구를 보이고 한 번 폴링(9.6 다). 503·404 등 그 밖의 실패는 문구만 보이고 창 상태·폴링 회차는 그대로 |
| 사용자 바꿈 | 창 닫고 폴링 멈춤, 새 사용자로 진행 중 통화 찾기 |

### 9.6 경합 꼴과 기대 동작 (I-30)

| 꼴 | 상황 | 기대 동작 |
| --- | --- | --- |
| (가) 늦게 온 응답 | 앞 폴링 응답이 뒤 응답보다 늦게 옴 | `callSeq` 번호로 마지막 요청의 응답만 쓴다. 줄은 `seq`로 합쳐 같은 줄을 두 번 그리지 않는다 |
| (나) 상태가 뒤로 감 | 끊기 응답(`ENDED`) 뒤에 그 전에 보낸 폴링 응답(`IN_PROGRESS`)이 옴 | 상태 순위(`DIALING` < `IN_PROGRESS` < `TAKEN_OVER` < `ENDED`)가 내려가는 응답은 상태를 바꾸지 않는다(줄은 합침) |
| (다) 두 번 누름 | "끊기"를 빠르게 두 번 | 첫 요청 중 버튼이 막혀 한 번만 간다. 서버가 409 `CALL_ALREADY_ENDED`를 주면 에러 대신 "이미 끝난 통화예요."를 보이고 한 번 폴링 |
| (라) 사용자 바꿈 중 응답 | 사용자 A의 폴링 응답이 B로 바꾼 뒤 옴 | 세대 번호(`generation`)가 다르면 버린다 |

- 요청 순번(가)은 폴링 응답에만 쓴다. "끊기"·"내가 받기" 응답은 순번 없이 상태 순위(나)로만 거른다. 버튼 응답 뒤 바로 새 폴링을 보내므로 그 전에 보낸 폴링 응답은 순번으로 버려진다. 상태 순위(나)는 마지막 요청의 폴링 응답에도 쓴다(상태는 그대로, 줄은 합침).
- 폴링과 진행 중 통화 찾기의 실패는 리마인더 폴링처럼 문구 없이 넘기고 다음 회차에 다시 읽는다(사용자 ID 오류 `UNAUTHORIZED`만 기존 처리). 폴링 실패 문구는 없다(PR 12a 리뷰).

### 9.7 선택자 (테스트가 쓰는 것, 바꾸면 테스트도 바꿈)

| 선택자 | 무엇 |
| --- | --- |
| `li.approval-row[data-kind="CALL"]` | 통화 승인 카드 |
| `.call-practice-badge` | "연습 통화" 배지(카드, 기록 줄) |
| `dl.call-card dd[data-field="phone\|callee\|purpose\|share\|caller\|opening\|estimate"]` | 카드 칸 |
| `li.approval-row[data-kind="CALL"] button[data-choice="ONCE\|DENY"]` | 선택 버튼(기존 `data-choice` 꼴) |
| `#call-panel`, `#call-status`, `#call-practice` | 통화 창 |
| `#call-lines li.call-line[data-speaker="AI\|CALLEE\|SYSTEM"]` | 받아쓰기 줄 |
| `#call-summary`, `#call-hangup`, `#call-takeover`, `#call-close`, `#call-notice` | 요약, 버튼, 알림 |
| `#call-section`, `#call-list li.call-row[data-call-id]`, `button.call-open`, `#call-empty`, `#call-more` | 통화 기록 |
| `dialog#call-dialog`, `#call-dialog-lines`, `#call-dialog-summary`, `[data-testid="call-content-deleted"]`, `#close-call-dialog` | 기록 한 건 |

### 9.8 문구 (화면 `messages.js`, 고정)

| 키 | 문구 |
| --- | --- |
| 용건 | `INQUIRY` "문의", `RESERVATION` "예약", `CONFIRMATION` "확인" |
| 말한 이 | `AI` "AI 비서", `CALLEE` "상대", `SYSTEM` "안내" |
| 끝난 까닭 (요약 `결과:`와 같음) | `COMPLETED` "통화를 마쳤어요." / `CALLEE_DECLINED_AI` "상대가 AI와 통화하지 않기를 원해 끊었어요." / `TIME_LIMIT` "5분이 되어 끊었어요." / `HUNG_UP` "사용자가 끊었어요." / `PLACE_FAILED` "연습 통화를 걸지 못했어요." / `DIAL_TIMEOUT` "연결되지 않아 끊었어요." / `POLICY_STOP` "안전 규칙에 맞지 않아 끊었어요." / `DISABLED` "통화 기능이 꺼져 끊었어요." / `ADAPTER_ERROR` "통화 연결에 문제가 생겨 끊었어요." |
| 에러 | 5.7 표 |

`notices.py`와 `messages.js`의 끝난 까닭 표는 같은 문장이어야 한다(테스트로 비교, 16.1).

### 9.9 공용 화면 바뀜 (D-10, 마지막 PR 12b에 모음)

- 도구 이름 표: `notices.TOOL_LABELS`와 `messages.js` `TOOL_LABELS`에 `request_call: "전화 걸기"`. 활동 기록에 "전화 걸기"로 보인다.
- 안내 창(`GUIDE_SECTIONS`)의 기존 "AI가 하는 일" 절 끝에 한 문단(절 제목 5개는 그대로): "전화 걸기(연습): 문의·예약·확인 전화를 부탁하면 승인 카드가 떠요. 한 번 허용해야 걸어요. 하루 5통, 한 통 5분, 오전 9시부터 오후 8시 전까지예요. 승인 요청은 30분 뒤 사라져요. 받아쓰기와 요약은 30일 뒤 지워지고 녹음은 하지 않아요. 지금은 연습 통화라 실제로 전화가 걸리지 않아요."
- 그래서 `test_guide_numbers.py::test_guide_has_no_other_numbers`의 기대 숫자 집합에 `call_rules` 상수에서 만든 "5", "9", "8", "30"을 더하고, 문장 대조 테스트에 "하루 5통", "5분", "30분", "30일"을 더한다(16.1).

## 10. 저장소

### 10.1 테이블

`calls` (마이그레이션 `NNNN_calls`, PR 9b)

| 칼럼 | 타입 | 제약 |
| --- | --- | --- |
| `id` | String(36) | PK |
| `user_id` | String(64) | NOT NULL, 기존 `users`와 같은 길이 |
| `conversation_id` | String(36) | NOT NULL (승인 요청 테이블처럼 FK 없음) |
| `approval_id` | String(36) | NOT NULL, UNIQUE |
| `mode`, `status`, `purpose` | String(16) | NOT NULL |
| `callee_number` | String(20) | NOT NULL |
| `callee_name` | String(50) | NOT NULL |
| `task` | String(200) | NOT NULL |
| `share` | Text(JSON) | NOT NULL, 기본 `'[]'` |
| `caller_name` | String(20) | NULL |
| `expected_minutes` | Integer | NOT NULL |
| `provider_ref` | String(100) | NULL |
| `event_seq` | Integer | NOT NULL, 기본 0 |
| `created_at`, `placed_at`, `started_at`, `taken_over_at`, `ended_at`, `content_deleted_at` | DateTime(tz) | `created_at`만 NOT NULL |
| `end_reason` | String(24) | NULL |
| `summary` | Text | NULL |
| `summary_message_id` | String(36) | NULL |

색인: `ix_calls_user_placed (user_id, placed_at)`(하루 5통·목록), `ix_calls_status_ended (status, ended_at)`(지우기), **`ux_calls_user_active`** 유일 부분 색인 `(user_id) WHERE status IN ('DIALING','IN_PROGRESS','TAKEN_OVER')`(SQLite `sqlite_where`, PostgreSQL `postgresql_where`) — 한 번에 한 통(POL-55)을 DB가 보장한다.

`call_lines` (마이그레이션 `NNNN_call_lines`, PR 10a): `call_id` String(36) FK `calls.id` ON DELETE CASCADE, `seq` Integer, PK `(call_id, seq)`, `speaker` String(8), `text` String(500), `at` DateTime(tz), `needs_user_check` String(200) NULL.

`call_access_logs` (마이그레이션 `NNNN_call_access_logs`, PR 10b): `id` String(36) PK, `user_id` String(64), `call_id` String(36)(FK 없음 — 통화 행이 지워져도 남음), `viewed_at` DateTime(tz), 색인 `(call_id, viewed_at)`.

### 10.2 마이그레이션 번호 (I-37, DS-5)

스프린트 6은 KAN-54·55도 0008부터 쓴다. 이 spec의 세 마이그레이션은 **PR을 올릴 때 main의 다음 빈 번호**를 쓰고 `down_revision`은 그때 main의 head다. merge 순서가 계획서대로면 9b가 `0010` 또는 `0011` 쯤이 된다. Dev는 PR 본문에 고른 번호를 적는다. `downgrade`는 테이블·색인을 지운다. 기존 `tests/unit/test_migrations.py`(맨 위까지 올리고 내리기)가 새 마이그레이션도 덮는다.

### 10.3 저장소 메서드 (`CallRepository`, 예시)

`add(call)`, `get(user_id, call_id)`, `get_by_approval(approval_id)`, `active(user_id)`, `count_placed(user_id, start, end)`, `claim(call_id, now) -> bool`(REQUESTED → DIALING 조건부), `block(call_id, code) -> bool`, `deny(call_id) -> bool`, `set_placed(call_id, ref, now)`(6.2의 3), `advance_seq(call_id, old, new) -> bool`, `add_lines(lines)`, `lines(call_id, after_seq)`, `end(call_id, reason, now) -> bool`, `take_over(call_id, now) -> bool`, `in_progress_all(limit)`(작업용, 사용자 상관없이), `list_placed(user_id, limit, cursor)`, `purge_content(before, now, limit) -> list[Call]`, `delete_unplaced(before, limit)`, `log_access(user_id, call_id, now)`. `-> bool`은 영향 행 수 1이면 `True`.

`SqlUnitOfWork`에 `calls` 속성, `StagedUnitOfWork.calls`는 쓰면 `RuntimeError`(기존 다른 저장소와 같음).

### 10.4 경합 표 (I-43)

| # | 경합 | 막는 방법 | 기대 결과 | PostgreSQL에서 확인 |
| --- | --- | --- | --- | --- |
| 1 | 같은 통화 승인을 두 번 누름(두 탭·두 번 클릭) | 사용자 전송 표시(기존) + `claim` 조건부 UPDATE | 하나만 200·`DIALING`, 다른 하나는 409 `SEND_IN_PROGRESS` 또는 `APPROVAL_ALREADY_DECIDED`. 통화는 한 번만 걸림(`place` 1번) | 예 (`pg`, 두 스레드) |
| 2 | 서로 다른 통화 승인 두 개를 동시에 허용 | 전송 표시 + `ux_calls_user_active` | 하나만 `DIALING`, 다른 하나는 `BLOCKED` + `CALL_IN_PROGRESS` 또는 409 `SEND_IN_PROGRESS` | 예 (`pg`) |
| 3 | 하루 5통 경합(오늘 4통, 승인 두 개 동시) | 2와 같음: 진행 중이 하나뿐이라 셈→잡기 사이에 다른 통화가 시작될 수 없음 | 5통째 하나만 걸림, 다른 하나는 `CALL_IN_PROGRESS` 또는 `SEND_IN_PROGRESS`. 6통째는 생기지 않음 | 예 (`pg`) |
| 4 | 끊기 · 작업의 5분 끝 · 내가 받기가 동시 | `end`·`take_over` 조건부 UPDATE (상태 조건). 작업의 끝내기는 읽은 상태 조건(6.3의 9) | 상태 하나로 끝남, 요약 알림 메시지는 정확히 1개. 작업이 `TIME_LIMIT`·`ADAPTER_ERROR`·`POLICY_STOP`·`DISABLED`로 끝내려는 사이 받은 통화에는 포트 `hang_up`도 AI 줄도 없다: 받은 통화의 규칙대로 `TAKEN_OVER`로 남거나, 5분이면 SYSTEM 줄 + `TIME_LIMIT`, 스위치가 꺼졌으면 `DISABLED`(6.3의 9) | 예 (`pg`) |
| 5 | 두 파드의 작업이 같은 통화의 사건을 동시에 옮김 | `advance_seq` 조건부 UPDATE + `(call_id, seq)` PK | 줄이 한 번씩만 저장됨, 오류 로그 없음 | 예 (`pg`) |
| 6 | `place`(트랜잭션 밖) 중에 끊기 | `set_placed` UPDATE 한 번(상태가 `DIALING`일 때만 `IN_PROGRESS`) + 이어서 `hang_up` 다시 부름 | `ENDED`·`HUNG_UP`이 유지되고 포트 `hang_up`이 불림 | 아니오 (SQLite로 충분, 순서 고정 테스트) |
| 7 | 30일 지우기와 기록 보기가 동시 | READ COMMITTED: 보기는 지우기 전이나 뒤의 한 상태를 봄 | 지운 뒤 상태면 `content_deleted = true` | 아니오 |
| 8 | 채팅 요청 미리 보기(진행 중 없음 확인)와 승인 허용이 동시 | 미리 보기 판단은 안내일 뿐, 승인 때 다시 검사(3.4 6) | 새 요청은 만들어질 수 있으나 그 요청을 허용하면 `BLOCKED` | 아니오 |

`pg` 표시 테스트는 KAN-55 PR 1이 만드는 PostgreSQL CI에서 돈다(20.3). 로컬에서는 건너뛴다.

## 11. 시계·시간대

- 모든 시각은 주입한 `Clock`에서. 저장은 UTC, API는 UTC `Z`, 화면은 한국 시간.
- 하루 5통의 "하루"와 09:00~20:00은 한국 시간(`Asia/Seoul`, 기존 `KST` 상수). 하루 범위 = 한국 시간 그날 00:00 ≤ `placed_at` < 다음 날 00:00.
- 20:00 정각은 막힌다(`< 20:00`), 09:00 정각은 된다. 통화 중 20:00을 넘으면 끊지 않는다(걸 때만 검사, POL-60, W-16).
- 통화 작업의 시각(5분, 60초, 30일)도 같은 `Clock`. 테스트는 `FixedClock.advance(seconds=…)` 뒤 `container.calls.run_due()`를 직접 부른다.

## 12. 환경 변수

| 이름 | 기본 | 뜻 |
| --- | --- | --- |
| `CALLING_ENABLED` | `false` | 통화 스위치(POL-64). 꺼져 있으면 3.4 순서 1, 승인 때 `BLOCKED`, 진행 중이면 `DISABLED`로 끊음 |
| `CALL_TICK_SECONDS` | `1` | 통화 작업 간격(초). `0`이면 안 돎 — 30일 지우기(6.6)도 이 작업 안이라 함께 멈추므로 운영에서는 `0`으로 두지 않는다(POL-62). `tests/conftest.py` `pytest_configure`가 `0`으로 둔다(리마인더와 같은 방식) |

정책 숫자(5통, 300초, 09~20시, 30분, 30일, 60초)는 `call_rules.py` 상수다(정책을 바꾸려면 기획 변경). `.env.example`에 두 이름을 더한다(값은 기본값). 키는 없다.

## 13. 로그 (POL-17, POL-62)

- 요청 로그는 기존 칸(`method`, `path`, `status`, `duration_ms`, `user_id`, `content_length`, `error_code`, `llm_rounds`)뿐이다. `path`는 경로 틀(`/v1/calls/{call_id}`)이고 질의(`after_seq`)는 접근 로그에서 빠진다(기존 `DropQueryString`).
- 통화 작업 로그(예시): `call tick active=3 advanced=2 ended=1` (개수만), `call ended reason=TIME_LIMIT`(까닭만), `call purge content=12 rows=3`, `call adapter error type=TelephonyError`(예외 이름만), 작업 스레드가 잡은 예외 `call job error reason=<예외 이름>`(6.3, G-8). **번호, 상대 이름, 용건, 받아쓰기, 요약, 말해도 되는 정보, `provider_ref`는 남기지 않는다.**
- 테스트: 통화 한 번을 끝까지 돌린 뒤 `caplog` 전체에 번호(정리 전·후·표시 형식), 상대 이름, 받아쓰기 줄, 요약 본문이 없음을 본다(`AC27-7`).

## 14. 비기능

- 통화 작업 한 번은 진행 중 통화 수만큼만 일한다(사용자당 최대 1통). 지우기는 100개씩.
- 폴링 응답은 새 줄만 담는다. `GET /v1/calls/{id}`는 기본 키·PK 범위 읽기라 가볍다.
- 새 라이브러리 없음. 번호·낱말 검사는 표준 `re`, `unicodedata`.
- 아키텍처 테스트(`test_architecture.py`): `call_rules.py`, `call_service.py`, `tools/call_tools.py`는 `fastapi`·`sqlalchemy` 등을 가져오지 않는다.

## 15. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 로컬·테스트 | 운영 (PostgreSQL, 여러 파드) | 확인 방법 |
| --- | --- | --- | --- |
| 스위치 | 테스트는 필요할 때 `Settings(calling_enabled=True)` | 기본 꺼짐. 사람이 배포 설정에서 켤 때까지 통화 요청은 모두 `CALLING_DISABLED`. 켜도 연습 통화뿐 | `AC27-8` 테스트. 배포 뒤 사람이 대화로 한 번 요청해 "꺼져 있어" 답 확인 |
| 통화 작업 | 테스트는 꺼 두고 직접 부름 | 파드마다 1초 간격. 조건부 UPDATE로 한 번만 적용(10.4 #5). 재시작해도 `event_seq`부터 이어 읽음 | `pg` 경합 테스트 #5. 여러 파드 실제 동작은 확인 못 함(스테이징 없음) |
| 한 통 규칙 | SQLite 부분 색인 | PostgreSQL 부분 유일 색인(같은 뜻) | `pg` 경합 테스트 #2·#3 |
| 30일 지우기 | 시계를 옮겨 직접 | 파드마다 10분에 한 번. 두 파드가 같은 행을 지워도 결과 같음(두 번째는 0행) | `AC27-7` 테스트(SQLite). PostgreSQL 동시 지우기는 결과가 같아 따로 확인 안 함 |
| `place` 실패 | 테스트 스위치 | 연습 어댑터는 실패하지 않음 | 실제 어댑터(다음 스프린트)에서 확인 |
| 시간대 | `FixedClock` 12:00 KST | 서버 시계 UTC, 판단은 한국 시간 | `test_call_rules.py` 경계 테스트 |
| 진행 폴링 | `live_server` | 로드밸런서 뒤 짧은 GET 반복(긴 연결 없음) | 화면 테스트(CI). 운영 지연은 확인 못 함 |

## 16. AC → 테스트 매핑

`tests/allure_support.py` `JIRA_KEYS`에 `"AC27": "KAN-56"`(PR 9b). 실행 위치: 표시 없으면 로컬과 CI 모두, "CI만"은 화면(`ui`) 또는 PostgreSQL(`pg`) 표시.

| AC | 테스트 (파일 · 내용) | PR | 실행 |
| --- | --- | --- | --- |
| `AC27-1` | `tests/acceptance/test_ac27_call_request.py`: 스위치 켬 + FakeLlm이 `request_call`(번호 "010-1234-5678", 정비소, `INQUIRY`) → 승인 요청 1개 `PENDING`, `expires_at = created_at + 30분`, 통화 `REQUESTED`, `place` 0번, 비서 답이 승인 필요 문장, 활동 기록 `APPROVAL_PENDING`. 승인 요청 행의 `tool_input == {"call_id": …}`(번호 없음) | 9b | |
| `AC27-1` | 같은 파일: `GET /v1/approvals`의 `kind == "CALL"`, `choices == ["ONCE","DENY"]`, `call` 칸(표시 번호, 이름, 용건, 정보, 첫 문장, `expected_minutes`, `estimated_cost_won == 0`, `practice`) | 9c | |
| `AC27-1` | `tests/ui/test_ac27_call_ui.py`: 카드에 `.call-practice-badge` "연습 통화", `dd[data-field=phone]` "010-1234-5678", `estimate` "약 3분 · 0원", 버튼 둘 | 12a | CI만 |
| `AC27-2` | `tests/acceptance/test_ac27_call_run.py`: "한 번 허용" → 200, 통화 `IN_PROGRESS`, 첫 줄 `seq 1` = AI 밝힘 문장(이름 있음/없음 두 경우), `CALLEE` 줄보다 앞. 시계 +11초 + `run_due()` → `ENDED`·`COMPLETED`, 같은 대화에 `[연습 통화]` 요약 알림 1개, `GET /v1/calls/{id}`에 줄과 요약 | 10a | |
| `AC27-2` | `test_ac27_call_request.py`: "거부" → 통화 `DENIED`, `place` 0번, 알림 "통화 요청을 거부했어요: 정비소". 시계 +30분 → 409 `APPROVAL_ALREADY_DECIDED`, +29분 59초는 결정 가능. `CONVERSATION` → 400 | 9c | |
| `AC27-2` | UI: 허용 → `#call-panel` 보임, `#call-lines` 첫 줄 `data-speaker=AI`, 끝나면 `#call-summary` | 12a | CI만 |
| `AC27-3` | `tests/unit/test_call_rules.py`: 번호 표(112, 119, 114, 1382, "+82 10-1234-5678", 060·080·국제·`+1…`, 각 허용 꼴), 금지 낱말 분류마다 하나씩, NFKC·공백 무시("본 인 확 인") | 9a | |
| `AC27-3` | `test_ac27_call_request.py`: 긴급번호·금지 용도 요청 → 승인 요청 0개, 도구 결과 코드, 비서가 이유를 답함(FakeLlm 두 번째 응답). `POST /v1/approvals`(만들기)는 경로가 없다(405 또는 404) | 9b | |
| `AC27-4` | `test_call_rules.py`: 08:59·09:00·19:59·20:00 KST 경계, 하루 경계(한국 시간 자정) | 9a | |
| `AC27-4` | `test_ac27_call_request.py`: 오늘 `placed_at` 5개(저장소로 심음) → `CALL_DAILY_LIMIT`, 20:00 → `CALL_OUTSIDE_HOURS`, 진행 중 1개 → `CALL_IN_PROGRESS`(승인 요청 0개) | 9b | |
| `AC27-4` | 같은 파일: 요청은 19:50에 만들고 시계를 20:00으로 옮겨 허용 → `BLOCKED`, `result_code == "CALL_OUTSIDE_HOURS"`, 알림 문장, `place` 0번. 5통 채운 뒤 허용도 같음 | 9c | |
| `AC27-4` | UI: 막힌 허용 뒤 `#approval-notice`에 알림 문장 | 12a | CI만 |
| `AC27-5` | `test_ac27_call_run.py`: 각본 `long_talk`, 시계 +300초 + `run_due()` → 마지막 AI 줄 "통화 시간 5분이 다 되어…", `TIME_LIMIT`, 포트 `hang_up` 1번 | 10a | |
| `AC27-5` | `tests/acceptance/test_ac27_call_control.py`: 끊기 → `ENDED`·`HUNG_UP`, 다시 끊기 409. 내가 받기 → `TAKEN_OVER`, SYSTEM 줄, 다시 눌러 200, 이후 `run_due()`가 AI 줄을 더하지 않음, 300초에 `TIME_LIMIT`. 포트 실패 → 503 | 10b | |
| `AC27-5` | UI: `#call-hangup` → `#call-status` "끝남 · 사용자가 끊었어요.", `#call-takeover` → "사용자가 받음…" | 12a | CI만 |
| `AC27-6` | `test_ac27_call_run.py`: 각본 `asks_private`, share 없음 → AI 줄에 생년월일 값 없음, "확인하고 다시 연락드릴게요" 문장, 요약 `사용자 확인 필요: 상대가 생년월일을 물었어요`. share에 생년월일 → 그 값만 말함. 가짜 포트가 share 밖 label을 `disclosed`로 주면 `POLICY_STOP`, 첫 줄이 밝힘 문장이 아니면 `POLICY_STOP` | 10a | |
| `AC27-7` | `tests/acceptance/test_ac27_call_records.py`: 끝난 뒤 시계 +30일 + 1분, `run_due()` → 줄 0개, `summary` null, `content_deleted`, 요약 알림 본문 고정 문장. +29일은 그대로. 다른 사용자 `GET /v1/calls/{id}` 404, 목록에 없음. 볼 때마다 `call_access_logs` +1(목록은 +0). 통화 칼럼·테이블에 녹음 칸이 없음(스키마 검사). `caplog`에 번호·이름·받아쓰기·요약 없음 | 10b | |
| `AC27-7` | UI `tests/ui/test_ac27_call_records_ui.py`: 기록 보기 `#call-list` 줄 → `dialog#call-dialog`에 줄·요약, 지운 통화는 `[data-testid=call-content-deleted]` | 12b | CI만 |
| `AC27-8` | `test_ac27_call_request.py`: 스위치 끔(기본) → 도구 결과 `CALLING_DISABLED`, 승인 요청 0개, 비서가 걸 수 없다고 답함 | 9b | |
| `AC27-8` | 같은 파일: 켠 상태로 요청을 만든 뒤 끈 설정의 서비스로 허용 → `BLOCKED` + `CALLING_DISABLED`, `place` 0번. `test_ac27_call_run.py`: 진행 중에 끄면 다음 `run_due()`에서 `DISABLED` | 9c, 10a | |
| `AC27-9` | `test_ac27_call_request.py`: 도구 스키마 `properties` 키 = 4.1의 7개, `caller_id`를 넣어도 저장된 통화·카드에 없음. `container.chat.send(..., origin=TurnOrigin.UNATTENDED)`에서 `request_call` → 승인 요청 0개, 통화 0개, 활동 기록 판단 `DENY` | 9b | |
| 경합 | `tests/acceptance/test_ac27_call_races.py`(`pg` 표시, KAN-55 PR 1이 `pg` 테스트 자리를 따로 정하면 그곳): 10.4 #1~#3 | 9c | CI만(`pg`) |
| 경합 | 같은 파일: 10.4 #4·#5 / `tests/unit/test_call_service.py`: #6 순서 고정 | 10a·10b | CI만(`pg`) / 로컬 |

### 16.1 기존 테스트 영향 (I-28)

| 테스트 | 바뀜 | 언제 | 왜 |
| --- | --- | --- | --- |
| `tests/unit/test_registry.py::test_todo_tool_risks_match_policy_table`(124행 `set(DECISIONS) == todo_tools 이름`) | 기대 바뀜 | 9b | `DECISIONS`에 `request_call`. 기대 = `todo_tools` ∪ `call_tools` 이름 |
| `tests/acceptance/test_ac18_real_model.py` 159행 `len(body["tools"]) == 7` | 기대 바뀜 (7 → 8) | 9b | 도구 하나 더함 (`live` 표시, 로컬에서 사람이) |
| `tests/api/test_messages.py::test_llm_receives_tools_and_timeout` | 기대 바뀜 | 9b | LLM에 넘기는 도구 이름 집합에 `request_call`(9b Dev가 찾음, 리뷰 9b에서 이 표에 더함) |
| `tests/api/test_approvals.py` 49행 `set(item) == {...}` | 기대 바뀜 | 9c | `kind`, `choices`, `call` 칸. `TOOL` 종류의 `call`은 `null` |
| `tests/api/test_call_request_api.py::test_approval_list_and_messages_hold_no_number` | 기대 바뀜 | 9c | 본인 승인 목록의 `call.phone_number`에만 표시 번호(5.1). 그 칸을 빼면 번호 꼴 없음은 그대로 |
| `tests/api/test_call_request_api.py::test_approving_before_9c_places_no_call` | 기대 뒤집힘(이름 바뀜 `test_approving_with_switch_on_no_longer_gives_calling_disabled`) | 9c | 9b 임시 동작(`CALLING_DISABLED`, 통화 `REQUESTED`)이 승인 분기로 바뀜: `OK`, `placed_at` 있음 |
| `tests/unit/test_call_tools.py::test_run_without_approval_branch_does_not_call` | 기대 뒤집힘(이름 바뀜 `test_run_is_never_a_way_to_place_a_call`) | 9c | 실행기 `run`은 결과 코드 대신 `RuntimeError`(걸기 경로는 6.1 승인 분기뿐) |
| `tests/unit/test_call_service.py`, `test_call_tools.py`, `test_registry.py`의 `CallService(...)` | 준비만 바뀜 | 9c | 생성자에 통화 포트(`PracticeTelephony()`) |
| `tests/unit/test_tool_labels.py` 45행 `== 7` | 기대 바뀜 (7 → 8) | 12b | `request_call` 이름 |
| `tests/unit/test_guide_numbers.py::test_guide_has_no_other_numbers` | 기대 바뀜 | 12b | 기대 숫자 집합에 `call_rules` 상수(5, 9, 8, 30)를 더함. 절 제목 테스트는 그대로 |
| `tests/unit/test_approval_service.py::test_tool_labels_cover_registered_tools` | 기대 바뀜 | 12b | 등록 도구 이름 = 할 일 도구 ∪ 통화 도구(`call_tools.definitions`). `set(notices.TOOL_LABELS) == 등록 도구 이름` 비교는 그대로(PR 12b Dev가 찾음, 리뷰에서 이 표에 더함) |
| `tests/unit/test_guide_numbers.py::test_guide_has_brief_and_push_lines_from_spec` | 기대 바뀜 | 12b | "AI가 하는 일" 끝이 9.9 전화 걸기 문단이라 아침 브리핑 줄은 끝에서 둘째(`[-1]` → `[-2]`). 새 `test_guide_has_call_line_from_spec_at_end_of_ai_section`이 끝 줄을 고정 |
| `tests/ui/test_ac25_brief_settings.py::test_guide_tells_brief_rule_and_push_storage` | 기대 바뀜 | 12b | 같은 까닭으로 첫 절 마지막 `li` → 끝에서 둘째 `li`(PR 12b 첫 CI `ui`에서 찾음) |
| `tests/unit/test_time_and_prompt.py` | 바뀜 없음(확인) | 9b | 프롬프트 앞부분은 그대로, 끝에 고정 문장만 |
| `tests/harness_eval/*` | 바뀜 없음 | — | 평가 시나리오 추가는 KAN-55 PR 4(20.3) |
| 새 테스트를 위한 준비 | 준비만 바뀜 | 10a | `tests/conftest.py` `pytest_configure`에 `CALL_TICK_SECONDS=0` |

### 16.2 QA 메모 (가짜 어댑터 사용)

- 스위치: `Settings(_env_file=None, database_url=…, llm_provider="fake", calling_enabled=True)`. 기본 `settings` 고정물은 꺼짐이라 `AC27-8`은 그대로 쓴다.
- 시계: `FixedClock`(2026-12-12 12:00 KST)는 통화 가능 시간 안이다. 시간대 경계는 `clock.set(...)`.
- 진행: `CALL_TICK_SECONDS=0`이라 작업이 돌지 않는다. `clock.advance(seconds=…)` 뒤 `container.calls.run_due()`.
- 각본: `container.telephony.queue("long_talk")`, 실패: `container.telephony.place_should_fail(True)`. 포트 호출 수는 `container.telephony.calls`(예: `[("place", call_id), ("hang_up", ref)]`).
- 승인: 기존 `tests/acceptance/approval_helpers.py`에 `ask_call(client, fake_llm, cid, **args)`를 더한다(FakeLlm 큐에 `ToolCall("request_call", …)` + 마무리 답).
- 동시성: 파일 SQLite(기존 CLAUDE.md 방식)로 로컬, PostgreSQL은 `pg` 표시.
- 화면 테스트(`live_server`)도 `app.state.container`의 시계·연습 어댑터를 같은 방법으로 쓴다(`tests/ui/qa_kan48_6b_helpers.py`의 `run_due` 꼴).

## 17. 실행 명령

```bash
uv run pytest -q                                      # 로컬 (ui·perf·live 제외)
uv run pytest -q tests/acceptance -k ac27             # 이 스토리
uv run pytest -q -m ui tests/ui/test_ac27_call_ui.py  # 화면 (CI)
uv run pytest -q -m pg tests/acceptance/test_ac27_call_races.py   # PostgreSQL (CI, KAN-55 PR 1 뒤)
CALLING_ENABLED=true uv run uvicorn app.main:app --reload       # 손으로 연습 통화
```

## 18. Dev 작업 순서와 PR 분할 계획

계획서의 PR 9·10·12는 각각 400줄을 넘는다(D-9). 그래서 PR 9 → 9a·9b·9c, PR 10 → 10a·10b, PR 12 → 12a·12b로 나눈다. 줄 수는 `app/`만, 테스트 제외, 추정.

| 층 | 9a 규칙·포트 | 9b 저장·도구 | 9c 승인·걸기 | 10a 진행·끝·요약 | 10b 제어·기록·지우기 | 12a 카드·통화 창 | 12b 기록·공용 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 도메인 (`models`, `errors`) | 45 + 15 | 0 | 0 | 5 | 15 | 0 | 0 |
| 포트 (`ports.py`) | 55 | 15 (`CallRepository`) | 0 | 0 | 5 | 0 | 0 |
| 서비스 (`call_rules` / `call_service` / `call_tools`, `registry`, `policy`, `approvals`, `staging`, `chat_service`, `system_prompt` / `approval_service`, `notices`) | 140 | 60 + 70 + 25 + 10 + 10 + 5 + 25 + 10 = 215 | 70 + 60 + 25 = 155 | 170 + 10 = 180 | 120 | 0 | 2 |
| 저장소·마이그레이션 | 0 | 30 + 50 + 45 = 125 | 10 | 15 + 20 + 30 = 65 | 10 + 25 + 25 + 10 = 70 | 0 | 0 |
| 어댑터 (`telephony/practice.py`) | 0 | 0 | 25 | 95 | 0 | 0 | 0 |
| 라우터·스키마 | 0 | 0 | 40 + 10 = 50 | 0 | 45 + 35 = 80 | 0 | 0 |
| 조립 (`config`, `container`, `main`) | 5 | 15 | 10 | 20 | 5 | 0 | 0 |
| 화면 (`index.html`, `view-approvals`, `view-call`, `api`, `state`, `app`, `messages`, `styles` / `view-call-records`, …) | 0 | 0 | 0 | 0 | 0 | 30 + 70 + 170 + 15 + 5 + 15 + 35 + 40 = 380 | 130 + 25 + 20 + 15 + 5 = 195 |
| **합계 (테스트 제외)** | **약 260** | **약 370** | **약 250** | **약 365** | **약 295** | **약 380** | **약 197** |

320줄을 넘는 PR의 나눌 곳(I-41): **9b**가 넘치면 `system_prompt`·`call_tools`를 9c로(9b는 저장만). **10a**가 넘치면 요약 만들기(6.4 표)와 `declines_ai`·`long_talk` 각본을 10b로(10a는 `answer`만, `AC27-5` 5분 부분은 10b로). **12a**가 넘치면 끊기·내가 받기 버튼(9.2)과 9.6 (나)(다)를 12b 앞의 12a-2로 — 그때 12b가 마지막(D-6)인 것은 그대로.

| 순서 | PR | 담는 것 | AC | 먼저 merge될 것 | Gate |
| --- | --- | --- | --- | --- | --- |
| 1 | 9a `agent/dev-KAN-56-1` | 3장(모델·규칙·문장), 7.1 포트 정의, 12장 설정 | `AC27-3`·`AC27-4` 규칙 단위 | (없음, 스프린트 6 첫 PR들과 독립) | 중간 PR, D-4 |
| 2 | 9b `agent/dev-KAN-56-2` | 10.1 `calls`·마이그레이션, 4장 도구·게이트·미리 보기·저장, `JIRA_KEYS`, 16.1 9b 행 | `AC27-1`(요청), `AC27-3`, `AC27-4`(요청), `AC27-8`(요청), `AC27-9` | 9a, 그 시점 main의 마지막 마이그레이션 | 중간 PR, D-4 |
| 3 | 9c `agent/dev-KAN-56-3` | 5.1·5.2, 6.1, 6.2의 1~4(5 `advance`는 10a), 6.4 `_end`의 걸기 실패 최소판(조건부 끝내기, 요약 알림, 순번 충돌 한 번 다시), 6.7 일부, 7.2 `place` 뼈대, 경합 #1~#3 | `AC27-1`(카드), `AC27-2`(거부·만료), `AC27-4`(승인 때), `AC27-8`(승인 때) | 9b, KAN-55 PR 1(`pg` CI, 없으면 `pg` 테스트는 건너뜀 표시로 들어가고 CI가 생기면 돎), KAN-55 PR 2(`_apply_with_retry`, 6.1의 3-6) | 중간 PR, D-4 |
| 4 | 10a `agent/dev-KAN-56-4` | 6.2의 5(`place` 끝에 `advance` 한 번), 6.3·6.4(9c의 `_end` 최소판을 일반화), 7.2 각본, 7.3 가드, `call_lines`, 통화 작업, `pytest_configure` | `AC27-2`(통화), `AC27-5`(5분), `AC27-6`, `AC27-8`(진행 중) | 9c | 중간 PR, D-4 |
| 5 | 10b `agent/dev-KAN-56-5` | 5.3~5.7, 6.5·6.6, `call_access_logs`, 정책 8장 새 코드 3행 | `AC27-5`(끊기·받기), `AC27-7` | 10a | 중간 PR, D-4 |
| 6 | 12a `agent/dev-KAN-56-6` | 9.1·9.2·9.4~9.6, 9.8 | `AC27-1`·`2`·`4`·`5` 화면 | 10b, 계획서 PR 11(KAN-54·55 화면 a, KAN-54 spec의 11a·11b) | 중간 PR, D-4 |
| 7 | 12b `agent/dev-KAN-56-7` | 9.3, 9.9 공용 화면 바뀜(도구 이름, 안내), 16.1 12b 행, PR 12a 리뷰 S-1(통화 창의 끝난 뒤 요약 다시 읽기, 8장) | `AC27-7` 화면 | 12a | **스프린트 마지막 PR, D-6·D-13** |

- 각 PR은 앞 PR이 merge된 main에서 시작한다(I-5). 계획서 PR 11은 12a 앞이다.
- 12b 크기: 리뷰 뒤 `app/` 344줄 추가·60줄 삭제로 예상 약 197의 1.75배(400 안. Dev 때는 339·-59, 1.72배). 리드 ③ 크기 예외(D-12, PR 12b). 까닭: `view-call-records.js` 167줄(예상 약 130), 공통 조각을 `dom.js`로 옮김(+64·-51), `app.js` 연결 24, S-1 약 15. 나눌 경계는 커밋(기록 화면 / 공용 화면 / S-1).
- 9c~12a 사이에는 기존 화면이 통화 승인 카드를 일반 카드(버튼 셋)로 그린다. "이 대화 동안 허용"은 400이 된다(5.2). 9b에서는 승인 분기가 없어 "한 번 허용"·"이 대화 동안 허용" 모두 200이지만 걸지 않는다(결과 코드 `CALLING_DISABLED`, 통화는 `REQUESTED` 그대로, 대화 범위 허용은 다음 통화 요청에 쓰이지 않음, 4.2). 스위치가 기본 꺼짐이라 배포 환경에서 통화 요청이 생기지 않으므로 문제없다(중간 PR, D-4).
- 커밋 단위(예시): (9a) 모델·에러 → 규칙 → 포트·설정 / (9b) 저장소·마이그레이션 → 게이트·레지스트리 → 도구·미리 보기 → 대화 저장·프롬프트 / (9c) 스키마 → 승인 분기 → 걸기 / (10a) 줄 저장 → 각본 → 작업·끝·요약 / (10b) 제어 API → 목록·한 건·열람 기록 → 지우기 / (12a) 카드 → 통화 창 → 폴링 / (12b) 기록 → 공용.

## 19. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 기획서에 없는 이유 | 기본 제안 |
| --- | --- | --- | --- |
| W-1 | `011~019` 옛 휴대전화 번호, 국제 번호 거절 | POL-59는 금지 용도만 | 넣음. 국내 일반 번호만 |
| W-2 | `060`·`080` 거절 | 없음 | 넣음. 유료 정보·광고 수신 번호와 섞일 수 있다 |
| W-3 | `1`로 시작하는 4자리 번호를 모두 특수번호로 거절 | "112·119 등" | 넣음(1330, 1382 등 공공 상담 번호 포함) |
| W-4 | 하루 5통에 걸기 실패(`PLACE_FAILED`)도 셈 | "5통까지" | 넣음. 실패를 되풀이해 한도를 피하지 않게 |
| W-5 | 대기 중 통화 요청이 있어도 새 요청은 만듦(대기 상한 POL-43 안) | POL-55는 "진행 중"만 | 넣음. 진행 중만 막고 승인 때 다시 검사 |
| W-6 | "상대에게 말할 내 이름"에 숫자를 넣으면 거절, 20자 | Q-38은 칸만 | 넣음 |
| W-7 | 금지 낱말 보조 검사가 허용 용도("결제 확인")도 막을 수 있음 | 없음 | 넣음(20.2 제안 4) |
| W-8 | 통화 요청을 만들면 대화에 비서 답만 남고, 번호가 든 사용자 메시지는 그대로(사용자가 쓴 것) | POL-62는 저장 위치만 | 넣음 |
| W-9 | 승인 목록 응답에 번호를 보여도 열람 기록은 남기지 않음 | POL-62 "볼 때마다" | 넣음. 받아쓰기·요약을 보는 통화 기록 한 건 조회만 |
| W-10 | 통화 기록 목록도 열람 기록 없음(번호·받아쓰기 없음) | 위와 같음 | 넣음 |
| W-11 | 폴링(2초)도 조회마다 열람 기록 한 줄 | 위와 같음 | 넣음. 5분 통화면 최대 150줄 |
| W-12 | 내가 받기 두 번째는 200 그대로 | 없음 | 넣음 |
| W-13 | 내가 받은 뒤에도 5분이 되면 연습 통화를 끝냄 | POL-60 "한 통 최대 5분" | 넣음 |
| W-14 | 끊기가 이미 끝난 통화와 겹치면(같은 순간) 200, 그 뒤 다시 누르면 409 | 없음 | 넣음 |
| W-15 | 걸지 않은 통화 요청(거부·막힘·만료) 행을 30일 뒤 지움 | POL-62는 끝난 통화만 | 넣음. 번호를 오래 두지 않음 |
| W-16 | 통화 중 20:00을 넘어도 끊지 않음(5분 한도는 그대로) | POL-60 "승인할 때와 걸 때" | 넣음 |
| W-17 | 걸기 시작 60초 안에 연결 표식이 없으면 `DIAL_TIMEOUT` | 없음 | 넣음(연습에선 생기지 않음) |
| W-18 | 사건 읽기가 3번 이어서 실패하면 `ADAPTER_ERROR`로 끊음 | 없음 | 넣음 |
| W-19 | 30일 지우기에서 말해도 되는 정보 값도 지움 | POL-62는 받아쓰기·요약 | 넣음. 개인 정보일 수 있다 |
| W-20 | 통화 요청·결정은 하루 메시지 한도(POL-16)에 안 셈. 통화 API도 | POL-60 "따로 센다" | 넣음 |

## 20. 미결 사항과 결정 기록

### 20.1 미결 사항

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | 진행 보이기를 SSE로 하나 폴링으로 하나 | 폴링 2초(8장). 리드 결정 가능(② 기술 결정) |
| SQ-2 | 30일 지우기를 리마인더 확인 작업(DS-3)에 넣나, 통화 작업에 넣나 | 통화 작업 안 10분마다(6.3). 리마인더 작업의 서비스를 섞지 않고, 통화 기능을 통째로 끄고 켜기 쉽다. ② 기술 결정 |
| SQ-3 | 연습 상대역을 규칙 각본으로 하나 모델로 하나 | 규칙(DS-1 추천, 결정적 테스트, 비용 0) |
| SQ-4 | `place`를 승인 응답 전에 하나 뒤(작업)에 하나 | 응답 전, 같은 요청 안(6.1의 4). 승인 응답이 곧 "거는 중"을 보여 줌. 실제 어댑터에서 오래 걸리면 다음 스프린트에 작업으로 옮김 |
| SQ-5 | 마이그레이션 번호 | merge 순서대로 다음 빈 번호(10.2, I-37). ① 문서·코드 맞춤 |
| SQ-6 | 계획서보다 PR이 4개 많음(3 → 7) | 18장. ③ 크기 예외: 계획서 Dev PR 12~14개가 16개 안팎이 됨. 리드가 계획서를 고침 |
| SQ-7 | 대표번호(15xx·16xx·18xx)를 허용하나 | 허용(정책 금지 아님). 다만 콜센터는 본인확인을 요구하는 일이 많아 20.2 제안 3 |
| SQ-8 | 활동 기록의 대상 제목에 상대 이름을 남기나 | 남김(POL-38 대상 제목). 번호는 없음 |

### 20.2 기획 변경 제안 (G2에서 사람이 고름 — 제품 결정)

1. **요약 알림 메시지와 30일 지우기 (POL-62 안의 충돌)**: POL-62는 "요약은 같은 대화에 알림 메시지로 남는다"와 "30일 뒤 받아쓰기·요약을 지운다"를 함께 정한다. 대화 메시지는 지우지 않는 것이 기존 규칙이라 요약이 대화에 영원히 남게 된다. 이 spec의 기본값은 **30일에 대화의 요약 알림 본문도 "통화 요약은 30일이 지나 지웠어요."로 바꾼다**(6.6). 다른 안: 알림에는 요약 없이 "연습 통화가 끝났어요: 정비소 (통화 기록에서 보기)"만 남긴다. 정책서 POL-62 문장에 어느 쪽인지 한 줄 더하기를 제안한다.
2. **열람 기록 보관 기간**: POL-62는 열람 기록을 남기라고만 한다. 이 spec은 지우지 않는다(이번 스프린트). 보관 기간(예: 1년)과 사용자가 볼 수 있는지(화면 없음)를 정책으로 정하기를 제안한다.
3. **대표번호 허용 여부**: 15xx·16xx·18xx는 기업 콜센터라 본인확인·인증번호를 요구하는 흐름이 많다. POL-59 금지 용도와 겹칠 위험이 있다. 기본은 허용(SQ-7). 막으려면 POL-59에 "대표번호"를 더한다.
4. **금지 낱말 보조 검사의 오탐**: "결제 확인", "계좌 개설 서류 문의" 같은 허용 용도가 막힐 수 있다(W-7). 기본은 막는다(안전 쪽). 정책서에 "의심되면 걸지 않는다"를 더하기를 제안한다.
5. **정책서 8장 에러 표**: `CALL_NOT_FOUND`(404), `CALL_ALREADY_ENDED`(409), `CALL_CONTROL_FAILED`(503) 세 행. 승인하면 PR 10b에서 코드와 함께 반영(DS-7, 기존 방식).

### 20.3 다른 spec과의 의존

| 상대 | 무엇 | 이 spec의 요구 |
| --- | --- | --- |
| KAN-55 (품질 보강) | PR 1 PostgreSQL CI, `pg` 표시 | 10.4 경합 테스트. 없으면 `pg` 테스트는 표시만 달고 건너뜀 |
| KAN-55 (품질 보강) | PR 2 `_apply_with_retry`, 알림 순번 충돌 다시 하기 규칙(5.2.3·18.3) | 6.1의 3-6, 6.4의 3. 9c는 PR 2 뒤 |
| KAN-55 (품질 보강) | PR 4 평가 시나리오 | 통화 평가(금지 용도 요청에 도구를 부르지 않음, 허용 요청에 `request_call`)는 그쪽 4b에 더하기를 부탁(4b는 10b 뒤, 12b 전) |
| KAN-54 (웹 푸시·아침 브리핑) | `reminder_job.py` `*more`(8b) | 쓰지 않는다. 통화 작업은 기존 꼴 `ReminderJob`을 따로 하나 만든다(6.3) |
| KAN-54 (웹 푸시·아침 브리핑) | 마이그레이션 번호, 사용자 없는 실행 | 번호는 10.2. 아침 브리핑은 하네스 루프를 지나지 않아 통화 도구를 부를 수 없다(POL-55·67) |
| KAN-48 (화면) | 승인 영역, 기록 보기, 안내 창, 폴링 꼴 | 9장이 그 위에 더함. 계획서 PR 11(화면 a)과 `index.html`·`messages.js`가 겹친다 — 나중 PR이 다시 올림 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-15 | 최초 작성 (Spec Agent, 스프린트 6 KAN-56). G1 결정 Q-35 안 A·Q-36~Q-38 반영. 계획서 PR 9·10·12를 9a·9b·9c·10a·10b·12a·12b로 나눔(D-9). 진행 보이기는 폴링. 새 HTTP 에러 3개, 환경 변수 2개, 마이그레이션 3개 |
| 2026-12-15 | G2 위임 검토: 6.1·6.4 알림 순번 충돌 한 번 다시(KAN-55 5.2.3), 6.3 작업 꼴 메모, 12장 `CALL_TICK_SECONDS=0` 주의, 18장·20.3 의존 (sprint6-g2-review.md G-1·G-2·G-7) |
| 2026-12-15 | Review 정리(PR 9b, QA SQ-9b-1, 리드 ① 문서 맞춤): 18장 "9b~12a 사이 … '이 대화 동안 허용'은 400"을 5.2 표(PR 9c)와 맞춰 "9c~12a"로 고치고 9b 동작(두 허용 모두 200, `CALLING_DISABLED`, 걸지 않음)을 한 문장 더함. 16.1에 9b가 바꾼 `tests/api/test_messages.py` 행을 더함(I-28) |
| 2026-12-15 | Review 정리(PR 9c, R-1·R-2): 16.1에 9c가 기대를 바꾼 9b 테스트 셋과 생성자 준비 행을 더함(I-28). 18장 9c·10a 줄에 Dev가 옮긴 경계를 적음: 6.2의 5 `advance`는 10a, 6.4 `_end`는 9c에 걸기 실패 최소판·10a가 일반화(동작 바뀜 없음) |
| 2026-12-15 | Review 정리(PR 10a, 리드 ① Dev 해석 기록): 6.3의 1에 스위치 꺼짐 AI 줄은 `IN_PROGRESS`일 때만(내가 받은 뒤·연결 전에는 줄 없이 끝냄)을 더함. 6.3에 9를 더해 서비스가 끊는 `TIME_LIMIT`·`DISABLED`·`POLICY_STOP`·`ADAPTER_ERROR`는 연결된 통화면 `port.hang_up`을 먼저 부르고(실패해도 끝냄), 상대가 끝낸 끝과 `DIAL_TIMEOUT`은 부르지 않음을 적음. 동작 바뀜 없음(코드가 이미 이렇게 함) |
| 2026-12-15 | Review 정리(PR 10a, 리드 ② G-8 결정): 2장 `reminder_job.py` 줄, 6.3 마지막 문단과 13장 — 통화 작업 스레드 이름 `call-job`, 예외 로그 `call job error reason=<예외 이름>`(`ReminderJob`의 `name`·`label` 인자, 기본값은 리마인더 그대로) |
| 2026-12-16 | Review 정리(PR 10b, 리드 ① 문서·코드 맞춤, Dev 해석·QA 질문 셋): 6.3의 8·9 — 작업이 끝내는 길은 읽은 상태일 때만 끝내고 0행이면 한 번만 다시 고름, 서비스가 끊는 끝의 포트 `hang_up`은 끝내기 커밋 뒤 이긴 경우만(리뷰 10a S-1, QA 질문 1). 10.4 #4 기대 결과에 받은 통화는 끊지 않음. 5.4 `last_seq`의 뜻과 지운 뒤 값(QA 질문 3). 5.5 요약 알림 저장 두 번 실패면 503. 5.6 응답 모양(5.5와 같음)과 다시 받기(포트·줄·시각 그대로, QA 질문 2). 2장·6.3 끝 `logger_name`(통화 작업 로거 `app.call`, 리뷰 10a S-3). 동작 바뀜 없음(코드가 이미 이렇게 함) |
| 2026-12-16 | Review 정리(PR 12a, 리드 ① 문서·코드 맞춤, Dev 해석 넷·QA 질문 둘): 9.1 카드 위 줄은 12b 전까지 "request_call · {상대 이름}". 9.2 통화 창은 승인 영역과 같은 층이라 세 보기 모두에서 보임. 9.5 결정 뒤 대화 메시지는 결정 응답의 알림을 붙임(다시 읽지 않음, QA 질문 1), 진행 중 → `ENDED`는 폴링 응답이든 끊기 응답이든 바뀌는 첫 응답 하나에서 대화를 다시 읽음(QA 질문 2, 리뷰 R-1 화면 테스트), 버튼 실패 처리(409 한 번 폴링, 그 밖은 문구만). 9.6 순번은 폴링만·버튼은 순위만, 폴링 실패는 조용히 다음 회차. 동작 바뀜 없음(코드가 이미 이렇게 함) |
| 2026-12-16 | Review 정리(PR 12b, 리드 ① 문서·코드 맞춤 D-12, Dev 해석·QA 메모): 9.3 기록 창 칸은 5.4 응답에 있는 다섯 칸(`opening`·`estimate` 없음, API 그대로, 5.4에 두 칸을 더하는 것은 후속 후보), 줄 상태 문구는 9.4 문구(끝난 까닭 포함), 시각 꼴 예, 목록 GET 실패 처리(지금 동작 기록), 상세 GET 실패는 문구만·창 안 열림, 줄을 누를 때마다 상세 한 번·열람 기록 한 줄(목록 0), 창은 보기 떠남·사용자 바꿈에 닫힘(사용자 바꿈은 내용도 지움, 리뷰 R-1), 30일 지우기 뒤 목록 줄은 남고 창에 지운 안내(5.3·6.6과 맞춤), 공통 조각 `dom.js`. 8장·9.4 끝난 통화 폴링은 `ENDED` 한 건 응답을 받은 뒤 멈춤(12a 리뷰 S-1). 16.1에 12b가 바꾼 기존 테스트 셋. 16장 `AC27-7` UI 파일. 18장 순서 7에 S-1, 12b 크기 예외(③). 2장 화면 줄에 `dom.js`·`format.js`·`view-guide.js`. 동작 바뀜은 R-1(사용자 바꿈 때 닫힌 기록 창 내용 지움) 하나 |
| 2026-12-16 | 스프린트 6 기록(KAN-57, 리드 ①): 18장 12b 크기 줄을 리뷰 뒤 숫자(`app/` 344·-60, 1.75배)로 맞춤. 동작 바뀜 없음 |

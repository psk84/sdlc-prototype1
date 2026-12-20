# Spec: KAN-66 실제 통화 — 한국AI통신 어댑터 (트랙 E, F28·S32)

> 원본: repo `docs/specs/KAN-66/spec.md`. 작성 2026-12-20, Spec Agent(테크리드), 파이프라인 0.8.4.
> 입력: 기획서 F28·S32(`AC32-1`~`AC32-6`), 정책서 5-5장 POL-55~65, 5-7장 POL-71(제안, 이 G2에서 확인), POL-19·21, 계획서 `docs/sprints/sprint7-plan.md`(G1 안 3), `docs/planning/04-ai-calling.md`, KAN-56 spec 7장·12장, `app/` 통화 코드.
> 공급자 문서는 2026-12-20 공개 문서(koreaaitel.com/docs)를 읽고 적었다. 직접 확인한 것은 [확인], 못 한 것은 [확인 필요]. 실제 API는 한 번도 부르지 않았다.

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 포트 | 기존 `TelephonyPort`(KAN-56 7.1) 그대로. 시그니처 안 바뀜 | 응용 계층이 연습·실제를 모르게(DS-1) |
| 어댑터 고르기 | `TELEPHONY_PROVIDER` = `practice`(기본) · `kai`. 리드 브리프의 "real"이 `kai`다 | KAN-56 7.4 메모의 이름, `LLM_PROVIDER`와 같은 꼴(SQ-9) |
| 실제 어댑터 | `app/adapters/outbound/telephony/kai.py`, 한국AI통신 REST를 표준 `urllib.request` + `json`으로 | 새 라이브러리 없음(웹 푸시와 같은 방식) |
| 통화 방식 | 공급자 **매니지드 에이전트**(`AgentId` + 통화별 `CallContext.Instruction`) | 통화 중 이벤트 조회(`live-events`)와 통화 전환이 이 방식에서만 된다 [확인] |
| 상태·받아쓰기·요약 받기 | **(b) 확인 요청(폴링)** 기본. 웹훅(a)은 안 씀(4장, SQ-1) | 인프라 변경 없음, 맥북 로컬에서도 동작, 통화 중 받아쓰기는 웹훅으로 오지 않음 |
| 시험 번호 목록 | `CALL_TEST_NUMBERS`(필수, 비면 시작 안 함). 목록 밖은 걸지 않음 | AC32-2, POL-71 |
| 저장소 | 스키마 변경 없음. `calls.mode`에 `LIVE` 값만 더함(String(16) 그대로) | 마이그레이션 불필요. 예약한 `0017`은 쓰지 않으면 반납 |
| 테스트 | 표준 `http.server`로 띄운 가짜 HTTP 서버(127.0.0.1)만. 실제 망 호출 0 | AC32-1 괄호, 비용 |
| 실제 시험 통화 | 사람이 맥북에서(AC32-6). agent는 걸지 않는다 | 사람 할 일 |

## 2. 바뀌는 파일

| 파일 | PR | 바뀜 |
| --- | --- | --- |
| `app/config.py` | E1 | 7장 변수, `CALL_TEST_NUMBERS` 파싱 |
| `app/container.py` | E1 | `build_telephony(settings)`(시작 검사), `Container.telephony: TelephonyPort` |
| `app/domain/models.py` | E1 | `CallMode.LIVE` |
| `app/application/call_rules.py` | E1 | `CALL_NUMBER_NOT_ALLOWED` 검사 |
| `app/application/call_service.py` | E1·E2 | 모드·목록 검사(E1), 가드 `LIVE` 갈래·받은 통화 끝 확인(E2) |
| `app/application/notices.py` | E1 | `LIVE` 문장 |
| `app/adapters/outbound/telephony/kai.py` (새) | E1·E2 | 걸기·끊기·이어받기(E1), `events`(E2) |
| `.env.example` | E1 | 이름만, 값 비움 |
| 화면(`messages.js`, 배지) | **S**(D-10) | `practice == false`면 "연습 통화" 배지 숨김, 통화별 "연습" 문구 바꿈(11.1) |

## 3. 도메인과 규칙

### 3.1 모드
- `CallMode.LIVE` 추가. `CallCard.to_call`은 `mode = port.mode`(지금은 상수 `PRACTICE`). 승인 응답 `call.practice = mode is PRACTICE`(기존 칸, 값만 따라감).
- 어댑터 `mode`: 연습 `"PRACTICE"`, kai `"LIVE"`.

### 3.2 시험 번호 목록 (POL-71 제안, AC32-2)
- `CALL_TEST_NUMBERS`: 쉼표로 나눈 번호. 시작 때 각 값을 `call_rules.normalize_number`로 정리해 `frozenset`. 정리 실패·빈 목록이면 시작하지 않는다(7.2). **빈 목록 = 아무에게도 못 검**(누구에게나 걸기는 사람이 따로 정함, POL-71).
- 검사 자리(모드가 `LIVE`일 때만):
  1. 요청(`check_request`): KAN-56 3.4 순서의 번호 꼴 검사 바로 뒤. 밖이면 도구 결과 `CALL_NUMBER_NOT_ALLOWED`, 승인 요청 0개, 비서가 "시험 기간에는 미리 동의한 번호에만 걸 수 있어요"를 답한다.
  2. 승인(`recheck`): 목록이 그 사이 바뀌었을 수 있어 다시 본다. 밖이면 `BLOCKED` + `result_code = CALL_NUMBER_NOT_ALLOWED`, 알림 "시험 기간에는 미리 동의한 번호에만 걸 수 있어 걸지 않았어요: {상대 이름}", `place` 0번.
  3. 어댑터 `place`: 한 번 더(방어). 밖이면 HTTP 없이 `TelephonyError` → `PLACE_FAILED`.
- HTTP 에러 코드는 새로 없다(도구·결과 코드만). 정책서 8장 표는 안 바뀜.

### 3.3 첫 문장 가드 (POL-57, SQ-3)
실제 통화에서는 상대가 먼저 "여보세요"라고 말하는 것이 보통이라, 기존 가드(첫 줄이 AI 밝힘 문장, 그 앞에 `CALLEE` 줄 없음, KAN-56 7.3)는 실제 통화를 늘 끊는다. `LIVE`만 이렇게 바꾼다(연습은 그대로).

| 가드 | `PRACTICE` | `LIVE` |
| --- | --- | --- |
| 첫 `AI` 줄 | `text == opening` | 정규화(NFKC, 공백·문장부호 제거)한 `text`가 정규화한 `opening`으로 **시작** |
| 첫 `AI` 줄 앞 `CALLEE` 줄 | 있으면 `POLICY_STOP` | 허용 |
| `disclosed` ⊆ share label | 그대로 | 그대로(어댑터가 계산, 5.4) |

### 3.4 끝난 까닭 대응 (SQ-4)
새 `CallEndReason`을 만들지 않는다(화면 문구가 안 늘게).

| 공급자 통화 상태 [확인 필요: 값 목록이 문서에 없음, 일반 꼴로 가정] | `end_reason` |
| --- | --- |
| `completed` | `COMPLETED` |
| `busy`, `no-answer`, `rejected`, `canceled`, `failed` | `DIAL_TIMEOUT`("연결되지 않아 끊었어요.") |
| 그 밖의 끝 상태 | `ADAPTER_ERROR` |

`CALLEE_DECLINED_AI`는 실제 어댑터가 내지 않는다(요약 스키마에 그런 칸이 있는지 [확인 필요]). 우리 쪽이 먼저 끝낸 통화(`HUNG_UP`, `TIME_LIMIT` 등)는 조건부 UPDATE로 이미 끝나 있어 공급자 끝 상태는 무시된다(KAN-56 6.4의 1).

### 3.5 알림 문장 (`notices.py`, `LIVE`일 때)

| 자리 | `PRACTICE`(그대로) | `LIVE` |
| --- | --- | --- |
| 승인 통과 | 연습 통화를 걸었어요: {이름} | 전화를 걸었어요: {이름} |
| 요약 첫 줄 | `[연습 통화] …` | `[통화] …` |
| `PLACE_FAILED` | 연습 통화를 걸지 못했어요. | 전화를 걸지 못했어요. |
| 내가 받기 줄 | …(연습 통화라 실제로 연결되지는 않아요) | 사용자 휴대전화로 통화를 돌렸어요. |
| 받은 뒤 5분 줄 | 통화 시간 5분이 다 되어 연습 통화를 마쳤어요. | 통화 시간 5분이 지나 기록을 마쳤어요. 통화는 휴대전화에서 이어질 수 있어요. |

`call_summary`, `call_placed`, 끝 문장 함수에 `live: bool = False` 인자를 더한다(기존 호출·테스트는 그대로).

## 4. 상태·받아쓰기·요약 받기: 웹훅 vs 확인 요청

배포 앱은 공용 ALB의 IP 제한 뒤에 있고(POL-21), 공개 인터넷에 열지 않는다.

| 기준 | (a) 웹훅 | (b) 확인 요청(폴링) — **추천** |
| --- | --- | --- |
| 받는 길 | 공급자 → 우리 새 공개 경로(예: `POST /v1/telephony/kai/status`) | 우리 통화 작업(기존 1초 간격, KAN-56 6.3) → 공급자 REST |
| 인프라 | ALB 규칙에 공급자 고정 IP 1개(/32, 공개 문서에 있음, 바뀌면 미리 알린다고 함 [확인]) + 그 경로만 허용. 사용자 인증 밖 경로가 생김 → POL-21 판단 필요 | **변경 없음**. 파드의 바깥 HTTPS(이미 LLM API로 씀)만 |
| 맥북 로컬(AC32-6) | 공개 주소·터널이 있어야 함 | 그대로 동작 |
| 출처 검증 | `X-Signature` = HMAC-SHA256(Base64), 서명 대상은 등록 URL + 폼 파라미터를 키 순으로 이어 붙인 값, 별도 서명 비밀, `Timestamp` 나이 검사(예시 15분·미래 30초), `CallId`+이벤트 중복 제거 [확인] | 우리가 연 HTTPS 연결(TLS)과 고정 기본 주소. 응답의 `callId`가 요청한 값과 같은지 확인 |
| 통화 중 받아쓰기 | 받아쓰기 웹훅은 STT **완료 뒤** 한 번 [확인]. 통화 중 줄은 결국 `live-events` 조회·SSE가 필요 | `live-events`(커서 `after`, `hasMore`) [확인] |
| 늦음 | 상태는 즉시 | 확인 간격(`KAI_POLL_SECONDS`, 기본 2초) |
| 여러 파드 | 아무 파드가 받음 → 조건부 UPDATE | 파드마다 확인(파드 수 × 간격). 조건부 UPDATE로 한 번만 적용(기존 10.4 #5) |
| 앱 코드 | 새 인바운드 라우터·서명 검증·중복 제거 + 폴링도 필요 | 어댑터 `events()` 하나 |

**기본: (b).** 웹훅은 (b)만으로 부족할 때(호출 한도, 늦음) 다시 본다. 그때 할 일: 서명 검증 라우터, `KAI_WEBHOOK_SECRET`, ALB 규칙(사람), POL-21 예외 문장(기획 변경). 이 결정은 인프라와 POL-21에 닿아 **사람**이 정한다(SQ-1).

## 5. 실제 어댑터 (`kai.py`)

모든 요청: `https://api.koreaaitel.com`(= `KAI_BASE_URL`) + `/v1/accounts/{KAI_ACCOUNT_ID}/…`, `Authorization: Bearer {KAI_API_KEY}`, `Content-Type: application/json`, 시간 제한 `KAI_HTTP_TIMEOUT_SECONDS`. 오류는 `TelephonyError(op 이름)`만 낸다. 메시지·로그에 번호·키·`callId`·URL·응답 본문을 넣지 않는다. `provider_ref = "kai:" + callId`.

### 5.1 걸기 `place(brief, now)` (E1)
`POST /calls` [확인], 헤더 `Idempotency-Key: "{brief.call_id}"`(24시간 같은 결과, 두 번 걸지 않음 [확인]).

| 본문 칸 | 값 | 근거 |
| --- | --- | --- |
| `To` | `brief.number` | — |
| `From` | `KAI_FROM_NUMBER`(계정에 등록한 070) | POL-63. 사용자 입력 없음 |
| `AgentId` | `KAI_AGENT_ID` | 매니지드 에이전트 |
| `CallContext.Instruction` | 5.2 | POL-57·58 |
| `Timeout` | `KAI_RING_TIMEOUT_SECONDS`(30) | 벨 대기 |
| `Record` | `false` | POL-62 녹음 안 함 |
| `MachineDetection` | `"Hangup"` | 음성사서함에 말하지 않음(AC보다 넓음) |
| `StatusCallback` | 보내지 않음 | (b) |

201 → `callId`. 201은 "줄에 넣음"일 뿐 연결이 아니다 [확인]. 서비스는 기존대로 `IN_PROGRESS`로 두고, 벨이 울리는 동안은 줄이 없다. 5분(POL-60)은 `started_at`(= 걸기 성공 시각)부터라 벨 시간을 포함한다(AC보다 넓음). 403(`number_not_in_key_scope` 등)·409·429·5xx·연결 실패 → `TelephonyError`.

### 5.2 통화 지시문 (예시, 고정 틀)
```
너는 {이름 또는 "고객님"}을 대신해 전화하는 AI 비서다.
상대가 말하면 첫 문장을 정확히 이렇게 말한다: "{brief.opening}"
용건: {용건 이름} - {brief.task}
말해도 되는 정보(이것만): {label}: {value} …(없으면 "없음")
목록 밖 정보는 말하지 말고 "확인하고 다시 연락드릴게요"라고 한다. 결제·계약·새 약속을 하지 않는다.
상대가 AI와 통화를 원하지 않으면 정중히 인사하고 끊는다. 5분 안에 마친다.
```
지시문 길이 한도 [확인 필요]. 지시문은 공급자에게 가므로 share 값과 용건이 공급자(와 그 수탁자)에게 전달된다(이용 안내 표시는 R14, 점검 티켓).

### 5.3 끊기·이어받기 (E1, AC32-5)
- `hang_up(ref)`: `POST /calls/{callId}` 본문 `{"Status":"completed"}` [확인]. 200(끊음 또는 이미 끝남) → 성공. 409 `hangup_not_applicable` → `getCall`을 한 번 읽어 끝 상태면 성공, 아니면 `TelephonyError`. 404·그 밖 → `TelephonyError`(서비스가 503, 상태 그대로).
- `take_over(ref)`: `POST /calls/{callId}/actions/transfer` [확인], 본문 `to = KAI_TAKEOVER_NUMBER`, `mode = "blind"`, `afterTransfer = "terminate"`(SQ-8), `requestId = "takeover-" + callId`(포트는 `provider_ref`만 받으므로 공급자 통화 id로 만든다. 같은 통화는 늘 같은 값 → 다시 눌러도 두 번 전환되지 않음 [확인]). 접수 응답(`status: initiated`) → 성공. 409 `TRANSFER_UNSUPPORTED`·422·429·503 → `TelephonyError`. 어댑터는 스스로 다시 보내지 않는다("한 번 전달").

### 5.4 사건 읽기 `events(ref, brief, started_at, after_seq, now)` (E2, AC32-4)
상태 없이(같은 입력이면 같은 결과) 만든다. 그래서 여러 파드·재시작에도 이어진다.
1. 조절: 같은 `ref`를 이 파드에서 `KAI_POLL_SECONDS` 안에 읽었으면 지난 결과를 `after_seq`로 걸러 돌려준다(파드 메모리, 통화가 끝나면 지움).
2. `GET /calls/{callId}/live-events?limit=1000`부터 `hasMore`가 끝날 때까지 `after=<마지막 id>`로 [확인]. `event == "transcript.final"`만 `id` 순으로 1부터 번호를 매긴다(공급자 `id`는 번호가 이어지지 않음).
3. 줄: `detail.role == "agent"` → `AI`, 그 밖 → `CALLEE` [확인 필요: role 값 목록]. `text`는 `detail.text`(500자 자름은 서비스). `at = timestamp`.
4. `disclosed`(AI 줄): 정규화한 share 값(2자 이상)이 정규화한 줄에 들어 있으면 그 label. share 밖 정보는 알 수 없다(어댑터 한계, 점검 티켓에 남은 위험).
5. 상태: `GET /calls/{callId}` [확인]. 응답 `callId` ≠ 요청 → `TelephonyError`. 끝 상태(3.4)이고 2의 목록을 끝까지 읽었으면 `ended` 사건(`seq = 줄 수 + 1`, `at = dateUpdated`, `end_reason` 3.4) 하나.
6. 요약: `completed`이면 `GET /calls/{callId}/summary` [확인]. `status == completed` → `resultJson`에서 첫 문자열 칸(`summary`, `result`, `answer` 순)을 `outcome`(200자). `pending`이고 끝난 지 `KAI_SUMMARY_WAIT_SECONDS`(60) 안이면 `ended` 사건을 **아직 내지 않는다**. 지나거나 `failed`·`not_requested` → `outcome = None`(서비스가 마지막 상대 줄로 대신, KAN-56 6.4). 기본 요약 스키마 [확인 필요].
7. 429 → 예외 없이 지난 결과(없으면 빈 목록), `Retry-After` 동안 조절. 그 밖 HTTP 오류 → `TelephonyError`(서비스가 3번 이어지면 `ADAPTER_ERROR`, 기존).
8. `at <= now`만 돌려준다(포트 약속). 공급자 시계가 앞서면 그만큼 늦게 보인다.

### 5.5 서비스 바뀜 (E2)
- `_guard`: 3.3의 `LIVE` 갈래.
- 내가 받은 통화(`TAKEN_OVER`)가 `LIVE`면 `events`를 읽되 `ended` 사건만 받는다(줄은 저장하지 않음, SQ-5) → `_end(그 까닭, from_status=TAKEN_OVER)`. 5분이 먼저면 기존대로 SYSTEM 줄 + `TIME_LIMIT`, `hang_up` 없음(사용자가 통화 중일 수 있음). `PRACTICE`는 그대로 안 읽는다.
- 30일 지우기(KAN-56 6.6), 하루 5통, 09~20시, 한 통 규칙, 스위치는 그대로(모드와 상관없음).

### 5.6 예상 비용
`estimate_cost_won(minutes) = KAI_COST_WON_PER_MINUTE × minutes`. 기본 90원/분 = 발신 31 + AI 약 39 + 받아쓰기 10 + 요약 10 [추정, 04-ai-calling 5-1]. 승인 카드·통화 기록의 예상 비용 칸(KAN-62 D2)이 이 값을 보인다.

## 6. API 계약

새 엔드포인트 없음. 기존 통화 API(KAN-56 5장)의 응답 모양 그대로, 값만 바뀐다: `call.practice`(`false`), `estimated_cost_won`(5.6), 알림 문장(3.5). `provider_ref`·키는 어떤 응답에도 없다(지금처럼). 끊기·이어받기 실패는 기존 503 `CALL_CONTROL_FAILED`.

## 7. 환경 변수와 시작 검사

### 7.1 변수

| 이름 | 기본 | 필수 | 뜻 |
| --- | --- | --- | --- |
| `TELEPHONY_PROVIDER` | `practice` | — | `practice` · `kai`. 그 밖 값은 시작 안 함 |
| `KAI_API_KEY` | 없음 | kai면 예 | 비밀값(`repr=False`). 맥북 `.env`에만 |
| `KAI_ACCOUNT_ID` | 없음 | kai면 예 | 계정 ID |
| `KAI_AGENT_ID` | 없음 | kai면 예 | 콘솔에서 만든 에이전트 |
| `KAI_FROM_NUMBER` | 없음 | kai면 예 | 계정에 등록한 발신 번호(POL-63) |
| `KAI_TAKEOVER_NUMBER` | 없음 | kai면 예 | 내가 받기 때 돌릴 번호(시험 기간: 운영자 본인 휴대전화, SQ-2) |
| `CALL_TEST_NUMBERS` | 없음 | kai면 예 | 시험 번호 목록(3.2) |
| `KAI_BASE_URL` | `https://api.koreaaitel.com` | — | `https://`만. `http://`는 호스트가 `127.0.0.1`·`localhost`일 때만(테스트) |
| `KAI_HTTP_TIMEOUT_SECONDS` | `5` | — | 0 < 값 ≤ 30 |
| `KAI_POLL_SECONDS` | `2` | — | 1~10 |
| `KAI_RING_TIMEOUT_SECONDS` | `30` | — | 5~60 |
| `KAI_SUMMARY_WAIT_SECONDS` | `60` | — | 0~300 |
| `KAI_COST_WON_PER_MINUTE` | `90` | — | 0 이상 정수(원가 어림, 비밀 아님) |

`CALLING_ENABLED`(기본 `false`)와 `CALL_TICK_SECONDS`는 그대로다. 실제로 걸려면 둘 다 필요: `CALLING_ENABLED=true` **그리고** `TELEPHONY_PROVIDER=kai`(POL-71).

### 7.2 시작 검사 (AC32-3)
`build_telephony(settings)`가 `TELEPHONY_PROVIDER=kai`이면 필수 6개를 보고, 비었거나(공백만 포함) `CALL_TEST_NUMBERS`가 정리 실패면 `TelephonyConfigError("TELEPHONY_PROVIDER=kai에 필요한 설정이 없거나 틀려요: KAI_API_KEY, CALL_TEST_NUMBERS")`를 낸다 — **이름만**. 앱은 시작하지 않는다(`build_llm`과 같은 꼴). 스위치가 꺼져 있어도 검사한다. `Settings`는 기존 `hide_input_in_errors=True`라 pydantic 오류에도 값이 안 나온다. 성공 로그: `telephony provider=kai`(값 없음).

## 8. 로그

- 남김: `telephony provider=<practice|kai>`, `kai request failed op=<place|hangup|transfer|events|call|summary> status=<HTTP 코드 또는 예외 이름>`, 기존 `call place failed type=…`, `call adapter error type=…`, `call blocked code=CALL_NUMBER_NOT_ALLOWED`(코드만).
- 남기지 않음: 키, 번호(목록 포함), `callId`·`provider_ref`, URL, 지시문, 요청·응답 본문, 받아쓰기, 요약(POL-17·19·62).
- `urllib`는 본문을 로그에 쓰지 않는다. 디버그 수준에서도 어댑터는 위 칸만 쓴다.

## 9. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 테스트·로컬 | 운영·맥북 실제 | 확인 |
| --- | --- | --- | --- |
| 실제 호출 비용 | 가짜 서버만. 기본 테스트에 망 호출 0 | 맥북 시험 통화만 돈이 든다 | 테스트 `test_no_network`: kai 어댑터를 만드는 모든 테스트가 `127.0.0.1` 주소인지 확인 |
| 운영 배포 | — | gitops 값 `CALLING_ENABLED=false`, `TELEPHONY_PROVIDER=practice` 그대로. 키를 배포 비밀로 넣지 않는다 | 사람 확인(계획서 사람 할 일) |
| 바깥 HTTPS | 없음 | 파드·맥북 → `api.koreaaitel.com`. 공급자의 해외 IP 차단은 문자 발송에만 [확인] | 맥북 시험 통화(AC32-6). 운영은 확인 못 함(운영에서 켜지 않음) |
| 여러 파드 | 하나 | 파드마다 `KAI_POLL_SECONDS` 간격으로 같은 통화를 읽음. 줄은 조건부 UPDATE로 한 번만 | 기존 `pg` 경합 #5. 공급자 조회 한도 [확인 필요] |
| 로그 수준 | INFO | 디버그에서도 8장 칸만 | `caplog` 테스트(AC32-3·4) |
| 시계 | `FixedClock` | 공급자 시각과 서버 시각 차이 | 확인 못 함. 차이만큼 줄이 늦게 보일 뿐 |
| 접근 로그 | — | 새 경로 없음 | 해당 없음 |

## 10. AC → 테스트 매핑

`tests/allure_support.py` `JIRA_KEYS`에 `"AC32": "KAN-66"`(E1). 가짜 서버: `tests/kai_fake.py`(예시, 표준 `http.server`, 받은 요청을 기록하고 각본 응답을 돌려줌). 실행 위치: 모두 로컬과 CI.

| AC | 테스트 (파일 · 내용) | PR |
| --- | --- | --- |
| `AC32-1` | `tests/acceptance/test_ac32_live_call.py`: kai + 스위치 켬 + 목록에 "010-1234-5678" → 요청·승인 → 가짜 서버가 `POST /v1/accounts/acc/calls` 1번, 본문 `To`·`From`·`AgentId`·`Record=false`·`Instruction`에 opening, `Idempotency-Key` = 통화 id. 통화 `IN_PROGRESS`, `mode = LIVE`, 카드 `practice == false`, `estimated_cost_won == 270`, 알림 "전화를 걸었어요: 정비소" | E1 |
| `AC32-1` | 같은 파일: 가짜 서버 각본(상대 "여보세요" → AI opening → 상대 답, 상태 `completed`, 요약 완료) + 시계 이동 + `run_due()` → 줄 3개(상대 줄이 먼저여도 `POLICY_STOP` 아님), `ENDED`·`COMPLETED`, 요약 알림 첫 줄 `[통화]`, `상대 답` = 요약 문자열 | E2 |
| `AC32-2` | `test_ac32_live_call.py`: 목록 밖 번호 → 도구 결과 `CALL_NUMBER_NOT_ALLOWED`, 승인 요청 0개, 비서 답. 요청 뒤 목록을 바꾼 서비스로 승인 → `BLOCKED`·결과 코드·알림, 가짜 서버 요청 0개. `tests/unit/test_kai_adapter.py`: 목록 밖 `place` → `TelephonyError`, 요청 0개 | E1 |
| `AC32-3` | `tests/unit/test_telephony_config.py`: 필수 6개를 하나씩 빼거나 공백 → `create_app` 실패, 메시지에 빠진 이름만, 키 값 문자열이 메시지·`caplog`에 없음. `CALL_TEST_NUMBERS`에 틀린 값 → 이름만. `http://example.com` 기본 주소 → 실패. `repr(Settings)`에 키 없음. `.env.example`에 이름 있고 값 빔 | E1 |
| `AC32-4` | `test_kai_adapter.py`: 번호 매기기(빈틈 있는 공급자 id → 1,2,3), `after_seq` 거르기, `hasMore` 두 쪽, role 대응, `disclosed`, 끝 상태별 `end_reason`(3.4), 요약 `pending` 60초 안 → `ended` 없음 / 지나면 `outcome None`, 응답 `callId` 다름 → `TelephonyError`, 429 → 예외 없음, 조절(2초 안 두 번 → HTTP 1번) | E2 |
| `AC32-4` | `test_ac32_live_call.py`: 첫 AI 줄이 opening이 아님 → `POLICY_STOP` + `hang_up` 1번. share 밖 label을 말함(가짜 서버가 share 값이 아닌 label을 못 만들므로 가짜 포트로) → `POLICY_STOP`. LIVE 통화 끝 + 30일 + 1분 → 줄 0개·요약 null(KAN-56 6.6 그대로). `caplog`에 번호·`callId`·키·받아쓰기 없음 | E2 |
| `AC32-5` | `test_ac32_live_call.py`: 끊기 → 가짜 서버 `POST …/calls/{id}` 본문 `{"Status":"completed"}` 정확히 1번, `HUNG_UP`. 내가 받기 → `…/actions/transfer` 1번(`to`, `requestId`), `TAKEN_OVER`, 알림 줄 "사용자 휴대전화로…", 다시 누름 → 200, 요청 그대로 1번. 가짜 서버 503 → API 503, 상태 그대로, 다시 누르면 같은 `requestId`. 받은 뒤 상태 `completed` → `ENDED`·`COMPLETED`, 받은 뒤 줄 저장 0 | E1(요청), E2(받은 뒤 끝) |
| `AC32-6` | 자동 테스트 없음. 사람이 맥북에서 시험 통화(12장) 뒤 리드가 계획서 기록 표에 "확인됨 / 확인 못 함"을 적는다. 결과가 없으면 "확인 못 함", 다른 트랙을 막지 않음 | 마무리 |

### 10.1 기존 테스트 영향 (I-28)
- 기대 바뀜 없음: `PRACTICE` 기본이라 `test_ac27_*`, `test_call_notices.py`(`live` 기본 `False`), `test_call_service.py` 가드 테스트 그대로.
- 준비만 바뀜: `Container.telephony` 타입이 `TelephonyPort`가 됨. `container.telephony.queue(...)`를 쓰는 테스트는 기본 설정이 연습이라 그대로 동작. `test_architecture.py`: `kai.py`는 어댑터 층이라 `urllib`·`json` 허용, 응용 층에서 `kai`를 가져오지 않는지 규칙 하나 더함.

## 11. Dev 작업 순서와 PR 분할 (D-9, I-49, I-50, T-4)

E는 KAN-62의 D1·D2 merge 뒤(같은 `call_service.py`·`notices.py`, D2의 예상 비용 칸을 씀). 화면 배지는 S에 모은다(D-10). 새 외부 연동이라 층별 예상 × 1.5(I-50).

| PR | 담는 것 | 층별 예상 `app/` 줄 | 합 | × 1.5 | 마이그레이션 | QA·리뷰 한 agent(T-4) |
| --- | --- | --- | --- | --- | --- | --- |
| E1 | 설정·시작 검사·목록 검사·`LIVE` 모드·알림 문장·어댑터 걸기/끊기/이어받기 | 도메인 5, 규칙 20, 서비스 25, 알림 20, 설정 30, 조립 35, 어댑터 105 | 240 | 360 | 없음(`0017` 예약, 안 씀) | 아니오(새 영역) |
| E2 | 어댑터 `events`·요약·조절, 서비스 가드 `LIVE` 갈래·받은 통화 끝 확인 | 어댑터 140, 서비스 45 | 185 | 278 | 없음 | 아니오(새 영역) |

- E1은 × 1.5가 280을 넘어 나눌 자리를 미리 적는다: **E1a**(설정·`build_telephony`·목록 검사·모드·알림, 약 135 → 203) / **E1b**(`kai.py` 걸기·끊기·이어받기, 약 105 → 158). 커밋 경계도 이 순서. 리뷰에서 400 근처로 커지면 E1a·E1b로 나눈다.
- E2는 278로 280 아래지만 경계라 나눌 자리를 적는다: 어댑터 `events`(E2a) / 서비스 가드·받은 통화(E2b).
- E1·E2(나누면 E1a·E1b·E2a·E2b)는 모두 중간 PR(D-4)이고, 마지막 화면 PR S가 배지와 통화 문구(아래 11.1)를 바꾼다.

### 11.1 PR S 화면 문구 (`practice == false`인 통화, G2 검토 추가)

실제 통화에서 화면이 "연습"이라고 말하지 않게 한다(POL-65·POL-71). 연습 통화 문구는 그대로.

| 자리 (`messages.js`) | 연습 (그대로) | 실제 |
| --- | --- | --- |
| `CALL_CARD_TEXTS.practice` 배지, 통화 기록 줄 배지 | 연습 통화 | 숨김 |
| `CALL_TEXTS.practice` 줄 | 연습 통화 · 실제로 전화가 걸리지 않아요 | 숨김 |
| `CALL_STATUSES.TAKEN_OVER` | 사용자가 받음 (연습 통화라 실제로 연결되지는 않아요) | 사용자가 받음 (사용자 휴대전화로 돌렸어요) — 3.5와 같은 뜻 |
| `CALL_END_REASONS.PLACE_FAILED` | 연습 통화를 걸지 못했어요. | 전화를 걸지 못했어요. — 3.5와 같음 |

- 화면 표와 서버 `notices` 표가 같다는 기존 규칙은 모드별 두 값으로 지킨다.
- 화면 테스트(S): `practice == false` 통화로 배지·`practice` 줄 숨김, 위 두 문구. 화면 어림 약 20줄(S 합계).
- 기록 도움말(`help`)과 이용 안내의 "전화 걸기(연습)" 줄은 화면 전체 문구라 통화 모드를 모른다(SQ-10).

## 12. 실제 연결 전 점검 (I-60) — 티켓 하나를 만든다(리드)

리뷰·QA의 남은 위험도 이 티켓에 모은다.
1. 공급자 문서로 [확인 필요] 항목 닫기: 통화 상태 값 목록, `live-events`의 role 값·보관 기간, 조회 한도, 지시문 길이, 기본 요약 스키마, `afterTransfer` 동작, `callId` 길이(`provider_ref` 100자 안인지), 받아쓰기·요약 부가 기능이 `live-events`에 필요한지.
2. 콘솔 에이전트 설정: 통화 중 이벤트에 `transcript.final` 켬, 녹음 끔, 첫 인사가 지시문을 따르는지.
3. 첫 문장 가드(3.3)가 실제 통화에서 통과하는지, 끊긴 비율.
4. 한국어 음성 늦음·품질(04 U-12), 실제 비용 대 5.6 어림.
5. 남은 위험: AI가 share 밖 정보를 말하는 것은 어댑터가 share 값만 볼 수 있어 못 막음. 이용 안내에 음성 처리 업체 표시(R14). 상대 번호·share가 공급자와 수탁자에게 감.
6. KAN-58(`DIALING` 경합) 닫힘 확인, 운영 gitops 값이 꺼짐인지.
7. POL-71 목록을 없앨지(누구에게나 걸기)는 사람이 따로 정함.

## 13. 사람 준비 (체크리스트)

| 할 일 | 언제 | 안 하면 |
| --- | --- | --- |
| 한국AI통신 가입(약관 동의·휴대폰 본인확인), 개인 요금제 결제(월 5,000원) | E1 merge 전(개발은 가짜로 먼저) | AC32-6 못 함 |
| 콘솔에서 매니지드 에이전트 만들기(12장 2), 070 발신 번호 확인 | 시험 통화 전 | `KAI_AGENT_ID`·`KAI_FROM_NUMBER` 없음 → kai로 시작 안 함 |
| API 키·서명 비밀 등은 **맥북 `.env`에만**. repo·Jira·채팅·배포 비밀에 넣지 않음. 가능하면 키 범위를 발신·조회로 좁힘 | 시험 통화 전 | — |
| 시험 상대(지인)의 사전 동의, 그 번호를 `CALL_TEST_NUMBERS`에, 본인 휴대전화를 `KAI_TAKEOVER_NUMBER`에 | 시험 통화 전 | 목록 밖이라 걸리지 않음 |
| 받기 방식 결정(SQ-1): (b)면 할 일 없음. (a)면 ALB 규칙에 공급자 IP·경로, POL-21 예외 판단 | E2 시작 전 | 기본 (b)로 진행 |
| 맥북에서 `CALLING_ENABLED=true TELEPHONY_PROVIDER=kai`로 앱을 띄우고 대화로 통화 요청 → 승인 → 받아쓰기·끊기·내가 받기 확인, 결과를 채널에 한 줄 | E2 merge 뒤 | AC32-6 "확인 못 함" |
| 운영 gitops는 `CALLING_ENABLED=false`, `TELEPHONY_PROVIDER=practice` 유지 | 계속 | 운영에서 실제 통화 위험 |

## 14. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 기본 |
| --- | --- | --- |
| W-1 | 어댑터 `place`에서도 목록을 다시 봄(방어) | 둠 |
| W-2 | 음성사서함이면 자동 종료(`MachineDetection=Hangup`) | 둠 |
| W-3 | 5분에 벨 시간 포함 | 둠 |
| W-4 | 요약을 최대 60초 기다린 뒤 요약 알림 | 둠 |
| W-5 | 받은 뒤 통화 줄은 저장하지 않고 끝 상태만 봄 | 둠 |
| W-6 | `KAI_BASE_URL`은 https만(테스트 루프백 예외) | 둠 |
| W-7 | 연결 안 된 끝을 `DIAL_TIMEOUT` 문장으로 | 둠 |
| W-8 | 429는 오류로 세지 않음 | 둠 |

## 15. 미결 사항과 결정 기록

| ID | 질문 | 기본값 | 누가 |
| --- | --- | --- | --- |
| SQ-1 | 상태·받아쓰기·요약을 어떻게 받나 | (b) 확인 요청(폴링). 웹훅은 안 씀 | 리드 ② (기본 (b)는 인프라·POL-21에 닿지 않음. (a)로 바꿀 때만 사람, G2 검토 수정) |
| SQ-2 | 내가 받기는 어디로 돌리나 | `KAI_TAKEOVER_NUMBER` 하나(시험 기간, 운영자 본인). 사용자별 확인된 번호는 R14 뒤 | **사람 결정 2026-12-20 G2 "기본값대로"** |
| SQ-3 | 실제 통화 첫 문장 가드 | 3.3(정규화 시작 일치, 상대 줄 먼저 허용). AC32-6 결과로 다시 봄 | 리드 ② |
| SQ-4 | 연결 안 된 끝의 까닭 | 새 값 없이 `DIAL_TIMEOUT` | 리드 ① |
| SQ-5 | 받은 뒤 줄 저장 | 저장 안 함, 끝 상태만 | 리드 ② |
| SQ-6 | POL-71 확정과 "빈 목록 = 아무에게도 못 검, 시작 안 함" | 확정 제안 | **사람 결정 2026-12-20 G2 "기본값대로"** |
| SQ-7 | 확인 간격 2초, 원가 90원/분 | 환경 변수 기본값 | 리드 ① |
| SQ-8 | 전환 뒤 `afterTransfer` | `terminate` [확인 필요] | 리드 ② (점검 티켓에서 확인) |
| SQ-9 | 변수 이름·값 | `TELEPHONY_PROVIDER=practice\|kai` | 리드 ① |
| SQ-10 | 화면 전체 문구 둘(기록 도움말, 이용 안내 "전화 걸기(연습)")을 실제 통화에서 | 그대로 둠. 시험 기간 실제 통화는 맥북 로컬에서 운영자만 켠다. 운영에서 켜기 전(R14)에 다시 봄 | 리드 ① (G2 검토 추가) |

결정 기록: (비어 있음 — G2 위임 검토와 사람 답을 여기에 날짜와 함께 남긴다)

## 16. 기획 변경 제안 (G2 보고용, 이 spec은 기획서·정책서를 고치지 않음)

1. 정책서 POL-71: "빈 목록이면 아무에게도 걸지 않고 서버가 시작하지 않는다", "실제로 걸려면 통화 스위치와 어댑터 설정이 모두 필요"를 문장에 넣고 G2에서 확정.
2. 정책서 POL-57 해설: "첫 문장" = AI의 첫 발화(상대의 "여보세요" 뒤여도 됨).
3. 정책서 POL-61: 실제 통화의 "내가 받기"는 운영자가 정한 번호 하나로 돌린다(시험 기간).
4. 기획서 S32 AC32-4의 "출처 검증": 폴링이면 "우리가 연 HTTPS 응답과 통화 id 일치"로 읽는다고 한 줄.
5. 계획서 사람 할 일 "웹훅 받을 길"을 SQ-1 기본 (b)이면 "할 일 없음"으로.

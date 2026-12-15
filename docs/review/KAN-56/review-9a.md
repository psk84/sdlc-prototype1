# KAN-56 리뷰 — PR 9a (규칙·모델·포트)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 9a 부분(3.1~3.6, 7.1, 11장, 12장, 13장, 14장, 15장, 16장 9a 행, 18장), 기획서 S27 `AC27-3`·`AC27-4`, 정책서 POL-57·59·60·62·63·64·65, QA 보고서 `docs/qa/KAN-56/qa-report-9a.md`. KAN-56의 Dev PR마다 이 폴더에 보고서를 하나씩 둔다(리드 지시: 9a는 `review-9a.md`).

## PR 9a KAN-56 PR #55 (`agent/dev-KAN-56-1`, 중간 PR)

대상: Dev 커밋 4개(`fa327c7` 모델·에러, `e94ab82` 규칙, `e587141` 포트·설정, `a949927` 상태 파일), QA 커밋 2개(`8c76855`, `b9283a7`), 리뷰 커밋(`f87a76c` R-1, 이 보고서 커밋). base main, 쌓인 PR 아님. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 도구·저장소·마이그레이션(9b), 승인·걸기·연습 어댑터(9c), 통화 작업·각본·가드(10a), API·지우기(10b), 화면(12a·12b).

### 1. 결론

**merge 가능.** spec 3장(모델·규칙·첫 문장·표시 형식), 7.1 포트, 12장 설정대로다. 차단 0, 주요 0. 경미 1건(R-1, 금지 낱말 보조 검사가 서식 문자·구두점으로 나눈 낱말을 놓침)은 리드 지시대로 ② 보수적 기술 수정으로 이 PR에서 고치고 단위 테스트 13개를 더했다. 크기는 `app/` 413줄로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다(나누지 않음). 사람 결정 항목 1건(H-1, `caller_name` 금지 낱말 검사)은 **막지 않는** 질문이다. D-4 중간 PR 조건 중 "사람 결정 항목 없음"은 H-1을 리드가 막지 않는 기록으로 볼지에 달렸다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** Dev가 적은 다른 점 5건(`JIRA_KEYS` 앞당김, `PlacedCall` 없음, HTTP 에러 3개는 10b, 순수 함수 `check_static`·`check_state`·`check_saved`, 입력 오류 `{칸 이름}` = 인자 이름)은 모두 spec이 "예시"로 둔 내부 구조이거나 18장 PR 경계 안이라 spec을 고치지 않는다(I-34). R-1은 spec 3.6 문장보다 엄격하게 한 것이라 spec 3.6에 한 줄 보완이 필요하다(8장, 리드가 merge 때 기록 표·wiki 사본과 함께).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/application/call_rules.py:170` (`_squash`) | spec 3.6(보조 검사, NFKC·소문자·공백 빼기), POL-59, QA 남은 위험 1 | 공백만 빼서 폭 없는 공백(U+200B)·ZWNJ(U+200C)을 낀 "본(U+200B)인확인", "o(U+200B)t(U+200B)p"와 구두점으로 나눈 "광-고"·"광.고"·"광_고"가 통과했다. spec 문장대로라 결함은 아니지만 보조 검사의 뜻(비서가 놓친 것을 서버에서 한 번 더 막음) 안에서 검사를 더 엄격하게만 하는 수정이라 리드가 ②로 정했다 | 고침 `f87a76c`: NFKC·소문자 뒤 공백, 유니코드 서식 문자(Cf), 구두점(P*)·기호(S*)를 빼고 찾는다(+8/−2줄). 테스트 `tests/unit/test_call_rules.py::test_r1_forbidden_words_ignore_format_chars_and_punctuation`(11: U+200B·U+200C·U+2060·U+FEFF, `-`·`.`·`_`·`·`·`/`, 기호 `~`·`★`), `test_r1_split_words_are_rejected_in_check_static_and_check_saved`(도구 때·승인 때 모두), `test_r1_punctuation_in_ordinary_text_still_passes`(괄호·물음표·콜론·`#` 든 보통 문장은 통과). 고치기 전 코드에서는 앞의 둘(12개)이 실패하고 셋째는 통과함을 확인. QA 인수 269개 그대로 통과(칸을 이어 붙이지 않는 동작 포함) |

#### 사람 결정 (막지 않음)

| ID | 질문 | 근거 | 지금 동작 | 제안 |
| --- | --- | --- | --- | --- |
| H-1 | 첫 문장에 들어가는 "상대에게 말할 내 이름"(`caller_name`)도 금지 낱말 검사를 할까? | spec 3.4 순서 5(검사 칸은 `callee_name`·`task`·`share`), 3.5, W-6, POL-57·59, QA 남은 위험 2 | `caller_name`은 숫자만 막는다(W-6). "{caller_name} 님을 대신해"에 다른 사람 이름이나 기관 이름을 넣는 사칭 꼴은 서버 규칙으로 막지 않고 시스템 프롬프트·비서 판단(첫째 막이)에 맡긴다 | 제품 결정이라 이 PR에서 바꾸지 않았다. 넣기로 하면 3.4 순서 5에 칸 하나를 더하는 spec 변경과 `_check_purpose` 한 줄(9b 이후 PR) |

#### 제안 (문서 근거 없음, 기록만)

- S-1 (9b에 넘김): `CallRejectedError`는 `InvalidRequestError`(HTTP 400 `INVALID_REQUEST`)를 이어받는다. spec 2장대로 9b의 `registry._run`이 이 예외를 도구 결과(`tool_code`)로 바꾸지 않으면 HTTP 400으로 새어 나간다. 9b 리뷰에서 그 경로의 테스트를 본다.
- S-2 (보조 검사 남은 틈): R-1 뒤에도 결합 문자(Mn, 예: "광" + U+0301 + "고", U+034F)와 한글 채움 문자(U+3164, U+115F)로 나눈 낱말은 통과한다. 첫째 막이가 비서 판단이고 표는 보조 검사라(3.6) 막지 않는다. 더 막으려면 Mn·한글 채움 문자도 빼는 같은 꼴의 수정이다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 (검사 순서, 포트, 스위치) | 맞음 / 해당 없음 | 검사 순서·포트·스위치가 이 PR 몫. 도구·승인·진행·요약·지우기는 9b 이후 |
| 2장 바뀌는 파일 (9a 줄) | 맞음 | `domain/models.py`, `domain/errors.py`(`CallRejectedError`만, 나머지 셋은 10b), `config.py`, `application/call_rules.py`(새), `application/ports.py` "통화" 절. `PlacedCall`은 만들지 않음(7.1 `place`가 `str`을 돌려줘 쓰는 곳 없음, 예시 구조), `CallRepository`는 18장 표대로 9b. `JIRA_KEYS` `AC27`은 9b 대신 9a(테스트 이름이 KAN-27로 잘못 묶이지 않게, ①) |
| 3.1 통화 모델 | 맞음 | `Call` 칸 24개가 표와 같음(이름·타입·기본값). `callee_number`에만 번호(POL-62). `CallLine` 6칸. `ShareItem(label, value)` |
| 3.2 상태·끝난 까닭 | 맞음 | `CallStatus` 7개, `ACTIVE_CALL_STATUSES` = `DIALING`·`IN_PROGRESS`·`TAKEN_OVER`(표의 "진행 중"), `CallEndReason` 9개. `BLOCKED`의 코드는 통화 행에 두지 않음(`block_code` 칸 없음, 표 아래 문장과 같음). 하루 5통 세기(`placed_at`)는 저장소가 하는 9b |
| 3.3 번호 정리·허용 꼴 | 맞음 | 공백(유니코드 공백 포함)·`-`·`(`·`)`·`.`를 빼고 `+82` → `0`, 그 밖의 `+`는 거절, ASCII 숫자만, 3자리·`1`로 시작 4자리는 긴급번호(허용 꼴보다 먼저), 정규식 다섯 개 전체 일치. 표시 형식 다섯 꼴. QA 인수(경계·유니코드 숫자·`+82 010` 등)와 Dev 단위 테스트 |
| 3.4 검사 순서 | 맞음 | `check_static` 1 → 2 → 3 → 4 → 5, `check_state` 6 → 7 → 8, 첫 실패에서 `CallRejectedError(tool_code, message)`. 고정 문장 8개가 표와 글자까지 같음. 결과 코드 모두 32자 이하. `check_saved`는 6.1의 "1, 3~8 다시" 중 정적 부분(1, 3~5), 6~8은 같은 `check_state`(9c에서 부름). `purpose`는 enum만, 모르는 키 버림 |
| 3.5 첫 문장 | 맞음 | 두 문장 그대로, 공백만인 이름은 "고객님". 숫자 든 이름은 `CALL_INVALID_INPUT`(W-6, NFKC 뒤 검사라 전각 숫자도 막음) |
| 3.6 금지 낱말 | 맞음 (R-1로 더 엄격) | 여섯 분류·낱말 표 그대로, 분류 순서대로 찾음, 칸을 이어 붙이지 않음. NFKC·소문자·공백 빼기에 R-1(서식 문자·구두점·기호 빼기)을 더함. W-7("결제 확인" 막힘) 그대로 |
| 4.1 입력 모양 | 맞음 | 길이 경계(번호 20, 이름 50, 용건 200, share 5개·label 20·value 100·겹침, `caller_name` 20), `expected_minutes` 정수만(불·소수 거절, 기본 3), 앞뒤 공백 뺀 뒤 길이. 발신번호 인자가 들어올 자리 없음(화이트리스트). 도구 스키마 자체는 9b |
| 7.1 `TelephonyPort` | 맞음 | `mode`, `estimate_cost_won`, `place(brief, now) -> str`, `events(ref, brief, started_at, after_seq, now)`, `hang_up`, `take_over`. `CallBrief` 8칸(`number`는 상대 번호), `CallEvent` 9칸 frozen, `TelephonyError`. **발신번호 칸·인자 없음**(POL-63, Dev `test_telephony_port.py`와 QA `test_ac27_9_telephony_port_has_no_caller_number_anywhere`) |
| 7.2~7.4 어댑터 | 해당 없음 (실제 전화망 없음 확인) | 이 PR에는 어댑터가 없다. `app/` 변경에 HTTP 클라이언트·외부 호출·공급자 이름·키 이름(`KAI_*`, `TELEPHONY_PROVIDER`)이 없다(7.4 "이번 PR에는 하나도 넣지 않는다") |
| 11장 시계·시간대 | 맞음 | `within_call_hours`: `now.astimezone(KST)`의 시각이 09:00 이상 20:00 미만(09:00 정각 됨, 20:00 정각 막힘). `call_day_bounds`: 기존 `kst_day_bounds_utc`(한국 시간 그날 00:00 ≤ t < 다음 날 00:00, UTC). 테스트: 08:59:59.999999·09:00·19:59:59.999999·20:00·20:00:00.000001, UTC 시각으로 준 같은 순간, 한국 자정 앞뒤, 해 바뀜(QA·Dev) |
| 12장 환경 변수 | 맞음 | `calling_enabled: bool = False`, `call_tick_seconds: float = Field(default=1, ge=0)`, `.env.example`에 두 이름과 기본값, 키 없음. 정책 숫자는 `call_rules.py` 상수(5, 300초, 09~20시, 30분, 30일, 60초). `CLAUDE.md` 6장 사용법 한 줄(PR이 고쳐도 되는 사용법 내용, I-38) |
| 13장 로그 | 맞음 (해당 없음) | 새 로그 줄 없음. `TelephonyError` 설명에 "메시지에 번호·본문을 넣지 않는다" |
| 14장 비기능 | 맞음 | 새 라이브러리 없음(`re`, `unicodedata`, `zoneinfo`). `call_rules.py`·`ports.py`는 `app.domain`·`app.application`만 import, `tests/unit/test_architecture.py` 통과 |
| 15장 운영 환경 (I-45) | 아래 표 | |
| 16장 9a 행 | 맞음 | `AC27-3` 번호 표·금지 낱말 분류마다·NFKC·"본 인 확 인", `AC27-4` 08:59·09:00·19:59·20:00 KST 경계·한국 자정. QA 인수 269개가 9a 범위 전부 덮음 |
| 18장 PR 분할 | 맞음 (내용) | 담은 것이 "3장(모델·규칙·문장), 7.1 포트 정의, 12장 설정"과 같음. 커밋 경계도 18장 예시(모델·에러 → 규칙 → 포트·설정) 그대로 |
| 19장 W-n (9a 몫) | 맞음 | W-1·W-2(011~019·060·080·국제 거절), W-3(`1`로 시작 4자리), W-6(이름 숫자), W-7(오탐 그대로) |
| 20장 미결 | 맞음 | 9a에 걸린 결정 없음. SQ-7(대표번호 허용) 기본값대로 허용 |
| **크기** | **넘음 (③ 크기 예외, 리드 받아들임)** | 테스트를 뺀 `app/` 변경 **413줄**(추가 413, 삭제 0, `git diff --numstat origin/main...HEAD -- app/`; Dev 407 + 리뷰 R-1 6). spec 18장 9a 예상 약 260줄의 **1.6배**. D-9 400 넘음. PR 본문에 이유(`call_rules.py` 문장 139개는 예상 140과 같고 나머지는 설명·빈 줄, 모델은 3.1 칸 그대로)와 커밋 경계(모델·에러 113 / 규칙 234 / 포트·설정 60)가 있음. 리드가 ③으로 받아들여 나누지 않음 |

#### 운영 환경에서 달라지는 것 (15장)

| 항목 | 9a 대조 | QA "확인 못 함" 처리 |
| --- | --- | --- |
| 스위치 | 맞음: 기본 `false`, 켜도 어댑터 없음 | — |
| 통화 작업 | 해당 없음(10a). 설정 `CALL_TICK_SECONDS` 기본 1, `0` 허용, `.env.example`·`CLAUDE.md`에 "운영에서 0으로 두지 않음"(G-7) | 10a 리뷰로 넘김 |
| 한 통 규칙 | 규칙 쪽만 맞음(`has_active` → `CALL_IN_PROGRESS`). 부분 유일 색인은 9b | 9b·9c(`pg` #2·#3)로 넘김 |
| 30일 지우기 | 해당 없음(10b). 상수 30일만 | 10b로 넘김 |
| `place` 실패 | 해당 없음(9c). 포트 모양과 `TelephonyError`만 | 9c로 넘김 |
| 시간대 | 맞음: 판단은 `astimezone(KST)`, 서버 시계가 UTC여도 같은 답(코드와 테스트) | 확인함 |
| 진행 폴링 | 해당 없음(10b·12a) | 넘김 |

#### 정책서 확인

POL-57(첫 문장에 AI 밝힘, 이름 없으면 "고객님") 맞음. POL-59(금지 용도 보조 검사 여섯 분류, 긴급·특수번호, 승인 때 다시 검사 `check_saved`) 맞음, R-1로 보강. POL-60(5통, 300초, 09~20시 한국 시간, 승인·걸 때 같은 `check_state`) 규칙 쪽 맞음. POL-62(번호는 `Call.callee_number`에만, 로그 없음) 이 PR 몫 맞음. POL-63(발신번호 지정 불가: 포트·브리프·입력 어디에도 발신번호 칸 없음) 맞음. POL-64(기본 꺼짐, 꺼지면 첫 검사) 맞음. POL-65(`CallMode.PRACTICE`만, 실제 전화망 없음) 맞음. POL-55·56·58·61은 9b 이후.

CLAUDE.md 규칙: 의존 방향 맞음, 모델 이름 없음(코드·설정·문서 변경에 AI 모델 이름 없음), 비밀값 없음, 로그 없음, uuid `id` 정렬 없음(I-31), 커밋 메시지 Jira 키 KAN-56(브랜치·spec과 같음). 화면 변경 없음(I-16·I-21 해당 없음), 측정 테스트 변경 없음(I-22).

### 4. 테스트

- Dev 단위 3파일: `test_call_rules.py`(112 + 리뷰 13), `test_call_models.py`(13), `test_telephony_port.py`(7), `test_allure_labels.py` 한 줄. QA 인수 `tests/acceptance/test_qa_ac27_9a_rules.py` 269개. 건너뛰기·xfail 없음. QA 인수는 공개 함수와 spec 문장만으로 기대값을 정해 구현을 따라 쓰지 않았다.
- AC 밖 spec 동작: 표시 형식(3.3 끝), 입력 모양 경계(4.1), 정책 상수, 첫 문장 이름 공백 처리 모두 Dev·QA 테스트가 있다. 비어 있던 것은 R-1(서식 문자·구두점)뿐이고 리뷰가 더했다.
- QA 하네스 요청: 없음. QA "막힌 곳 메모"(`CallRejectedError` import 경로, `check_saved`의 `Call` 생성 칸)는 9b부터 `approval_helpers.ask_call`을 쓰므로 `CLAUDE.md` "가짜 어댑터 사용법"에 더할 것 없음.
- QA spec 질문: 0개. QA 남은 위험 4건 처리: 1 → R-1로 고침(리드 ②), 2 → H-1(사람 결정, 막지 않음), 3(`+82 010…`·유니코드 하이픈·전각 숫자 거절)·4(선택 칸 `null` = 없음) → spec 문장대로, 안전 쪽이라 그대로 두고 남은 위험에 둔다.

#### 흔들린 테스트 (I-42)

- `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`: 리뷰 첫 전체 실행에서 `StopIteration`으로 한 번 실패, 따로 돌리면 8번 중 2번 실패. 스트림 끝 로그(`app.stream`)가 응답을 다 읽은 뒤에 남는 경우가 있어 `caplog`에 아직 없을 때 `next(...)`가 터진다(KAN-50 PR 2b `e4178eb`부터 있던 테스트, 이 PR과 무관, CI에서는 통과). 이 PR에서 고치지 않았다. 후속: 테스트가 로그 줄을 잠깐 기다리게 하거나 로그를 응답 닫기 전에 남기는 작은 수정(리드가 KAN-55 품질 트랙이나 후속 티켓으로).

### 5. 실행 결과와 CI

```bash
uv run pytest -q                 # 2199 passed, 411 deselected (Dev 1917 + QA 269 + 리뷰 13)
uv run pytest -q -m eval         # 23 passed, 2587 deselected
uv run ruff check . && uv run ruff format --check .   # 통과
```

| 무엇 | 링크·결과 |
| --- | --- |
| CI (QA 마지막 커밋 `b9283a7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49550902212 (`test`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49550902184 (`build` success) |
| CI (리뷰 커밋) | 이 보고서 커밋 push 뒤 확인, 결과는 PR 코멘트와 리뷰 보고(리드)에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |
| main 워크플로 (I-27) | 최근 `80c5ea4` CI·deploy 성공. 그 앞 `f498f33` CI 실패(deploy 건너뜀)는 다음 커밋에서 성공으로 돌아옴. 지금 실패 없음 |
| 합칠 수 있음 | `mergeable_state: clean`, main이 base 뒤로 앞서지 않음 |

### 6. 남은 위험과 merge 전 확인

1. H-1(`caller_name` 금지 낱말) 사람 결정. 막지 않는다.
2. 보조 검사의 남은 틈(S-2: 결합 문자·한글 채움 문자)과 오탐(W-7, 20.2 제안 4). 첫째 막이는 비서 판단.
3. 붙여 넣은 번호의 쓰기 편의(QA 남은 위험 3): `+82 010-…`, 유니코드 하이픈, 전각 숫자는 거절된다. 비서가 다시 물으면 된다.
4. `CallRejectedError`가 9b에서 도구 결과로 바뀌는지(S-1).

### 7. merge 방법 (G5)

squash merge 권장(`KAN-56: Call rules, call models and telephony port (PR 9a) (#55)`). 중간 PR이라 D-4 조건(결론 merge 가능, CI 통과, 충돌 없음, 사람 결정 항목 없음)을 리드가 확인한다. H-1은 막지 않는 질문이라 리드가 기록만 하고 넘길지 정한다. merge 뒤: 9b는 main에서 새로 시작(I-5), 리드가 상태 파일 "기록할 것"을 공용 표로 모으고 spec 3.6에 R-1 한 줄(변경 이력 "Review 정리(R-1)", wiki 사본 포함)을 더한다. 브랜치 삭제는 사람이 요청할 때만.

### 8. 기록할 것 (리드에게)

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| R-1: 금지 낱말 보조 검사에서 서식 문자(Cf)·구두점(P*)·기호(S*)도 뺌. spec 3.6 문장에 한 줄 보완 필요 | ② | 리드 지시, QA 남은 위험 1, `f87a76c` |
| H-1: `caller_name` 금지 낱말 검사 여부 | 사람 결정(막지 않음) | spec 3.4 순서 5, QA 남은 위험 2 |
| `app/` 413줄(예상 260의 1.6배), 나누지 않음 | ③ 크기 예외(리드 받아들임) | D-9 |
| 흔들린 테스트 `test_stream_end_log_has_counts_only` 후속 | 후속 티켓 제안 | 4장 |

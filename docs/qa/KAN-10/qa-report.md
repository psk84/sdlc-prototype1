작성: QA Agent · 2026-12-12 · 대상: PR #2 (`agent/dev-KAN-10` → `agent/dev-KAN-4`) · Jira: KAN-10 (에픽 KAN-4) · 기준: spec `docs/specs/KAN-10/spec.md` 8장, 기획서 S6(AC6-1~AC6-7), 정책서 7-1장(POL-21~23)·8장 "화면 문구"

## 1. 결론

수용 기준 **7개 중 7개 통과**. 인수 테스트 13개(AC마다 1~2개)를 CI `ui` 잡(Chromium, 헤드리스)에서 돌려 모두 통과했다. 코드 결함 0건, 문서 문제 0건, 테스트 결함 0건(첫 CI 실행에서 통과). 리뷰를 막을 결함은 없다.

## 2. AC별 결과

| AC | 테스트 (`tests/ui/`) | 결과 | 비고 |
| --- | --- | --- | --- |
| AC6-1 | `test_ac6_1_first_visit.py::test_ac6_1_first_visit_shows_id_dialog_and_sends_no_api_request` | 통과 | 빈 localStorage로 `/` → "사용자 ID 입력" 대화상자 보임. `page.on("request")` 기록에 `/v1/` 0건(페이지 요청은 기록됨을 함께 확인) |
| AC6-1 | `test_ac6_1_first_visit.py::test_ac6_1_api_requests_start_only_after_id_entered_with_user_header` | 통과 | 대조군: ID 입력 뒤에야 `/v1/conversations`·`/v1/todos` 요청이 나가고, 모든 `/v1` 요청에 `X-User-Id: alice`(POL-21) |
| AC6-2 | `test_ac6_2_send_message.py::test_ac6_2_send_shows_user_then_assistant_and_conversation_moves_to_top` | 통과 | 기존 대화 1개 + 화면 모르게 API로 더 새 대화 1개를 만든 뒤(FixedClock 진행) 화면의 새 대화에서 "안녕" → "안녕하세요". 이력 user→assistant 순서, 목록 3개를 다시 조회해 이 대화가 맨 위·`aria-current="true"` |
| AC6-3 | `test_ac6_3_todo_refresh.py::test_ac6_3_added_todo_appears_in_panel_after_answer` | 통과 | 각본 add_todo("우유 사기") → 텍스트. 답변 뒤 OPEN 탭에 `data-status="OPEN"` 항목 |
| AC6-3 | `test_ac6_3_todo_refresh.py::test_ac6_3_completed_todo_leaves_open_tab_and_shows_in_done_tab` | 통과 | 할 일 id는 공개 API `GET /v1/todos`로 얻고 각본 complete_todo → OPEN 탭에서 사라지고 DONE 탭에 `data-status="DONE"` |
| AC6-4 | `test_ac6_4_waiting.py::test_ac6_4_send_blocked_and_waiting_shown_until_answer` | 통과 | `FakeStep(delay_s=1.5)`. 보내기 직후 버튼 disabled, "답하는 중…" 보임, 입력창 편집 불가(spec 3.2). 답변 뒤 표시 사라지고 새 문장 입력 시 보내기 다시 가능 |
| AC6-4 | `test_ac6_4_waiting.py::test_ac6_4_enter_while_waiting_does_not_send_again` | 통과 | 기다리는 중 Enter → 두 번째 전송 없음. 화면 이력 2개, API 저장 메시지 2개 |
| AC6-5 | `test_ac6_5_errors.py::test_ac6_5_daily_limit_shows_policy_text_and_keeps_input` | 통과 | API로 오늘 100개 미리 전송 후 화면 전송 → `#notice`(`role=alert`)에 429 화면 문구, 입력값 유지, 화면·API 모두 메시지 200개 그대로 |
| AC6-5 | `test_ac6_5_errors.py::test_ac6_5_llm_unavailable_shows_policy_text_keeps_input_and_resend_succeeds` | 통과 | `FakeStep(error=TimeoutError())` → 503 화면 문구, 입력값 유지, 화면·API 이력 0개. 같은 문장 다시 보내기 → 201, 이력 2개, 입력창 비움, 저장 내용 일치 |
| AC6-6 | `test_ac6_6_html_escape.py::test_ac6_6_assistant_answer_html_shown_as_text_not_executed` | 통과 | 답변 `<img src=x onerror=alert(1)><b>굵게</b>`가 글자 그대로 보이고 `#message-list`에 `img`·`b` 요소 0개, dialog 이벤트 0건 |
| AC6-6 | `test_ac6_6_html_escape.py::test_ac6_6_todo_title_html_shown_as_text_not_executed` | 통과 | add_todo 제목 `<script>…</script>할 일`이 할 일 패널에 글자 그대로, `#todo-list script` 0개, 스크립트 부작용(`window.__aiboXss`) 없음, dialog 0건 |
| AC6-7 | `test_ac6_7_reload.py::test_ac6_7_reload_with_stored_id_shows_conversation_list_without_dialog` | 통과 | 화면에서 대화 2개 만든 뒤 새로 고침 → ID 대화상자 없이 목록 2개, `#user-id-label`에 ID |
| AC6-7 | `test_ac6_7_reload.py::test_ac6_7_reload_selects_first_conversation_and_shows_its_history` | 통과 | spec 3.2: 새로 고침 뒤 첫 대화("최근 대화")가 선택되고 이력 2개를 불러옴 |

기대 문구는 정책서 8장 "화면 문구"에서 그대로 옮겼다(`tests/ui/ac6_helpers.py`의 `TEXT_DAILY_LIMIT`, `TEXT_LLM_UNAVAILABLE`).

## 3. 결함

없음.

| 분류 | 건수 |
| --- | --- |
| 코드 결함 | 0 |
| 문서 문제 | 0 |
| 테스트 결함 | 0 (첫 CI 실행에서 13개 모두 통과, 고친 테스트 없음) |

## 4. spec 질문

AC 매핑표(spec 8장)와 기획서 S6의 AC6-1~AC6-7은 7개 모두 일치한다. 차단 질문은 없다. 참고 사항 2건:

| ID | 내용 | 영향 |
| --- | --- | --- |
| QQ-1 | QA skill은 인수 테스트 위치를 `tests/acceptance/`로 두지만, KAN-10 spec 2장은 `tests/ui/test_ac6_*.py`로 정했다. spec을 따랐다 | 없음. 파이프라인 skill에 "화면 인수 테스트는 spec이 정한 위치" 한 줄을 더하면 좋다 |
| QQ-2 | AC6-5는 503에서만 "입력한 문장이 남아"를 요구하지만 spec 3.3은 429도 입력을 유지한다. 테스트는 spec 3.3·8장 매핑("429 문구, 입력 유지")대로 429도 유지를 확인했다 | 없음(구현이 spec과 같음) |

## 5. 하네스 요청

차단 요청은 없다(모든 AC를 `live_server`, FakeLlm 각본, FixedClock, 공개 API, 문서에 적힌 선택자만으로 재현했다). 다음 사이클을 위한 선택 요청:

- HR-1: `INTERNAL_ERROR`(500)와 네트워크 오류를 화면 테스트에서 재현하는 방법을 README나 PR 본문에 적어 주면 좋다(예: FakeLlm 각본에 일반 예외를 넣으면 500인지, 또는 Playwright `page.route` 차단을 써도 되는지). AC6에는 없어서 이번에는 쓰지 않았다.
- HR-2: QA가 하네스 사용법을 확인하려고 `FakeStep`, `FixedClock.advance`, `LlmResponse`·`ToolCall`의 생성자 서명을 `inspect.signature`로 봤다(소스는 열지 않음). `FixedClock.advance(**timedelta 인자)`와 `ToolCall`·`LlmResponse`의 import 위치(`app.application.ports`)를 CLAUDE.md "가짜 어댑터 사용법"에 적어 두면 이 단계가 필요 없다.

## 6. 남은 위험 (AC 밖이라 이번 인수 테스트가 보지 않은 것)

- 대화 목록 시각 표시(한국 시간 `MM-DD HH:mm`), "더 보기"(`next_offset`) 페이지 나누기, 4,000자 카운터(`#char-count`)와 4,001자 막기, Shift+Enter 줄바꿈, 한글 조합 중 Enter.
- `CONVERSATION_NOT_FOUND`(404), `INVALID_REQUEST`(400), `UNAUTHORIZED`(401 → ID 대화상자 다시 열기), `INTERNAL_ERROR`(500)·네트워크 오류 문구. 정책서 문구와의 글자 일치는 Dev 서버 테스트가 `messages.js`를 정책서 표와 비교한다고 PR 본문에 적혀 있다(QA는 확인하지 않음).
- "ID 바꾸기" 뒤 화면 상태 비우기, ID 형식 검사(`^[A-Za-z0-9_-]{1,64}$`)의 화면 쪽 동작.
- 할 일 기한 표시, "전체" 탭.
- 보안 헤더(CSP 등)와 외부 자원 없음(POL-22 후반)은 Dev 서버 테스트·스모크 테스트 몫이고 인수 테스트에는 없다. AC6-6은 CSP가 인라인 스크립트를 막더라도 요소가 만들어지지 않았음(`img`·`b`·`script` 0개)으로 판정하므로 CSP에 기대지 않는다.
- Chromium만 확인했다(Firefox·Safari 미확인). 900px 미만 배치는 Dev 스모크 테스트가 본다.
- `ui` 잡의 경고 1개는 pytest-playwright 내부 `base_url` 픽스처의 pytest 폐기 예정 경고(`PytestRemovedIn10Warning`)로 이 PR 코드와 무관하다. pytest 10에서 깨질 수 있으니 플러그인 업데이트를 지켜볼 것.

## 7. 실행 명령과 숫자

로컬(브라우저 내려받기가 막힌 환경이라 UI 테스트는 수집만):

```bash
uv run ruff check .              # All checks passed!
uv run ruff format --check .     # 73 files already formatted
uv run pytest                    # 154 passed, 1 skipped, 15 deselected
uv run pytest -m ui --collect-only -q   # 15/170 tests collected (AC6 13 + 스모크 2)
```

CI (head `9fc8ed7`, 첫 실행):

| 잡 | 결과 | 숫자 |
| --- | --- | --- |
| `test` | 성공 | ruff 통과, 154 passed, 1 skipped, 15 deselected, 커버리지 99.23% (기준 85%) |
| `ui` | 성공 | 15 passed(AC6 13 + Dev 스모크 2), 155 deselected, 경고 1개(위 6장), 16.79s |

CI 왕복 1회. 건너뛰기·xfail·삭제로 통과시킨 테스트 없음.

## 8. 독립성 선언

QA는 애플리케이션 코드(`app/`, 정적 HTML·JS·CSS 포함)와 Dev 테스트(`tests/api`, `tests/unit`, `tests/ui/test_smoke.py`)를 읽지 않았다. 읽은 것: spec(KAN-10, KAN-4), 기획서 S6, 정책서 7-1·8장, `tests/conftest.py`, `tests/ui/conftest.py`, README, CLAUDE.md, `pyproject.toml`의 마커 설정, `.github/workflows/ci.yml`, PR #2 본문 "QA에 넘길 것". 하네스 클래스는 생성자 서명만 `inspect.signature`로 확인했다(5장 HR-2).

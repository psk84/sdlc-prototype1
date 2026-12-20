# KAN-61·KAN-59 PR C2 QA·리뷰 (T-4 겸임)

작성: QA·리뷰 겸임 agent (Dev와 다른 agent) · 2026-12-20 · PR #79 `agent/dev-KAN-59-c2` · 기준: spec 2장, 4장 `AC30-1`·`AC30-4`, review-c1 R-1

## 1. QA

`app/` 0줄이라 변이 검사 없음. 고친 테스트 둘의 원인은 앱 코드(`streaming.py`, `view-chat.js`, `chat_service.py`)를 읽어 맞춰 봤다.

QA 테스트 추가: `tests/acceptance/test_qa_ac30_ci.py`에 `test_ac30_2_newline_in_tests_fails_before_pytest` (4가지, C1 R-1 확인). 이 테스트는 C1의 `ci.yml`(main)로 돌리면 4가지 중 3가지가 실패한다(종료 0, "통과 1/1"). 이 브랜치에선 통과.

### AC 결과

| AC | 확인 내용 | 근거 | 결과 |
| --- | --- | --- | --- |
| `AC30-1` ① | `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`, `marker=default`, `repeat=20` → "통과 20/20" | run 50628075566 (checkout `ref: agent/dev-KAN-59-c2`, head ff1d602) | 통과 |
| `AC30-1` ② | `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`, `marker=ui`, `repeat=20` → "통과 20/20" | run 50628078171 (같은 브랜치) | 통과 |
| `AC30-1` 링크 | 실행 링크 둘을 C2 상태 파일에 | `docs/status/agent-dev-KAN-59-c2.md` "QA·리뷰" 줄 | 통과 |
| `AC30-4` | 상태 틀(`docs/status/README.md`) 코드 블록 안에 "흔들린 테스트" 표(이름, 처음 본 PR, 원인 추정, 후속 티켓) | 파일 대조 | 통과 |
| `AC30-4` | C2 상태 파일에 KAN-59 두 줄, 후속 티켓 칸 있음 | 파일 대조 | 통과 |
| `AC30-4` | `pyproject.toml` `markers`에 `flaky` 등록. 고친 둘에는 안 닮(`grep mark.flaky tests` 0건) | 파일 대조 | 통과 |
| spec 2.1 | `caplog.at_level` 블록 **안**에서 `join_all(JOIN_S)` 뒤 로그 읽기. 기대 문장 그대로. `streaming.run_stream`의 로그 위치(`done` 뒤) 안 바뀜 | diff, `streaming.py:92-127` | 맞음 |
| spec 2.2 | `wait_sent`: `#message-list .message.user` 그 글자 1개 + `#stream-list` 숨김. ac15·ac16 두 곳에 씀 | diff | 맞음 |
| R-1(C1) | `tests`에 줄바꿈이면 pytest 전에 실패, 요약 없음, "줄바꿈" 메시지 | 새 QA 테스트 4가지 | 통과 |

AC 2/2 통과. 코드 결함 0. spec 질문 0. 하네스 요청 0.

### 실패와 재현

실패 없음. 로컬 화면 두 파일 20개 모두 통과, 흔들림 없음.

### 실행 명령과 숫자

- `uv run pytest tests/acceptance/test_qa_ac30_ci.py -q -p no:cacheprovider`: `76 passed`
- `uv run pytest -m ui tests/ui/test_qa_ac15_activity.py tests/ui/test_qa_ac16_approval.py -p no:cacheprovider -q`: `20 passed, 1 warning in 13.68s`
- `uv run ruff check . && uv run ruff format --check .`: 통과 (`All checks passed!`, `371 files already formatted`)
- 전체: `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85 -q -p no:cacheprovider`: `3851 passed, 1092 deselected, 18 warnings in 233.59s`, 커버리지 99.56%

## 2. 리뷰

### 결론

**merge 가능.** 차단 0, 주요 0, 경미 0, 제안 2. Dev 해석으로 spec을 고친 수: 0.

### 확인한 것

- 2.1: 끝 로그는 `done`을 큐에 넣은 뒤 남는다(`streaming.py:118`). `join_all`은 작업자 스레드가 끝날 때까지 기다리므로 로그 줄이 반드시 있다. `caplog` 블록 안이라 로거 수준도 그대로다. `join_all`이 시간 안에 못 끝나면 `assert`로 바로 실패해 숨지 않는다.
- 2.2 일찍 통과 여부: 서버는 사용자 메시지와 활동 기록을 같은 ③ 트랜잭션에서 저장한다(`chat_service.py` 머리말). 화면은 보내는 동안 사용자 글을 `#stream-list`의 `li.draft`(`.message` 아님)로만 그린다. `#message-list .message.user`가 생기는 길은 `done`의 `finishSaved`, 끊긴 뒤 `checkSaved`, 서버 목록 다시 읽기뿐이다. 셋 다 ③ 커밋 뒤다. 보내는 중 다시 읽기는 `reloadAfterSend`로 미뤄진다. 그래서 `wait_sent`가 ③ 전에 통과할 길이 없다.
- 2.2 멈춤 여부: 스트림이 실패하면 사용자 메시지가 안 붙어 `expect` 기본 5초 뒤 실패한다. 멈추지 않는다.
- `#stream-list` 숨김: 사용자 메시지 기다림 **뒤에** 보므로 "한 번도 안 보인 목록이라 바로 통과"는 문제가 안 된다. `finishSaved`는 `renderMessages` 다음 같은 흐름에서 `endSend`로 숨긴다. 사실상 확인용 한 줄이고 해롭지 않다.
- 같은 꼴: `tests/ui`에서 승인 결정(알림 메시지를 붙임) 뒤 `type_and_send`·`messages(page).last` 글자 기다림을 쓰는 곳을 다 봤다. ac15·ac16 두 곳(이번에 고침) 말고는 `test_ac16_9_…`의 "늦은 답"(알림과 겹치지 않는 글자)과 개수 기다림(`to_have_count`)뿐이라 같은 문제 없음. spec 2.2의 "두 곳뿐"과 맞다.
- CI 한 줄: `[[ "$TESTS" != *$'\n'* ]]`는 `read` 앞에 있어 첫 줄만 읽는 일을 막는다. 앞·뒤 줄바꿈도 실패.
- 문서: README 틀의 표는 코드 블록 안, 규칙 문단은 블록 밖. spec 2.3 문장("두 번 흔들리면 `flaky`, 건너뛰지 않음")과 같다.
- 크기: 앱 코드 0줄, 테스트 약 20줄, CI 1줄, 문서 약 35줄. 400줄 기준 해당 없음.

### 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 제안 | `tests/ui/ac6_helpers.py:96-105` | 없음 | `wait_sent`는 `has_text`(부분·대소문자 무시 일치)로 1개를 센다. 같은 글자의 사용자 메시지가 이미 있는 대화에서 쓰면 보내기 전부터 1개라 바로 통과한다(지금 쓰는 두 곳은 해당 없음). 독스트링에 "대화에 처음 보내는 글자일 때만" 한 줄, 또는 보내기 전 개수 + 1을 기다리게 | 기록만 |
| R-2 | 제안 | `docs/status/README.md` | spec 2.3 | "두 번 흔들리면"의 "두 번"을 같은 PR 안인지, 스프린트 전체인지 적지 않았다. 첫 사례가 나올 때 리드가 정함 | 기록만 |

### 남은 위험·사람 확인

- 없음. 이 PR은 계획의 중간 PR(D-4)이다. merge는 리드가 한다.

## G4 재확인

QA 결함 0이라 고친 커밋 없음. 이 QA 커밋에서 QA 테스트 76개, 화면 두 파일, 전체 기본 실행을 다시 돌려 통과. G4 조건(AC 2/2, 열린 결함 0, spec 질문 0, CI 통과) 채움.

## CI·리포트 링크

- PR CI(Dev head ff1d602): https://github.com/psk84/sdlc-prototype1/actions/runs/50628076748 (성공)
- 수동 실행 `AC30-1` ①: https://github.com/psk84/sdlc-prototype1/actions/runs/50628075566 ("통과 20/20 (default: tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only)")
- 수동 실행 `AC30-1` ②: https://github.com/psk84/sdlc-prototype1/actions/runs/50628078171 ("통과 20/20 (ui: tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix)")
- Allure 리포트: 위 PR CI run의 `allure-report` 아티팩트. 이 QA 커밋의 CI는 push 뒤 PR #79 checks에서 본다

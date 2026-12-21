# KAN-62 PR D1 QA 보고서 (KAN-58, PR #81)

작성: QA agent (Dev와 다른 agent) · 2026-12-21 · 브랜치 `agent/dev-KAN-58-d1` · 기준: spec 3장·6장 D1 줄, KAN-56 spec 5.5·5.6·6.5·10.4
리뷰는 별도 agent. 애플리케이션 코드는 테스트를 쓰기 전에 읽지 않았다. 끝난 뒤 `gh pr diff 81`의 `call_service.py`만 보고 포트 호출 수를 설명했고, 되돌림 확인(변이)은 `main`의 `call_service.py`를 임시로 덮었다가 복구했다(커밋 안 함).

## 1. 외부 검수 빈틈 확인

| # | 내용 | 확인 | 처리 |
| --- | --- | --- | --- |
| 1 | #12 테스트가 순서를 고정하지 않음 | 맞음(두 스레드, 최종 상태·호출 수만 봄) | 순서 고정 4개 추가 |
| 2 | no-ref 단위 테스트가 `take_over` 뒤 `hang_up`을 불러 hang_up 경로를 따로 못 봄 | 맞음(표식 없는 `DIALING`에서 둘을 이어 부름) | 새 `DIALING`마다 한 동작씩 2개 추가 |

## 2. 결과 (`tests/acceptance/test_qa_ac31_dialing_order.py`, 함수 9개, `[sqlite]` 9 + `[pg]` 9(`pg`는 CI))

| AC·경합 | 테스트 | 기대 | 결과 |
| --- | --- | --- | --- |
| `AC31-1` #12 받기 → 끊기 (걸기 중) | `..._12_takeover_then_hangup_while_placing` | 200 `TAKEN_OVER` → 200 `ENDED`·`HUNG_UP`, 요약 1, SYSTEM 줄 1, 걸기 끝난 뒤 포트 `hang_up` 1·`take_over` 0 | 통과 |
| #12 끊기 → 받기 (걸기 중) | `..._12_hangup_then_takeover_while_placing` | 200 `ENDED` → 409 `CALL_ALREADY_ENDED`, 요약 1, SYSTEM 줄 0, 포트 `hang_up` 1 | 통과 |
| #12 받기 → (걸기 커밋) → 끊기 | `..._12_takeover_then_hangup_after_placed_commit` | `TAKEN_OVER` 뒤 `ENDED`, 포트 `take_over` 1 + `hang_up` 1, 요약 1, SYSTEM 줄 1 | 통과 |
| #12 끊기 → (걸기 커밋) → 받기 | `..._12_hangup_then_takeover_after_placed_commit` | 409, 포트 `hang_up` 1, 요약 1, SYSTEM 줄 0 | 통과 |
| #12 리뷰 R-2: 둘 다 `DIALING`을 읽음 → 걸기 커밋 → 받기 쓰기 → 끊기 쓰기 | `..._12_both_read_dialing_then_placed_then_takeover_then_hangup` | 200 `TAKEN_OVER`, 200 `ENDED`·`HUNG_UP`, 포트 `take_over` 1 + `hang_up` 1(도착 순서 안 봄), 요약 1, SYSTEM 줄 1 | 통과 |
| 각 동작 따로 (표식 없음) | `test_qa_ac31_no_ref_after_write_does_not_notify[hang_up·take_over]` | 쓰기 뒤에도 표식 없으면 포트 0번, 걸기 끝나면 걸기 쪽이 그 동작을 1번 | 통과 |
| 늦은 알림 실패 (SQ-D1) | `test_qa_ac31_late_notify_failure_is_200_keeps_state_one_warning[hang_up·take_over]` | 200, 바뀐 상태 유지, WARNING 정확히 한 줄 `call port notify failed action=… type=TelephonyError`, 표식·번호 없음 | 통과 |

#9·#10·#11은 Dev 테스트(`test_ac31_call_dialing_race.py`)가 spec 기대값대로 보고 있어 다시 쓰지 않았다. 기존 AC27 통화 제어 회귀(`test_ac27_call_control.py`, `test_race6_*`)는 통과.

## 3. 포트 호출 사실: "받기 먼저 → 끊기"

- 걸기가 포트 안에 있는 동안(표식 없음)이면 받기도 끊기도 포트에 알리지 못한다. 걸기가 커밋하면 걸기 쪽이 마무리 상태 `ENDED`의 `hang_up`만 1번 알린다. `take_over`는 포트에 한 번도 가지 않는다(상태는 `TAKEN_OVER` → `ENDED`, SYSTEM 줄 1, 요약 1).
- 걸기가 받기와 끊기 사이에 커밋하면 포트에 `take_over` 1번(걸기 쪽)과 `hang_up` 1번(끊기)이 각각 간다. 상태는 둘 다 한 번씩 바뀐다.
- 그래서 spec 3.4 #12 "포트 알림은 이긴 쪽 동작으로 최대 1번"은 이 순서에서는 맞지 않는다(받은 통화를 끊는 것은 KAN-56 5.5의 기존 동작이라 결함으로 보지 않음). 리뷰가 spec 문구(받은 뒤 끊으면 포트 알림이 동작별 최대 1번)를 고칠지 판단한다. Dev 상태 파일의 "spec 질문"과 같은 사안이다.

## 4. 실패·결함

코드 결함 0. spec 질문 1(위 3장, Dev가 이미 기록). 하네스 요청 0.

되돌림 확인: `main`의 `call_service.py`로 덮고 새 8개를 돌리면 늦은 알림 실패 2개만 실패한다(R-2 테스트는 이 확인 뒤에 더해 main 코드로는 안 돌렸다)(늦은 알림 경로 없음). 나머지 6개는 고치기 전에도 통과한다. 이유: 이 6개는 spec 3.4의 기대를 고정하는 회귀 방어이고, 걸기 쪽 알림 경로는 원래 있던 동작이다.

## 5. 운영 환경 점검 (spec 7장)

| 항목 | 확인 |
| --- | --- |
| 통화 | `test_qa_ac31_*`의 `control_calls`로 호출 수 확인(연습 어댑터 호출 기록) |
| 운영 DB 경합 | `[pg]`는 로컬 PostgreSQL이 없어 확인 못 함. CI `pg`로 판정 |
| 로그 수준 | `test_qa_ac31_late_notify_failure_...`: WARNING 한 줄, 번호·표식 없음 |
| 백그라운드 스레드·비용 호출·저장 데이터·접근 로그 | D1에는 해당 없음(D2 몫) |

## 6. 실행 명령과 숫자

- `uv run pytest tests/acceptance/test_ac31_call_dialing_race.py tests/unit/test_call_control.py tests/acceptance/test_ac27_call_control.py -q`: 65 passed (36 deselected = `pg`)
- 새 QA 테스트 10번 반복: 10/10 통과(R-2 추가 뒤 9개씩)
- `ruff check`·`ruff format --check`: 통과
- 전체: `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85 -q`: 3865 passed(R-2 추가 전. 추가 후 3866 예상), 3 skipped(선택 live 테스트), 커버리지 99.54%

## CI 실행·리포트 링크

https://github.com/psk84/sdlc-prototype1/actions/runs/50713898407 (head `26648de`, `test`·`ui`·`pg`·`coverage`·`perf`·`lint`·`build` 통과)

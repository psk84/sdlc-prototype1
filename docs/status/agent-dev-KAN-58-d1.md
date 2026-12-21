# agent/dev-KAN-58-d1 (KAN-58·KAN-62, PR D1, PR #81)

| 항목 | 값 |
| --- | --- |
| 단계 | merge 2026-12-21 11:37 (squash `e92369f`, D-4). Dev·QA·리뷰 따로(T-4 아님: 통화 상태 머신, spec 10장) |
| 담은 것 | spec 3장(review-10b R-1): `call_service.py` `_end`가 `_Ended(won, provider_ref)`를 돌려줌(끝낸 트랜잭션에서 다시 읽은 표식). `hang_up`·`take_over`는 첫 읽기에 표식이 없었고 쓰기가 이겼으면, 같은 트랜잭션에서 본 표식으로 커밋 뒤 포트를 한 번 부름(`_notify_late`). 실패면 상태 유지·200·WARNING `call port notify failed action=… type=…`(SQ-D1). 작업(`_stop`·`_advance`·`_apply`)은 `won`만 씀. `place`는 그대로. `tests/allure_support.py` `JIRA_KEYS`에 `"AC31": "KAN-62"`, 매핑 단위 테스트 한 줄 |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3857 passed, 3 skipped, 1101 deselected, 커버리지 99.54%. 건너뜀 3개는 `test_anthropic_live.py`(실제 키가 있을 때만 도는 선택 테스트, 이 worktree에 `.env` 없음). `ruff check`·`ruff format --check` 통과 |
| 새 테스트 | `tests/acceptance/test_ac31_call_dialing_race.py`: #9·#10·#12 `[sqlite]`(파일)·`[pg]`, #11 `[pg]`만. `tests/unit/test_call_control.py`: `test_late_port_notify_failure_keeps_state_and_logs_type`(끊기·받기), `test_control_after_placed_commit_notifies_the_port_once`, `test_control_with_no_ref_after_the_write_does_not_notify`. 고치기 전 코드에서 #9·#10과 단위 넷이 실패함을 확인 |
| 로컬 반복 | 새 테스트(`[sqlite]`)와 `test_call_control.py` 10/10 통과 |
| `pg` | 로컬 PostgreSQL 없음 → CI `pg`에서 확인: run 50710034984 `pg` 448 passed, 건너뜀 0 (`test_ac31_call_dialing_race.py` 4개 포함). CI 전체(test·ui 3샤드·coverage·pg·perf·lint·build) 통과 |
| 크기 | `app/` 49줄 더함·13줄 뺌(62줄 바뀜). spec 예상 70, 상한 105 안 |
| 마이그레이션 | 없음 (`0016` 반납, spec 3.3) |
| 화면 | 화면 파일 바뀜 없음 |
| 기존 테스트 기대 | 바뀐 것 없음(`test_race6_*`, `test_control_while_placing_*`, `test_hang_up_whose_summary_cannot_be_saved_is_503` 그대로 통과) |
| 남은 일 | 없음. 리뷰 R-3(늦은 알림 순서·이어받기 뒤 `hang_up`)은 E1(KAN-66)에서 |
| QA | 끝(2026-12-21): 코드 결함 0, spec 질문 1(#12 받기 → 끊기의 포트 알림). 새 QA 테스트 9개(R-2 포함)(`[sqlite]`) 10/10, 전체 3865 passed. CI `pg` 확인 대기. 보고서 `docs/review/KAN-62/qa-report-d1.md` |
| 리뷰 | 끝(2026-12-21 11:10 KST): **merge 가능**. 차단 0·주요 0·경미 2·제안 2. R-1 spec 3.4 #12 문구를 리뷰가 고침(받기 → 끊기는 차례로 누른 것과 같음, 포트 알림은 동작마다 많아야 1번, 13장 E1 점검 한 줄). R-2 늦은 알림 두 개 꼴 테스트(이번 PR 또는 D2). 외부 검수 주요 지적은 재현했으나 코드 결함 아님. 보고서 `docs/review/KAN-62/review-d1.md` |
| 보고서 | `docs/review/KAN-62/qa-report-d1.md` |

## 흔들린 테스트

| 이름 | 처음 본 PR | 원인 추정 | 후속 티켓 |
| --- | --- | --- | --- |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-21 | spec 질문: 3.4 #12 "상태는 한 번만 바뀜"은 받기가 먼저 커밋된 경우와 안 맞는다. 받은 통화도 끊을 수 있으므로(KAN-56 5.5) 받기 → 끊기 순이면 `TAKEN_OVER` → `ENDED` 두 번 바뀐다. 보수적 해석: 각 조건부 UPDATE가 한 번만 적용, 마무리 상태는 `ENDED·HUNG_UP` 또는 `TAKEN_OVER`, 요약·SYSTEM 줄 많아야 1개, 포트 알림은 마무리 상태의 동작으로 1번(멈춰 둔 걸기가 커밋 뒤 알림)으로 테스트함 | 리드 ① | spec 3.4 #12, KAN-56 5.5 |
| 2026-12-21 | #12 테스트는 걸기를 포트 `place` 안에서 멈춰 둔 채 두 누름을 겨루게 했다(표식이 없어야 `DIALING` 중 경합). 그래서 포트 알림은 늘 걸기 쪽에서 1번 | ② | spec 3.4 #12 |
| 2026-12-21 | 늦은 알림 실패에 다시 시도는 없음(SQ-D1 기본값). 실제 어댑터에서 정함 | 리드 ② → E1 | SQ-D1, spec 13장 |
| 2026-12-21 | 마이그레이션 번호 `0016`을 쓰지 않음 → 다음 PR에 넘길 수 있음 | 리드 ① | spec 3.3 |

다음 할 일 한 줄: D2(KAN-60·62) rebase → QA·리뷰 → merge.
열린 PR·merge 대기: 이 PR(D1), #80(C3, KAN-59, 리드 쪽), #74(스프린트 6 회고 브리핑, 다른 세션 것, 손대지 않음).

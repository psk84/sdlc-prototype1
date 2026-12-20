# agent/dev-KAN-59-c2 (KAN-59·KAN-61, PR C2)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-20, 맥북 로컬 T-1). PR을 올린 뒤 수동 실행 20번 둘(`AC30-1`), QA·리뷰 겸임(T-4) |
| 담은 것 | spec 2.1 `test_stream_end_log_has_counts_only`: `caplog` 블록 안에서 `join_all` 뒤 로그 읽기. 2.2 `tests/ui/ac6_helpers.py` `wait_sent`(보낸 사용자 메시지 1개 + `#stream-list` 숨김), `test_ac15_4_conversation_scope_shows_scope_prefix`·`test_ac16_4_allow_for_conversation_on_screen_skips_next_request`에 씀. 2.3 `flaky` 표시 등록, 상태 틀에 "흔들린 테스트" 표. C1 리뷰 R-1: 수동 실행 `tests`에 줄바꿈이면 실패 |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3847 passed, 1092 deselected, 99.54%. 로컬 반복: 스트림 로그 20/20, 화면 둘 5/5 |
| 크기 | `app/` 0줄 (테스트·CI 한 줄·문서) |
| 마이그레이션 | 없음 |
| QA·리뷰 | 2026-12-20, T-4 겸임(Dev와 다른 agent). 결론 merge 가능, 차단·주요·경미 0, 제안 2. QA 테스트 `test_ac30_2_newline_in_tests_fails_before_pytest`(4가지) 추가 |
| `AC30-1` | ① https://github.com/psk84/sdlc-prototype1/actions/runs/50628075566 "통과 20/20 (default: tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only)" ② https://github.com/psk84/sdlc-prototype1/actions/runs/50628078171 "통과 20/20 (ui: tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix)" |
| QA 테스트 | `tests/acceptance/test_qa_ac30_ci.py`: 76 passed. 화면 `test_qa_ac15_activity.py`·`test_qa_ac16_approval.py`: 20 passed. 전체: `3851 passed, 1092 deselected, 18 warnings in 233.59s`, 커버리지 99.56% |
| 남은 일 | D-4 merge(리드) |
| 보고서 | `docs/review/KAN-61/review-c2.md` |

## 흔들린 테스트

| 이름 | 처음 본 PR | 원인 추정 | 후속 티켓 |
| --- | --- | --- | --- |
| `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only` | KAN-46 9a (review-9a: 8번 중 2번) | 끝 로그가 `done` 뒤에 남아 테스트가 작업자보다 먼저 `caplog`를 읽음 | KAN-59 (이 PR에서 고침) |
| `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix` | KAN-42 7a (qa-report-7a, review-11b) | "지웠어요." 알림으로 먼저 통과해 스트림 커밋 전에 기록 보기를 엶 | KAN-59 (이 PR에서 고침) |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-20 | C1 리뷰 R-1(경미)을 C2에 넣음: `manual` 셸에서 `tests`에 줄바꿈이면 바로 실패 | ② | review-c1 R-1, spec 3.1 |
| 2026-12-20 | 고친 둘에는 `flaky`를 달지 않음(spec 2.3). 표시는 등록만 | ① | spec 2.3, SQ-C3 |
| 2026-12-20 | 리뷰 R-1(제안): `wait_sent`는 대화에 처음 보내는 글자일 때만 맞다. 독스트링 한 줄 또는 개수 + 1 기다림 | ② | review-c2 R-1 |
| 2026-12-20 | 리뷰 R-2(제안): "두 번 흔들리면"의 범위(같은 PR / 스프린트) 첫 사례 때 정하기 | 리드 ① | review-c2 R-2, spec 2.3 |

다음 할 일 한 줄: D-4 merge → D1(KAN-58).
열린 PR·merge 대기: #74(스프린트 6 회고 브리핑, 다른 세션 것, 손대지 않음).

# agent/dev-KAN-59-c3 (KAN-59, PR C3)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-21, 맥북 로컬 T-1, 리드). 사람 "추천대로 flaky 표시하고 D1 시작하자"(2026-12-21) |
| 담은 것 | I-54: 두 번 흔들린 `test_spec_7_4_next_poll_10s_after_response_and_never_overlaps`에 `@pytest.mark.flaky`와 이유 주석. 건너뛰지 않음. 한 번 흔들린 `test_race_d_…`는 아래 표에만 적음. 원인 고치기는 후속 KAN-69 |
| 테스트 | 표시한 테스트 로컬 1 passed. `-m flaky` 수집 1개. CI 수동 실행 한 번(I-54): https://github.com/psk84/sdlc-prototype1/actions/runs/50710460941 "통과 1/1 (ui: …test_spec_7_4_…)". 첫 실행 50708644213은 job 0개로 30분 넘게 대기해 같은 입력으로 다시 띄움 |
| 크기 | `app/` 0줄 (테스트 3줄·문서) |
| 마이그레이션 | 없음 |
| QA·리뷰 | 2026-12-21 T-4 겸임 끝: **merge 가능**. 차단 0, 주요 0, 경미 0, 제안 2(R-1·R-2 기록만). Dev 해석으로 spec을 고친 수 0. I-54 규칙·CI 미제외·사실 대조 맞음. 로컬 화면 12 passed, 기본 3232 passed, PR CI 전부 통과. 수동 실행 50708644213은 약 16분째 대기(job 0)라 "통과 n/N" 미확인. 보고서 `docs/review/KAN-61/review-c3.md` |
| 남은 일 | D-4 merge(리드), KAN-59 완료 |

## 흔들린 테스트

| 이름 | 처음 본 PR | 원인 추정 | 후속 티켓 |
| --- | --- | --- | --- |
| `tests/ui/test_qa_ac21_6b2_polling.py::test_spec_7_4_next_poll_10s_after_response_and_never_overlaps` | 스프린트 6 PR #74 `c03f3b1`, 두 번째 PR #77 | 셋째 요청(붙잡음)을 기다리는 시간 여유가 CI 러너 부하에 비해 짧음(추정) | KAN-69 (`flaky` 표시) |
| `tests/ui/test_qa_ac22_6a_stream.py::test_race_d_done_after_switch_is_not_appended_but_lists_reread` | 스프린트 6 PR #74 `e2ca4f8` (한 번) | 전환 뒤 목록 다시 읽기와 늦은 `done`의 순서(추정). 대화 목록 항목 1개 기대, 2개 보임 | KAN-69 (한 번 더 흔들리면 `flaky`) |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-21 | KAN-59 남은 둘: C3 원인 고치기 대신 `flaky` 표시 + 후속 KAN-69 | 사람 결정 | 사람 "추천대로 flaky 표시하고 D1 시작하자" |
| 2026-12-21 | review-c2 R-2 "두 번 흔들리면" 범위: 스프린트를 넘어 같은 테스트의 실패를 센다(첫 사례: #74 스프린트 6, #77 스프린트 7) | 리드 ① | review-c2 R-2, KAN-61 spec 2.3 |

다음 할 일 한 줄: D-4 merge → KAN-59 완료 → D1 QA·리뷰.
열린 PR·merge 대기: #74(다른 세션 것, 손대지 않음), D1(KAN-58, Dev 진행 중).

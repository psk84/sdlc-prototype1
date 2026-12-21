# agent/dev-KAN-60-d2 (KAN-60·KAN-62, PR D2)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-21, 맥북 로컬 T-1). CI 결과는 아래 "CI" 줄. QA·리뷰는 아직 |
| 리뷰 | 끝 2026-12-21 14:20 (I-51). **수정 후 merge**: 차단 0·주요 0·경미 4·제안 2. Dev 고칠 것: R-3(AC31-3 기대 코드를 `==`로 고정), R-4(비용 0이 아닌 시험 포트로 SQ-D2 테스트), R-2(`_SCHEME` 없애고 `_post` 분리, 이번 PR 권장·리드가 후속 가능). R-1은 리뷰가 spec 5.2·7장 문구 고침. 보고서 `docs/review/KAN-62/review-d2.md` |
| 담은 것 | D2-1 (KAN-62): spec 4.1 `caller_name`을 `_check_purpose`에 더함(요청·미리 보기·승인 때), 4.2 `_squash`를 NFKD → 결합 문자(M*)·한글 채움 문자(U+115F·1160·3164·FFA0) 빼기 → NFC, 4.3 대표번호는 테스트만, 4.4 `CallDetail`·`CallDetailOut`에 `opening`·`estimated_cost_won`(볼 때 계산, SQ-D2). D2-2 (KAN-60): 5.1 `push_rules.check_endpoint` 공개, `PushNotifier`가 보내기 직전 다시 검사해 `skipped`로 셈(등록 안 지움, 로그에 주소 없음), `urllib_transport`가 `https` 외 거절, 5.2 `WebPushSender.send`가 작은 풀(4)에서 전송하고 `future.result(timeout=)`으로 보내기 한 번 전체 상한(`reason=timeout`), 5.3 로그 |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3918 passed, 3 skipped, 1092 deselected, 커버리지 99.56%. 화면 두 파일 `-m ui`: 40 passed. 새 테스트 로컬 5번 반복 모두 통과. 고치기 전 `app/`으로 되돌리면 새 AC31-2·4·5 테스트와 바뀐 기대가 실패함(AC31-3·6은 코드가 안 바뀌어 통과가 맞음) |
| 크기 | `app/` +58 −11 (6개 파일, spec 예상 99줄 안) |
| 마이그레이션 | 없음 |
| 새 환경 변수 | 없음 (SQ-D5). `WEB_PUSH_TIMEOUT_SECONDS` 뜻만 "보내기 한 번 전체"로 |
| 기대 바뀜 (I-28) | `DETAIL_KEYS` 둘, `tests/ui/qa_kan56_12b_helpers.py` `DIALOG_FIELDS`·`DIALOG_NAMES`와 `test_ac27_call_records_ui.py` `dt` 목록(일곱 칸, SQ-D3), `test_push_notifier.py` 요약 줄. spec 6장 표 밖: `test_reminder_push.py`·`test_ac24_push.py`·`test_qa_ac24_push_sending.py`의 `push run … dropped=N` 줄에 `skipped=0`, 리다이렉트 시험 둘(`test_webpush.py`, `test_qa_ac24_push_sending.py`)은 로컬 http 서버를 쓰므로 `webpush._SCHEME`만 시험 안에서 바꿈. 각 자리에 "기대 바뀜" 주석 |
| 남은 일 | CI 확인, QA·리뷰, D1(#81) merge 뒤 merge |
| CI | PR #82, D1(#81) merge 뒤 main(8807427)에 rebase한 커밋 기준 모든 작업 통과(lint, test 2샤드, ui 3샤드, pg, perf, coverage, build, allure). 충돌 없음. rebase 뒤 로컬 전체: 3936 passed, 3 skipped, 1110 deselected, 99.54% |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-21 | 풀은 `webpush` 모듈 전역 `ThreadPoolExecutor(max_workers=4)`, 종료 때 따로 `shutdown`하지 않음. 남은 스레드는 소켓 제한(`timeout_s`)으로 끝나고 종료 때 인터프리터가 기다림. DNS가 안 풀리는 최악에는 종료가 늦을 수 있음(spec 7장 "Dev가 고른 방법") | ② | spec 5.2·7장 |
| 2026-12-21 | spec 6장 "바뀌는 기존 테스트" 표에 없던 테스트 5곳도 기대를 맞춤(위 "기대 바뀜" 줄). 전송 함수의 https 검사 때문에 `webpush._SCHEME` 상수를 두고 시험이 바꿈(app 1줄) | ① | spec 5.1, 6장 |
| 2026-12-21 | 4.3 "+82 112"는 `0112`(4자리, 0으로 시작)라 `CALL_INVALID_NUMBER`로 막힘(spec이 허용한 두 코드 중 하나) | ① | spec 4.3 |

| 2026-12-21 | spec 5.2·7장 풀 스레드·종료 문구 고침(Review 정리 D2 R-1). 표준 풀은 `shutdown(wait=False)`·데몬 어느 쪽도 종료 대기를 없애지 못함(실측) | ① | review-d2 R-1 |
| 2026-12-21 | KAN-54 spec 12장 로그 표에 `skipped=`·`push send skipped …` 더하기 | ① | review-d2 대조표 |
| 2026-12-21 | R-2(`_SCHEME`) 이번 PR 또는 후속 | ② | review-d2 R-2 |

## 흔들린 테스트

없음.

다음 할 일 한 줄: CI 통과 확인 → QA·리뷰 → D1(#81) merge 뒤 merge.
열린 PR·merge 대기: #82(D1 #81은 merge됨, rebase 끝).

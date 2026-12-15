# agent/dev-KAN-56-1 (KAN-56, PR 9a)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-15): **merge 가능**. G5(중간 PR, D-4) 대기 |
| 담은 것 | spec 3장(모델·규칙·첫 문장·표시 형식), 7.1 `TelephonyPort`, 12장 설정 `CALLING_ENABLED`·`CALL_TICK_SECONDS`. 마이그레이션 없음 |
| 테스트 | `uv run pytest -q`: 1917 passed, 411 deselected (main 1784 → +133). 커버리지 99%, `call_rules.py` 100%. 화면 바뀜 없음(CI `ui`로 확인) |
| 크기 | `app/` 407줄 추가(spec 예상 약 260). `call_rules.py` 234줄 중 문장 139개(spec 예상 140), 나머지는 설명·빈 줄 |
| 남은 일 | 9b(저장·도구, `calls` 마이그레이션)부터. 9b는 이 PR merge 뒤 main에서 시작 |
| QA | 2026-12-15 QA 끝(Dev `a949927` 기준). 인수 테스트 `tests/acceptance/test_qa_ac27_9a_rules.py` 269 passed. 9a 범위 `AC27-3`·`AC27-4` 규칙 단위(+ `AC27-2` 첫 문장, `AC27-8` 설정, `AC27-9` 포트) 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0. `uv run pytest -q`: 2186 passed, 411 deselected. CI(QA 커밋 `8c76855`): `test`·`ui`·`allure-report`·`build` success |
| 리뷰 | 2026-12-15 리뷰 끝. 결론 merge 가능(차단 0, 주요 0, 경미 1 R-1 고침). Dev 해석으로 spec을 고친 수 0. 사람 결정 1건 H-1(막지 않음). `uv run pytest -q`: 2199 passed, 411 deselected(+ 리뷰 테스트 13). `app/` 413줄(예상 260의 1.6배, ③ 리드 받아들임). 흔들린 테스트 `test_stream_end_log_has_counts_only`(이 PR과 무관) 후속 제안 |
| 보고서 | `docs/qa/KAN-56/qa-report-9a.md`, `docs/review/KAN-56/review-9a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | `JIRA_KEYS` `"AC27": "KAN-56"`을 spec(9b)보다 한 PR 앞인 9a에서 더함. 9a의 `test_ac27_3_*`·`test_ac27_4_*` 단위 테스트가 규칙 ②로 KAN-27에 잘못 이어지지 않게 | ① | spec 2장·16장, 리드 지시 "없으면 자기 트랙 줄 더함" |
| 2026-12-15 | `app/` 407줄로 400줄·예상 1.5배(390)를 넘음. 나눌 커밋 경계: 모델·에러(113) / 규칙(234) / 포트·설정(60) | ③ | D-9, spec 18장 9a 약 260 |
| 2026-12-15 | spec 2장 목록의 `PlacedCall`은 만들지 않음(7.1의 `place`가 `str`을 돌려주므로 쓰는 곳 없음). `CallRepository`는 18장 표대로 9b | ① | spec 2장·7.1·18장 |
| 2026-12-15 | `CallNotFoundError`·`CallAlreadyEndedError`·`CallControlFailedError`는 HTTP 매핑과 함께 10b(18장 도메인 15줄)로 둠. 9a는 `CallRejectedError`만 | ① | spec 2장 "(9a, 10b)", 18장 |
| 2026-12-15 | (QA) 금지 낱말 보조 검사가 폭 없는 글자(U+200B·U+200C)와 구두점("광-고")을 빼지 않아 우회됨. 서식 문자(Cf)·구두점도 빼자는 spec 보완 제안 → 리드가 ②로 정해 리뷰 R-1에서 고침(아래 줄) | ② | qa-report-9a 4장 남은 위험 1 |
| 2026-12-15 | (QA) `caller_name`은 금지 낱말 검사 칸이 아니어서 첫 문장에 다른 사람 이름을 넣는 꼴은 서버 규칙으로 막지 않음(spec 3.4 순서 5). POL-57·59와 맞는지 확인 제안. 리뷰 H-1로 올림, 코드는 바꾸지 않음 | 사람 결정(막지 않음) | qa-report-9a 4장 남은 위험 2 |
| 2026-12-15 | (리뷰 R-1) 금지 낱말 보조 검사(`call_rules._squash`)가 NFKC·소문자 뒤 공백과 함께 유니코드 서식 문자(Cf)·구두점(P*)·기호(S*)도 빼고 찾음. 검사를 더 엄격하게만 함(spec 3.6 뜻 안). spec 3.6 문장에 한 줄 보완(변경 이력 "Review 정리(R-1)", wiki 사본)은 리드가 merge 때. 결합 문자(Mn)·한글 채움 문자로 나눈 낱말은 아직 통과(리뷰 S-2, 막지 않음) | ② | 리드 지시, review-9a R-1 |
| 2026-12-15 | (리뷰) 흔들린 테스트 `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`(이 PR과 무관, KAN-50 2b부터): 스트림 끝 로그가 늦게 남으면 `StopIteration`. 후속 티켓 제안 | 후속 티켓 | review-9a 4장 |

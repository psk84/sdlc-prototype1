# agent/dev-KAN-56-1 (KAN-56, PR 9a)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝, PR 올림 (2026-12-15). G3 확인 대기 |
| 담은 것 | spec 3장(모델·규칙·첫 문장·표시 형식), 7.1 `TelephonyPort`, 12장 설정 `CALLING_ENABLED`·`CALL_TICK_SECONDS`. 마이그레이션 없음 |
| 테스트 | `uv run pytest -q`: 1917 passed, 411 deselected (main 1784 → +133). 커버리지 99%, `call_rules.py` 100%. 화면 바뀜 없음(CI `ui`로 확인) |
| 크기 | `app/` 407줄 추가(spec 예상 약 260). `call_rules.py` 234줄 중 문장 139개(spec 예상 140), 나머지는 설명·빈 줄 |
| 남은 일 | 9b(저장·도구, `calls` 마이그레이션)부터. 9b는 이 PR merge 뒤 main에서 시작 |
| QA | 2026-12-15 QA 끝(Dev `a949927` 기준). 인수 테스트 `tests/acceptance/test_qa_ac27_9a_rules.py` 269 passed. 9a 범위 `AC27-3`·`AC27-4` 규칙 단위(+ `AC27-2` 첫 문장, `AC27-8` 설정, `AC27-9` 포트) 모두 통과. 코드 결함 0, spec 질문 0, 하네스 요청 0. `uv run pytest -q`: 2186 passed, 411 deselected. CI(QA 커밋 `8c76855`): `test`·`ui`·`allure-report`·`build` success |
| 보고서 | `docs/qa/KAN-56/qa-report-9a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | `JIRA_KEYS` `"AC27": "KAN-56"`을 spec(9b)보다 한 PR 앞인 9a에서 더함. 9a의 `test_ac27_3_*`·`test_ac27_4_*` 단위 테스트가 규칙 ②로 KAN-27에 잘못 이어지지 않게 | ① | spec 2장·16장, 리드 지시 "없으면 자기 트랙 줄 더함" |
| 2026-12-15 | `app/` 407줄로 400줄·예상 1.5배(390)를 넘음. 나눌 커밋 경계: 모델·에러(113) / 규칙(234) / 포트·설정(60) | ③ | D-9, spec 18장 9a 약 260 |
| 2026-12-15 | spec 2장 목록의 `PlacedCall`은 만들지 않음(7.1의 `place`가 `str`을 돌려주므로 쓰는 곳 없음). `CallRepository`는 18장 표대로 9b | ① | spec 2장·7.1·18장 |
| 2026-12-15 | `CallNotFoundError`·`CallAlreadyEndedError`·`CallControlFailedError`는 HTTP 매핑과 함께 10b(18장 도메인 15줄)로 둠. 9a는 `CallRejectedError`만 | ① | spec 2장 "(9a, 10b)", 18장 |
| 2026-12-15 | (QA) 금지 낱말 보조 검사가 폭 없는 글자(U+200B·U+200C)와 구두점("광-고")을 빼지 않아 우회됨. spec 3.6대로라 결함 아님. 서식 문자(Cf)·구두점도 빼자는 spec 보완 제안 | 사람 결정(막지 않음) | qa-report-9a 4장 남은 위험 1 |
| 2026-12-15 | (QA) `caller_name`은 금지 낱말 검사 칸이 아니어서 첫 문장에 다른 사람 이름을 넣는 꼴은 서버 규칙으로 막지 않음(spec 3.4 순서 5). POL-57·59와 맞는지 확인 제안 | 사람 결정(막지 않음) | qa-report-9a 4장 남은 위험 2 |

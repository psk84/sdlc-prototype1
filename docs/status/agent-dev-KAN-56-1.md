# agent/dev-KAN-56-1 (KAN-56, PR 9a)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝, PR 올림 (2026-12-15). G3 확인 대기 |
| 담은 것 | spec 3장(모델·규칙·첫 문장·표시 형식), 7.1 `TelephonyPort`, 12장 설정 `CALLING_ENABLED`·`CALL_TICK_SECONDS`. 마이그레이션 없음 |
| 테스트 | `uv run pytest -q`: 1917 passed, 411 deselected (main 1784 → +133). 커버리지 99%, `call_rules.py` 100%. 화면 바뀜 없음(CI `ui`로 확인) |
| 크기 | `app/` 407줄 추가(spec 예상 약 260). `call_rules.py` 234줄 중 문장 139개(spec 예상 140), 나머지는 설명·빈 줄 |
| 남은 일 | 9b(저장·도구, `calls` 마이그레이션)부터. 9b는 이 PR merge 뒤 main에서 시작 |
| 보고서 | 없음(중간 PR, QA·리뷰는 트랙 끝에서) |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | `JIRA_KEYS` `"AC27": "KAN-56"`을 spec(9b)보다 한 PR 앞인 9a에서 더함. 9a의 `test_ac27_3_*`·`test_ac27_4_*` 단위 테스트가 규칙 ②로 KAN-27에 잘못 이어지지 않게 | ① | spec 2장·16장, 리드 지시 "없으면 자기 트랙 줄 더함" |
| 2026-12-15 | `app/` 407줄로 400줄·예상 1.5배(390)를 넘음. 나눌 커밋 경계: 모델·에러(113) / 규칙(234) / 포트·설정(60) | ③ | D-9, spec 18장 9a 약 260 |
| 2026-12-15 | spec 2장 목록의 `PlacedCall`은 만들지 않음(7.1의 `place`가 `str`을 돌려주므로 쓰는 곳 없음). `CallRepository`는 18장 표대로 9b | ① | spec 2장·7.1·18장 |
| 2026-12-15 | `CallNotFoundError`·`CallAlreadyEndedError`·`CallControlFailedError`는 HTTP 매핑과 함께 10b(18장 도메인 15줄)로 둠. 9a는 `CallRejectedError`만 | ① | spec 2장 "(9a, 10b)", 18장 |

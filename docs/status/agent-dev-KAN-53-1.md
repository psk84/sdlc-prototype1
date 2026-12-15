# agent/dev-KAN-53-1 (KAN-53, PR #54)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝(CI 통과, b78f2aa). QA 끝(`AC23-1` 통과, `AC23-2` 문서 통과·실제 기록은 사람 확인 대기, 결함 0, spec 질문 0), 리뷰 끝: **merge 가능**(경미 3 고침 R-1~R-3, 차단·주요 0, 사람 결정 없음, Dev 해석으로 spec을 고친 수 0). D-4 중간 PR, merge는 리드. 2026-12-15 |
| 테스트 | `uv run pytest -m "not ui and not perf"`: 1829 passed, 3 skipped (새 단위 테스트 `tests/unit/test_check_deploy.py` 44 passed). 화면 테스트 영향 없음(화면 파일 변경 없음), CI `ui` 통과. QA: `tests/acceptance/test_ac23_deploy_check.py` 14 passed, 전체 `-m "not ui and not perf"` 1843 passed, 3 skipped. 리뷰: 단위 47 passed(+3), 전체 1846 passed, 3 skipped, CI 성공(`55a0b8e`, run 49555305469) |
| 남은 일 | 리드 merge(PR 6 #53과 같은 `JIRA_KEYS` `AC23` 줄은 merge 때 한 줄로). 사람이 맥북에서 `docs/deploy.md` "배포 확인 (KAN-53)" 절대로 배포 확인과 실제 모델 확인을 돌려 결과 줄을 붙여 넣는다(`AC23-2`, 리드 기록) |
| 보고서 | QA `docs/qa/KAN-53/qa-report-pr5.md`. 리뷰 `docs/review/KAN-53/review-pr5.md` |

만든 것: `scripts/check_deploy.py`(표준 라이브러리만, 읽기 GET 다섯 개, 종료 코드 0·1·2), `docs/deploy.md` "배포 확인 (KAN-53)" 절, `tests/unit/test_check_deploy.py`, `tests/allure_support.py` `JIRA_KEYS`의 `"AC23": "KAN-53"`(+ `test_allure_labels.py` 한 줄). `app/` 변경 0줄, 마이그레이션 없음.

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | spec 5.3에 꼴이 없는 실패 이유 다섯 개를 보수적으로 정함: [1] `status가 ok 아님`, [2] `HTML 아님`(Content-Type이 `text/html`이 아님), [3] `javascript 아님`·`본문 없음`, [5] 401인데 본문이 JSON이 아니면 `JSON 아님`. 모두 응답 값을 옮기지 않는 고정 문장 | 리드 ② (spec 질문, 보수적 해석) | spec 5.2 성공 조건에는 있으나 5.3 표에 실패 문장이 없음 |
| 2026-12-15 | 사용법 오류 중 5.1에 문장이 없는 둘을 고정 문장으로 정함: `--timeout` 범위 밖 `사용법 오류: --timeout은 1~60 사이 정수여야 해요.`, 그 밖 argparse 오류(모르는 옵션, 인자 둘 등) `사용법 오류: python3 scripts/check_deploy.py [URL] [--expect-mode practice\|real] [--timeout 10]`. argparse 기본 문장은 받은 값을 되풀이해(사용자 정보가 든 주소가 찍힐 수 있음) 쓰지 않음 | 리드 ② | spec 5.1 "문장에 받은 주소를 되풀이하지 않는다" |
| 2026-12-15 | 연결 실패는 `OSError`(URLError·TimeoutError·ConnectionError·ssl.SSLError를 모두 포함)와 `http.client.HTTPException`으로 받는다. 괄호 안 이름은 `URLError`가 감싼 원인 예외의 클래스 이름(예: `ConnectionRefusedError`, `TimeoutError`) | 리드 ② | spec 5.2 목록과 같은 범위, Python 3.9의 `socket.timeout`도 포함 |
| 2026-12-15 | `docs/deploy.md` "결과 읽기" 표에 spec 6장 일곱 줄 외에 3xx `다른 곳으로 보냄` 한 줄과 "두 번 돌려 같은지"(spec 15장 여러 파드), TLS 줄을 더함 | 리드 ① | spec 5.2 W-6, 15장 |
| 2026-12-15 | 크기: `app/` 0줄(예상 0). 그 밖은 `scripts/check_deploy.py` 301줄(예상 약 170, 문서 문자열·고정 문장 상수·검사별 판정 함수), 단위 테스트 460줄(예상 약 200, 매개변수 경우·읽기 시간 초과·문서 예시 대조 테스트 포함), 문서 +83줄(예상 약 70). D-9는 `app/`만 세므로 예외 아님 | 리드 ③ (참고) | spec 2장·17장 |
| 2026-12-15 | Python 3.9.25에서 스크립트를 가짜 서버와 닫힌 포트로 직접 돌려 동작을 확인함(자동 테스트는 CI의 3.12). `datetime.UTC` 대신 `timezone.utc`를 쓰고 ruff UP017을 그 줄만 끔 | 리드 ② | spec 13장 "Python 3.9에서 돌 것" |
| 2026-12-15 | 리뷰 R-1(경미): 잘못된 주소(`urlsplit` ValueError)는 종료 코드 2와 5.1 `http 또는 https` 문장, 요청 중 ValueError(IDNA 실패)는 `연결 오류 (UnicodeError)`로 끝까지 돈다. R-2(경미): 3.9 `socket.timeout`도 `연결 오류 (TimeoutError)`. 고침 `25c0424`, 테스트 3개 | 리뷰 지적(고침) | spec 1장·5.1·5.3·13장, W-5 |
| 2026-12-15 | 리뷰 R-3(경미): QA 보고서의 모델 이름 꼴 목록을 뺌 | 리뷰 지적(고침) | spec 14장 `AC23-6` |
| 2026-12-15 | 리뷰 제안 S-1(기록만): `--timeout`은 DNS 조회와 조금씩 오는 본문 전체 시간을 제한하지 않음. 후속 티켓 필요 없음 | 기록만 | spec 13장 |
| (사람 결과 대기) | 배포 확인·실제 모델 확인 결과 원문 줄을 여기에 붙인다(spec 6장 기록 규칙, `AC23-2`) | 사람 결과 → 리드 기록 | `docs/deploy.md` "기록" |

# KAN-53 QA 보고서: PR 5 (배포 확인 스크립트와 절차)

기준: spec `docs/specs/KAN-53/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md`)의 1장, 4장(읽는 계약), 5.1~5.5, 6장(절차·기록 규칙), 14장 `AC23-1`·`AC23-2` 행, 14.2(가짜 HTTP 서버), 15장, 17장 PR 표(PR 5 = `AC23-1`·`AC23-2`·`AC23-6` 스크립트·절차 부분). 기획서 S23 `AC23-1`·`AC23-2`. PR 6(`agent/dev-KAN-53-2`)의 QA와 겹치지 않게 이 파일에 따로 쓴다.

대상: PR #54, 브랜치 `agent/dev-KAN-53-1`, Dev 마지막 커밋 `761a87f`.

QA는 애플리케이션 코드(`app/**`), `scripts/check_deploy.py`, Dev 단위 테스트(`tests/unit/test_check_deploy.py`)를 읽지 않았다(변이 검사 대상 PR이 아님). 쓴 것: spec, 기획서 S23, PR 본문 "QA에 넘길 것", `docs/deploy.md`(검사 대상 문서), `tests/conftest.py`, `tests/ui/conftest.py`의 `live_server`(같은 방식으로 이 파일에 서버를 둠), CLAUDE.md "가짜 어댑터 사용법". 스크립트는 공개 명령줄(`python scripts/check_deploy.py …`, 종료 코드, 표준 출력·오류)로만 봤다.

## 1. 결론

**이 PR 범위의 AC 통과: `AC23-1`(로컬 서버·가짜 서버로 모두 확인), `AC23-2`(문서 절차·기록 규칙 확인, 실제 기록은 사람 확인 대기). 코드 결함 0, spec 질문 0, 하네스 요청 0.** 인수 테스트 `tests/acceptance/test_ac23_deploy_check.py` 11개 함수(매개변수 포함 14개), 키 없이 돈다. 배포 주소에는 닿지 않는다(spec 1장 "실행 위치", QA가 ALB에 닿을 수 없음).

`AC23-2`의 실제 기록(사람이 맥북에서 돌린 결과 → 리드가 계획서 기록 표에 "확인됨/확인 못 함")은 **사람 확인 대기**다. 다른 트랙을 막지 않는다(기획서 `AC23-2` 끝 문장).

## 2. AC별 결과

| AC | 테스트 (`tests/acceptance/test_ac23_deploy_check.py`) | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC23-1` 정상 | `test_ac23_1_local_server_all_pass` | 통과 | spec 14장 준비 그대로: uvicorn 스레드 서버(`root_path="/assistant"`, 파일 SQLite, `llm_provider="fake"`, 리마인더 간격 0). 종료 코드 0, 8줄, 1줄 `배포 확인 check-deploy/1 <UTC>Z`, 2줄 `주소: http://(호스트 생략)/assistant`, [1] `성공 200 llm_mode=practice`, [2] `성공 200 AI 고지 있음`, [3] `성공 200 static/app.js <n>B`, [4] `성공 200 /v1/todos (X-User-Id deploy-check)`, [5] `성공 401 UNAUTHORIZED`, 줄마다 `<n>ms`, 끝 줄 `결과: 모두 성공 5/5`, 표준 오류 비어 있음 |
| `AC23-1` 끝 `/` | `test_ac23_1_trailing_slash_is_same_address` | 통과 | spec 5.1 끝 문장: `…/assistant/`도 같은 주소, 모두 성공 |
| `AC23-1` 환경 변수 | `test_ac23_1_url_from_env_and_arg_wins` | 통과 | 인자 없이 `DEPLOY_CHECK_URL`만 → 0. 인자(열린 앱) + 환경 변수(닫힌 포트) → 0. 반대로 인자가 닫힌 포트면 1, `결과: 실패 있음 0/5`(인자를 썼다는 확인) |
| `AC23-1` 주소 없음 | `test_ac23_1_no_url_exit_2_without_request` | 통과 | 인자·환경 변수 없음, 공백뿐인 환경 변수 → 종료 코드 2, 표준 오류에 5.1 문장 `주소 오류: 주소가 없어요. 인자나 DEPLOY_CHECK_URL로 주세요.`, 검사 줄 없음 |
| `AC23-1` 실패 하나 | `test_ac23_1_one_failure_exit_1` | 통과 | 가짜 서버(14.2)에서 [3]만 404 `NOT_FOUND`. 종료 코드 1, `[3] 정적 파일: 실패 404 NOT_FOUND <n>ms`(5.3 예), 나머지 넷 성공, `결과: 실패 있음 4/5`, 실패 뒤에도 `/v1/todos`를 두 번 보냄(W-5 끝까지 돈다) |
| `AC23-1` 어느 검사든 | `test_ac23_1_any_single_check_failure_exit_1` [1]·[2]·[4]·[5] | 통과 | 한 검사만 503(본문 없음) → 그 줄 `실패 503 - <n>ms`(5.3 예), 나머지 성공, 종료 코드 1, `4/5`. [4]·[5]가 실패해도 1(W-1) |
| `AC23-1` 모드 값 | `test_ac23_1_expect_mode_mismatch` | 통과 | 가짜 서버 `practice` + `--expect-mode real` → 1, `[1] 상태 확인: 실패 200 llm_mode=practice (기대 real)`. 같은 서버 `--expect-mode practice` → 0 |
| `AC23-1` 비밀값 없음 | `test_ac23_1_output_has_no_host_or_secret` | 통과 | 로컬 서버, 자식 환경에 `ANTHROPIC_API_KEY`(`sk-test-secret-kan53`)·`DATABASE_URL`(비밀번호·내부 호스트 포함). 출력·오류에 `127.0.0.1`, 포트 숫자, 키 값, `secret`, DB 호스트 없음. `http://u:pw-kan53@127.0.0.1:1/` → 2, 표준 오류가 5.1 고정 문장, `pw-kan53`·`127.0.0.1` 없음, 검사 줄 없음 |
| `AC23-1` 응답 옮기지 않음 | `test_ac23_1_failure_lines_do_not_echo_response_or_location` | 통과 | [2] 302(`Location`이 다른 호스트) → `실패 302 다른 곳으로 보냄`(W-6, 따라가지 않음), [4] 500에 `error.code`가 `<script>…` → `실패 500 -`(5.3 `^[A-Z_]{1,40}$`). 출력에 목적지·본문·이상한 코드 없음, `결과: 실패 있음 3/5` |
| `AC23-2` 절차·기록 규칙 | `test_ac23_2_deploy_doc_has_procedure_and_record_rule` | 통과 | `docs/deploy.md` "배포 확인 (KAN-53)" 절의 `###` 소제목이 6장 순서 그대로 여섯 개(언제, 어디서, 명령, 붙여 넣을 것, 결과 읽기, 기록). `scripts/check_deploy.py`, `DEPLOY_CHECK_URL`, `--expect-mode real`, `확인됨`·`확인 못 함`, `pytest -m live`, `check_llm.py`, `<호스트>` 자리표시. "기록" 소제목에 리드, `확인 못 함 (결과 없음)`, `AC23-2` |
| `AC23-2` 출력 예 | `test_ac23_2_doc_example_output_matches_result_line_format` | 통과 | 문서의 정상 출력 예가 5.3 꼴 8줄(사람이 붙여 넣은 줄과 대조할 기준) |
| `AC23-2` 실제 기록 | (사람·리드) | **사람 확인 대기** | 사람 맥북에서 배포 확인·실제 모델 확인 → 리드가 계획서 기록 표에 "배포: 확인됨/확인 못 함", "실제 모델: 확인됨/확인 못 함". 스프린트 마무리까지 결과가 없으면 리드가 "확인 못 함 (결과 없음)" |
| `AC23-6` (스크립트·절차 부분) | 자동 테스트는 PR 6 `test_ac23_docs.py::test_ac23_6_no_secret_shapes`(spec 14장) | 수동 확인 통과 | 14.3 패턴을 `scripts/check_deploy.py`·`docs/deploy.md`에 `grep -E`로 돌려 맞는 줄 0, 127.0.0.1·0.0.0.0이 아닌 IPv4 0. 모델 이름 꼴 `grep -i` 0(이름 목록은 repo에 두지 않는다, spec 14장 `AC23-6`. Review R-3에서 목록을 뺌). PR 6 테스트가 merge 뒤 두 파일도 덮는다 |

## 3. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음. Dev가 "기록할 것"에 적은 5.3에 없는 실패 문장(`status가 ok 아님`, `HTML 아님` 등)과 5.1에 없는 사용법 오류 문장은 QA가 테스트하지 않았다(문서가 꼴을 정하지 않음). 모두 응답 값을 옮기지 않는 고정 문장이라 `AC23-1` "비밀값 없음"과 어긋나지 않는다. 리드 ② 결정으로 두면 된다.
- 하네스 요청: 없음. 메모: 이 세션은 HTTPS 프록시 환경 변수가 있어, 자식 프로세스 환경에서 `http_proxy`류를 빼고 돌렸다(CI에는 프록시가 없음). 스크립트가 표준 라이브러리 프록시 규칙을 따르는 것은 spec 5.2대로다.

## 4. 남은 위험

- 실제 배포(ALB IP 제한, https, 여러 파드, PostgreSQL)에 대한 실행은 사람 맥북 결과로만 확인된다(`AC23-2` 사람 확인 대기).
- Python 3.9 동작은 Dev가 직접 돌린 기록뿐이다(자동 테스트는 CI의 3.12). 사람 맥북의 `python3`이 3.9면 그때 확인된다.
- 첫 화면 고지 문구와 `static/app.js` 경로를 화면 PR(KAN-48 등)이 바꾸면 `test_ac23_1_local_server_all_pass`가 실패한다(spec 19.3 의도된 동작).

## 5. 운영 환경 점검 (spec 15장)

| 항목 | 확인 |
| --- | --- |
| 로그 수준 | 스크립트 출력: `test_ac23_1_output_has_no_host_or_secret`, `test_ac23_1_failure_lines_do_not_echo_response_or_location`. 운영 서버 요청 로그는 확인 못 함(클라우드 세션에 운영 접속 없음) |
| 비용이 드는 호출 | 확인 못 함(인수 테스트로는). 스크립트가 LLM을 부르지 않는 것은 Dev 단위 테스트 `test_sends_only_get_and_fixed_headers`(spec 14.1) 몫. 인수 테스트의 로컬 앱은 가짜 LLM이라 비용 없음 |
| 백그라운드 작업·DB 연결 | 해당 없음(읽기만, spec 15장) |
| DB 격리·경합 | 확인 못 함: 쓰기 없음이라 경합 없음, 운영 PostgreSQL 조회는 사람 맥북 결과 |
| 여러 파드 | 확인 못 함(운영 파드 수를 클라우드에서 볼 수 없음). 문서 "결과 읽기"에 "두 번 돌려 같은지" 줄이 있음(눈으로 확인) |
| 접근 로그의 질의 문자열 | `test_ac23_1_output_has_no_host_or_secret`의 사용자 정보 주소 거절 + 5.2 요청 표(질의 문자열 없는 주소만 받음, Dev `test_query_or_fragment_exit_2`) |
| 네트워크 앞단 | `test_ac23_1_failure_lines_do_not_echo_response_or_location`(3xx를 실패로, 목적지 안 찍음), `test_ac23_1_any_single_check_failure_exit_1`(5xx). ALB 403·IP 제한은 사람 실행 |
| TLS | 확인 못 함(로컬은 http, 사람 실행) |

## 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac23_deploy_check.py   # 14 passed
uv run pytest -q -m "not ui and not perf"                      # 1843 passed, 3 skipped, 408 deselected (Dev 1829 + QA 14)
uv run ruff check . && uv run ruff format --check .            # 통과
```

화면 테스트 없음(spec 14장, 화면 파일 변경 없음). CI `ui`는 기존 테스트 그대로 돈다.

## 7. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/54 |
| CI (QA 커밋 `8badcd7`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49548663089 (`test`, `ui`, `allure-report` success). 이 줄을 더한 보고서 커밋에서도 CI를 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC23` → KAN-53 링크(`tests/allure_support.py` `JIRA_KEYS`) |

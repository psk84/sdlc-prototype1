# KAN-53 리뷰: PR 5 배포 확인 스크립트와 절차 (PR #54, `agent/dev-KAN-53-1`, 중간 PR)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-53/spec.md`의 PR 5 부분(1장, 2장 PR 5 행, 4장, 5장, 6장, 10장, 12장, 13장, 14장 `AC23-1`·`AC23-2`·`AC23-6`(스크립트·절차), 14.1·14.2·14.4, 15장, 16장, 17장 PR 5, 18장 W-1~W-8, 19.1 SQ-1~SQ-5), G2 검토 `docs/specs/sprint6-g2-review.md`(G-3, G-18), 정책서 POL-1·16·17·19·20·40·46, `CLAUDE.md`, QA 보고서 `docs/qa/KAN-53/qa-report-pr5.md`. PR 6(설계·초안 문서, `AC23-3`~`AC23-5`)은 따로 리뷰한다.

대상: Dev 커밋 4개(`d3380e2`, `bbc463e`, `b78f2aa`, `761a87f`), QA 커밋 2개(`8badcd7`, `7b86779`), 리뷰 커밋(`25c0424` 코드·테스트, 이 보고서 커밋). base main(`80c5ea4`를 이미 포함, 충돌 없음). 리드가 직접 고친 커밋은 없다(I-44 해당 없음).

## 1. 결론

**merge 가능.** 스크립트는 spec 5장대로 GET 다섯 개만 보내고, 리다이렉트를 따라가지 않으며, 호스트·포트·응답 본문·헤더·예외 메시지를 찍지 않는다. 표준 라이브러리만 쓰고 Python 3.9.25에서 직접 돌려 같은 출력을 확인했다. 경미 3건(R-1 잘못된 주소에서 추적 출력과 종료 코드 1, R-2 Python 3.9에서 시간 초과 이름이 `timeout`, R-3 QA 보고서의 모델 이름 꼴 목록)은 이 PR에서 고쳤고 R-1·R-2에 테스트 3개를 더했다. 차단 0, 주요 0, 사람 결정 항목 없음. `app/` 변경 0줄. D-4 중간 PR 조건을 채운다(merge는 리드).

**Dev 해석으로 spec을 고친 수: 0.** (Dev가 "기록할 것"에 적은 5.3에 없는 실패 문장 다섯 개, 5.1에 없는 사용법 오류 문장 둘, 3.9 `timezone.utc`는 spec 문구 안의 보수적 해석이라 spec을 고치지 않았다. 리드 ② 기록으로 충분하다.)

## 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `scripts/check_deploy.py:256` (`normalize_url`), `:207` (`_run_one`) | spec 1장·5.1(사용법 오류는 종료 코드 2, 주소를 되풀이하지 않음), 18장 W-5(실패가 있어도 다섯 검사를 끝까지 돈다) | (가) `urlsplit`이 `ValueError`를 내는 주소(닫히지 않은 `[`, 예: `http://[::1`)는 잡지 않아 추적 출력과 종료 코드 1로 끝났다. (나) IDNA로 바꿀 수 없는 호스트(63자 넘는 이름표)는 첫 요청에서 `UnicodeError`(`ValueError` 계열)가 나 나머지 검사를 돌지 않고 추적 출력으로 끝났다. 두 경우 모두 추적 메시지에 호스트는 없었지만 사람이 "출력 전체"를 붙여 넣는 절차라 정해진 꼴이 아닌 줄이 남는다. 고치기 전 새 테스트 3개 실패 확인 | 고침 `25c0424`: `urlsplit`·`hostname`의 `ValueError`는 5.1 문장 `주소 오류: http 또는 https 주소여야 해요.`(종료 코드 2), 요청 중 `ValueError`는 `연결 오류 (UnicodeError)`처럼 클래스 이름만. 테스트 `tests/unit/test_check_deploy.py::test_malformed_url_exit_2_without_traceback`(2개), `::test_unencodable_host_is_connection_error` |
| R-2 | 경미 | `scripts/check_deploy.py:213` | spec 5.3 예 `연결 오류 (TimeoutError)`, 13장 "Python 3.9에서 돌 것" | Python 3.9의 `socket.timeout`은 `TimeoutError`가 아니어서(3.10부터 같은 것) 사람 맥북이 3.9면 `연결 오류 (timeout)`으로 찍혔다(3.9.25에서 재현). 판정은 같지만 줄 꼴이 판마다 달랐다 | 고침 `25c0424`: `socket.timeout`이면 `TimeoutError`로 찍는다. `test_read_timeout_is_connection_error`가 정확한 줄을 대조하게 바꿈(CI 3.12), 3.9.25에서 직접 실행해 같은 줄 확인 |
| R-3 | 경미 | `docs/qa/KAN-53/qa-report-pr5.md:31` | spec 14장 `AC23-6` 행 "모델 이름은 리뷰가 `rg -i`로(이름 목록을 repo에 두지 않기 위해, KAN-46 선례)", `CLAUDE.md` 모델 이름 규칙 | QA 보고서가 모델 이름 꼴 검색어 목록을 그대로 적었다 | 고침(이 보고서 커밋): 목록을 빼고 "모델 이름 꼴 `grep -i` 0"과 근거만 남김 |

제안(기록만, 문서 근거 없음):

- S-1: `--timeout`은 소켓 한 번의 기다림이라 DNS 조회(`getaddrinfo`)는 제한하지 않고, 바이트를 조금씩 보내는 서버는 한 요청이 `--timeout`보다 길어질 수 있다. 13장 "닿지 않는 주소는 `--timeout` × 5 + 1초 안"은 닫힌 포트·응답 없는 서버에서 맞음(테스트 둘). 운영 ALB에서는 문제될 일이 드물어 기록만 한다.

## 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1장 결정 요약 | 맞음 | 한 파일, `urllib.request`·`json`·`argparse`·`time` 등 표준 라이브러리만, `app/` import 없음(AST 테스트), 확인 항목 다섯, 인자 > 환경 변수, 종료 코드 0·1·2(R-1 뒤 잘못된 주소도 2) |
| 2장 바뀌는 파일 (PR 5 행) | 맞음 | `scripts/check_deploy.py`, `docs/deploy.md` 절, 단위·인수 테스트, `JIRA_KEYS` `"AC23": "KAN-53"` 한 줄(+ `test_allure_labels.py` 기대 한 줄), 상태 파일. PR 6 줄은 이 PR에 없음 |
| 3장 도메인 모델 | 해당 없음 (예시와 같음) | `CheckResult` 여섯 칸 그대로 |
| 4장 API 계약 (읽기만) | 맞음 | 다섯 요청의 기대값이 표와 같음. 응답 계약은 바꾸지 않음(`app/` 0줄) |
| 5.1 주소 검사 | 맞음 (R-1 뒤) | 세 문장 고정, 받은 값을 되풀이하지 않음, 끝 `/` 모두 뗌. argparse 오류도 고정 문장(`_Parser.error`). 검사 전 실패면 요청 0(테스트가 가짜 서버 요청 수 대조) |
| 5.2 검사 다섯 개 | 맞음 | 메서드 `GET`만(`Request(method="GET")`, 단위 테스트가 서버가 받은 메서드 대조), `User-Agent: check-deploy/1`, `Accept`는 [1]·[4]·[5] JSON, [2] HTML, [4]에만 `X-User-Id: deploy-check`, 쿠키·인증 헤더 없음(`build_opener`에 쿠키 처리기 없음). 본문 1MB까지(`read(MAX_BODY)`). 4xx·5xx는 `HTTPError`로 판정. 3xx는 `_NoRedirect.redirect_request`가 `None`을 돌려 `HTTPError`가 되고 실패(단위·인수 테스트가 따라간 요청이 없음을 대조). TLS 검증 끄는 옵션 없음, 프록시는 표준 라이브러리 규칙 |
| 5.3 결과 줄 | 맞음 (R-2 뒤) | 시각 UTC 초 단위 `Z`, `(호스트 생략)`, 응답에서 옮기는 값은 `llm_mode` 두 값과 `^[A-Z_]{1,40}$` `error.code`뿐, 3xx는 목적지 없이 `다른 곳으로 보냄`, 연결 오류는 클래스 이름만. 5.3에 꼴이 없는 실패 문장 다섯 개는 모두 응답 값을 옮기지 않는 고정 문장(Dev 기록, 리드 ②) |
| 5.4 명령줄 | 맞음 | `main(argv, out, err, environ)`, `run_checks(base, out, timeout, expect_mode)`. 테스트는 `importlib`로 경로에서 불러옴 |
| 5.5 비밀값 | 맞음 | 환경 변수는 `DEPLOY_CHECK_URL`만 읽음(테스트가 소스 대조), `.env` 안 읽음. 출력에 호스트·포트·본문·헤더·예외 메시지 없음(단위·인수 테스트, R-1 경로도 대조) |
| 6장 사람 절차와 기록 | 맞음 | 소제목 여섯 개가 6장 순서 그대로, `<호스트>` 자리표시만, `--expect-mode real` 권장, live·`check_llm.py` 명령, 붙여 넣을 것 네 항목, "실패하면" 표 일곱 줄 + 3xx 한 줄, 기록 규칙 표와 리드 기록 줄 꼴, 마무리까지 결과가 없을 때 규칙. 여러 파드 "두 번 돌려 같은지"(15장)와 TLS 줄 더함(리드 ①) |
| 7장 화면 | 해당 없음 | 화면 파일 변경 없음 |
| 8장 외부 의존성 포트 | 해당 없음 | 테스트 가짜는 `ThreadingHTTPServer`(14.2) |
| 9장 저장소·경합 | 해당 없음 | 쓰기 요청 없음, 마이그레이션 없음. `pg` 테스트 불필요(spec 19.3 KAN-55 행) |
| 10장 시계·환경 변수 | 맞음 | `datetime.now(timezone.utc)`, `time.monotonic()`. `DEPLOY_CHECK_URL`은 `.env.example`·`app/config.py`에 없음 |
| 12장 로그 | 맞음 | 스크립트는 로그를 쓰지 않고 표준 출력 한 곳. 서버 요청 로그는 기존 그대로 |
| 13장 비기능 | 맞음 | 표준 라이브러리만(`test_imports_standard_library_only`), Python 3.9: 실행 중 평가되는 주석 없음(`from __future__ import annotations`), 모듈 수준 `Callable[[Response], tuple[bool, str]]`는 3.9 PEP 585로 됨, `match`·3.10 API 없음. 3.9.25에서 정상·리다이렉트·시간 초과·잘못된 주소·IDNA 실패를 직접 돌려 확인. 닫힌 포트 `--timeout 1` 7초 안(테스트) |
| 14장 `AC23-1` | 맞음 | QA 인수 14개(로컬 uvicorn `/assistant`, 가짜 서버 실패 경우, 비밀값 없음)와 Dev 단위 47개(리뷰 3 포함). 모든 Then을 실제로 대조하고 건너뛰기·xfail 없음 |
| 14장 `AC23-2` | 맞음 (문서) / 사람 확인 대기 | 문서 구조·출력 예 테스트 둘. 실제 기록은 사람 맥북 → 리드(I-39) |
| 14장 `AC23-6` (스크립트·절차) | 맞음 | 14.3 패턴을 `scripts/check_deploy.py`·`docs/deploy.md`에 돌려 0줄, 127.0.0.1·0.0.0.0 밖 IPv4 0. 모델 이름 꼴 `rg -i` 0(두 파일과 이 PR의 테스트·상태 파일). QA 보고서의 꼴 목록은 R-3. 인수 테스트의 `sk-test-secret-kan53`은 spec 14장이 정한 가짜 값이고 14.3 대상 파일 밖 |
| 14.1 Dev 단위 테스트 | 맞음 | 표의 열두 줄이 모두 있고, 더해서 `expect_mode`·환경 변수·사용자 정보·인자 되풀이·HTML 아님·javascript 아님·401 다른 코드·읽기 시간 초과·본문 없음·문서 예 대조 |
| 14.2 가짜 HTTP 서버 | 맞음 | 단위·인수가 각자 파일에 둠(폴더끼리 import 없음) |
| 14.4 기존 테스트 영향 | 맞음 | `test_allure_labels.py`에 한 줄 더함, 기존 기대 그대로. PR 6(#53)의 같은 `JIRA_KEYS` 줄은 리드가 merge 때 푼다(이 PR에서 바꾸지 않음) |
| 16장 실행 명령 | 맞음 | 아래 6장 |
| 17장 PR 분할 (PR 5) | 맞음 | 커밋 ①②③ 경계 그대로, QA가 인수 테스트를 더함. 쌓이지 않음 |
| 18장 W-1~W-8 | 맞음 | W-1 [4]·[5] 실패도 종료 코드 1(인수 테스트), W-2 읽기만, W-3 종료 코드 2, W-4 호스트 없음, W-5 끝까지(R-1 뒤 IDNA 실패도), W-6 3xx 실패, W-7 `--expect-mode` 기본은 두 값 모두 성공, W-8 문서 기록 규칙. W-9는 PR 6 |
| 19.1 SQ-1~SQ-5 | 맞음 | 기본값 그대로(쓰기 없음, `(호스트 생략)`, 상태 확인에 태그 없음, 모드 강제 없음, `docs/deploy.md` 새 절). G2 검토 G-18 "리드 결정 필요(기본값 권장)"와 같음 |
| **크기** | **맞음 (400 안)** | 테스트를 뺀 `app/` 변경 **0줄**(`git diff --numstat origin/main...HEAD -- app/` 빈 출력). spec 17장 예상 0줄이라 배수는 계산하지 않음(0 ÷ 0, I-41 해당 없음). D-9 400 안. 참고(D-9에 세지 않음): `scripts/check_deploy.py` 309줄은 예상 약 170의 1.8배(문서 문자열, 고정 문장 상수, 검사별 판정 함수, 리뷰 +8), 단위 테스트 480줄은 예상 약 200의 2.4배, 문서 +83줄은 예상 약 70의 1.2배 |

### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 결과 | 확인 |
| --- | --- | --- |
| 로그 수준 | 맞음 / 운영 서버 로그는 확인 못 함 | 스크립트 출력은 테스트로. 운영 요청 로그는 클라우드에 접속이 없어 남은 위험(기존 로그 규칙 그대로라 새 위험 아님) |
| 비용이 드는 호출 | 맞음 | 요청은 `/health`, `/`, `/static/app.js`, `/v1/todos` GET뿐(`test_sends_only_get_and_fixed_headers`). LLM 경로 없음 |
| 백그라운드 작업·DB 연결 | 해당 없음 | 읽기만 |
| DB 격리·경합 | 해당 없음 / 사람 결과 | 쓰기 없음. 운영 PostgreSQL 조회는 사람 맥북 [4] |
| 여러 파드 | 확인 못 함 (문서 대응 있음) | `docs/deploy.md` "결과 읽기"에 "두 번 돌려 같은지" 줄 확인 |
| 접근 로그의 질의 문자열 | 맞음 | 질의 문자열 든 주소는 종료 코드 2(테스트), 스크립트 경로에 질의 문자열 없음 |
| 네트워크 앞단 | 맞음 / 사람 실행 | 3xx 실패·목적지 없음, 403·5xx는 상태와 `-`. ALB 실제 동작은 사람 실행 |
| TLS | 코드로 확인 / 사람 실행 | `ssl` 기본 컨텍스트 그대로(검증 끄는 코드·옵션 없음), `SSLError`는 `OSError`라 `연결 오류 (SSLError)` 꼴. 실제 https는 사람 실행 |

QA "운영 환경 점검" 칸의 "확인 못 함" 다섯 개 중 비용(코드·단위 테스트로 확인)과 TLS(코드로 검증 기본값 확인)는 위처럼 확인했고, 로그·여러 파드·DB·실제 ALB는 사람 맥북 결과로만 확인된다(남은 위험).

### 지시 초점 확인

- **GET만**: `_fetch`가 유일한 요청 경로이고 `Request(..., method="GET")`. 본문을 보내는 곳이 없다. 가짜 서버는 POST·HEAD도 받게 해 두고 받은 메서드가 모두 GET임을 대조한다.
- **리다이렉트 안 따라감**: 기본 `HTTPRedirectHandler`를 `_NoRedirect`로 바꿔 `redirect_request`가 `None` → `HTTPDefaultErrorHandler`가 `HTTPError`로 올린다. 302·`Location` 다른 호스트에서 서버가 받은 요청이 5개뿐이고 출력에 목적지가 없다(단위·인수). 3.9에서도 같은 줄.
- **되풀이 없음**: 사용법 오류는 상수 문장만(argparse `error`를 덮음, `UsageError` 메시지 고정, R-1의 `ValueError`도 `from None`으로 버림). 결과 줄의 이유는 고정 문장이거나 두 값 중 하나인 `llm_mode`, 정규식에 맞는 `error.code`, 바이트 수뿐. 2줄은 scheme과 경로만. 비밀번호가 든 주소, 질의 문자열 토큰, 응답 본문 표식, 다른 호스트 `Location`이 출력에 없음을 테스트가 대조.
- **시간 제한**: 요청마다 `timeout`을 `urlopen`에 넘김. 연결 거부, 응답 없는 서버(읽기 시간 초과), 느린 응답(3.9 직접 실행 1003ms에서 끊김) 모두 그 줄만 실패하고 다음 검사로 간다. 범위 1~60 정수, 벗어나면 2. 남은 것은 S-1(DNS·느린 본문).
- **Python 3.9**: 위 13장 행. R-2를 고쳐 줄 꼴도 같다.
- **표준 라이브러리만**: AST 테스트 + 눈으로 확인(`argparse`, `http.client`, `json`, `os`, `re`, `socket`(리뷰), `sys`, `time`, `urllib`, `collections.abc`, `dataclasses`, `datetime`, `typing`, `__future__`).

### 정책서 확인

POL-1(사용자 ID 헤더: [4]는 `deploy-check`, [5]는 헤더 없이 401 `UNAUTHORIZED`를 확인), POL-16(조회만이라 하루 한도에 세지 않음), POL-17(스크립트는 로그를 쓰지 않고 서버 로그 규칙 그대로), POL-19(비밀값을 받지도 읽지도 않음), POL-20(모델 이름 없음, R-3), POL-40(첫 화면 AI 고지 문구 확인), POL-46(상태 확인 `llm_mode`) 맞음. POL-21(공개 인터넷 금지)은 문서 "어디서"(ALB IP 제한)와 맞다.

### 체크리스트 6장

화면 변경 없음(I-16·I-21 해당 없음). uuid `id` 정렬 없음(I-31, 스크립트·테스트 도우미에 정렬 없음). 측정 테스트 변경 없음(I-22). 쌓인 PR 아님(base main). 커밋의 Jira 키는 모두 KAN-53(브랜치·spec과 같음). main 워크플로 최근 결과(I-27): `80c5ea4`의 CI·deploy 성공, 그 앞 `f498f33`의 CI 실패는 다음 커밋에서 성공으로 바뀜. `image-build`는 최근 세 실행 성공. 사람 할 일로 올릴 실패 없음.

## 4. 흔들린 테스트 (I-42)

없음. 이 세션은 HTTPS 프록시 환경 변수가 있지만 테스트는 `http://127.0.0.1`만 써서 영향이 없었다(QA 메모와 같음).

## 5. QA spec 질문 처리

QA spec 질문 0개. QA가 "리드 ② 결정으로 두면 된다"고 적은 5.3·5.1 밖 고정 문장은 1장 결론대로 spec을 고치지 않고 리드 ② 기록(상태 파일 "기록할 것")으로 둔다. 하네스 요청 없음.

## 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/unit/test_check_deploy.py            # 47 passed (Dev 44 + 리뷰 3)
uv run pytest -q -m "not ui and not perf"                    # 1846 passed, 3 skipped, 408 deselected (QA 1843 + 리뷰 3)
uv run ruff check . && uv run ruff format --check .          # 통과
python3.9 -I scripts/check_deploy.py …                       # 3.9.25: 정상 5/5, 302 실패, 읽기 시간 초과 (TimeoutError), 잘못된 주소 2, IDNA 실패 다섯 줄 연결 오류
```

리뷰 테스트 3개는 고치기 전 코드에서 실패함을 확인했다(`git stash`로 스크립트만 되돌려 3 failed).

## 7. 남은 위험과 사람이 merge 전에 확인할 것

- 실제 배포(ALB IP 제한, https, 여러 파드, PostgreSQL)는 사람 맥북 결과로만 확인된다(`AC23-2` 사람 확인 대기, 리드 기록). merge를 막지 않는다(spec 6장 "다른 트랙의 merge·Gate는 이 결과를 기다리지 않는다").
- 맥북에 `HTTPS_PROXY` 같은 프록시 환경 변수가 있으면 요청이 프록시로 간다(spec 5.2 그대로). 그때 실패하면 `연결 오류 (OSError)`나 프록시가 준 상태로 보인다.
- PR 6(#53)이 같은 `"AC23": "KAN-53"` 줄을 더한다. 리드가 merge 때 한 줄로 푼다.
- 첫 화면 고지 문구나 `static/app.js` 경로를 화면 PR이 바꾸면 인수 테스트가 잡는다(spec 19.3, 의도된 동작).

## 8. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/54 |
| CI (QA 커밋 `7b86779`, 리뷰 전 head) | `test`, `ui`, `allure-report` 성공 |
| CI (리뷰 커밋 `55a0b8e`, `25c0424` 포함) | https://github.com/psk84/sdlc-prototype1/actions/runs/49555305469 (`test`, `ui`, `allure-report` 성공). 이 줄을 더한 커밋의 CI도 다시 확인 |
| Allure | 위 실행의 artifact `allure-report`, `AC23` → KAN-53 |

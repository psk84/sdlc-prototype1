작성: Spec Agent · 2026-12-15 · 작업: KAN-53 S23 쓸 수 있는 상태 준비(F19, 스프린트 6 "쓸 수 있는 상태" 트랙, 계획 PR 5·PR 6) · 입력: docs/planning/01-policy.md (POL-1·16·17·19·20·21·38·40·41·46·48, 5-5장 POL-55~65, 5-6장 POL-66·67), docs/planning/01-requirements.md (F19, S23 `AC23-1`부터 `AC23-6`까지, Q-19·Q-33·Q-41·Q-42, R2·R12·R14), docs/planning/04-ai-calling.md (5장 비용), docs/sprints/sprint6-plan.md (PR 5·PR 6, G1 (d) 사람 할 일, 기록 표 규칙), docs/deploy.md, .github/workflows/deploy.yml·image-build.yml, docs/HANDOFF.md 4-1

이 문서는 "쓸 수 있는 상태" 트랙의 기술 spec이다. 이 트랙은 **앱 코드(`app/`)를 바꾸지 않는다.** 만드는 것은 배포 확인 스크립트 하나(`scripts/`), 사람이 맥북에서 돌리는 절차와 기록 규칙, 설계·초안 문서 넷(로그인 R2, 사용량 원장 R12, 개인정보 처리방침 초안, 이용약관 초안)과 그 테스트다. 기존 spec(KAN-4부터 KAN-48까지)의 API·저장소·화면은 그대로이고, 이 spec은 그것을 **읽기만** 한다.

모델 이름은 이 문서 어디에도 쓰지 않는다(POL-20). 법률 문서 초안은 법률 자문이 아니다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 결정 (2026-12-15 20:40 KST, 사람 "추천대로") | Q-41 초안은 repo 문서로만, 게시 안 함 → 11.3·11.4, 2장(이미지에 들어가지 않음). Q-42 로그인은 후보 비교·추천만, 구현은 다음 스프린트 → 11.1. G2 위임 켜짐 → 19.2에 제품 결정을 따로 모음 |
| 기획서 F19, S23 `AC23-1`~`AC23-6` | 5장(스크립트), 6장(사람 절차·기록), 11장(문서), 14장(테스트) |
| 정책서 POL-1·21 사용자 ID 헤더, 공개 인터넷 금지 | 11.1 옮기는 순서·여는 조건 |
| 정책서 POL-16·48 하루 한도, 답변별 사용량 | 11.2 |
| 정책서 POL-38·62·66·67 등 보관 기간 | 11.3 대조 표 |
| 정책서 POL-17·19·20 로그·비밀값·모델 이름 | 5.5, 13장, `AC23-6` |
| 정책서 POL-40·46 AI 고지, 상태 확인의 모드 값 | 5.2 검사 [1]·[2] |
| 계획서 PR 표 (PR 5 `scripts/` 0줄, PR 6 문서 0줄), G1 (d) "배포 확인은 사람 맥북" | 17장, 6장 |
| 배포 문서·워크플로 | `ROOT_PATH=/assistant`, 서비스 주소 `http(s)://<호스트>/assistant/`, 공용 ALB 경로 나눔, IP 제한, `image-build.yml`의 기동 확인(`/health`, 첫 화면의 `static/app.js`) → 5.2 |
| 기존 코드 | `routers.py`(`GET /health` → `{"status","llm_mode"}`, `GET /v1/todos`), `deps.py`(`X-User-Id`, 401 `UNAUTHORIZED`), `web/mount.py`(`/`, `/static`, `ROOT_PATH` 308, `HEAD /` 405), `static/index.html`(`data-testid="ai-notice"` "답변은 AI가 만들어요", `static/app.js`), `orm.py`(`user_id` 칼럼을 가진 테이블 6개, `messages.usage_*` 4칸), `harness/loop.py`(한 턴의 성공 호출 사용량 합), `chat_service.py`(하루 한도는 사용자 메시지 개수), `scripts/check_llm.py`와 `tests/unit/test_check_llm.py`(스크립트 테스트 모양), `tests/ui/conftest.py` `live_server`(uvicorn 스레드), `tests/allure_support.py` `JIRA_KEYS` |
| 직접 확인 (2026-12-15, 로컬 `ROOT_PATH=/assistant`) | `GET /health`와 `GET /assistant/health` 둘 다 200 `{"status":"ok","llm_mode":"practice"}`. `GET /assistant` 308, `GET /assistant/` 200 HTML에 고지 문구 2번, `GET /assistant/static/app.js` 200 `text/javascript`, `GET /assistant/v1/todos` 헤더 없으면 401 `UNAUTHORIZED`, `X-User-Id: deploy-check`면 200 `{"items":[]}`. `HEAD /assistant/`는 405라 스크립트는 GET만 쓴다 |
| 마지막 번호 확인 (I-37) | 마이그레이션 마지막은 `0007_todo_reminder`. 이 spec은 **마이그레이션을 만들지 않는다**. 새 POL·AC·에러 코드도 없다 |
| 정해야 했는데 입력에 없던 것 | 18장 W-1~W-9, 19장 SQ-1~SQ-7, 기획 변경 제안 P-1·P-2 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 배포 확인 도구 | `scripts/check_deploy.py` 한 파일, **Python 표준 라이브러리만**(`urllib.request`, `json`, `argparse`, `time`). `app/`을 import하지 않는다 | 배포된 앱을 HTTP로만 본다. 새 라이브러리 없음. 맥북에서 `uv run python …`이나 `python3`(3.9 이상)로 바로 돈다 |
| 확인 항목 | [1] 상태 확인(200, 모드 값) [2] 첫 화면(200, AI 고지 문구) [3] 정적 파일(200) [4] API 읽기 한 번(`GET /v1/todos`, 시험 사용자 `deploy-check`) [5] 사용자 ID 없는 요청이 401 `UNAUTHORIZED` | [1]~[3]은 `AC23-1`. [4]·[5]는 리드 요청(최소 API 왕복)으로 더함(W-1). [4]는 쓰기 없이 DB와 마지막 마이그레이션(`todos` 칼럼, 0007)까지 닿는다 |
| 주소 받기 | 첫 위치 인자, 없으면 환경 변수 `DEPLOY_CHECK_URL`. 둘 다 없으면 종료 코드 2 | `AC23-1` "인자나 환경 변수로만". 코드·문서에 호스트를 적지 않는다 |
| 결과 줄 | 줄마다 번호·이름·성공/실패·HTTP 상태·짧은 이유·소요 ms. **호스트, 포트, 응답 본문, 헤더를 찍지 않는다** | `AC23-1` 비밀값 없음, 사람이 줄을 채팅과 repo 기록에 붙여 넣는다(5.5) |
| 종료 코드 | 0 모두 성공, 1 하나라도 실패(검사는 실패해도 끝까지 다 돈다), 2 사용법 오류 | `AC23-1`. 2는 argparse 관례(W-3) |
| 실행 위치 | 자동 테스트는 로컬 서버(로컬·CI). 배포 주소 실행은 사람이 맥북에서 | 클라우드 세션에는 AWS 접속이 없고 ALB가 IP 제한(계획서 알려진 문제) |
| 절차 문서 | `docs/deploy.md`에 "배포 확인 (KAN-53)" 절을 더한다 | 배포 문서가 이미 이곳(SQ-5) |
| 기록 | 사람이 붙여 넣은 결과 줄을 **리드가** 계획서 기록 표에 "배포: 확인됨/확인 못 함", "실제 모델: 확인됨/확인 못 함"으로 옮긴다. 결과가 없으면 마무리 단계에서 "확인 못 함(결과 없음)" | `AC23-2`, I-39(기록 표는 리드만) |
| 설계·초안 문서 | `docs/design/login-r2.md`, `docs/design/usage-ledger-r12.md`, `docs/legal/privacy-policy-draft.md`, `docs/legal/terms-draft.md` | `AC23-3`·`AC23-5`·`AC23-4`. `docs/`는 이미지에 들어가지 않아(Dockerfile은 `app/`만 복사) 게시되지 않는다(Q-41) |
| 앱 코드 | **0줄.** 마이그레이션·환경 변수(앱)·에러 코드·화면 변경 없음 | F19 "로그인·원장 구현은 하지 않는다", 계획서 PR 5·6 어림 0 |
| 테스트 | 단위(Dev)·인수(QA) pytest. 스크립트는 로컬 uvicorn 서버(`ROOT_PATH=/assistant`)와 표준 라이브러리 가짜 HTTP 서버로, 문서는 필수 절·문구 검사로, `AC23-6`은 비밀값 모양 검사 + 리뷰의 모델 이름 `rg` | 키 없이 돈다(비기능 "테스트") |

## 2. 바뀌는 파일

| 파일 | PR | 바뀜 | 어림 줄 |
| --- | --- | --- | --- |
| `scripts/check_deploy.py` | 5 | 새 파일 | 약 170 |
| `docs/deploy.md` | 5 | "배포 확인 (KAN-53)" 절 추가(6장) | 약 +70 |
| `tests/unit/test_check_deploy.py` | 5 | 새 파일(Dev) | 약 200 |
| `tests/acceptance/test_ac23_deploy_check.py` | 5 | 새 파일(QA, `AC23-1`·`AC23-2`) | 약 120 |
| `tests/allure_support.py` | 5 | `JIRA_KEYS`에 `"AC23": "KAN-53"` 한 줄(I-25, DS-7). 없으면 규칙 ②가 KAN-23(하네스)로 잘못 잇는다 | +1 |
| `docs/design/login-r2.md` | 6 | 새 문서(11.1) | 약 200 |
| `docs/design/usage-ledger-r12.md` | 6 | 새 문서(11.2) | 약 180 |
| `docs/legal/privacy-policy-draft.md` | 6 | 새 문서(11.3) | 약 170 |
| `docs/legal/terms-draft.md` | 6 | 새 문서(11.4) | 약 130 |
| `tests/acceptance/test_ac23_docs.py` | 6 | 새 파일(QA, `AC23-3`~`AC23-6`) | 약 150 |
| `docs/status/agent-dev-KAN-53-1.md`, `-2.md` | 5, 6 | PR 상태 파일(I-38) | — |

`app/` 아래 파일은 하나도 바뀌지 않는다. 바뀌면 리뷰가 막는다(14장 `AC23-3`·`AC23-5` "앱 코드 변경 없음").

## 3. 도메인 모델

해당 없음. 앱 도메인을 바꾸지 않는다. 스크립트 안의 결과 한 줄은 아래 값으로 만든다(예시).

```python
@dataclass(frozen=True)
class CheckResult:          # 예시. Dev가 이름을 바꿔도 spec을 고치지 않는다
    number: int             # 1~5
    name: str               # "상태 확인", "첫 화면", "정적 파일", "API 읽기", "사용자 ID 없음"
    ok: bool
    status: int | None      # HTTP 상태, 연결 실패면 None
    detail: str             # 5.3의 정해진 꼴만
    elapsed_ms: int
```

## 4. API 계약

새 API 없음. 스크립트가 읽는 기존 계약(바꾸지 않음):

| 요청 | 기대 | 근거 |
| --- | --- | --- |
| `GET {base}/health` (헤더 없음) | 200, JSON `{"status": "ok", "llm_mode": "practice" \| "real"}` | KAN-46 spec 4.8, POL-46 |
| `GET {base}/` | 200, `text/html`, 본문에 "답변은 AI가 만들어요"와 `static/app.js` | POL-40, KAN-10 spec 4장, `image-build.yml` |
| `GET {base}/static/app.js` | 200, `Content-Type`에 `javascript`, 본문 1바이트 이상 | KAN-48 5a |
| `GET {base}/v1/todos` + `X-User-Id: deploy-check` | 200, JSON 객체에 `items` 배열 | POL-1·15, KAN-4 spec |
| `GET {base}/v1/todos` (헤더 없음) | 401, JSON `{"error": {"code": "UNAUTHORIZED", …}}` | POL-1, 8장 |

`{base}`는 사람이 준 주소에서 끝 `/`를 뗀 값이다(예: `https://<호스트>/assistant`). `ROOT_PATH` 없는 앱이면 `http://127.0.0.1:8000`처럼 경로 없이 준다.

## 5. 핵심 흐름: 배포 확인 스크립트

### 5.1 주소 검사 (실패하면 종료 코드 2, 검사는 하나도 하지 않음)

| 순서 | 규칙 | 문장 (고정) |
| --- | --- | --- |
| 1 | 인자 > `DEPLOY_CHECK_URL` 순서로 고른다. 앞뒤 공백을 뗀다. 둘 다 없거나 빈 문자열 | `주소 오류: 주소가 없어요. 인자나 DEPLOY_CHECK_URL로 주세요.` |
| 2 | `urllib.parse.urlsplit` 결과의 scheme이 `http`·`https`가 아니거나 호스트가 비었음 | `주소 오류: http 또는 https 주소여야 해요.` |
| 3 | 사용자 정보(`@`가 netloc에 있음), 질의 문자열(`?`), 조각(`#`)이 있음 | `주소 오류: 주소에 사용자 정보, 질의 문자열, 조각은 넣지 마세요.` |

문장에 받은 주소를 되풀이하지 않는다(사용자 정보에 비밀번호가 있을 수 있다). 경로 끝의 `/`는 모두 뗀다(`…/assistant/` = `…/assistant`).

### 5.2 검사 다섯 개 (항상 순서대로 모두 돈다)

| 번호 | 이름 | 요청 | 성공 조건 |
| --- | --- | --- | --- |
| 1 | 상태 확인 | `GET {base}/health` | 200, JSON, `status == "ok"`, `llm_mode`가 `practice`·`real` 중 하나. `--expect-mode`를 주면 그 값과 같음 |
| 2 | 첫 화면 | `GET {base}/` | 200, `Content-Type`이 `text/html`로 시작, 본문(UTF-8)에 `답변은 AI가 만들어요`와 `static/app.js`가 모두 있음 |
| 3 | 정적 파일 | `GET {base}/static/app.js` | 200, `Content-Type`에 `javascript`, 본문 1바이트 이상 |
| 4 | API 읽기 | `GET {base}/v1/todos`, 헤더 `X-User-Id: deploy-check` | 200, JSON 객체, `items`가 배열 |
| 5 | 사용자 ID 없음 | `GET {base}/v1/todos`, 사용자 헤더 없음 | 401, JSON `error.code == "UNAUTHORIZED"` |

- 모든 요청: 메서드 GET만, 헤더 `User-Agent: check-deploy/1`, `Accept`는 [1]·[4]·[5] `application/json`, [2] `text/html`. 쿠키·인증 헤더를 보내지 않는다. 시험 사용자 ID는 고정 `deploy-check`(POL-1 형식, 쓰기 없음, 하루 한도에 세지 않는 조회, POL-16).
- 시간 제한: 요청마다 `--timeout` 초(기본 10, 1~60 정수, 벗어나면 종료 코드 2). 본문은 1MB까지만 읽는다.
- 4xx·5xx는 `urllib.error.HTTPError`를 받아 상태와 본문으로 판정한다. 연결 실패(`URLError`, `TimeoutError`, `ConnectionError`, `ssl.SSLError`, `http.client.HTTPException`)는 상태 없이 실패.
- 리다이렉트는 따라가지 않는다(3xx는 실패). `{base}/`를 직접 부르므로 308이 필요 없다. 다른 곳으로 보내는 ALB·로그인 페이지를 성공으로 잘못 보지 않기 위해서다.
- TLS는 기본 검증 그대로(검증 끄는 옵션 없음). 프록시는 표준 라이브러리가 환경 변수를 따른다.

### 5.3 결과 줄 (고정 꼴, 테스트가 대조)

```
배포 확인 check-deploy/1 2026-12-16T01:23:45Z
주소: https://(호스트 생략)/assistant
[1] 상태 확인: 성공 200 llm_mode=real 35ms
[2] 첫 화면: 성공 200 AI 고지 있음 38ms
[3] 정적 파일: 성공 200 static/app.js 10909B 20ms
[4] API 읽기: 성공 200 /v1/todos (X-User-Id deploy-check) 41ms
[5] 사용자 ID 없음: 성공 401 UNAUTHORIZED 12ms
결과: 모두 성공 5/5
```

- 1줄: 도구 이름과 판 번호, 실행 시각(UTC, 초 단위, `Z`). 2줄: scheme, `(호스트 생략)`, 경로(경로가 없으면 `/`). 호스트·포트는 어디에도 찍지 않는다(SQ-2).
- 검사 줄: `[n] 이름: 성공|실패 <상태 또는 연결 오류> <이유> <ms>ms`. 실패 이유는 아래 꼴만 쓴다. 응답에서 옮기는 값은 `llm_mode`(두 값 중 하나일 때만, 아니면 `알 수 없음`)와 `error.code`(`^[A-Z_]{1,40}$`에 맞을 때만, 아니면 `-`)뿐이다.

| 경우 | 꼴 (예) |
| --- | --- |
| 연결 실패 | `[1] 상태 확인: 실패 연결 오류 (TimeoutError) 10003ms` (괄호 안은 예외 클래스 이름만, 메시지 없음) |
| 상태가 다름 | `[3] 정적 파일: 실패 404 NOT_FOUND 15ms`, `[1] 상태 확인: 실패 503 - 20ms`, `[5] 사용자 ID 없음: 실패 200 401이 아님 9ms` |
| 본문이 다름 | `[1] 상태 확인: 실패 200 llm_mode=알 수 없음 8ms`, `[1] 상태 확인: 실패 200 llm_mode=practice (기대 real) 8ms`, `[2] 첫 화면: 실패 200 AI 고지 없음 30ms`, `[2] 첫 화면: 실패 200 static/app.js 없음 30ms`, `[4] API 읽기: 실패 200 items 없음 30ms`, `[n] …: 실패 200 JSON 아님 5ms` |
| 3xx | `[2] 첫 화면: 실패 302 다른 곳으로 보냄 12ms` (어디로 보내는지 찍지 않음) |

- 끝 줄: `결과: 모두 성공 5/5` 또는 `결과: 실패 있음 3/5`(앞 숫자는 성공 수).
- 출력은 표준 출력 하나. 사용법 오류(종료 코드 2)는 표준 오류에 5.1 문장 한 줄.

### 5.4 명령줄 (예시)

```
python3 scripts/check_deploy.py [URL] [--expect-mode practice|real] [--timeout 10]
uv run python scripts/check_deploy.py https://<호스트>/assistant --expect-mode real; echo "exit=$?"
DEPLOY_CHECK_URL=https://<호스트>/assistant python3 scripts/check_deploy.py
```

함수 모양(예시): `main(argv: list[str] | None = None, out=sys.stdout, err=sys.stderr, environ=os.environ) -> int`, `run_checks(base: str, out, timeout: float, expect_mode: str | None) -> int`. 테스트는 `importlib`로 경로에서 불러온다(`test_check_llm.py`와 같은 방식, 스크립트는 패키지가 아님).

### 5.5 비밀값과 개인정보 (`AC23-1`·`AC23-6`)

- 스크립트는 비밀값을 받지도 읽지도 않는다. 환경 변수는 `DEPLOY_CHECK_URL`만 읽는다. `.env`를 읽지 않는다.
- 결과 줄에는 호스트·포트·IP·응답 본문·응답 헤더·예외 메시지를 넣지 않는다(5.3). 사람이 줄을 채팅·repo에 붙여 넣어도 ALB 주소와 허용 IP가 남지 않는다.
- 배포된 서버의 요청 로그에는 `user_id=deploy-check`와 경로만 남는다(POL-17, 기존 요청 로그 그대로).

## 6. 사람 절차와 기록 (`docs/deploy.md` "배포 확인 (KAN-53)" 절, `AC23-1`·`AC23-2`)

PR 5가 `docs/deploy.md`에 더하는 절의 필수 내용(소제목 이름은 그대로 쓴다. 14장 테스트가 찾는다):

| 소제목 | 내용 |
| --- | --- |
| `### 언제` | gitops 이미지 태그 PR을 사람이 merge하고 ArgoCD가 sync한 뒤. 이번 스프린트는 PR 5 merge 뒤 한 번, 스프린트 마무리(계획서 순서 5) 전에 한 번 더 해도 된다 |
| `### 어디서` | 사람 맥북, ALB가 허용한 IP(집·사무실 망)에서. 클라우드 세션에는 AWS 접속이 없고 ALB가 IP 제한이라 agent는 돌릴 수 없다 |
| `### 명령` | 5.4의 두 줄(`--expect-mode real` 권장, 배포가 연습 모드여야 하면 `practice`), 끝에 `echo "exit=$?"`. 주소는 `<호스트>` 자리표시로만 적는다(실제 호스트를 문서에 쓰지 않음). 같은 자리에서 실제 모델 확인(HANDOFF 4-1): `uv run pytest -m live -rs`, `uv run python scripts/check_llm.py --quiet` |
| `### 붙여 넣을 것` | ① 배포 확인 출력 전체(8줄)와 `exit=` 줄 ② live 테스트 마지막 요약 줄(예: `3 passed`) ③ `check_llm.py --quiet`의 `결과:`·`캐시:` 줄 ④ (선택) gitops `values.yaml`의 이미지 태그 12자리. 키·`.env` 내용·호스트는 붙여 넣지 않는다 |
| `### 결과 읽기` | 아래 "실패하면" 표 |
| `### 기록` | 아래 기록 규칙. 기록은 리드가 한다(I-39) |

실패하면(문서에 표로):

| 줄 | 흔한 원인 | 할 일 |
| --- | --- | --- |
| 모든 줄 연결 오류 | 허용되지 않은 IP, VPN, 주소 오타 | 허용 망에서 다시. ALB 허용 목록은 infra-aws/gitops |
| 모든 줄 403 | ALB IP 제한 규칙 | 위와 같음 |
| 모든 줄 404 | 경로 접두사(`/assistant`)를 빠뜨림, ingress 경로 | 주소 끝에 `/assistant` |
| [1] `llm_mode=practice (기대 real)` | 배포 비밀값(`LLM_PROVIDER` 등) 미설정 | Secrets Manager 값 확인(값을 붙여 넣지 않기) |
| [2] AI 고지 없음 | 스프린트 4 이전 이미지가 떠 있음 | gitops 태그·ArgoCD sync 확인 |
| [4] 500 | DB 연결, 마이그레이션 | 파드 로그 확인 |
| [5] 401이 아님 | 사용자 헤더 검사가 빠진 배포(심각) | 배포를 되돌리고 리드에게 알림 |

기록 규칙(`AC23-2`):

| 항목 | 확인됨 | 확인 못 함 |
| --- | --- | --- |
| 배포 | 배포 확인 `exit=0`, 결과 `모두 성공 5/5` | 결과 없음, 실패 줄 있음, 출력이 5.3 꼴이 아님. 이유를 괄호로: `(결과 없음)`, `(실패: [4] 500)`, `(연결 오류)` |
| 실제 모델 | live `3 passed`이고 `check_llm.py` `결과: 모두 성공` | 결과 없음, 건너뜀(키 없음), 실패. 캐시 안 맞음은 확인됨에 메모로 |

- 리드는 사람 결과가 오면 계획서 기록 표에 한 줄: `| 시각 | 배포: 확인됨 (check-deploy 5/5, llm_mode=real, 태그 …) · 실제 모델: 확인됨 (live 3 passed, check_llm 모두 성공, 캐시 적중) | 사람 결과 | 사람이 붙여 넣은 결과 줄(채팅 시각) | AC23-2 |`. 원문 줄은 `docs/status/agent-dev-KAN-53-1.md` "기록할 것"에 그대로 붙인다(호스트가 없으므로 붙여도 된다).
- 스프린트 마무리(계획서 순서 6)까지 결과가 없으면 리드가 `배포: 확인 못 함 (결과 없음) · 실제 모델: 확인 못 함 (결과 없음)`으로 적고 다음 스프린트 사람 할 일로 넘긴다. 다른 트랙의 merge·Gate는 이 결과를 기다리지 않는다.
- "확인 못 함"이면 후속 티켓을 만들지는 리드가 정한다(실패 줄이 있을 때만 권장).

## 7. 화면

해당 없음. 화면 파일(`app/adapters/inbound/web/static/`)을 건드리지 않는다(D-10과 겹치지 않음). 처리방침·약관 초안은 화면·이용 안내(`messages.js` 이용 안내)에 연결하지 않는다(`AC23-4`, Q-41).

## 8. 외부 의존성 포트

해당 없음. 스크립트는 헥사고날 밖의 운영 도구라 포트를 쓰지 않는다. 테스트의 "가짜"는 표준 라이브러리 `http.server.ThreadingHTTPServer`로 만든 정해진 응답 서버(14.2)다. 실제 배포에 닿는 테스트는 없다.

## 9. 저장소

해당 없음. 테이블·인덱스·마이그레이션 변경 없음. 같은 행을 두 요청이 고치는 경합(I-43)도 없다: 스크립트는 읽기 요청만 보낸다.

| 경합 꼴 | 기대 동작 | PostgreSQL에서 확인 |
| --- | --- | --- |
| (없음) 스크립트 [4]·[5]는 조회만 하고 행을 만들거나 바꾸지 않는다 | — | 해당 없음(쓰기 없음). 사람의 배포 확인 [4]가 운영 PostgreSQL에서 조회가 되는지를 본다 |

## 10. 시계·시간대와 환경 변수

- 시계: 스크립트 첫 줄의 실행 시각만 UTC(`datetime.now(timezone.utc)`, 초 단위). 하루 경계 계산 없음. 테스트는 시각 줄을 정규식 `^배포 확인 check-deploy/1 \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`로만 본다. 소요 ms는 `time.monotonic()`.
- 환경 변수:

| 이름 | 누가 읽나 | 기본값 | 필수 | 메모 |
| --- | --- | --- | --- | --- |
| `DEPLOY_CHECK_URL` | `scripts/check_deploy.py`만 | 없음 | 인자가 없을 때 | 앱 설정(`app/config.py`)이 아니므로 `.env.example`에 넣지 않는다. `docs/deploy.md` 절에만 적는다 |

앱 환경 변수는 바뀌지 않는다.

## 11. 설계·초안 문서 (PR 6, `AC23-3`~`AC23-6`)

공통 규칙(네 문서 모두):

- 맨 위 줄: 작성자·날짜·작업 키(KAN-53)·입력 문서. 진행 상태는 쓰지 않는다.
- 모델 이름, 비밀값, 실제 호스트·IP·계정 ID·ARN을 쓰지 않는다(`AC23-6`). 공급자 회사 이름(예: LLM API 공급자, AWS, 통화 서비스 사업자)은 처리 위탁·국외 이전 설명에 필요하면 쓴다.
- 추정 값은 `[추정]`, 확인한 사실은 출처(문서 경로나 공개 페이지 이름)와 `[확인]`, 확인하지 못한 것은 `[확인 필요]`로 표시한다. 정책서·기획서에 없는 값을 만들어 쓰지 않는다. 없으면 "정책서에 정하지 않음"이라 적고 그 문서의 "열린 질문" 절에 올린다.
- 정책·기획을 바꾸는 내용은 결정처럼 쓰지 않고 "제안"으로 쓴다(G2 위임: 제품 결정은 사람).
- 각 문서 끝에 `## 열린 질문`과 `## 변경 이력`.
- `app/` 변경 없음.

### 11.1 `docs/design/login-r2.md` (로그인 R2 설계, `AC23-3`, Q-42)

필수 절(제목 그대로, 이 순서):

| 절 | 담을 것 |
| --- | --- |
| `## 1. 지금` | `X-User-Id` 헤더(POL-1), 화면이 ID를 브라우저에 저장(POL-21), ALB IP 제한(`docs/deploy.md`), 그래서 생기는 문제(아무 ID나 쓰면 남의 데이터를 봄, 공개 불가). `user_id` 칼럼을 가진 테이블 목록을 **문서를 쓸 때 `orm.py`에서 실제로 뽑아** 적는다(2026-12-15 기준 `conversations`, `messages`, `todos`, `send_leases`, `activity_records`, `approval_requests`. 스프린트 6의 0008 이후 테이블(푸시 등록, 브리핑 설정, 통화 기록·열람 기록)은 merge된 것만, 아직이면 "KAN-54·56 spec 예정"으로) |
| `## 2. 요구` | 대상(지금은 운영자와 소수 시험 사용자, 다음은 공개), 휴대폰 브라우저, 웹 푸시·SSE·서비스 워커와 함께 동작, 통화 승인(POL-56)은 본인만, 로컬·테스트는 키 없이(비기능 "테스트"), 공용 ALB의 다른 서비스에 영향 없음 |
| `## 3. 후보 비교` | 후보 **셋 이상**을 아래 다섯 기준으로 비교한 표(기준은 열 이름 그대로): **사용자 경험**, **보안**, **비용**, **구현 크기**(어림 `app/` 줄, 새 라이브러리 이름과 이유, 화면 변경), **개인정보**(새로 모으는 항목). 넣을 후보: ① 메일 일회용 코드(또는 링크) + 서버 세션 쿠키 ② 소셜 로그인(OIDC: 국내 사업자 계정, 해외 사업자 계정) ③ 패스키(WebAuthn) ④ ALB 인증 기능(OIDC·관리형 사용자 풀)으로 앞단에서 인증하고 앱은 ALB가 서명한 헤더를 검증. (참고) 아이디·비밀번호는 비교에 넣되 추천에서 빼는 이유를 적는다. 표 아래 후보마다 위험 한두 줄(예: ④는 API·SSE 요청이 세션 만료 때 로그인 페이지로 리다이렉트되는 문제 [확인 필요], 로컬 개발과 다름) |
| `## 4. 추천과 이유` | 추천 **하나**(단계로 나눠도 됨: 예 "1단계 ①, 2단계 ③ 추가")와 3장 기준별 이유. 추천은 제안이고 구현 전에 사람이 고른다(Q-42, R2) |
| `## 5. 옮기는 순서` | 단계 표: (가) 계정·로그인 수단·세션 테이블 추가(마이그레이션 번호는 구현 때 마지막 번호 다음, 이름만 제안) (나) 인증 방식 스위치(제안 이름 예: `AUTH_MODE=header|session`, 기본 `header`라 로컬·기존 테스트는 그대로) (다) 세션 모드에서는 클라이언트의 `X-User-Id`를 받지 않고 세션에서 `user_id`를 정함, 기존 401 `UNAUTHORIZED` 의미 유지 (라) 화면: ID 입력 화면 → 로그인 화면, 브라우저 저장 ID 지우기, CSRF 대책(쿠키 세션일 때) (마) 웹 푸시 등록·통화 기록 등 사용자 데이터의 소유 이어받기 (바) 운영 전환과 되돌리기 |
| `## 6. 기존 데이터 이어받기` | 지금 ID는 비밀이 아니라 "옛 ID를 입력하면 연결"은 안전하지 않다는 점을 적고, 방법 셋 이상 비교(예: 새로 시작 / 운영자가 옛 ID → 새 계정을 한 번 연결하는 관리 스크립트, 사람 확인 뒤 / 로그인한 사용자가 옛 화면 브라우저에서 증명). 추천 하나. 계정 테이블이 지금 `user_id` 문자열을 그대로 내부 키로 갖게 하면 기존 테이블을 바꾸지 않아도 된다는 점(또는 다른 설계와 그 비용) |
| `## 7. 공개 인터넷에 여는 조건` | POL-21의 "로그인 전까지 공개 금지"를 풀기 위한 점검표: 로그인 구현·세션 만료·로그인 시도 제한, HTTPS, 헤더 모드가 운영에서 꺼짐, 처리방침·약관 게시(Q-41), 계정·데이터 지우기 수단(19.2 P-1), 보안 검토, 로그 정책(POL-17) 유지, 통화 기능 스위치 기본 꺼짐(POL-64), ALB IP 제한 해제는 마지막 |
| `## 8. 개인정보와 문서 영향` | 새로 모으는 항목(메일 주소, 외부 계정 식별자, 세션 기록 등)과 처리방침 초안에 더할 줄 |
| `## 열린 질문`, `## 변경 이력` | 공통 |

### 11.2 `docs/design/usage-ledger-r12.md` (사용량 원장 R12 설계, `AC23-5`)

| 절 | 담을 것 |
| --- | --- |
| `## 1. 지금 저장되는 것` | `messages`의 `usage_input_tokens`·`usage_output_tokens`·`usage_cache_read_tokens`·`usage_cache_write_tokens`(마이그레이션 0006, POL-48). 비서 답변(`role = assistant`)만 값, 사용자 메시지·알림은 NULL, 연습 모드 0. 한 답변 값은 그 턴의 **성공한** LLM 호출 합(`harness/loop.py`). 빠지는 것(정직하게): 실패한 턴(POL-8은 아무것도 저장 안 함), 어댑터 안의 다시 시도(POL-47) 중 실패한 시도, 서버 쪽 대체로 바뀐 호출의 단가 차이. 사용자가 대화를 지우는 길이 지금 없어 메시지 행이 계속 남는다는 점 |
| `## 2. 하루·월 합계 만드는 법` | 하루 경계는 한국 시간(POL-16·18). 집계 SQL 예(PostgreSQL·SQLite 둘 다 되는 꼴 또는 각각): `messages`에서 `role='assistant'`를 `user_id`, 한국 날짜(`created_at` + 9시간)로 묶어 네 칸 합. 월은 한국 날짜의 연-월. 원장 테이블 제안(이름 예 `usage_daily`: `user_id`, `day_kst`, `kind`, 네 토큰 칸, `units`, `cost_estimate`, `updated_at`, 기본 키 (`user_id`, `day_kst`, `kind`))과 채우는 방법 둘 이상 비교(예: 답변 저장 트랜잭션에서 같이 더하기 → 같은 행 경합, I-43 PostgreSQL 테스트 필요 / 간격 작업이 지난 날을 다시 계산해 덮어쓰기 → 멱등, 늦음). 추천 하나. 원장을 메시지와 따로 두는 이유(대화가 지워져도 합계는 남게, 보관 기간은 19.2 P-1) |
| `## 3. 하루 한도(POL-16)와의 관계` | POL-16은 사용자 **메시지 개수**(`count_user_messages`)이고 원장은 토큰·비용이다. 원장이 생겨도 한도는 바뀌지 않는다. 비용 기준 한도·사용량 보기(Q-33)는 제품 결정이라 제안으로만. 승인 결정·알림·브리핑은 한도에 세지 않고(POL-43·51·67) LLM도 부르지 않아 원장 토큰이 0이라는 점 |
| `## 4. 통화·푸시 비용 칸` | `kind` 값 제안: `llm`, `call`, `push`. 통화: 단위는 초(통화 기록의 시작·끝, KAN-56), 연습 통화 0원(POL-65), 실제 통화(R14) 단가는 `04-ai-calling.md` 5장 값을 `[추정]`으로. 푸시: 단위는 보낸 건수, 표준 웹 푸시는 브라우저 푸시 서비스 요금이 없다 `[확인 필요]`. 푸시 보낸 수를 지금 저장하는지(KAN-54 spec)와, 없으면 R12 구현 때 세는 자리 |
| `## 5. 1인 월 원가 계산 예` | 식과 예. 식: 월 원가 = Σ(토큰 칸 × 칸별 단가) + 통화 초 × 초당 단가 + 기본료 몫 + 인프라 몫. 단가는 모델 이름 없이 "입력·출력·캐시 읽기·캐시 쓰기 100만 토큰당 단가"로 두고 예시 숫자와 환율을 `[추정]`(또는 `[가정]`)으로 표시. 예: 하루 메시지 20개(가정)·평균 토큰(가정)·캐시 비율(가정)로 한 달 LLM 원가, 하루 1통(270원 [추정]) 통화 포함·미포함 두 줄. 실제 숫자는 사람이 `check_llm.py` 사용량 줄로 다시 맞추라는 메모 |
| `## 6. 보관·개인정보·화면` | 원장 보관 기간(정책서에 없음 → 열린 질문), 원장은 내용 없이 숫자만(POL-17 취지), 화면 표시는 Q-33대로 이번 아님 |
| `## 7. 구현 크기 어림` | 다음 스프린트 구현 PR 어림(층별 `app/` 줄) |
| `## 열린 질문`, `## 변경 이력` | 공통 |

### 11.3 `docs/legal/privacy-policy-draft.md` (개인정보 처리방침 초안, `AC23-4`)

- **첫 줄(제목보다 위)** 고정 문장: `> 초안, 게시하지 않음, 사람 검토 필요. 법률 자문이 아니다.`
- 필수 절:

| 절 | 담을 것 |
| --- | --- |
| `## 1. 처리 목적` | 대화로 할 일 관리, 알림·브리핑, 연습 통화 등 |
| `## 2. 처리 항목과 보관 기간` | 아래 **대조 표** 그대로 |
| `## 3. 파기` | 기간이 지난 데이터를 지우는 방법(활동 기록 90일, 통화 받아쓰기·요약 30일 등 지금 하는 것만 사실로, 나머지는 "정하지 않음") |
| `## 4. 처리 위탁과 국외 이전` | 호스팅(AWS 서울 리전, `deploy.yml`의 `ap-northeast-2`), 실제 모델 모드일 때 대화 내용이 LLM API 공급자에게 감(공급자 이름·국가 `[확인 필요]`), 웹 푸시는 브라우저 푸시 서비스로 알림 글(할 일 제목·개수, POL-66)이 감, 연습 통화는 외부로 나가지 않음(POL-65) |
| `## 5. 이용자 권리` | 열람·정정·삭제·처리정지 요구 방법. 지금 할 수 있는 것과 없는 것(대화·활동 기록을 사용자가 지울 수 없음, POL-41)을 사실대로, 없는 것은 19.2 P-1로 |
| `## 6. 안전성 확보 조치` | 로그에 본문 없음(POL-17), 비밀값은 환경 변수(POL-19), 통화 기록 열람 기록(POL-62), 접근 제한(지금 IP 제한, POL-21) |
| `## 7. 자동 저장 장치` | 쿠키 없음, 브라우저에 사용자 ID 저장(POL-21), 서비스 워커·푸시 등록(POL-66) |
| `## 8. AI 사용` | 생성형 AI 사용 고지(POL-40), 통화 상대에게 AI 고지(POL-57) |
| `## 9. 보호책임자와 연락처` | 자리표시 `<사람이 채움>`. 개인 연락처를 문서에 쓰지 않는다 |
| `## 10. 시행일과 변경` | 미정 |
| `## 열린 질문`, `## 변경 이력` | 공통 |

대조 표(`## 2.`, 열 이름 그대로: `항목 | 목적 | 보관 기간(초안) | 정책서 값 | 근거 | 같음`). 행은 기획서 `AC23-4`의 아홉 항목 순서 그대로. "보관 기간(초안)"은 "정책서 값"과 같은 말이어야 하고, 정책서에 값이 없으면 둘 다 `정책서에 정하지 않음`이고 "같음"은 `같음(값 없음, 열린 질문)`이다. 아래는 2026-12-15 정책서 기준 값(Dev는 PR 6을 쓸 때 정책서를 다시 읽어 맞춘다):

| 항목 | 정책서 값 | 근거 |
| --- | --- | --- |
| 사용자 ID | 정하지 않음 | POL-1·21 |
| 대화(메시지) | 정하지 않음(지우는 기능 없음) | POL-2~6 |
| 할 일 | 사용자가 지울 때까지(지우면 바로 영구 삭제) | POL-26 |
| 활동 기록 | 90일 뒤 지움 | POL-38·41 |
| 알림(알림 시각·상태, 알림 메시지) | 정하지 않음(할 일·대화와 같이 남음) | POL-50~52 |
| 사용량 | 정하지 않음(비서 답변과 같이 남음) | POL-48 |
| 푸시 등록 | 사용자가 끄면 지움, 만료되면 지움, 브라우저 5개 넘으면 가장 오래된 것 지움. 시간 기준 없음 | POL-66 |
| 아침 브리핑 설정 | 정하지 않음 | POL-67 |
| 통화 기록 | 받아쓰기·요약은 통화가 끝난 지 30일 뒤 지움, 녹음 없음. 상대 번호·통화 기록 자체·열람 기록의 기간은 정하지 않음(KAN-56 spec이 정하면 "spec 값, 정책서에 없음"으로 적고 열린 질문에 남김) | POL-62 |

### 11.4 `docs/legal/terms-draft.md` (이용약관 초안, `AC23-4`)

- 첫 줄은 11.3과 같은 고정 문장.
- 필수 절: `## 1. 서비스` (대화로 할 일 관리, 지금은 로그인 없는 시험 운영, POL-21) · `## 2. AI가 하는 일과 하지 않는 일` (POL-10·40, 답이 틀릴 수 있음) · `## 3. 이용 한도` (하루 메시지 100개 POL-16, 통화 하루 5통·5분·09:00~20:00 POL-60) · `## 4. 통화 기능` (지금은 연습 통화만 POL-65, 승인해야 건다 POL-56, 금지 용도 POL-59, 상대에게 AI 고지 POL-57, 발신번호 지정 불가 POL-63, 통화 용건의 책임) · `## 5. 이용자의 의무` · `## 6. 데이터` (처리방침 초안을 가리킴) · `## 7. 서비스 변경·중단` · `## 8. 책임의 한계` · `## 9. 준거법과 분쟁` (`[확인 필요]`) · `## 열린 질문` · `## 변경 이력`.
- 숫자는 정책서 값 그대로. 정책서에 없는 약속(보상, 가용성 수치 등)을 만들지 않는다.

## 12. 로그

| 로그 | 남기는 것 | 남기지 않는 것 |
| --- | --- | --- |
| 스크립트 출력(5.3) | 검사 번호·이름, 성공/실패, HTTP 상태, `llm_mode`(두 값), `error.code`, 바이트 수, ms, UTC 시각, scheme·경로 | 호스트, 포트, IP, 응답 본문·헤더, 예외 메시지, 환경 변수 값 |
| 배포된 서버 요청 로그(기존, 바뀌지 않음) | `method=GET path=/health`(또는 `/`, `/static`, `/v1/todos`) `status=… duration_ms=…`, [4]만 `user_id=deploy-check` | 그대로(POL-17) |

`/static/app.js` 요청은 기존 규칙대로 `path=/static`으로 남는다(KAN-10 spec 4장).

## 13. 비기능

| 항목 | 기준 | 확인 |
| --- | --- | --- |
| 실행 시간 | 정상 서버에서 5개 검사 합 2초 안(로컬). 닿지 않는 주소는 `--timeout` × 5 + 1초 안 | `test_runs_against_closed_port_within_timeout` |
| 의존성 | 표준 라이브러리만, `app/` import 없음, Python 3.9에서 돌 것(`match` 문, 실행 중에 평가되는 `X | Y` 타입 식, 3.10 이후 표준 라이브러리 API를 쓰지 않음. 주석 안의 `X | Y`는 `from __future__ import annotations`로 됨) | `test_imports_standard_library_only`(AST로 import 이름이 `sys.stdlib_module_names`에 있음), 리뷰 |
| 비밀값 | 5.5 | `AC23-1`·`AC23-6` 테스트 |
| 앱 영향 | `app/` 변경 0줄 | 리뷰(`git diff --stat origin/main... -- app/`가 비어 있음) |

## 14. AC → 테스트 매핑

이름 규칙은 기존과 같다(`test_ac23_N_…` → story `AC23-N`, `JIRA_KEYS["AC23"] = "KAN-53"`). 모두 키 없이 돈다. 화면 테스트 없음.

| AC | 준비 | 실행 | 기대값 | 테스트 위치 | 실행 위치 |
| --- | --- | --- | --- | --- | --- |
| `AC23-1` 정상 | 로컬 uvicorn 스레드 서버(`create_app(Settings(_env_file=None, root_path="/assistant", database_url=f"sqlite:///{tmp}/app.db", llm_provider="fake", reminder_check_interval_seconds=0))`, `live_server`와 같은 방식, 그 픽스처를 import하지 않고 이 파일에 둠) | `subprocess.run([sys.executable, "scripts/check_deploy.py", f"http://127.0.0.1:{port}/assistant"], env=…)` | 종료 코드 0, 8줄, `[1] 상태 확인: 성공 200 llm_mode=practice`로 시작하는 줄, `[2] 첫 화면: 성공 200 AI 고지 있음`, `[3] 정적 파일: 성공 200 static/app.js`, `[4]`·`[5]` 성공, 끝 줄 `결과: 모두 성공 5/5` | `tests/acceptance/test_ac23_deploy_check.py::test_ac23_1_local_server_all_pass` | 로컬·CI |
| `AC23-1` 환경 변수 | 위 서버 | 인자 없이 `DEPLOY_CHECK_URL`만 | 종료 코드 0. 인자와 환경 변수를 같이 주면 인자를 씀(환경 변수는 닫힌 포트) | `…::test_ac23_1_url_from_env_and_arg_wins` | 로컬·CI |
| `AC23-1` 실패 하나 | 가짜 HTTP 서버(14.2)에서 [3]만 404 | 실행 | 종료 코드 1, `[3] 정적 파일: 실패 404`, 나머지 네 줄은 성공(끝까지 돈다), `결과: 실패 있음 4/5` | `…::test_ac23_1_one_failure_exit_1` | 로컬·CI |
| `AC23-1` 모드 값 | 가짜 서버 `llm_mode=practice` | `--expect-mode real` | 종료 코드 1, `[1] 상태 확인: 실패 200 llm_mode=practice (기대 real)` | `…::test_ac23_1_expect_mode_mismatch` | 로컬·CI |
| `AC23-1` 비밀값 없음 | 로컬 서버, 자식 프로세스 환경에 `ANTHROPIC_API_KEY=sk-test-secret-kan53`, `DATABASE_URL=…secret…` | 실행 | 출력에 `127.0.0.1`, 포트 숫자, `sk-test-secret-kan53`, `secret`이 없음. 사용자 정보가 든 주소(`http://u:pw-kan53@127.0.0.1:1/`)는 종료 코드 2이고 출력·오류에 `pw-kan53`이 없음 | `…::test_ac23_1_output_has_no_host_or_secret` | 로컬·CI |
| `AC23-2` | — | `docs/deploy.md` 읽기 | "배포 확인 (KAN-53)" 절 아래 6장의 소제목 여섯 개, `scripts/check_deploy.py` 명령, `확인됨`·`확인 못 함` 두 낱말, `pytest -m live`, `check_llm.py`가 있음. 실제 기록(사람 결과 → 계획서 기록 표)은 마무리 단계에서 리드가 하고 QA 보고서에 "사람 확인 대기 / 확인됨 / 확인 못 함"으로 적는다 | `…::test_ac23_2_deploy_doc_has_procedure_and_record_rule` + 리드 기록 | 로컬·CI / 사람 맥북 |
| `AC23-3` | — | `docs/design/login-r2.md` 읽기 | 11.1의 절 제목 여덟 개, 3장 표 열에 다섯 기준 낱말, 후보 행 셋 이상(표 본문 줄 3개 이상), "추천" 절. 내용(비교의 타당성, 이어받기, 여는 조건)은 **리뷰가 문서로** 확인 | `tests/acceptance/test_ac23_docs.py::test_ac23_3_login_design_sections` + 리뷰 | 로컬·CI |
| `AC23-4` | — | 두 초안 읽기 | 첫 줄이 고정 문장, 처리방침 대조 표에 아홉 항목 행이 모두 있고 "같음" 칸이 모두 `같음`으로 시작, 약관 절 제목. `app/` 아래 어떤 파일도 `privacy-policy-draft`·`terms-draft`·`docs/legal`을 가리키지 않음(화면·이용 안내 연결 없음). 값의 정책서 일치는 **리뷰가** 정책서와 대조 | `…::test_ac23_4_drafts_marked_and_table_complete`, `…::test_ac23_4_not_linked_from_app` + 리뷰 | 로컬·CI |
| `AC23-5` | — | `docs/design/usage-ledger-r12.md` 읽기 | 11.2의 절 제목, `POL-48`·`POL-16` 낱말, `kind` 값 `call`·`push`, `[추정]` 표시가 5장에 하나 이상. 계산의 타당성은 **리뷰** | `…::test_ac23_5_ledger_design_sections` + 리뷰 | 로컬·CI |
| `AC23-6` | — | 이 스토리 파일(`scripts/check_deploy.py`, `docs/deploy.md`, 11장 문서 넷)을 읽어 비밀값 모양 검사 | 아래 14.3 패턴에 하나도 맞지 않음. 모델 이름은 리뷰가 `rg -i`로(이름 목록을 repo에 두지 않기 위해, KAN-46 선례) | `…::test_ac23_6_no_secret_shapes` + 리뷰 | 로컬·CI |

`AC23-3`·`AC23-5`의 "앱 코드 변경 없음"은 리뷰가 PR 6 diff로 확인한다(13장).

### 14.1 Dev 단위 테스트 (`tests/unit/test_check_deploy.py`, 로컬·CI)

| 테스트 | 기대 |
| --- | --- |
| `test_no_url_exit_2` / `test_bad_scheme_exit_2` / `test_query_or_fragment_exit_2` | 5.1 문장, 종료 코드 2, 요청 없음 |
| `test_trailing_slash_normalized` | `…/assistant/`와 `…/assistant`가 같은 요청 경로 |
| `test_health_unknown_mode_fails` / `test_health_not_json_fails` | 5.3 꼴 |
| `test_index_without_notice_fails` / `test_index_without_app_js_fails` | `AI 고지 없음` / `static/app.js 없음` |
| `test_api_500_shows_code` | `[4] API 읽기: 실패 500 INTERNAL_ERROR` |
| `test_api_bad_code_not_echoed` | 가짜 서버가 `error.code`에 `<script>`나 소문자 긴 값을 주면 `-` |
| `test_missing_header_not_401_fails` | `[5] 사용자 ID 없음: 실패 200 401이 아님` |
| `test_redirect_not_followed` | 302 `Location: http://elsewhere/` → `실패 302 다른 곳으로 보냄`, 출력에 `elsewhere` 없음 |
| `test_runs_against_closed_port_within_timeout` | 닫힌 포트, `--timeout 1` → 다섯 줄 `연결 오류`, 종료 코드 1, 7초 안 |
| `test_timeout_out_of_range_exit_2` | `--timeout 0`, `61` |
| `test_imports_standard_library_only` | 13장 |
| `test_sends_only_get_and_fixed_headers` | 가짜 서버가 받은 요청이 모두 GET, [4]에만 `X-User-Id: deploy-check`, 쿠키·`Authorization` 없음 |

### 14.2 가짜 HTTP 서버 (테스트 도우미, 예시)

`http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)`를 데몬 스레드로. `Handler`는 경로별 `(상태, 헤더, 본문)` 표를 받고(기본값은 정상 앱과 같은 응답), 받은 요청(메서드, 경로, 헤더)을 목록에 남긴다. 테스트 끝에 `shutdown()`. 단위·인수 테스트가 각자 자기 파일에 둔다(폴더끼리 import하지 않는 기존 규칙).

### 14.3 비밀값 모양 패턴 (`AC23-6`, 예시)

`sk-[A-Za-z0-9_-]{16,}`, `AKIA[0-9A-Z]{16}`, `ASIA[0-9A-Z]{16}`, `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `gh[pousr]_[A-Za-z0-9]{20,}`, `github_pat_`, `xox[abprs]-`, `\.elb\.amazonaws\.com`, `arn:aws:[a-z0-9-]+:[a-z0-9-]*:\d{12}:`, `(ANTHROPIC_API_KEY|ASSISTANT_LLM_MODEL|VAPID_PRIVATE_KEY|DATABASE_URL)\s*=\s*[^\s`<]+`(값이 있는 대입), IPv4 주소 중 `127.0.0.1`·`0.0.0.0`이 아닌 것. 대상 파일에 맞는 줄이 있으면 파일 이름과 줄 번호만 실패 메시지에 넣는다(맞은 값은 넣지 않음).

### 14.4 기존 테스트 영향 (I-28)

정책·AC를 바꾸지 않아 기존 테스트의 준비·기대는 바뀌지 않는다. `tests/allure_support.py`의 `JIRA_KEYS` 한 줄은 기존 `test_allure_labels.py`의 기대를 바꾸지 않는다(새 키만 더함). 다른 트랙도 같은 표에 `AC24`~`AC27` 줄을 더하므로 merge 충돌은 줄 단위로 푼다(19.3).

## 15. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 로컬·테스트 | 운영 | 기대 동작 | 확인 방법 |
| --- | --- | --- | --- | --- |
| 로그 수준 | 스크립트는 로그를 쓰지 않음 | 같음. 배포 서버는 기존 요청 로그 | 본문·비밀값 없음(12장) | `test_ac23_1_output_has_no_host_or_secret` / 운영 로그는 확인 못 함(클라우드에 접속 없음) |
| 비용이 드는 호출 | 없음 | 없음. 스크립트는 LLM을 부르지 않는다([4]는 조회) | 배포 확인 비용 0 | 14.1 `test_sends_only_get_and_fixed_headers` |
| 백그라운드 작업·DB 연결 | 테스트 서버는 리마인더 간격 0 | 운영은 간격 작업이 돈다 | 스크립트 요청과 무관 | 해당 없음(읽기만) |
| DB 격리·경합 | SQLite | PostgreSQL | 쓰기 없음이라 경합 없음. [4]가 운영 DB 조회를 본다 | 사람 맥북 실행 결과 |
| 여러 파드 | 하나 | 여러 개일 수 있음 | 다섯 요청이 다른 파드로 갈 수 있어 한 파드만 고장이면 결과가 실행마다 다를 수 있다 → 절차 "결과 읽기"에 "두 번 돌려 같은지" 한 줄 | 확인 못 함(운영 파드 수를 클라우드에서 볼 수 없음) |
| 접근 로그의 질의 문자열 | 없음 | 없음. 스크립트 요청에 질의 문자열이 없다 | — | 5.2 요청 표 |
| 네트워크 앞단 | 직접 | ALB(IP 제한, 경로 `/assistant`) | 403·연결 오류는 실패로 보이고 6장 표로 원인 안내 | 사람 실행 |
| TLS | http | https(또는 http) | 인증서 검증 기본값, 실패하면 `연결 오류 (SSLError)` 같은 꼴 | 사람 실행 |

## 16. 실행 명령

```bash
uv run pytest tests/unit/test_check_deploy.py tests/acceptance/test_ac23_deploy_check.py tests/acceptance/test_ac23_docs.py
uv run python scripts/check_deploy.py http://127.0.0.1:8000            # 로컬 앱(ROOT_PATH 없음)
ROOT_PATH=/assistant uv run uvicorn app.main:app &                      # 접두사 흉내
uv run python scripts/check_deploy.py http://127.0.0.1:8000/assistant
uv run ruff check . && uv run ruff format --check .
```

CI는 기존 명령(`-m "not ui and not perf"`)에 새 테스트가 저절로 들어간다. 새 마커 없음.

## 17. Dev 작업 순서와 PR 분할 계획

| PR | 브랜치 | 스토리·AC | 담는 것 | 층별 예상 `app/` 줄 (도메인/포트/서비스/저장소·마이그레이션/라우터·스키마/조립/화면) | 합 | 그 밖 (D-9에 세지 않음) | merge |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | `agent/dev-KAN-53-1` | S23 `AC23-1`·`AC23-2`·`AC23-6`(스크립트·절차 부분) | `scripts/check_deploy.py`, `docs/deploy.md` 절, 단위 테스트, `JIRA_KEYS` 한 줄 | 0/0/0/0/0/0/0 | **0** | `scripts/` 약 170, 테스트 약 200(Dev)+120(QA), 문서 약 70 | D-4 (중간 PR) |
| 6 | `agent/dev-KAN-53-2` | S23 `AC23-3`·`AC23-4`·`AC23-5`·`AC23-6`(문서 부분) | 문서 넷, 문서 테스트 | 0/0/0/0/0/0/0 | **0** | 문서 약 680, 테스트 약 150(QA) | D-4 (중간 PR) |

- 두 PR 모두 400줄(D-9)과 320줄(I-41) 기준 아래(`app/` 0줄)라 더 나눌 자리가 필요 없다. 문서 PR 6이 길면(1,000줄 넘음) 리뷰 편의로 "설계 둘"과 "초안 둘" 두 커밋으로 나눈다(같은 PR).
- 화면 파일을 건드리지 않아 D-10과 무관. 마지막 PR이 아니므로 D-6과 무관.
- 순서: PR 5와 PR 6은 서로 기대지 않는다. PR 5를 먼저 올려 사람이 일찍 배포 확인을 할 수 있게 한다(계획서 순서 5). PR 6의 처리방침 대조 표·원장의 통화·푸시 칸은 KAN-54·56 spec(같은 G2 묶음)의 저장소 장을 읽고 쓴다. 그 spec이 merge 전 바뀌면 리드가 PR 6 문서를 맞추는 후속 커밋(① 문서·코드 맞추기)을 지시한다.

커밋 단위(예시):

1. PR 5: ① `scripts/check_deploy.py`와 단위 테스트 ② `docs/deploy.md` 절 ③ `JIRA_KEYS`·상태 파일. QA가 `tests/acceptance/test_ac23_deploy_check.py`를 더한다.
2. PR 6: ① `docs/design/login-r2.md` ② `docs/design/usage-ledger-r12.md` ③ `docs/legal/` 둘 ④ 상태 파일. QA가 `tests/acceptance/test_ac23_docs.py`를 더한다.

QA 메모: PR 5는 로컬 uvicorn 서버로 `AC23-1`을 덮고, `AC23-2`는 문서 검사 + "사람 확인 대기"로 보고서에 남긴다(QA가 배포 주소에 닿을 수 없음). PR 6은 문서 구조 검사만 자동이고 내용은 리뷰 몫임을 보고서에 적는다. 리뷰 메모: PR 6 대조표에 "정책서 값 대조(아홉 행)", "모델 이름 `rg -i`", "`app/` diff 없음" 세 줄.

## 18. AC보다 넓은 동작 (G2에서 고름)

| ID | 동작 | 어느 쪽 | 추천 |
| --- | --- | --- | --- |
| W-1 | `AC23-1`의 세 검사에 [4] API 읽기(`GET /v1/todos`, `deploy-check`)와 [5] 사용자 ID 없음 401을 더함. 이 둘이 실패해도 종료 코드 1 | 기획서를 넓힐지 / spec을 줄일지 | 넓힘(리드 요청 "최소 API 왕복". 정책 동작을 바꾸지 않는 확인 도구 범위라 리드 ② 기술 결정으로 정할 수 있음) |
| W-2 | API 왕복은 읽기만(대화 만들기 같은 쓰기 없음) | spec | 그대로(운영 DB에 시험 행을 남기지 않음, SQ-1) |
| W-3 | 사용법 오류는 종료 코드 2 | spec | 그대로 |
| W-4 | 결과 줄에 호스트·포트를 찍지 않음 | spec | 그대로(SQ-2) |
| W-5 | 실패가 있어도 다섯 검사를 모두 돈다 | spec | 그대로 |
| W-6 | 리다이렉트를 따라가지 않음(3xx는 실패) | spec | 그대로 |
| W-7 | `--expect-mode`로 모드 값을 판정에 넣을 수 있음(기본은 두 값 모두 성공) | spec | 그대로 |
| W-8 | 실행이 실패하면 기록은 "확인 못 함 (실패: …)"(`AC23-2`의 두 값 안에서 실패를 이유로 적음) | spec | 그대로(① 문서 해석) |
| W-9 | 처리방침 대조 표에서 정책서에 값이 없는 항목은 "정책서에 정하지 않음"으로 같게 적고 열린 질문으로 올림 | spec | 그대로(값을 만들면 제품 결정, P-1) |

## 19. 미결 사항과 결정 기록

### 19.1 미결 사항 (기본값으로 진행)

| ID | 질문 | 기본값 | 분류 |
| --- | --- | --- | --- |
| SQ-1 | API 왕복에 쓰기(대화 만들기)를 넣나? | 아니오. 읽기만 | 리드 ② 기술 결정 |
| SQ-2 | 결과 줄에 호스트를 보이나? | 아니오(`(호스트 생략)`). 기록이 repo에 남고 ALB 주소·허용 IP를 남기지 않기 위해 | 리드 ② |
| SQ-3 | 배포된 판(이미지 태그)을 상태 확인 응답에 넣나? | 아니오(앱 코드 0줄 유지). 사람이 gitops 태그를 선택 항목으로 붙여 넣는다 | 리드 ② |
| SQ-4 | 모드 기대값을 기본으로 강제하나? | 아니오. 절차에서 `--expect-mode real` 권장 | 리드 ② |
| SQ-5 | 절차 문서 위치는? | `docs/deploy.md`의 새 절 | 리드 ① |
| SQ-6 | 로그인 추천을 spec이 정하나? | 아니오. 설계 문서가 기준대로 하나를 추천하고, 고르기는 R2 구현 전에 사람(Q-42) | 이번 스프린트를 막지 않음 |
| SQ-7 | 초안 위치는? | `docs/legal/`(이미지에 들어가지 않아 게시되지 않음) | 리드 ② |

### 19.2 기획 변경 제안 (제품 결정, 이번 스프린트를 막지 않음)

| ID | 제안 | 왜 | 언제 정하면 되나 |
| --- | --- | --- | --- |
| P-1 | 정책서에 보관 기간·지우기 수단을 더한다: 사용자 ID·계정, 대화·메시지(지금 사용자가 지울 길이 없음), 할 일의 알림, 사용량·원장, 아침 브리핑 설정, 푸시 등록의 시간 기준, 통화 기록의 상대 번호·메타데이터와 열람 기록. 정보주체의 삭제 요구를 어떻게 받을지(계정 지우기) | `AC23-4` 대조 표의 아홉 항목 중 여럿이 "정책서에 정하지 않음"이 된다. 처리방침을 게시하려면(Q-41, R2) 기간과 파기 절차가 있어야 한다 | 로그인(R2) 구현 spec 전, 처리방침 게시 전. **이번 스프린트는 초안에 "정하지 않음"으로 두므로 G2를 막지 않는다** |
| P-2 | 공개 인터넷에 여는 조건(11.1 7장)을 정책서 POL-21 옆에 점검표로 둔다 | 지금 POL-21은 "로그인 전까지 공개 금지" 한 문장이라 로그인 뒤 무엇이 더 필요한지 기준이 없다 | R2 구현 spec 때 |

### 19.3 다른 spec과의 의존

| spec | 겹치는 곳 | 처리 |
| --- | --- | --- |
| KAN-54 (웹 푸시, 아침 브리핑) | 처리방침 대조 표의 "푸시 등록"·"아침 브리핑 설정" 행, 원장 `push` 칸, 로그인 문서의 테이블 목록 | PR 6이 KAN-54 spec 저장소 장 값을 읽는다. `tests/allure_support.py` `JIRA_KEYS` 같은 표에 줄을 더함. 참고: 기존 `tests/acceptance/test_ac24_perf_measurement.py`의 `test_ac24_4_…`·`test_ac24_5_…`(KAN-24 성능)가 지금 규칙 ②로 KAN-24에 이어지는데, KAN-54가 `"AC24": "KAN-54"`를 더하면 이 테스트들이 KAN-54로 잘못 묶인다. story가 새 KAN-54 테스트와 같아 `STORY_JIRA_KEYS`로는 가를 수 없다. G2 검토에서 KAN-54 spec 15.1에 파일 경로 예외(`PATH_JIRA_KEYS`, 성능 파일 → KAN-24, `test_kan25_polish.py` → KAN-25)를 더해 정리함 |
| KAN-55 (품질, PostgreSQL CI) | 없음(이 spec은 쓰기·경합이 없어 `pg` 마커 테스트가 필요 없다) | — |
| KAN-56 (AI 통화) | 처리방침 대조 표의 "통화 기록" 행(상대 번호·열람 기록 보관), 약관 4장, 원장 `call` 칸 | PR 6이 KAN-56 spec 값을 읽는다. 정책서에 없는 값은 P-1 |
| KAN-48 (화면) | 첫 화면 고지 문구 `답변은 AI가 만들어요`와 `static/app.js` 경로에 기댐 | 화면 PR 11·12가 이 둘을 바꾸면 `AC23-1` 테스트가 잡는다. 바꾸지 않을 것(POL-40 "끌 수 없다") |

### 19.4 결정 기록

| 날짜 | 무엇 | 누가 |
| --- | --- | --- |
| 2026-12-15 | spec 작성. G2 위임 검토 대기 | Spec Agent |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-15 | 최초 작성 (KAN-53, 스프린트 6 "쓸 수 있는 상태" 트랙, PR 5·6) |
| 2026-12-15 | G2 위임 검토: 19.3의 `JIRA_KEYS` 질문을 KAN-54 15.1 경로 예외로 정리함 (docs/specs/sprint6-g2-review.md G-3) |

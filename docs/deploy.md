# 배포 (AWS EKS)

인프라는 [psk84/infra-aws](https://github.com/psk84/infra-aws) (Terraform), 배포 설정은 psk84/gitops (ArgoCD)에서 관리한다.

## 흐름
```
main 머지 → CI(테스트) 성공 → deploy 워크플로
  → arm64 이미지 빌드 → ECR `assistant:<커밋 12자리>` push (GitHub OIDC, main만)
  → gitops 저장소에 이미지 태그 변경 PR
  → 사람이 머지 (= 배포 승인) → ArgoCD가 EKS에 sync
```
서비스 주소는 `http(s)://<호스트>/assistant/` (공용 ALB에서 경로로 서비스를 나눈다).

## 운영 환경 변수 (k8s에서 주입)
| 변수 | 값 |
|---|---|
| `ROOT_PATH` | `/assistant` |
| `DATABASE_URL` | `postgresql+psycopg://...` (Secrets Manager → External Secrets) |
| `LLM_PROVIDER`, `ASSISTANT_LLM_MODEL`, `ANTHROPIC_API_KEY` | Secrets Manager |
| `WEB_PUSH_VAPID_PUBLIC_KEY`, `WEB_PUSH_VAPID_PRIVATE_KEY`, `WEB_PUSH_SUBJECT` | Secrets Manager. 사람이 `uv run python scripts/make_vapid_keys.py`로 만든 두 값과 `mailto:` 연락 주소. 없거나 틀리면 앱은 뜨고 앱 밖 알림만 꺼진다(KAN-54) |

## 저장소 설정 (Settings → Secrets and variables → Actions)
| 종류 | 이름 | 값 |
|---|---|---|
| Variable | `AWS_ECR_PUSH_ROLE_ARN` | infra-aws 출력 `app_ci_role_arns.assistant` |
| Variable | `GITOPS_REPO` | `psk84/gitops` (비워 두면 이미지 push까지만) |
| Secret | `GITOPS_TOKEN` | gitops 저장소에 PR을 열 수 있는 토큰 (fine-grained PAT: Contents·Pull requests 쓰기) |

## 로컬에서 이미지 확인
```bash
docker build -t assistant:dev .
docker run --rm -p 8000:8000 -e ROOT_PATH=/assistant assistant:dev   # http://localhost:8000/assistant/
```

> 이 서비스는 로그인이 없다(`X-User-Id` 헤더로만 구분). 운영 ALB는 허용한 IP에서만 접근하게 막는다 (infra-aws/gitops 설정).

## 배포 확인 (KAN-53)

배포된 앱이 실제로 떠서 답하는지를 사람이 맥북에서 확인하는 절차다. `scripts/check_deploy.py`(표준 라이브러리만, `app/`을 import하지 않음)가 서비스 주소에 **읽기 GET 다섯 개**를 보낸다: [1] 상태 확인(`/health`, 200, `llm_mode`) [2] 첫 화면(`/`, 200, AI 고지 문구 `답변은 AI가 만들어요`와 `static/app.js`) [3] 정적 파일(`/static/app.js`, 200) [4] API 읽기(`GET /v1/todos`, 시험 사용자 `X-User-Id: deploy-check`, 200 `items`) [5] 사용자 ID 없는 `GET /v1/todos`가 401 `UNAUTHORIZED`. 쓰기 요청은 없어 운영 DB에 행을 남기지 않는다. 리다이렉트는 따라가지 않는다(3xx는 실패).

종료 코드는 0 모두 성공, 1 하나라도 실패(실패가 있어도 다섯 검사를 끝까지 돈다), 2 사용법 오류(주소 없음, http·https가 아님, 주소에 사용자 정보·질의 문자열·조각, `--timeout`이 1~60 정수가 아님). 출력에는 호스트·포트·응답 본문·헤더·예외 메시지가 없어 결과 줄을 그대로 채팅과 repo 기록에 붙여 넣어도 된다.

### 언제

gitops 이미지 태그 PR을 사람이 merge하고 ArgoCD가 sync한 뒤. 이번 스프린트(6)는 KAN-53 PR 5 merge 뒤 한 번 하고, 스프린트 마무리(계획서 순서 5) 전에 한 번 더 해도 된다.

### 어디서

사람 맥북, ALB가 허용한 IP(집·사무실 망)에서. 클라우드 세션에는 AWS 접속이 없고 ALB가 IP 제한이라 agent는 이 확인을 돌릴 수 없다. Python 3.9 이상이면 `uv` 없이 `python3`으로도 돈다.

### 명령

주소는 첫 인자로 주거나, 없으면 환경 변수 `DEPLOY_CHECK_URL`로 준다(둘 다 있으면 인자). 아래 `<호스트>`는 자리표시다. 실제 호스트를 이 문서나 기록에 적지 않는다.

```bash
uv run python scripts/check_deploy.py https://<호스트>/assistant --expect-mode real; echo "exit=$?"
DEPLOY_CHECK_URL=https://<호스트>/assistant python3 scripts/check_deploy.py --expect-mode real; echo "exit=$?"
```

- `--expect-mode real`을 권장한다(실제 모델로 떠 있어야 성공). 배포가 연습 모드여야 하면 `--expect-mode practice`. 빼면 두 값 모두 성공으로 본다.
- `--timeout`은 요청마다 초(기본 10, 1~60 정수).
- 같은 자리에서 실제 모델도 확인한다(`docs/HANDOFF.md` 4-1, 로컬 `.env`의 키 사용, 비용이 든다):

```bash
uv run pytest -m live -rs
uv run python scripts/check_llm.py --quiet
```

정상 출력 예(8줄, 시각과 ms는 실행마다 다름):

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

### 붙여 넣을 것

채팅에 아래를 붙여 넣는다. 키, `.env` 내용, 호스트는 붙여 넣지 않는다.

1. 배포 확인 출력 전체(8줄)와 `exit=` 줄
2. live 테스트 마지막 요약 줄(예: `3 passed`)
3. `check_llm.py --quiet`의 `결과:` 줄과 `캐시:` 줄
4. (선택) gitops `values.yaml`의 이미지 태그(커밋 12자리)

### 결과 읽기

| 줄 | 흔한 원인 | 할 일 |
| --- | --- | --- |
| 모든 줄 `연결 오류` | 허용되지 않은 IP, VPN, 주소 오타 | 허용 망에서 다시. ALB 허용 목록은 infra-aws/gitops |
| 모든 줄 403 | ALB IP 제한 규칙 | 위와 같음 |
| 모든 줄 404 | 경로 접두사(`/assistant`)를 빠뜨림, ingress 경로 | 주소 끝에 `/assistant` |
| [1] `llm_mode=practice (기대 real)` | 배포 비밀값(`LLM_PROVIDER` 등) 미설정 | Secrets Manager 값 확인(값을 붙여 넣지 않기) |
| [2] `AI 고지 없음` | 스프린트 4 이전 이미지가 떠 있음 | gitops 태그·ArgoCD sync 확인 |
| [4] 500 | DB 연결, 마이그레이션 | 파드 로그 확인 |
| [5] `401이 아님` | 사용자 헤더 검사가 빠진 배포(심각) | 배포를 되돌리고 리드에게 알림 |
| 3xx `다른 곳으로 보냄` | ALB·앞단이 다른 곳(로그인 페이지 등)으로 보냄 | 주소와 ALB 규칙 확인 |

- 파드가 여러 개면 다섯 요청이 다른 파드로 갈 수 있어, 한 파드만 고장이면 결과가 실행마다 다를 수 있다. 실패가 있으면 **두 번 돌려 같은지** 본다.
- TLS 인증서 검증은 끄지 않는다. 검증이 실패하면 `연결 오류 (SSLError)` 같은 꼴로 나온다.

### 기록

기록은 리드가 한다(I-39). 사람이 붙여 넣은 결과 줄을 보고 리드가 계획서 기록 표에 "배포", "실제 모델"을 각각 `확인됨` 또는 `확인 못 함`으로 적는다.

| 항목 | 확인됨 | 확인 못 함 |
| --- | --- | --- |
| 배포 | 배포 확인 `exit=0`, 결과 `모두 성공 5/5` | 결과 없음, 실패 줄 있음, 출력이 위 꼴이 아님. 이유를 괄호로: `(결과 없음)`, `(실패: [4] 500)`, `(연결 오류)` |
| 실제 모델 | live `3 passed`이고 `check_llm.py` `결과: 모두 성공` | 결과 없음, 건너뜀(키 없음), 실패. 캐시 안 맞음은 확인됨에 메모로 |

- 리드는 사람 결과가 오면 계획서 기록 표에 한 줄을 넣는다: `| 시각 | 배포: 확인됨 (check-deploy 5/5, llm_mode=real, 태그 …) · 실제 모델: 확인됨 (live 3 passed, check_llm 모두 성공, 캐시 적중) | 사람 결과 | 사람이 붙여 넣은 결과 줄(채팅 시각) | AC23-2 |`. 원문 줄은 `docs/status/agent-dev-KAN-53-1.md` "기록할 것"에 그대로 붙인다(호스트가 없으므로 붙여도 된다).
- 스프린트 마무리(계획서 순서 6)까지 결과가 없으면 리드가 `배포: 확인 못 함 (결과 없음) · 실제 모델: 확인 못 함 (결과 없음)`으로 적고 다음 스프린트 사람 할 일로 넘긴다. 다른 트랙의 merge·Gate는 이 결과를 기다리지 않는다.
- `확인 못 함`이면 후속 티켓을 만들지는 리드가 정한다(실패 줄이 있을 때만 권장).

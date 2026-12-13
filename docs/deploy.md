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

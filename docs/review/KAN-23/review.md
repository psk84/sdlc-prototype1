작성: Review Agent · 2026-12-13 · 대상: PR #18 (`agent/dev-KAN-23-1`, KAN-23 Dev PR 1/2, 중간 PR) · 기준: spec `docs/specs/KAN-23/spec.md`(G2 승인) 2~4장·6~10장, 설계서 `docs/design/harness.md`, 정책서 POL-8·POL-17·POL-39·8장, QA 보고서 `docs/qa/KAN-23/qa-report.md`

## PR 1

### 1. 결론

**merge 가능.** H-11 루프 구조(준비 → 루프 → 적용), 전송 표시, Alembic 0001·0002, SQLite 설정이 spec대로 들어갔다. 차단·주요 지적 없음. 문서 1건(R-1, 가짜 어댑터 사용법)을 고쳤다. 제안 2건 기록. Dev가 PR에 적은 해석 12개는 모두 정책·spec과 어긋나지 않아 받아들였다(4장). 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

시작 시점 확인: CI `test`·`ui`·`build` 통과, `MERGEABLE`, base `main`.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | `CLAUDE.md` "가짜 어댑터 사용법" | reviewer 4장 4번, QA 보고서 하네스 메모 | `FakeStep(wait=...)`, 파일 SQLite 설정, `SendLeaseRow` 사용법이 표에 없었다 | 표에 3줄 더함 |
| R-2 | 제안 | `chat_service.py` `_apply` | spec 4.2 "만료 > LLM 마감" | 적용 단계가 전송 표시가 아직 자기 것인지 확인하지 않는다. 마감(30초)은 LLM 호출 앞뒤에서만 재고 도구 실행 시간은 들어가지 않으므로, 이론상 60초를 넘기면 같은 사용자의 두 전송이 겹칠 수 있다. 지금 도구는 짧은 DB 읽기라 현실적 위험은 낮다 | 기록만. PR 2 레지스트리 실행기에서 도구 시간도 마감에 넣을지 검토 후보 |
| R-3 | 제안 | `repositories.py` 메모리 SQLite | 문서 근거 없음 | 메모리 SQLite는 `StaticPool` 연결 하나라 동시 쓰기 트랜잭션을 재현하지 못한다(테스트 전용). 동시성 테스트는 파일 SQLite를 써야 한다 | R-1 표에 적음 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2 패키지 구조 (PR 1 몫) | 맞음 | `harness/loop.py`, `harness/staging.py`, `SendLeaseRow`, `migrations/versions/0001·0002`, `messages.js`, 정책서 8장 |
| 3 마이그레이션 | 맞음 | `run_migrations`: 기존 `create_all` DB는 0001 stamp 뒤 head, PostgreSQL은 advisory lock(SQ-1). H-12 5개 |
| 4.1 포트·에러 | 맞음 | `SendLeaseRepository`, `SendInProgressError` 409, `SeqConflictError`(해석 2) |
| 4.2 준비 | 맞음 | 쓰기 트랜잭션에서 대화(404) → 한도(429) → 전송 표시(409) 순서, LLM 전에 commit |
| 4.3 루프 | 맞음 | 트랜잭션 없음, 마감·왕복 5번·빈 답변 규칙 그대로, 도구는 `StagedUnitOfWork` |
| 4.4 적용 | 맞음 | 한도 다시 세기(H-8), 묶음 적용, seq 충돌 1번 재시도(H-9), 같은 트랜잭션에서 표시 풀기. 실패 시 별도 트랜잭션으로 풀기(POL-8, H-5) |
| 4.5 변경 적용·대상 없음 | 맞음 | 필드 단위(H-7), 묶음 전체 건너뛰기(W-4, 해석 4), 로그에 id·제목 없음 |
| 4.6 SQLite | 맞음 | 파일 DB WAL·`busy_timeout=5000`, 쓰기 UoW `BEGIN IMMEDIATE`. 할 일 수정·삭제·대화 생성도 쓰기 UoW |
| 4.7 화면 | 맞음 | `messages.js`와 정책서 8장 같은 문구(H-17) |
| 6 환경 변수 (PR 1 몫) | 맞음 | `SEND_LEASE_SECONDS=60`, 마감 이하면 시작 실패, `.env.example` |
| 7 로그 | 맞음 | 두 줄 그대로. 더한 경고 `send lease release failed`(해석 8)는 id 없음 → POL-17 맞음 |
| 8 테스트 매핑 (PR 1 몫) | 맞음 | QA 보고서 13/13 |
| 9 비기능 | 맞음 | `docs/perf/README.md` H-11 뒤 줄. CI P3·P4 약 2ms 늘어남, 200ms 기준 안 |
| 10 PR 분할 | 맞음 (크기 초과) | 코드 +803줄(예상 약 450). 마이그레이션·docstring이 대부분. 범위는 PR 1 그대로 |

### 4. Dev 해석 처리 (PR 본문 12개)

모두 받아들임. 동작(제품 결정)이 바뀌는 것은 없다.
- 1 `executor.specs()`, 2 `SeqConflictError`를 포트에 둠(계층 방향 지킴), 3 묶음에 도구 이름, 10 대화 생성 쓰기 트랜잭션: 구조 선택, spec 문장과 맞음.
- 4 묶음 안 대상 모두 확인 뒤 쓰기: W-4 "묶음 건너뛰기"를 반쯤 적용하지 않는 쪽으로 읽음. 정책 POL-8(부분 적용 금지)과 맞음.
- 5 최신 값과 비교, 6 수정 뒤 지우기는 둘 다 남김: StagedTodos 단위 테스트(H-11)로 고정.
- 7 시작 시 설정 검사: spec 6장 "아니면 시작 실패" 그대로.
- 8 경고 로그 한 줄: 7장 보충, id 없음.
- 9 인수 테스트는 QA 몫: QA가 H-1~3, 5~7을 썼다.
- 11 정책서 변경 이력 한 줄: 정책서 9장 규칙.
- 12 PostgreSQL 잠금 미검증: 남은 위험(5장).

### 5. 남은 위험

- PostgreSQL에서 마이그레이션 잠금과 전송 표시 경쟁은 CI에서 돌지 않는다(CI에 PostgreSQL 없음). 운영 배포 전 확인 필요.
- R-2 (도구 시간이 마감에 안 들어감).
- merge: squash, 제목 `KAN-23: Harness loop structure H-11 (PR 1/2) (#18)`. 중간 PR이라 D-4 조건(merge 가능, 사람 결정 없음, CI 통과, 충돌 없음)을 채우면 agent가 merge.

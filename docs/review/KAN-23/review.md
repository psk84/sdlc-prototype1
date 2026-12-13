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

## PR 2

작성: Review Agent · 2026-12-13 · 대상: PR #22 (`agent/dev-KAN-23-2`, KAN-23 Dev PR 2/2, **마지막 PR**) · 기준: spec 5·6·7·8·10장, 정책서 POL-8·POL-17·POL-37·POL-38, 설계서 DH-2·DH-5·DH-7, QA 보고서 "PR 2"

### 1. 결론

**merge 가능.** 도구 레지스트리(`ToolDefinition`, 위험 등급), 정책 판단(등록 안 된 도구·판단표에 없는 도구는 거절), 결과 상한(`TOOL_RESULT_CAP`), 활동 기록(마이그레이션 0003, 요청 실패 시 "취소됨"), 90일 보관이 spec대로 들어갔다. KAN-28 도구 2개도 레지스트리와 판단표에 들어갔다. 차단·주요 지적 없음. 문서 1건(R-4)을 고쳤다. 마지막 PR이라 G5(사람 결정).

시작 시점 확인: CI `test`·`ui`·`allure-report`·`build` 통과, `MERGEABLE`, base `main`.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-4 | 경미(문서) | `CLAUDE.md` 가짜 어댑터 표 | QA 보고서 메모 | 활동 기록 읽기·넣기, 도구 거절 재현, `todo_service.add` 반환값이 PR 본문에만 있었다 | 표에 4줄 더함 |
| R-5 | 제안 | `chat_service.py` `_release_after_failure` | POL-8 | 실패 경로에서 활동 기록 저장과 전송 표시 풀기가 한 트랜잭션이다. 기록 저장이 실패하면 표시도 못 풀어 그 사용자는 60초 동안 409를 받는다. 드문 경우이고 만료로 풀린다 | 기록만. 다음 증분에서 표시 풀기를 먼저 하거나 나눌지 검토 |
| R-6 | 제안 | `_apply` | PR 1 R-2 후속 | 적용 단계가 전송 표시가 아직 자기 것인지 확인하지 않는다(Dev도 PR에 후속 후보로 적음). 도구 시간이 마감에 들어간다는 것은 테스트로 확인했으므로 실제 위험은 낮다 | 기록만. 후속 후보 |
| R-7 | 제안 | 파이프라인 | 리뷰 관찰 | KAN-28 PR 2가 반복 도구를 더할 때 `DECISIONS`를 빠뜨리면 거절된다. 테스트로 막히지만 Dev 지시에 명시할 것 | KAN-28 PR 2 지시에 넣음 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 5.1 도구 정의·레지스트리 | 맞음 | 이름 중복 거부, 등록 순서대로 LLM 목록, `tools/todo_tools.py`로 이동(동작 같음) |
| 5.2 정책 판단 | 맞음 | 모르는 도구 `UNKNOWN_TOOL`(DENY 기록), 표에 없는 도구 `TOOL_DENIED`, 실행 안 함(H-13). `delete_todo`는 ALLOW(DH-2: 묻기는 승인 기능과 함께) |
| 5.3 활동 기록 | 맞음 | 실행 전 시도 기록 → 결과 → 성공 시 적용 트랜잭션에서 APPLIED/TARGET_MISSING/NOT_APPLICABLE, 실패 시 CANCELLED. 14개 칼럼, 입력값·본문 없음, 서버 로그에 안 씀(POL-17·38, QA 확인) |
| 5.4 실행기·조립 | 맞음 | 조회 → 판단 → 시도 → 묶음 → 실행 → 상한 → 결과 → JSON |
| 6 환경 변수 | 맞음 | `TOOL_RESULT_CAP=50`, `ACTIVITY_RETENTION_DAYS=90`, `.env.example` |
| 7 로그 | 맞음 | 새 로그 없음 |
| 8 테스트 매핑 (PR 2 몫) | 맞음 | QA: H-13~16, H-5·H-6 기록 부분 통과. Allure 리포트에 story `H-n`, KAN-23 링크로 나옴 |
| 10 PR 분할 | 맞음 | 커밋 순서 그대로 |

### 4. Dev 해석 처리

모두 받아들임: 1 도구별 상한 우선, 2 `ToolContext.activity`(요청별 상태를 실행기에 두지 않음), 3 예외로 끝난 도구 `INTERNAL_ERROR`·CANCELLED, 4 보관 정리는 저장·취소 단계까지 간 전송마다, 5 대상 id·제목은 도구 결과의 할 일에서만(LLM이 지어낸 id를 저장하지 않음, POL-38), 6 TARGET_MISSING은 변경 묶음으로 찾음, 7 KAN-28 도구를 판단표에 넣음. KAN-28 리뷰 R-2(브리핑 도구가 준비 단계 날짜 사용)도 반영됨.

### 5. 남은 위험과 merge

- R-5, R-6(제안). PostgreSQL 동작은 CI에서 확인 못 함(PR 1과 같음).
- merge: squash, 제목 `KAN-23: Tool registry, policy gate and activity records (PR 2/2) (#22)`. 마지막 PR → 사람 G5. merge 뒤 KAN-23 에픽(하네스 1차) 완료, KAN-21 하네스 트랙 다음 증분 후보: 승인(묻기), 활동 기록 조회 API, R-5·R-6.

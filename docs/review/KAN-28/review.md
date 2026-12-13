작성: Review Agent · 2026-12-13 · 대상: PR #20 (`agent/dev-KAN-28-1`, KAN-28 Dev PR 1/3, 중간 PR) · 기준: spec `docs/specs/KAN-28/spec.md`(G2 승인) 3.1·4·5·8·9·10·11장, 기획서 S10·S11, 정책서 POL-16·POL-29~32, QA 보고서 `docs/qa/KAN-28/qa-report.md`

## PR 1

### 1. 결론

**merge 가능.** 오늘 브리핑(S10)과 다가오는 일(S11)의 서비스, 도구 2개, API 2개, 시스템 프롬프트 줄이 spec대로 들어갔다. 차단·주요 지적 없음. 문서 1건(R-1)을 고쳤고 제안 2건을 기록했다. Dev 해석 5개는 모두 spec과 맞아 받아들였다. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건.

시작 시점 확인: CI `test`·`ui`·`build` 통과, `MERGEABLE`, base `main`.

### 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | `CLAUDE.md` 구조표 | repo 인계 규칙 | "도구 5개"가 남아 있었다 | "도구 7개", 브리핑 서비스, `harness/`, 전송 표시 포트로 고침 |
| R-2 | 제안 | `briefing_service.py` `today()` | spec 8장 | 브리핑의 "오늘"을 도구 실행 시각으로 다시 계산한다. 시스템 프롬프트의 오늘은 준비 단계 시각이라, 자정을 걸친 메시지 하나 안에서 둘이 하루 다를 수 있다. 실제로는 몇 초 차이라 위험이 낮다 | 기록만. KAN-23 PR 2 레지스트리 실행기에서 `ToolContext.today`를 넘길지 검토 후보 |
| R-3 | 제안 | `assistant_tools.py` `todo_to_dict` | QA 보고서 메모 | 도구 결과의 시각은 `+00:00`, API는 `Z`. 둘 다 ISO-8601 UTC라 문제는 없지만, PR 3 화면이 둘을 섞으면 문자열 비교를 하지 말 것 | 기록만. PR 3 Dev에 전달 |

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 3.1 브리핑·다가오는 일 규칙 | 맞음 | `OPEN`만, 기한 지남/오늘/나머지, 정렬 기한→만든 시각→id, 제목 10개와 `more`, 오늘 포함 7일 |
| 4 도구 (S10, S11 몫) | 맞음 | `get_briefing`, `list_upcoming`(50개, `truncated`, `total`), 결과 형식이 API와 같음(해석 1), StagedTodos 위에서 같은 코드(4.5) |
| 4.6 시스템 프롬프트 | 맞음 | 브리핑 3줄. 반복 2줄은 PR 2(해석 4) |
| 5 API | 맞음 | `GET /v1/todos/briefing`, `/upcoming`. 읽기 UoW, 한도와 무관(POL-16, AC11-5), 결과 상한 없음(W-7), `TodoOut.repeat` 항상 null |
| 8 시계·시간대 | 맞음 (R-2 제안) | KST 날짜, 자정 경계(AC10-2) |
| 9 로그 | 해당 없음 | 새 로그 없음 |
| 10 AC 매핑 (PR 1 몫) | 맞음 | QA 10/10 |
| 11 PR 분할 | 맞음 | 코드 221줄(예상 약 250) |
| 2 의존 방향 | 맞음 | `schemas.py`(어댑터) → `briefing_service`(애플리케이션), 반대 없음. `test_architecture` 통과 |

### 4. Dev 해석 처리

모두 받아들임: 1 도구 결과에도 `repeat: null`(4.3 같은 형식), 2 `RepeatOut` 형식만, 3 50개 경계, 4 반복 프롬프트 줄은 PR 2, 5 `AssistantTools`가 BriefingService를 받거나 직접 만듦(container는 명시적으로 넘김).

### 5. 남은 위험과 merge

- R-2, R-3 기록만.
- merge: squash, 제목 `KAN-28: Today briefing and upcoming todos (PR 1/3) (#20)`. 중간 PR, D-4.

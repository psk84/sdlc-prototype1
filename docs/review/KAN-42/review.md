# KAN-42 spec 리뷰 (스프린트 4)

작성: Review Agent · 2026-12-14 · 기준: spec `docs/specs/KAN-42/spec.md`(G2 승인 11:31), QA 보고서 `docs/qa/KAN-42/qa-report.md`. 이 spec의 Dev PR을 PR마다 절로 더한다.

## PR 2/6 KAN-39 R-14 (PR #29, `agent/dev-KAN-39`, 중간 PR)

### 1. 결론

**merge 가능.** spec 6장 그대로다. 차단·주요·경미 지적 없음. 사람 결정 항목 없음 → D-4 중간 PR 자동 merge 조건을 채운다.

### 2. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 6장 `state.todoSeq` | 맞음 | `loadTodos` 시작 때 `++state.todoSeq`, 응답 뒤 `seq !== state.todoSeq`면 버림. 기존 `todoStatus` 확인 유지 |
| 6장 사용자 바꾸기 | 맞음 | `clearScreen`(사용자 바꾸기 경로)에서 `summarySeq`와 같이 올림 |
| 6장 테스트 | 맞음 | `tests/ui/test_kan39_todo_race.py`, CI만. 고치기 전 커밋에서 실패, 고친 뒤 통과(QA) |
| 8장 매핑 | 맞음 | 이름 `test_r14_` → Allure story `R-14`·KAN-39 |
| 10장 크기 | 맞음 | 코드 +4줄(예상 약 20) |

### 3. 제안

| ID | 내용 | 처리 |
| --- | --- | --- |
| R-1 | 같은 순번 방식이 요약(`summarySeq`), 목록(`todoSeq`), 곧 활동 기록(`activitySeq`)에 세 번 쓰인다. 화면 PR에서 작은 도우미(`latest(name)`)로 묶을 수 있다 | 기록만. 화면 PR(6번째)에서 판단 |

PR에는 COMMENT 리뷰만 남긴다(승인 상태 없음).

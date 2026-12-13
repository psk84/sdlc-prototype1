작성: Review Agent · 2026-12-13 · 대상: PR #17 (`agent/dev-KAN-25`) · 기준: spec `docs/specs/KAN-25/spec.md`(G2 승인), KAN-13 spec 6장, 기획서 AC9-3, 정책서 7-1·POL-23, QA 보고서 `docs/qa/KAN-25/qa-report.md`

## 1. 결론

**merge 가능.** 화면 파일 두 개(`app.js`, `index.html`)와 화면 테스트만 바뀐다. spec 2장 세 항목이 모두 구현됐고 AC25 8개 테스트가 Then을 검증한다. 코드 지적 없음. spec 문구 1건(R-1)을 기획서 AC9-3에 맞게 정리했다(동작 변경 없음). 제안 1건 기록.

시작 시점 확인: CI `test`·`ui`·`build` 통과, `MERGEABLE`, base `main`.

## 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | spec 2.2 | 기획서 AC9-3 | spec이 "끝나면 `renderTodos()`로 다시 그린다"고 했는데, 실패 때 다시 그리면 고치기 줄의 입력값이 지워져 AC9-3과 어긋난다. Dev는 다시 그리지 않고 `disabled`만 풀었다(PR 본문에 적음) | 코드가 기획서와 맞다. spec 문구를 고치고 변경 이력에 "Review 정리(R-1)". Confluence·Notion 사본도 고침 |
| R-2 | 제안 | `app.js` `runTodoAction` | 문서 근거 없음 | 대체 초점 후보(`fallbackIds`)를 요청 전 목록으로 계산한다. 요청 중 비서 답변으로 목록이 바뀌면 초점 후보가 옛 순서일 수 있다(후보가 없으면 목록으로 가므로 깨지지는 않음) | 기록만 |

## 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 1 결정 요약 (R-7 위치, R-9 막기, R-10 키·초점, 서버 변경 없음) | 맞음 | 서버 파일 변경 없음 |
| 2.1 목록 조회 실패 → `#todo-notice`, 401 기존 규칙, 대화 오류는 `#notice` | 맞음 | `loadTodos`만 `showTodoNotice`로 보냄. `handleError`의 401 분기 그대로 |
| 2.2 `todoBusy`, 버튼·탭 막기, 입력칸 안 막음, 클릭 처리기 무시, 메시지 보내기 중 안 막음 | 맞음 (R-1 문구 정리) | `applyTodoBusy`가 `renderTodos`마다 다시 적용되어, 요청 중 비서 답변으로 목록이 다시 그려져도 막힘이 유지됨 |
| 2.3 Enter 저장(조합 중 무시), Esc 취소, 초점 표 7줄 | 맞음 | 조합 검사는 메시지 입력칸과 같은 `isComposing()` 함수를 함께 씀(QA 남은 위험 확인). Enter는 고치기 상태의 `input`에서만 |
| 3 AC25-1~8 | 맞음 | QA 8/8 |
| 4 바뀌는 파일, R-5 테스트 기대 | 맞음 | `#todo-list tabindex="-1"` |
| 6 W-1~3, 7 SQ-1~2 (G2 기본값) | 맞음 | |

## 4. QA 질문 처리

없음.

## 5. 남은 위험과 merge 전 확인

- QA 남은 위험(조합 중 Enter, Safari)은 그대로.
- AC 밖 동작 4가지(PR 본문)는 spec 2장 문장과 어긋나지 않는다: 실패 뒤 다시 그리지 않음(R-1), 없어진 줄의 초점 규칙, 바뀐 것 없는 저장의 초점, 요청 중 키 무시.
- merge 방법: squash, 제목 `KAN-25: Polish todo edit/delete in screen (R-7, R-9, R-10) (#17)`. 이 작업의 하나뿐인 PR이라 마지막 PR(G5, 사람 결정). KAN-28 PR 3보다 먼저 merge.

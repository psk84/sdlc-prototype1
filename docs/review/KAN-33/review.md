작성: Review Agent · 2026-12-13 · 대상: PR #21 (`agent/dev-KAN-33`) · 기준: spec `docs/specs/KAN-33/spec.md`(G2 승인), QA 보고서 `docs/qa/KAN-33/qa-report.md`

## 1. 결론

**merge 가능.** 테스트 코드에 표시를 붙이지 않고 폴더·이름에서 분류하는 hook, 화면 실패 스크린샷, CI 리포트 작업과 PR 댓글이 spec대로 들어갔다. 기존 CI 명령은 그대로다. 차단·주요 지적 없음. 문서 1건(R-1)을 고쳤다. 이 작업의 하나뿐인 PR이라 마지막 PR(G5, 사람 결정).

시작 시점 확인: CI `test`·`ui`·`allure-report`·`build` 통과, base `main`.

## 2. 지적

| ID | 심각도 | 위치 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미(문서) | `CLAUDE.md` | spec 5장 파일 목록 | CLAUDE.md에 리포트 사용법이 없었다 | "테스트 리포트" 줄 더함 |
| R-2 | 제안 | `tests/allure_support.py` `JIRA_KEYS` | SQ-6 | 새 스토리가 생기면 표를 손으로 고쳐야 한다. 빠지면 링크만 없고 테스트는 통과하므로 놓치기 쉽다 | 기록만. 기획 skill(스토리 생성 단계)에 "매핑 표 갱신"을 넣을 후보 |
| R-3 | 제안 | 파이프라인 skill | SQ-7 | QA·reviewer 보고 양식에 리포트 링크 칸 | 파이프라인 원본(sdlc-ax-pipeline)에서 고칠 후보 |

## 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2.1 폴더 → 층 | 맞음 | `LAYERS` 5개, 그 밖은 라벨 없음 |
| 2.2 이름 → 라벨·Jira 링크 | 맞음 | 규칙 ①~④, `AC1-5` 예외, H → KAN-23 |
| 2.3 스크린샷 | 맞음 | `call` 실패만, 예외 삼킴(W-3) |
| 2.4 CI | 맞음 | job 단위 `PYTEST_ADDOPTS`, 결과 아티팩트 2개, `allure-report` 작업 `if: always()`, 둘 다 없으면 실패(W-7), 쓰기 권한은 이 작업만, 같은 repo PR에만 댓글(W-2), Node 22, `allure@3` |
| 3 위험 | 맞음 | 비밀값 없음(AC33-9) |
| 4 AC | 맞음 | QA 10/10 |
| 6·7 W·SQ (G2 기본값) | 맞음 | SQ-3 action 입력 확인, SQ-10 라벨 대체 확인(Dev 보고) |

## 4. 남은 위험과 merge

- QA 남은 위험 그대로.
- merge: squash, 제목 `KAN-33: Allure test report in CI (#21)`. 마지막 PR이라 사람 G5.

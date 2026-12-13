# 스프린트 3 (사이클 3) 작업 기록: 한 일과 할 일

갱신: 2026-12-13 22:20 KST (로컬 세션 Orca, 사람 요청으로 일시 정지). 이어가는 방법은 `docs/HANDOFF.md` 0장(멈춘 지점)과 9장(시작 프롬프트). 이 문서는 **회고(KAN-26)용 시간 기록**과 한 일·할 일 목록이다. 시각은 모두 KST, git 커밋과 PR 시각 기준.

## 1. 한 일 (시간 순)

| 시각 | 단계 | 내용 | 근거 |
| --- | --- | --- | --- |
| 19:19 | 준비 | 스프린트 3 계획 브리핑(HTML) 작성, Confluence 753936 첨부. 사본 `docs/reports/sprint3-brief.html` | HANDOFF 8장 |
| 19:25 | **개입 1: 시작** | 사람 "시작하자". Jira 스프린트 3(id 3) 생성·시작. 다른 세션의 PR #11(EKS 배포)을 KAN-27로 merge | #11, 커밋 19:27 |
| 19:33~19:44 | 기획·설계 | KAN-17 기획(F8~F10, S10~S13, POL-29~36), KAN-22 하네스 설계서. 스토리 KAN-29~32 | #12, #13 |
| 19:37~20:05 | **개입 2: G1 묶음** | "제안대로" (설계 DH-1~DH-8 기본값) | 커밋 20:05 |
| 19:53~20:11 | Spec | KAN-28, KAN-25 spec / KAN-23, KAN-24 spec. spec마다 `docs/specs/<키>/spec.md`, 0장 추적 | #14, #15 |
| 20:05~20:24 | **개입 3: G2 묶음** | "제안대로" (W·SQ 기본값) | 커밋 20:24 |
| 20:14~20:29 | Dev·QA·Review | KAN-24 p95 측정, KAN-25 화면 다듬기 | #16, #17 |
| 20:27~20:29 | **개입 4: G5 묶음 1** | KAN-24, KAN-25 "제안대로" → merge | 커밋 20:29 |
| 20:47 | 문서 | Notion 위치가 "27년도 공부" 아래로 옮겨진 것 반영 (사람 요청) | 커밋 20:47 |
| — | 조사 | GitHub Copilot 활용 가능성 조사 (사람 요청). 결론: 지금은 불가, 구독 여부 질문 중 | HANDOFF 0-5 |
| 20:53~21:04 | Dev·QA·Review | KAN-23 PR 1: 루프 구조 H-11, 전송 표시 409, Alembic 0001·0002. 중간 PR → D-4 agent merge | #18 |
| ~21:05 | **개입 5: Allure 결정** | 사람이 Allure 테스트 리포트 제안 → "제안대로"(Allure 3, PR 산출물+PR 댓글, Pages 보류, 이번 스프린트) → KAN-33 생성 | — |
| 21:09~21:13 | Spec | KAN-33 spec. **개입 6: G2** "계속 진행해줘" | #19 |
| 21:11~21:24 | Dev·QA·Review | KAN-28 PR 1: 브리핑·다가오는 일 API, 도구 2개. 중간 PR → D-4 agent merge | #20 |
| 21:21~21:33 | Dev·QA·Review | KAN-33 Allure CI(`allure-report` 작업). **개입 7: G5** "merge해줘" | #21 |
| 21:44~22:04 | Dev·QA·Review | KAN-23 PR 2: 레지스트리, 정책 판단, 결과 상한, 활동 기록(0003), 90일 보관. QA 19개 추가, 결함 0 | #22 |
| 22:04 | **개입 8: G5** | "머지해줘 그리고 다음작업 진행하자" → merge, **KAN-23 완료** | main 6b1ab03 |
| 22:05~22:10 | Dev | KAN-28 PR 2 시작. 커밋 3개(반복 규칙, 0004, TodoService) | 브랜치 `agent/dev-KAN-28-2` |
| 22:10 | **세션 교체** | 사람 요청으로 정지, 기록 남김(이 문서, HANDOFF 0장) | 커밋 22:15 |

요약: 시작부터 정지까지 약 2시간 45분. 개발 PR 9개 중 7개 merge(#16, #17, #18, #20, #21, #22 + spec·기획 PR #12~15, #19). 사람 개입 8번. QA 결함 0건. Review 지적은 모두 경미·제안(각 `docs/review/<키>/review.md`).

## 2. 산출물 위치

| 무엇 | repo |
| --- | --- |
| 기획 | `docs/planning/01-requirements.md`, `01-policy.md`, `02-benchmark.md` |
| 하네스 설계 | `docs/design/harness.md` |
| spec | `docs/specs/KAN-23`, `KAN-24`, `KAN-25`, `KAN-28`, `KAN-33` / `spec.md` |
| QA 보고서 | `docs/qa/<키>/qa-report.md` (KAN-23은 PR 1·PR 2 절, KAN-28은 PR 1 절) |
| 리뷰 보고서 | `docs/review/<키>/review.md` |
| 성능 기준 | `docs/perf/README.md` |
| 계획 브리핑 | `docs/reports/sprint3-brief.html` |

## 3. 할 일

| 순서 | 작업 | Gate | 상태 |
| --- | --- | --- | --- |
| 1 | KAN-28 PR 2 반복 할 일: 남은 커밋 4(도구·오류 코드·프롬프트), 5(API·TodoOut.repeat) → PR → G3 → QA → G4 → Review → D-4 merge | 자동(D-4) | 🔄 HANDOFF 0-3 |
| 2 | KAN-28 PR 3 화면(오늘 요약, 다가오는 일 탭, 반복 표시) | **사람 G5** | ⏳ |
| 3 | KAN-28·KAN-29~32 상태 정리, 상태 문서 갱신 | — | ⏳ |
| 4 | 회고 KAN-26 (이 문서 1장 시간표 사용, 세션 교체 1번 포함) + SDLC-25 메모 34 | 사람 확인 | ⏳ |
| 5 | 스프린트 3 종료(Jira), 결과 보고서 여부는 사람에게 질문 | 사람 | ⏳ |

사람 답 대기: GitHub Copilot 구독 여부. 하네스 다음 증분 후보와 보안 메모는 HANDOFF 0-5.

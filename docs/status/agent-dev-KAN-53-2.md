# agent/dev-KAN-53-2 (KAN-53, PR #53)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝, G5 대기 (2026-12-15). 리뷰 결론 merge 가능 |
| 바뀐 것 | 설계·초안 문서 넷: `docs/design/login-r2.md`(`AC23-3`), `docs/design/usage-ledger-r12.md`(`AC23-5`), `docs/legal/privacy-policy-draft.md`·`docs/legal/terms-draft.md`(`AC23-4`). `tests/allure_support.py` `JIRA_KEYS`에 `"AC23": "KAN-53"` 한 줄과 매핑 단위 테스트 한 줄. `app/` 변경 0줄 |
| 테스트 | CI 명령(`-m "not ui and not perf"`) 1785 passed, 3 skipped (main 기준 1784 passed, 3 skipped에 매핑 단위 테스트 1개), 커버리지 99.43%. CI `ui` 407 passed. PR #53 3d26e9f에서 CI test·ui·allure-report 모두 통과. 문서 검사 인수 테스트 `tests/acceptance/test_ac23_docs.py`는 QA 몫 |
| QA | `AC23-3`~`AC23-6` 4/4 통과(문서 구조 검사), 결함 0, spec 질문 0, 하네스 요청 0. `tests/acceptance/test_ac23_docs.py` 7개, 변이 16/16 잡음. CI 명령 1792 passed, 3 skipped, 커버리지 99.43%. CI(1529b4f) test·ui·allure-report 모두 성공(test 1792 passed, ui 407 passed). 보고서 `docs/qa/KAN-53/qa-report-pr6.md` |
| 리뷰 | **merge 가능.** 차단 0, 주요 0, 경미 3(R-1~R-3, Review 커밋에서 고침), 제안 4(R-4~R-7, 기록만). Dev 해석으로 spec을 고친 수 0. 처리방침 대조 표 아홉 행 모두 정책서와 같음, 보관·삭제 주장 코드와 맞음, 모델 이름 `rg -i` 없음, `app/` diff 0줄, 원가 계산 검산 맞음. 로컬 1792 passed, 3 skipped, 커버리지 99.43%. 보고서 `docs/review/KAN-53/review-pr6.md` |
| 남은 일 | G5: merge는 리드·사람. PR 5와 겹치는 `JIRA_KEYS` `"AC23"` 줄 정리(리드 ①) |
| 보고서 | `docs/qa/KAN-53/qa-report-pr6.md`, `docs/review/KAN-53/review-pr6.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | 처리방침 대조 표에서 정책서에 값이 없는 항목(사용자 ID, 대화, 알림, 사용량, 아침 브리핑 설정, 푸시 등록의 시간 기준, 통화 기록의 상대 번호·기록 자체·열람 기록)은 "정책서에 정하지 않음"으로 적고 열린 질문에 올림. KAN-54·KAN-56 spec의 보관 동작은 근거 칸에 "spec 값, 정책서에 없음" | 사람 결정 (KAN-53 spec 19.2 P-1, G2 검토 P-5) | spec 11.3, W-9 |
| 2026-12-15 | 로그인 추천(제안): 1단계 메일 일회용 코드 + 서버 세션 쿠키, 2단계 패스키. 이어받기는 운영자 한 번 연결(계정 `user_id` = 지금 문자열) | 사람 결정 (Q-42, R2 전, G2 검토 G-19) | `docs/design/login-r2.md` 4·6장 |
| 2026-12-15 | 사용량 원장 추천(제안): `usage_daily`를 간격 작업이 어제·오늘 이틀치 다시 계산해 덮어씀(경합 없음), 푸시 건수만 보낸 자리에서 더함 | 리드 ② (R12 spec 때) | `docs/design/usage-ledger-r12.md` 2·4장 |
| 2026-12-15 | 코드에서 찾은 사실: 활동 기록 90일 지우기는 그 사용자가 메시지를 보낼 때만 돈다. 쓰지 않는 사용자의 기록은 90일을 넘겨 남을 수 있음 | 사람 결정 또는 리드 ② (처리방침 게시 전) | `app/application/harness/activity.py` `save`, 처리방침 초안 3장·열린 질문 3 |
| 2026-12-15 | 코드에서 찾은 사실: 승인 요청 행은 만료 뒤에도 지우지 않는다(정책서에 보관 기간 없음). 대조 표 아홉 항목 밖이라 처리방침 초안 2장 아래 표와 열린 질문 1에 적음 | 사람 결정 (P-1에 더함) | `repositories.py`에 지우는 코드 없음 |
| 2026-12-15 | `JIRA_KEYS` `"AC23": "KAN-53"` 줄은 PR 5(`agent/dev-KAN-53-1`)도 더할 수 있다. 겹치면 줄 단위로 하나만 남김 | 리드 ① | spec 2장, 14.4 |
| 2026-12-15 | KAN-54·KAN-56이 merge되어 테이블·보관 동작이 spec과 달라지면 로그인 문서 1장 표와 처리방침 대조 표 근거 칸을 맞추는 후속 커밋 | 리드 ① | spec 17장 "순서" |
| 2026-12-15 | 리뷰 정리: 로그인 문서의 `cryptography`·`static/sw.js`를 "KAN-54 spec 예정"으로(R-1·R-2), 원장 5장 식 표기(R-3). 제안 R-4~R-7은 보고서에만 | 리드 ① | `docs/review/KAN-53/review-pr6.md` 2장 |

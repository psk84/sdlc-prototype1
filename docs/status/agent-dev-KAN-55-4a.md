# agent/dev-KAN-55-4a (KAN-55, PR 4a, PR #61)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev, 2026-12-15. 평가 세트 E-23~E-29와 경로 검사(`AC26-9`). QA D-1 수정함, 다음은 QA 재확인 |
| 테스트 | 로컬 CI 명령(`-m "not ui and not perf and not pg" --cov --cov-fail-under=85`): 2545 passed, 3 skipped(live), 2 xfailed(`brief`·`call` 경로, PR 4b), 커버리지 99.48%. `uv run pytest tests/harness_eval`: 32 passed, 2 xfailed. CI(`ba289fd`): `test` 2545 passed·3 skipped·2 xfailed, `pg` 182 passed, `ui` 407 passed, `allure-report` success |
| QA | 2026-12-15, `origin/main` `facd109`(KAN-56 9c #60)를 합침(충돌 없음). `tests/harness_eval/test_qa_ac26_9_eval_set.py` 49개: 48 통과, **1 실패(D-1 경미: 실행기 `Expect.reminders` 비교가 할 일 여럿일 때 정렬 기준이 달라 맞는 기대를 틀렸다고 함, Dev에 되돌림)**. E-23~E-29 spec 5.6.3 표대로, 기대 변이 28/28, 앱 코드 변이 평가 세트 9/12·QA 포함 10/12(못 잡은 둘은 기존 테스트가 잡음), 가짜 LLM만·네트워크 0·모델 이름 없음. 로컬 CI 명령 2731 passed·1 failed·3 skipped·2 xfailed, 커버리지 99.49%, `pg` 236 passed. CI(`4e5d50e`): `test` failure(1 failed = D-1), `pg` 236 passed, `ui` 407 passed, `allure-report` success. G4 미충족(D-1). 보고서 `docs/qa/KAN-55/qa-report.md` "PR 4a" |
| D-1 수정 | 2026-12-15, Dev. `runner.py` `Run.check`가 `Expect.reminders`의 실제값과 기대값을 같은 키 `_reminder_key`(제목, 상태 None은 문자열보다 앞)로 정렬. QA 재현 테스트 `test_ac26_9_reminders_expectation_for_several_todos_ignores_order` 통과(QA 테스트는 바꾸지 않음), 키 단위 테스트 `test_ac26_9_reminder_key_orders_none_state_and_shared_title_prefixes` 추가. 로컬 CI 명령 2733 passed·3 skipped·2 xfailed, 커버리지 99.49%. CI(`e79a50a`): `test` 2733 passed·3 skipped·2 xfailed, `pg` 236 passed, `ui` 407 passed, `allure-report` success. 다음은 QA 재확인 |
| 리뷰 | 2026-12-15, Review. 0단계 G4 재확인: `test_qa_ac26_9_eval_set.py` 49 passed, D-1 닫힘(QA 보고서 "D-1 재확인" 줄). 결론 **merge 가능**(중간 PR, D-4). 경미 R-14(spec 5.6.3 E-27 "대화로 완료" 문구, 리드 ①), R-15(`StreamSend.todos_changed` 기대, E-23 true·E-24 false, QA 제안 채택, 리뷰 ②) 처리. 차단·주요·사람 결정 0. 로컬 CI 명령(R-15 뒤) 2733 passed·3 skipped·2 xfailed, 커버리지 99.49%. 리뷰 커밋 CI는 PR 댓글에. 보고서 `docs/review/KAN-55/review.md` "PR 4a" |
| 새 테스트 | `tests/harness_eval/test_eval.py::test_eval[E-23]`~`[E-29]`, `test_ac26_9_each_new_path_has_two_scenarios[stream\|reminder\|brief\|call]` |
| 실행기 | `StreamSend`·`SetReminder`·`RunReminders` 단계, `Expect.reminders`·`llm_calls`·`messages`, `Scenario.path`(spec 5.6.2). `notices`는 사용자의 모든 대화를 센다(알림 확인이 새 대화를 만들 수 있어서) |
| 마이그레이션 | 없음 |
| `app/` 변경 | 0줄(spec 예상 0). 테스트 +248 −11, D-1 수정 +22 −3 |
| 통화 도구 | 이 PR 시나리오는 통화 도구를 쓰지 않는다(E-32~E-35는 PR 4b). base는 `origin/main` `61dce03` |
| 남은 일 | G3(CI), QA. PR 4b에서 E-30~E-35와 `brief`·`call` xfail 지우기 |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | spec 16장 작업 순서에 PR 4a 단계가 없어 ① 실행기 + 스트림 E-23~E-25 ② 알림 E-26~E-29 ③ 경로 검사로 커밋함 | 리드 ① | 커밋 3개 |
| 2026-12-15 | E-27 "API로 알림 → 완료": 할 일 완료 API가 없어 완료는 대화(`complete_todo`)로 함 | 리드 ① | spec 5.6.3 |
| 2026-12-15 | `Expect.notices`가 실행기가 만든 대화만이 아니라 사용자의 모든 대화(`GET /v1/conversations`)를 세게 바꿈. API로 정한 알림은 대화가 없으면 새 대화에 쓰이므로(KAN-49 W-9) E-28 "알림 메시지 0"이 헛되이 통과하지 않게. 기존 E-01~E-22 결과 같음 | 리드 ① | `runner.py` `check` |
| 2026-12-15 | E-29는 승인 요청·`SCHEDULED` 없음에 더해 31분 뒤 확인까지 돌려 알림 메시지 0을 봄(spec 표보다 한 단계 더) | 리드 ① | spec 5.6.3 |
| 2026-12-15 | `RunReminders`는 확인 앞뒤 가짜 LLM 호출 수가 같은지도 검사(사용자 없는 턴 없음) | 리드 ① | spec 5.6.2 `llm_calls` |
| 2026-12-15 | QA 제안(막지 않음): 변이 M11(`done`의 `todos_changed`)을 평가 세트가 못 잡음. `StreamSend`에 `todos_changed` 기대를 더할지. 지금은 `test_ac22_streaming.py`가 잡음 | 리드 ② | QA 보고서 PR 4a 4장 |
| 2026-12-15 | Review 정리(R-14): spec 5.6.3 E-27 "API로 알림 → 완료"를 "대화로 완료(`complete_todo`, 할 일 완료 API는 없음)"로 | 리드 ① | spec 변경 이력, Confluence·Notion 사본 맞추기 필요 |
| 2026-12-15 | QA 제안(M11) 채택(R-15): `StreamSend`에 `todos_changed` 기대, E-23 true·E-24 false. 평가 세트 앱 변이 9/12 → 10/12 | 리드 ② (리뷰 결정) | `69ee506` |

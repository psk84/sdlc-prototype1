# agent/dev-KAN-55-4a (KAN-55, PR 4a, PR #61)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev, 2026-12-15. 평가 세트 E-23~E-29와 경로 검사(`AC26-9`). 다음은 G3 확인 뒤 QA |
| 테스트 | 로컬 CI 명령(`-m "not ui and not perf and not pg" --cov --cov-fail-under=85`): 2545 passed, 3 skipped(live), 2 xfailed(`brief`·`call` 경로, PR 4b), 커버리지 99.48%. `uv run pytest tests/harness_eval`: 32 passed, 2 xfailed. CI(`ba289fd`): `test` 2545 passed·3 skipped·2 xfailed, `pg` 182 passed, `ui` 407 passed, `allure-report` success |
| 새 테스트 | `tests/harness_eval/test_eval.py::test_eval[E-23]`~`[E-29]`, `test_ac26_9_each_new_path_has_two_scenarios[stream\|reminder\|brief\|call]` |
| 실행기 | `StreamSend`·`SetReminder`·`RunReminders` 단계, `Expect.reminders`·`llm_calls`·`messages`, `Scenario.path`(spec 5.6.2). `notices`는 사용자의 모든 대화를 센다(알림 확인이 새 대화를 만들 수 있어서) |
| 마이그레이션 | 없음 |
| `app/` 변경 | 0줄(spec 예상 0). 테스트 +248 −11 |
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

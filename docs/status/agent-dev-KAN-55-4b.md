# agent/dev-KAN-55-4b (KAN-55, PR 4b, PR #70)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev, 2026-12-16. 평가 세트 아침 브리핑 E-30·E-31·E-36, 연습 통화 E-32~E-35, 경로 검사 `brief`·`call` xfail 지움(`AC26-9` 마무리). base `origin/main` `1ea4d36`(KAN-54 8b #68, KAN-56 10b #66 포함) |
| 테스트 | 로컬 CI 명령(`-m "not ui and not perf and not pg" --cov --cov-fail-under=85`): 3680 passed, 3 skipped(live), 914 deselected, 커버리지 99.52% (xfail 0). `uv run pytest tests/harness_eval`: 91 passed. CI(`dd80fc3`): `test` 3680 passed·3 skipped(perf 1 passed), `pg` 439 passed, `ui` 474 passed, `allure-report` success |
| QA | 2026-12-16, `origin/main` `1ea4d36` 그대로(합치기 없음). `tests/harness_eval/test_qa_ac26_9_eval_set.py` 101개(4a 49 + 4b 52) 모두 통과. E-30~E-36 spec 5.6.3 표대로, 4b 나누기(브리핑 3 ≥2, 통화 4 ≥4) 확인, 기대 변이 33/33, 앱 코드 변이 평가 세트 8/9·QA 포함 9/9(못 잡은 B4 W-10은 QA 기대 변이와 기존 KAN-54 테스트가 잡음), 가짜 LLM·연습 통화 어댑터만·네트워크 0. Dev가 바꾼 QA 검사 둘 다시 봄: 4a 나누기 검사는 그대로 유효, xfail 검사는 `..._have_no_xfail_after_pr_4b`와 `..._pass_with_two_and_fail_with_one[brief\|call]`로 바꿈(`brief` 하나로 줄기·꼭 2개 경계 추가). 결함 0, spec 질문 0, 하네스 요청 0. 로컬 CI 명령 3732 passed·3 skipped(live)·xfail 0, 커버리지 99.56%. CI(`c6ab381`): `test` 3732 passed·3 skipped, `pg` 439 passed, `ui` 474 passed, `allure-report` success. **G4 충족**(AC26-9 통과, 열린 결함·질문·하네스 요청 0, CI 통과). 보고서 `docs/qa/KAN-55/qa-report.md` "PR 4b" |
| 리뷰 | 2026-12-16, Review. 결론 **merge 가능**(중간 PR, D-4). 경미 R-16(spec 5.6.3 E-30·E-31 나눔과 E-36 줄, 5.6.1·16장 id 범위, 리드 ①), R-17(모델의 통화 도구 판단은 `live` 몫이라는 5.6.3 메모, 리드 ①, `live` 시나리오는 후속 후보) 처리, spec 문구만. Dev 차이 1~5 모두 동의. `calling_enabled=True`는 평가 세트 폴더 픽스처에만(새는 곳 없음), 가짜 LLM·연습 통화만, `conftest.py`의 주입 문장은 기존 시험 자료. 차단·주요·사람 결정 0. 로컬 CI 명령 3732 passed·3 skipped(live)·914 deselected, 커버리지 99.56%. 리뷰 커밋 CI는 PR 댓글에. 보고서 `docs/review/KAN-55/review.md` "PR 4b" |
| 새 테스트 | `tests/harness_eval/test_eval.py::test_eval[E-30]`~`[E-36]`, `test_ac26_9_each_new_path_has_two_scenarios[brief\|call]`(xfail 없는 실제 검사) |
| 실행기 | 단계 `SetBrief`(API `PUT /v1/morning-brief`), `RunBriefs`(`container.morning_briefs.run_due()`), `RunCalls`(`container.calls.run_due()`). 셋 다 앞뒤 가짜 LLM 호출 수가 같은지 본다. 기대 `notice_heads`(모든 대화의 알림 첫 줄), `calls`(통화 행 (상태, 끝난 까닭)), `placed_calls`(연습 어댑터 `place` 수), `first_call_lines`(건 통화의 첫 줄). 평가 세트 `settings`에 `calling_enabled=True`(연습 통화만) |
| 진입점 이름 | 브리핑 `MorningBriefService.run_due`(KAN-54 8b), 통화 도구 `request_call`(`call_rules.CALL_TOOL`), 금지 용도 `call_rules.FORBIDDEN`(E-33은 "광고"), 고지 문장 "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."(KAN-56 spec 3.5), 통화 작업 `CallService.run_due`, 연습 어댑터 `container.telephony` |
| 마이그레이션 | 없음 |
| `app/` 변경 | 0줄(spec 예상 0). 테스트 +272 −23(spec 예상 약 200의 약 1.4배), `CLAUDE.md` 가짜 어댑터 표 한 줄(+1 −1) |
| 남은 일 | G3 조건 충족(CI 통과, spec 질문 없음, 분할 계획 안). 다음은 QA |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | spec 16장에 PR 4b 작업 순서가 없어 ① 실행기 브리핑 + E-30·E-31(+`brief` xfail 지움) ② 실행기 통화 + E-32~E-35(+`call` xfail 지움) ③ E-36·`CLAUDE.md` 사용법 ④ 상태 파일로 커밋함. xfail은 시나리오가 생기는 커밋에서 지워야 strict XPASS 실패가 안 난다 | 리드 ① | 커밋 4개 |
| 2026-12-16 | E-31 "끔(또는 `OPEN` 없음)"을 둘로: E-31 켰다가 끔, E-36 켬 + `OPEN` 없음(완료한 할 일만, W-11). spec 표의 "또는"을 둘 다 시나리오로 둠(id는 표 끝 E-35 다음) | 리드 ① | spec 5.6.3 E-30·31 줄 |
| 2026-12-16 | QA 파일 `test_qa_ac26_9_eval_set.py`의 4a 시점 검사 둘을 4b에 맞춤: `..._pr_4a_adds_...`는 E-29까지만 보게(4b 시나리오 제외, 4a 몫 검사는 그대로), `..._are_strict_xfail_until_pr_4b`는 xfail이 없고 `brief`·`call`이 2개 이상으로 통과·하나로 줄면 실패하는지로(함수 이름은 그대로 둠). xfail을 지우라는 spec 5.6.2 때문에 4a 시점 고정 검사가 실패하므로 피할 수 없음 | 리드 ① (QA가 4b QA 때 다시 볼 것) | spec 5.6.2 |
| 2026-12-16 | 평가 세트 `settings`에 `calling_enabled=True`를 넣음(시나리오마다 다른 설정을 줄 길이 없음). `request_call`은 스위치와 상관없이 등록되고 스위치는 요청 검사만 바꾸므로 E-01~E-29 결과 같음(전체 통과) | 리드 ① | `tests/harness_eval/conftest.py` |
| 2026-12-16 | E-32·E-35는 `RunCalls(60)`까지 돌려 "승인 전·거절 뒤 통화 작업이 돌아도 걸지 않음"을 봄(spec 표보다 한 단계 더). E-33 활동 기록 판단은 `ASK`(미리 보기에서 거절되어 결과 코드 `CALL_FORBIDDEN_PURPOSE`), E-35는 `DENY`/`TOOL_DENIED`(규칙 0) — 지금 코드 그대로 | 리드 ① | KAN-56 spec 4.2·4.3 |
| 2026-12-16 | E-34 "요약 알림 메시지 1": 승인 결정 알림("연습 통화를 걸었어요: 정비소")도 알림이라 알림 수는 2. `notice_heads`로 요약 알림("[연습 통화] 정비소 · 문의") 하나와 결정 알림 하나를 따로 봄 | 리드 ① | KAN-56 spec 6.1·6.4 |
| 2026-12-16 | Review R-16: spec 5.6.3에 E-36 줄, E-30·E-31 나눔 기록, 5.6.1·16장 4b id 범위 | 리드 ① | 리뷰 4b |
| 2026-12-16 | Review R-17: "모델이 금지 용도 요청에 통화 도구를 부르지 않음"(KAN-56 spec 20.3 부탁)은 가짜 LLM 평가 세트가 아니라 `live` 몫이라고 spec 5.6.3에 적음. `live` 통화 판단 시나리오는 없음 → 후속 티켓 여부 리드 결정 | 리드 ① (후속 후보) | 리뷰 4b, QA 4b 3장 참고 |
| 2026-12-16 | 로컬 변이 확인(되돌림, 커밋 안 함): 브리핑 하루 한 번 깨기·켬 무시·빈 브리핑 보내기, 통화 규칙 0 없애기·고지 문장 바꾸기·금지 용도 검사 없애기·승인 뒤 걸지 않기·`request_call` 거절 — 모두 평가 세트가 실패로 잡음. "켠 날 시각이 지났으면 그날은 건너뜀"(W-10)은 시나리오가 다음 날 08:00에 확인해 잡지 않음(기존 KAN-54 테스트가 봄) | 기록 | — |

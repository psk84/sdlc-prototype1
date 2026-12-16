# agent/dev-KAN-54-8b (KAN-54, PR 8b)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-16), 결론 merge 가능. G5 대기(중간 PR, D-4) |
| 담은 것 | spec 6.1(`MorningBriefService.run_due`: 후보 읽기 → 사용자마다 쓰기 트랜잭션 하나에서 조건부 갱신으로 그날을 잡고 알림 메시지, `SeqConflictError` 한 번 다시), 6.2(3시간 늦음, 정확히 3시간은 보냄), 6.3(`notices.morning_brief`), 5.3 브리핑 푸시 글(`notices.brief_push`, 본문은 개수만), 6.5(`ReminderJob(service, interval_s, *more)`, 앱 작업이 리마인더 → 아침 브리핑), 6.6(시스템 프롬프트 한 줄), `notice_conversation` 공개. 리뷰 이월: 7b R-1(푸시 보내기에서 한 사용자의 등록 읽기 실패는 로그 한 줄 뒤 다음 사용자로), 8a R-4(설정 저장의 읽기를 PostgreSQL `FOR UPDATE`로). `CLAUDE.md` 가짜 어댑터 표에 아침 브리핑 줄(spec 15.2) |
| AC | `AC25-1`, `AC25-2`, `AC25-3`, `AC25-4`, `AC25-5`(보냄), `AC25-6`, `AC25-7` (Dev 단위·API 테스트. 인수 테스트는 QA) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3451 passed, 3 skipped, 777 deselected, 2 xfailed, 커버리지 99.49%. `-m pg -rs`(로컬 PostgreSQL 16, `TEST_PG_URL`): 369 passed, 건너뜀 0. 화면은 바뀌지 않음 |
| 마이그레이션 | 없음 |
| 크기 | `app/` +222 −20 = 242줄(10개 파일, spec 예상 약 173의 1.40배, 400 미만. 리뷰 이월 R-1·R-4 약 25줄 포함). 커밋 경계: 문장 +40 / run_due(+조립 `container` 한 줄, R-1·R-4) +155 −16 / 작업·조립·프롬프트 +27 −4 |
| QA | 2026-12-16 QA 끝, AC 7/7 통과, 코드 결함 0, 하네스 요청 0, spec 질문 0. Dev `3a4ccf1`, main 그대로(`5de16cc`)라 merge 없음. 인수 테스트 69개 더함: `tests/acceptance/test_ac25_morning_brief.py`에 8b 장 47개(AC25-1~7, W-10~W-16, 6.1 미룸·실패 롤백·100명, 6.5 `*more`·앱 작업 순서·예외 격리, 6.6 프롬프트, 12장 로그), 새 `tests/acceptance/test_ac25_concurrency.py`(`[sqlite]` 10 + `[pg]` 12: 9.4 확인 둘 동시·사용자 여럿·`EMPTY`/`LATE` 한 번·확인과 설정 저장·PostgreSQL 두 세션 순번 충돌 한 번 다시). `not ui and not perf and not pg`: 3508 passed, 3 skipped, 789 deselected, 2 xfailed. `-m pg -rs`(로컬 PostgreSQL 16): 381 passed, 건너뜀 0. ruff 통과. 보고서 `docs/qa/KAN-54/qa-report-8b.md`. CI(`fe260de`): `test` 3508 passed, `pg` 381 passed·건너뜀 0, `ui` 407 passed, `allure-report`·`build` success → **G4 조건 충족** |
| 리뷰 | 2026-12-16 Review: 결론 **merge 가능**(차단 0, 주요 0, 경미 4 R-1~R-4 모두 spec 문구를 리뷰 커밋에서 맞춤, 코드 변경 없음, Dev 해석으로 spec 고친 수 2). 확인: 잡기·메시지가 한 쓰기 트랜잭션, 푸시는 모든 커밋 뒤·보내는 동안 트랜잭션 없음, 3시간 초과만 `LATE`(정확히 3시간 보냄), 사용자별 실패 격리, 로그에 제목·문장·주소 없음, 프롬프트 줄은 비서가 켠다고 말하지 않음. R-1 6.1 ②-1·2 `scheduled`는 ①의 분·`not_yet`은 한국 날짜가 바뀐 경우만·③ `not_yet` 칸(QA 참고 2), R-2 ②-3·6 0행이면 `skipped`, R-3 5.2·12장 `push subscriptions read failed`(7b R-1)·6.4-1·9.3 `get(user, lock=True)`(8a R-4), R-4 9.4 순번 충돌 행을 QA `pg` 테스트로(QA 참고 1)·15.1 프롬프트 테스트 행. Dev 기록할 것 9줄 모두 받아들임. 크기 `app/` 242줄(예상 173의 1.40배). 로컬 `d14eebe`: `not ui and not perf and not pg` 3508 passed, 3 skipped, 789 deselected, 2 xfailed, `-m pg -rs` 381 passed·건너뜀 0. 보고서 `docs/review/KAN-54/review-8b.md` |
| 남은 일 | G5(리드). #66 뒤 main을 합치면 `reminder_job.py`의 `background job error` 줄을 `self._logger`로(리뷰 7장). 화면은 11b |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | `BriefRunResult`에 `not_yet` 칸을 끝에 더함(spec 6.1은 "세지만 로그 없음"). 로그 줄 `morning brief run …`은 spec 12장 여섯 칸 그대로(`not_yet` 제외) | 리드 ① | spec 6.1 ③·12장 |
| 2026-12-16 | 보수적 해석: `LATE`·`EMPTY` 잡기가 0행이면(①과 ② 사이 설정이 바뀜, 다른 확인이 먼저 잡음) `skipped`, 메시지 없음. spec 6.1-3·6은 `True`만 적음 | 리드 ① | spec 6.1 |
| 2026-12-16 | `MorningBriefService(uow_factory, clock, briefing_service=None, notifier=None)`: 8a 호출 그대로, 브리핑 서비스는 없으면 같은 시계로 만듦. `container.morning_briefs`는 `container.briefing_service`·`container.push_notifier`를 넘김. 조립(`container.py` 한 줄)은 API 테스트를 위해 run_due 커밋에 넣음(작업·`main.py`는 셋째 커밋) | 리드 ① | spec 2장·17장 커밋 단위 |
| 2026-12-16 | 기존 테스트 기대 바뀜(I-28), spec 15.1에 없던 줄: `tests/unit/test_time_and_prompt.py::test_system_prompt_has_reminder_rules_after_delete_rule`이 알림 줄 다음 바로 `- 도구 결과에 error가…`를 기대했다. 6.6 "알림 줄들 뒤"에 한 줄이 들어가 그 사이에 새 줄을 기대하도록 고침. 인수 테스트 `test_ac21_reminder_set.py`(알림 줄 묶음만 봄)·`AC10-5`·`test_system_prompt_has_briefing_rules`는 그대로 | 리드 ① (I-28) | spec 6.6·15.1 |
| 2026-12-16 | 7b 리뷰 R-1 반영: `PushNotifier.send`에서 한 사용자의 등록 읽기가 실패하면 WARNING `push subscriptions read failed reason=<예외 이름>`(`app.push`, spec 12장에 없던 줄, 사용자·주소 없음) 뒤 다음 사용자로. 그 사용자는 세지 않음. 리마인더·브리핑 푸시 둘 다 | 리드 ② | 리뷰 7b R-1, 리드 지시 |
| 2026-12-16 | 8a 리뷰 R-4 반영(작아서 넣음): 포트 `MorningBriefRepository.get(user_id, lock=False)`, `update`가 `lock=True`로 읽음(PostgreSQL `SELECT … FOR UPDATE`, SQLite는 SQL에 나오지 않음). 줄이 없을 때는 잠글 것이 없지만 두 저장 모두 "새로 켬"으로 보고 잡기는 조건부라 같은 결과. `pg` 테스트 `TestRacesTwoSessionsPg::test_turn_on_waits_for_an_uncommitted_turn_off_and_starts_tomorrow`(고치기 전 코드로는 실패 확인) | 리드 ② | 리뷰 8a R-4, 리드 지시 |
| 2026-12-16 | 9.4 경합 Dev 테스트 위치: `tests/api/test_morning_brief_run.py`의 `TestRaces`(확인 둘 동시 → 메시지·푸시 1개, 확인과 끄기·시각 바꿈이 겹침, 파일 SQLite + `[pg]`)와 `TestRacesTwoSessionsPg`(확인이 잡은 채 메시지 순번을 기다리는 동안 끄기가 줄을 기다림 → 메시지 1개·`SENT`·꺼짐 / 끄기가 커밋 전이면 확인의 잡기가 기다린 뒤 0행). spec 9.4 첫 줄의 `tests/acceptance/test_ac25_concurrency.py`는 QA 몫이라 비워 둠. 단위 `tests/unit/test_morning_brief_run.py::test_settings_changed_between_read_and_claim_is_skipped`(①과 ② 사이 저장) | 리드 ① | spec 9.4, I-43 |
| 2026-12-16 | 확인 못 함(spec 9.4 그대로): 브리핑 메시지 순번이 다른 파드 메시지와 충돌하는 경우는 단위 테스트(`SeqConflictError` 주입)로만 | 리드 ① | spec 9.4 |
| 2026-12-16 | `CLAUDE.md` 6장 `REMINDER_CHECK_INTERVAL_SECONDS` 설명에 "같은 작업이 아침 브리핑도 확인, 0이면 둘 다 안 보냄"을 더함(사용법, I-38 허용) | 리드 ① | spec 6.5 |
| 2026-12-16 | Review 정리 R-1~R-4(spec 6.1 ②-1·2·3·6·③, 5.2, 6.4-1, 9.3, 9.4 순번 충돌 행, 12장 새 줄, 15.1 행). 동작 변경 없음. spec wiki 사본(Confluence·Notion)에 같은 문구를 옮길 것 | 리드 ① | 리뷰 R-1~R-4 |
| 2026-12-16 | 8a 리뷰 R-4(제안)는 이 PR의 `FOR UPDATE` 읽기로 닫힘 | 리드 ② | 리뷰 8b R-3 |
| 2026-12-16 | #66(KAN-56 10b)과 합칠 때: `ReminderJob`은 `*more`와 `logger_name`을 둘 다 두고 `background job error`는 `self._logger`로(모듈 `logger`가 #66에서 지워짐) | 리드 ① | 리뷰 8b 7장 |

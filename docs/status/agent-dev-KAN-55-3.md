# agent/dev-KAN-55-3 (KAN-55, PR #59)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev, 2026-12-15. PR 3(알림 한도 경쟁 막기, 알림 목록 읽기 로그 줄이기, 알림 색인) 구현 끝 |
| 테스트 | 로컬 CI 명령(`-m "not ui and not perf and not pg" --cov`): 2496 passed, 3 skipped, 564 deselected, 커버리지 99.48%. `-m pg -rs`(로컬 PostgreSQL 16): 156 passed, 0 skipped |
| QA 테스트 | `tests/acceptance/test_qa_ac26_4_reminder_limit_race.py`·`test_qa_ac26_5_reminder_poll_log.py`·`test_qa_ac26_6_reminder_overview_query.py` 66개(SQLite 잡 40, `pg` 26). `AC26-4`·`AC26-5`·`AC26-6` 통과, 코드 결함 0. 로컬 CI 명령: 2536 passed, 3 skipped(live), 커버리지 99.48%. `-m pg -rs`(PostgreSQL 16.15): 182 passed, 건너뜀 0. 이 PR 전 코드(`origin/main` `9c54566`)에서는 QA 테스트 SQLite 15·`pg` 14개 실패(재현). CI(`8c49a1d`): `test` 2536 passed·3 skipped, `pg` 182 passed·건너뜀 0, `ui` 407 passed, `allure-report`·`build` success |
| 새 테스트 | `tests/acceptance/test_ac26_reminder_limit_race.py`(경쟁 6종, `[sqlite]`·`[pg]`), `tests/unit/test_staging_reminder_limit.py`, `tests/unit/test_reminder_quota_lock.py`, `tests/api/test_ac26_reminder_poll_log.py`, `tests/unit/test_ac26_reminder_overview_query.py`, 저장소·마이그레이션 단위 테스트 추가 |
| 마이그레이션 | `0009_todo_user_reminder_index`(down_revision `0008_calls`, KAN-56 PR 9b #58 다음). 사슬 0007 → 0008 → 0009 |
| `app/` 변경 | +254 −27(합 281, 12개 파일) (spec 예상 약 160) |
| 남은 일 | CI 확인, QA(G3), 리뷰 |
| 보고서 | `docs/qa/KAN-55/qa-report.md` "PR 3" 절 |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | 마이그레이션 번호를 `0009_todo_user_reminder_index`(down_revision `0008_calls`)로 함. spec은 0008을 예상했으나 KAN-56 PR 9b(#58)가 먼저 `0008_calls`를 씀. `test_migrations.py` HEAD를 0009로 | 리드 ① | 리드 지시, spec 8.1 |
| 2026-12-15 | `app/` 변경이 spec 예상 약 160줄의 약 1.75배(400줄 아래). 나눈다면 작업 순서 ⑤(로그 줄이기, 약 38줄)를 3b로 뗄 수 있음 | 리드 ③ | PR 본문 "크기" |
| 2026-12-15 | 경쟁 재현 파일은 spec 5.3.4대로 Dev가 `tests/acceptance/`에 둠(PR 2 선례와 같음) | 리드 ① | spec 5.3.4 |
| 2026-12-15 | 대화 적용의 잠금 판단은 묶음의 op만 보고 함(시각만 바꾸는 op도 잠금). 잠그기 전에 행을 읽지 않기 위함 | 리드 ② | `chat_service._apply_groups` |
| 2026-12-15 | 반복 할 일을 끝낼 때(알림이 있으면) 저장 전에 잠금. spec 불변식 "행을 쓰기 전에 잠금"을 autoflush까지 지키기 위함. spec 5.3에 없는 자리 | 리드 ② | `todo_service.complete` |
| 2026-12-15 | 건너뛴 묶음을 `Skipped(group, reason)`으로 넘김(spec 예시대로). 기존 테스트는 준비 코드만 고침 | 리드 ① | `staging.py` |
| 2026-12-15 | `main.py`는 고치지 않음. 필터는 기존 `install_access_log_filter`가 한 번씩 붙임 | 리드 ① | `logging.py` |
| 2026-12-15 | API 한도 초과 응답은 지금 코드대로 400 `INVALID_REQUEST`(메시지만, `detail.code` 없음). spec 표기와 맞출지 | 리드 ① | 경쟁 테스트 |
| 2026-12-15 | spec은 잘못된 `since`를 422로 적었으나 실제는 400. 로그 테스트는 400으로 씀 | 리드 ① | `test_ac26_reminder_poll_log.py` |
| 2026-12-15 | QA 테스트 `test_ac21_reminder_list.py::test_logs_have_no_since_value_or_titles`가 INFO 200 줄을 기대해 준비 코드(`app.request` DEBUG 잡기)만 고침. spec 11.1 목록에 없던 기존 테스트 | 리드 ① | 커밋 ⑤ |
| 2026-12-15 | 반복 이어받기 경쟁 테스트는 끝내는 회차의 알림을 SENT로 둠(세지 않게). 그래야 API로 한도를 채운 상태에서 이어받기 알림이 떨어지는 경우가 생김 | 리드 ① | `test_ac26_4_repeat_carry_drops_reminder_at_apply` |
| 2026-12-15 | `test_ac26_4_api_then_chat_apply`는 "API가 잠금(트랜잭션)을 쥔 채 대화 적용이 시작됨"으로 읽음 | 리드 ① | 경쟁 테스트 |
| 2026-12-15 | QA: spec 4장·5.3.4 "`400 REMINDER_LIMIT`(`detail.code`)"와 5.4 "잘못된 `since` 422"는 KAN-47 5.2·5.5(400 `INVALID_REQUEST`)에 맞춰 문구만 고치면 됨. QA 기대값은 KAN-47로 정함(막지 않음) | 리드 ① | QA 보고서 PR 3 4장 |
| 2026-12-15 | QA: `test_ac23_deploy_check.py`의 uvicorn 기본 로그 설정이 `uvicorn.access` 수준을 WARNING으로 남겨, 뒤에 도는 접근 로그 테스트가 줄을 못 받아 "버림" 검사가 헛되이 통과할 수 있음. QA 파일은 수준·전파를 되돌림. CLAUDE.md 가짜 어댑터 표에 한 줄 더할지 | 리드 ① (막지 않음) | QA 보고서 PR 3 4장 |
| 2026-12-15 | QA: 사용자 하나뿐인 DB에서는 `ANALYZE` 뒤 플래너가 기존 `ix_todos_reminder_due`를 고름. 사용자 여럿이면 새 색인. 결함 아님(남은 위험) | 리드 ② (정보) | QA 보고서 PR 3 5장 |

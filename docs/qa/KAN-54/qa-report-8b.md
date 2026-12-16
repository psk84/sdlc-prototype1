# KAN-54 QA 보고서 — PR 8b (아침 브리핑 보내기)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영, 8a Review 정리 R-1~R-3 포함) 5.1~5.3(브리핑 푸시), 6.1~6.3·6.5·6.6, 9.4(브리핑 줄), 10장, 12장, 14장, 15장 `AC25-1`~`AC25-7` 행, 17장 8b 행, 18장 W-7·W-10~W-16. 기획서 S25 `AC25-1`~`AC25-7`, 정책서 POL-67·POL-66·POL-31(바뀐 문장)·POL-16·POL-17·POL-2. 참고 spec: KAN-47 6.3(메시지를 남길 대화)·6.4(알림 문장)·6.5(확인 작업), KAN-28 3.1·4.3(오늘 브리핑).

## PR 8b KAN-54 PR #68 (`agent/dev-KAN-54-8b`)

대상 Dev 마지막 커밋 `3a4ccf1`(base main `5de16cc`). QA 동안 main이 움직이지 않아(#66·#67 아직 merge 전) merge하지 않았다. 마이그레이션 없음.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/api/test_morning_brief_run.py`, `tests/api/test_morning_brief_startup.py`, `tests/unit/test_morning_brief_*`, `tests/unit/test_brief_notices.py` 등)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API, 하네스(FixedClock, FakeLlm, FakePush, `db`·`pg_url`·`pg_admin` fixture, `tests/pg.py`의 `hold_message_insert`·`wait_for_lock_wait`), PR 본문 "QA에 넘길 것"과 CLAUDE.md "아침 브리핑 보내기" 줄(`container.morning_briefs.run_due()`, `BriefRunResult`, `MorningBriefService(uow_factory, clock, briefing_service, notifier)`, `uow.morning_briefs.get`, `BriefResult`), spec 6.5의 `ReminderJob(service, interval_s, *more)`만 썼다. 생성자·결과 칸 이름은 `inspect.signature`·`dataclasses.fields`로만 확인했다. 기대 문장은 spec 6.3·5.3을 QA가 따로 옮긴 도우미(`expected_text`, `expected_push_body`, 같은 시각 `GET /v1/todos/briefing`에서 만듦)와 spec의 예 문장 그대로로 정했다.

### 1. 결론

**8b 범위 AC 7개 모두 통과. 새 인수 테스트 69개(로컬 57 + `pg` 12), 실패 0, 코드 결함 0, 하네스 요청 0, spec 질문 0, CI 모두 success(7장) → G4 조건 충족. 리뷰는 리드가 시작한다.**

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 정한 시각이 지나면 가장 최근 대화에 브리핑 notice 하나, 내용은 6.3 예 문장, 같은 시각 `GET /v1/todos/briefing`과 개수·제목 같음 | 통과. 대화 둘(A 오래됨, B 최근)이면 B에만. `ai_generated == false`, LLM 호출 수·오늘 `role=user` 수 그대로, `last_result == SENT` | `test_ac25_1_brief_is_left_in_latest_conversation_with_todays_briefing` |
| "가장 최근"은 마지막 메시지 시각 (KAN-47 6.3-2), 보낸 뒤 대화 시각 갱신(6.1-10) | 통과. 나중에 만든 B보다 A에 메시지가 더 최근이면 A에. 보낸 뒤 A가 목록 맨 위, `last_message_at`이 보낸 시각 | `test_ac25_1_latest_means_last_message_not_last_created` |
| 대화가 없으면 새 대화 | 통과. 제목 "새 대화", 그 안에 브리핑 하나뿐 | `test_ac25_1_user_without_conversation_gets_a_new_conversation` |
| 하루 한도 그대로 (POL-16) | 통과. 99개 보낸 뒤 브리핑 → 100번째 201, 101번째 429 | `test_ac25_1_daily_limit_is_untouched` |
| LLM 맥락 밖·활동 기록 없음 (W-15, 6.1) | 통과. 다음 턴 LLM 메시지에 브리핑·제목 없음, `GET /v1/activities` 비어 있음 | `test_ac25_1_brief_is_not_in_llm_context_and_leaves_no_activity` |
| 다른 사용자 할 일 섞이지 않음 | 통과. bob 할 일 없음, 켜지 않은 bob은 받지 않음 | `test_ac25_1_other_users_todos_are_not_in_the_brief` |
| 6.3 문장 형식 | 통과. 0개 묶음(`기한 지남 0개`, 쌍점 없음), 기한 지남 12개(10개 + ` 외 2개`), 오늘 마감 11개(` 외 1개`), 앞날 기한은 남은 일 | `test_ac25_1_brief_text_follows_spec_6_3` (4) |
| 하루 한 번, 다음 날 다시 (AC25-2) | 통과. 같은 날 08:00:05 두 번·09:00·10:59·14:00 → 메시지·푸시 하나, 두 번째부터 결과 모두 0. 12-14 07:59:59 없음, 08:00:05 둘째(그날 브리핑: 기한 지남 3개), `tag` `brief-2026-12-13`·`brief-2026-12-14` | `test_ac25_2_second_run_the_same_day_sends_nothing`, `test_ac25_2_next_day_at_0800_sends_again` |
| 동시 확인 (AC25-2, 9.4 첫 줄) | 통과(파일 SQLite·PostgreSQL). 서비스 둘이 `Barrier` 뒤 → 사흘 연속 날마다 메시지·푸시 1, 합 `sent == 1`, `SENT`. 사용자 여섯·확인 2·4개 → 사용자마다 1. `EMPTY`·`LATE`도 한 번만 셈 | `test_ac25_concurrency.py::test_ac25_2_two_runs_send_once`, `..._many_users_many_runs_each_get_one` (2), `..._two_runs_mark_a_skipped_day_once` (2), 각 `[sqlite]`·`[pg]` |
| `OPEN` 0개면 보내지 않음 (AC25-3, W-11) | 통과. `DONE`만 → `EMPTY`, 메시지·푸시 없음. 09:00에 할 일이 생겨도 그날 0. 다음 날 보냄. 할 일이 아예 없으면 대화도 만들지 않음 | `test_ac25_3_*` (2) |
| 켜지 않은 사용자 (AC25-4) | 통과. 줄 없음·`false`·켰다 끈 사용자는 할 일·등록이 있어도 08:00:05·11:00·14:00 확인 모두 결과 0, 메시지·푸시 없음 | `test_ac25_4_users_who_did_not_turn_it_on_get_nothing` |
| 07:30에 보냄 (AC25-5) | 통과. 07:29:59 0개, 07:30:05 1개, 정확히 07:30:00도 보냄. alice 07:30·bob 09:00(10:00에서 바꿈)이 각자 시각에 자기 대화로. 시각 전 늦춤은 새 시각에, 보낸 뒤 늦춤은 그날 다시 안 보냄(다음 날 새 시각). 지나서 켜면 다음 날부터(W-10) | `test_ac25_5_brief_is_sent_*` (2), `..._each_user_gets_their_own_time_only`, `..._moving_time_*` (2), `..._turning_on_after_the_time_sends_from_tomorrow` |
| 늦음 (AC25-6, 6.2, W-13·W-14) | 통과. 10:30·정확히 11:00:00 보냄(문장 같음, 늦음 표시 없음), 11:00:01·11:30 `LATE`(메시지·푸시 없음), 그날 다시 안 보내고 다음 날 08:00:05 보냄 | `test_ac25_6_late_check_sends_within_three_hours_only` (4), `..._skipped_late_day_sends_again_next_morning` |
| 서버 시작 (AC25-6, 6.5) | 통과. 파일 SQLite·간격 3600으로 lifespan을 10:30에 켜면 2초 안에 브리핑 1개, 11:30이면 `LATE`·메시지 없음. 간격 0이면 아무것도 안 감 | `test_ac25_6_server_start_sends_late_brief_or_skips` (2), `..._check_interval_zero_sends_nothing_at_start` |
| 개수만 담은 푸시 (AC25-7, 5.2·5.3, W-7) | 통과. 등록 둘 → 등록 순서대로 하나씩, `kind brief`, 제목 `AI 비서 아침 브리핑`, 본문 `오늘 할 일 5개: 기한 지남 1, 오늘 마감 2, 남은 일 2`, `tag brief-2026-12-13`, 대화 id = 브리핑 대화, 칸 여섯뿐·`v == 1`, `ttl_s 10800`, `urgency normal`. 페이로드에 할 일 제목·브리핑 문장 없음 | `test_ac25_7_counts_only_push_goes_to_each_registration` |
| 푸시 대상·실패 (AC25-7, POL-66, W-6) | 통과. 등록 없는 사용자는 메시지만, 켜지 않은 bob 등록으로는 안 감. `GONE` 등록은 지우고 `FAILED`는 남김, 메시지·`SENT` 그대로, 다음 날은 남은 등록에만. 키 없음(`FakePush(available=False)`)은 메시지만, 등록 409. `EMPTY`·`LATE`·미룸은 푸시 없음 | `test_ac25_7_no_push_without_registration_*`, `..._push_failures_keep_the_brief`, `..._push_unavailable_still_leaves_the_brief`, `..._no_push_when_skipped_late_or_deferred` |
| 커밋 뒤 푸시, 트랜잭션 안 쥠 (5.1-1, 14장) | 통과. 파일 SQLite에서 `send` 안의 다른 연결이 이미 브리핑 메시지와 `SENT`를 읽고, 쓰기 트랜잭션을 바로 연다 | `test_ac25_7_push_goes_after_the_brief_is_committed` |
| 답하는 중이면 미룸 (W-12, 6.1-4) | 통과. 전송 표시가 살아 있으면 `deferred`, 그날 잡지 않음. 90초 지나면 다음 확인에서 보냄 | `test_ac25_1_brief_waits_while_an_answer_is_in_progress` |
| 실패와 롤백 (6.1 "잡기와 메시지 저장이 한 트랜잭션") | 통과. alice 메시지 저장만 실패시키면 alice `last_*` 없음·메시지·푸시 없음, 결과 `sent=1, failed=1`, WARNING `morning brief failed user=alice reason=RuntimeError`, bob은 받음. 다음 확인에서 alice도 받음 | `test_ac25_1_failure_rolls_back_that_user_and_others_still_get_it` |
| 한 번에 100명 (6.1 ①) | 통과. 07:30 사용자 100명 + 08:00 `a-late` → 첫 확인 100명(`a-late`는 이름이 앞서도 시각 순으로 밀림), 둘째 확인 1명, 셋째 0 | `test_ac25_1_more_than_100_due_users_are_finished_on_the_next_check` |
| 확인과 설정 저장 (9.4 둘째 줄) | 통과(파일 SQLite·PostgreSQL). ①과 ② 사이 끄기·늦춤·지난 시각으로 당김 → 그 확인은 보내지 않음(`sent 0`, `skipped + not_yet == 1`), 끄기·늦춤은 그날 안 잡힘(늦춘 09:00에는 보냄), 07:30 당김은 저장이 `SET_AFTER`. 확인이 먼저면 끄고 켜고 늦춰도 `SENT` 그대로. 실제 동시(5회): 끝은 늘 꺼짐, 메시지 있으면 `SENT`·없으면 그날 안 잡힘 | `test_ac25_concurrency.py::test_ac25_2_settings_saved_between_read_and_claim_win` (3), `..._run_first_then_save_keeps_the_sent_day`, `..._run_and_turn_off_together_never_disagree`, 각 `[sqlite]`·`[pg]` |
| 순번 충돌 한 번 다시 (6.1, 9.4 "다른 파드의 메시지와 충돌") | 통과(PostgreSQL 두 세션). 다른 세션이 그 대화의 다음 순번 notice를 붙잡은 채 → 확인이 기다림 → 상대 커밋이면 충돌 뒤 다시 해서 그다음 순번에 브리핑 1, `sent 1`·`SENT`. 상대 되돌림이면 그 순번에 1 | `test_ac25_concurrency.py::test_ac25_1_brief_seq_conflict_retries_once_pg` (commit·rollback) |
| 로그 (12장, POL-17) | 통과. `morning brief sent user=alice`, `skipped user=bob reason=empty`, `skipped user=carol reason=late`, `deferred user=dave reason=send_in_progress`, `run sent=1 empty=1 late=1 deferred=1 skipped=0 failed=0`. 모두 0인 회차는 run 줄 없음. DEBUG에서 `app` 로그 전체에 할 일 제목·브리핑 문장·푸시 글·등록 주소 없음 | `test_ac25_logs_name_users_and_counts_but_no_titles_text_or_endpoints` |
| 확인 작업 `*more` (6.5) | 통과. 회차마다 차례로(시작 직후 한 번), 첫째 예외 `reminder job error reason=RuntimeError`, 나머지 `background job error runner=QaSecond reason=ValueError`(`app.reminder` WARNING), 예외가 다음 것을 막지 않음, `ReminderJob(service, interval_s)` 꼴 그대로. 앱 작업: 10:30 시작에 09:00 늦은 알림 → 08:00 브리핑 순서로 같은 대화, 푸시도 `reminder` → `brief`. 리마인더 확인이 예외여도 브리핑, 브리핑 확인이 예외여도 리마인더(`runner=MorningBriefService`) | `test_spec6_5_*` (7) |
| 시스템 프롬프트 (6.6, W-16) | 통과. 새 줄 한 번, 기존 "물을 때만" 줄 그대로 | `test_spec6_6_system_prompt_says_settings_are_on_the_screen` |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC25-1` | `test_ac25_morning_brief.py::test_ac25_1_*` (13: 대화·문장·한도·맥락·다른 사용자·형식 4·미룸·실패·100명) | 통과 | |
| `AC25-2` | `test_ac25_2_*` (2), `test_ac25_concurrency.py::test_ac25_2_*` (`[sqlite]` 10, `[pg]` 10) | 통과 | 로컬에서 동시성 파일 5번 더 돌려 모두 통과(흔들림 없음) |
| `AC25-3` | `test_ac25_3_*` (2), 동시 `..._mark_a_skipped_day_once[empty]` | 통과 | W-11 포함 |
| `AC25-4` (보내지 않음) | `test_ac25_4_users_who_did_not_turn_it_on_get_nothing` | 통과 | GET 부분은 8a |
| `AC25-5` (보냄) | `test_ac25_5_brief_is_sent_*`, `..._each_user_*`, `..._moving_time_*`, `..._turning_on_after_the_time_sends_from_tomorrow` (6) | 통과 | API 부분은 8a, 화면은 11b |
| `AC25-6` | `test_ac25_6_*` (8: 늦음 경계 4, 다음 날, 시작 2, 간격 0) | 통과 | W-13 정확히 3시간 보냄 |
| `AC25-7` | `test_ac25_7_*` (6) | 통과 | |
| 6.5·6.6·12장 (AC 밖, spec 8b 몫) | `test_spec6_5_*` (7), `test_spec6_6_*`, `test_ac25_logs_*` | 통과 | |
| 6.1 순번 충돌 (9.4) | `test_ac25_1_brief_seq_conflict_retries_once_pg` (2) | 통과 | spec 9.4는 "확인 못 함: 두 파드 타이밍"이었으나 하네스로 재현됨(4장 참고) |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC25-5` (화면), W-15 "화면 폴링이 브리핑을 따로 알리지 않음", 이용 안내 두 줄(W-19) | 11b |
| KAN-55 평가 세트의 아침 브리핑 시나리오 | KAN-55 PR 4b |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md "아침 브리핑 보내기" 줄과 PR 본문 "QA에 넘길 것"으로 모두 재현했다. 실패 주입은 공개 호출 꼴 `uow_factory(write=...)`와 CLAUDE.md의 `uow.messages.add`를 감싼 QA 감싸개(`FailNoticeAdd`), ①과 ② 사이 변경은 리마인더와 같은 "첫 쓰기 전" 감싸개(`BeforeFirstWrite`)로 만들었다.
- spec 질문: 없음.
- Review 참고 (질문 아님):
  1. spec 9.4 "브리핑·리마인더 메시지 순번이 다른 파드의 메시지와 충돌" 행은 "`pg`에서 재현 어려움 → 단위 테스트로만, 확인 못 함"이라고 적혀 있다. QA는 `tests.pg.hold_message_insert`로 브리핑 쪽을 PostgreSQL 두 세션에서 재현해 통과를 봤다(`test_ac25_1_brief_seq_conflict_retries_once_pg`). spec 행의 확인 방법을 이 테스트로 바꿀 수 있다(리드 ①).
  2. spec 6.1-2 "`t < scheduled` → `not_yet` (①과 ② 사이 설정이 바뀐 경우)"의 `scheduled`가 ①에서 읽은 분인지 ②에서 다시 읽은 분인지 문장으로 정해지지 않는다. 어느 쪽이든 메시지가 가지 않는 결과는 같아서, QA 테스트는 `skipped + not_yet == 1`로만 봤다(Dev 기록 "`not_yet` 칸 더함"과 맞음).
- 남은 위험 (결함 아님):
  1. 로그 검사는 `app.*` 로거만 본다. DEBUG에서 SQLAlchemy 엔진 로거(`sqlalchemy.engine`)를 켜면 SQL 매개변수로 브리핑 문장이 찍힐 수 있으나, 이는 운영 로그 설정(`echo` 끔, INFO) 밖의 경우로 보고 테스트하지 않았다.
  2. 두 파드에서 확인 작업이 같은 15초 간격으로 겹치는 실제 타이밍은 스레드 둘·서비스 넷으로만 흉내 냈다(14장 "여러 파드").
  3. Jira 스토리 코멘트는 남기지 않았다(리드가 모아서 남김).

### 5. 운영 환경 점검 (spec 14장)

| 항목 | 8b에서 |
| --- | --- |
| 로그 수준 | `test_ac25_logs_name_users_and_counts_but_no_titles_text_or_endpoints`(DEBUG에서 `app` 로그에 할 일 제목·브리핑 문장·푸시 글·주소 없음). 푸시 어댑터 쪽 DEBUG는 7b `test_no_secret_in_logs` 그대로 |
| 비용 드는 호출 | 푸시는 `FakePush`만(실제 푸시 서비스 요청 없음). 브리핑은 LLM을 부르지 않음: `test_ac25_1_brief_is_left_in_latest_conversation_with_todays_briefing`(LLM 호출 수 그대로) |
| 백그라운드 작업과 DB 연결 | `test_ac25_7_push_goes_after_the_brief_is_committed`(푸시 동안 쓰기 트랜잭션 안 쥠, 파일 SQLite), `test_spec6_5_app_job_sends_reminder_then_brief_at_start`(작업 하나가 리마인더 → 브리핑 → 푸시 순서) |
| 격리 수준과 경합 | `test_ac25_concurrency.py`의 `[pg]` 10개와 `test_ac25_1_brief_seq_conflict_retries_once_pg` (2) |
| 여러 파드 | `test_ac25_2_two_runs_send_once`, `test_ac25_2_many_users_many_runs_each_get_one[2·4]` (각 `[sqlite]`·`[pg]`), 순번 충돌 두 세션 |
| 접근 로그 | 해당 없음(8b는 새 HTTP 경로 없음) |
| HTTPS | 확인 못 함: 배포 주소는 사람 확인(SQ-4). 8b는 서버 확인 작업만 |
| 나가는 길(egress) | 확인 못 함: 클라우드 접속 없음(SQ-5). 테스트는 `FakePush`만 |
| 비밀값 | 키 없음 경로: `test_ac25_7_push_unavailable_still_leaves_the_brief`(메시지만, 등록 409) |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac25_morning_brief.py tests/acceptance/test_ac25_concurrency.py
                                                                  # 134 passed, 12 deselected (8a 77 + 새 57)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_ac25_concurrency.py
                                                                  # 12 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -m "not ui and not perf and not pg" -q              # 3508 passed, 3 skipped (live, 원래부터), 789 deselected, 2 xfailed
TEST_PG_URL=… uv run pytest -m pg -rs -q                          # 381 passed, 건너뜀 0
uv run ruff check . && uv run ruff format --check .               # 통과
```

Dev 숫자(3451 passed, `pg` 369)보다 기본 실행 57개, `pg` 12개가 늘었다(이 PR의 새 인수 테스트 수와 같음). 화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다(세션에 브라우저 없음).

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `fe260de`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49723786849: `test` success(3508 passed, 3 skipped, 789 deselected, 2 xfailed), `pg` success(381 passed, 건너뜀 0), `ui` success(407 passed), `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49723786706 `build` success |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

# KAN-54 리뷰 — PR 8b (아침 브리핑 보내기)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영, 8a Review 정리 R-1~R-3 포함)의 8b 부분(17장 4번째 줄: 6.1~6.3, 6.5, 6.6, 9.4 브리핑 줄, 12장. 그리고 5.1~5.3 브리핑 푸시, 10장, 13장, 14장, 15장 `AC25-1`~`AC25-7`·Dev 필수 단위·15.1·15.2, 18장 W-7·W-10~W-16), 기획서 S25 `AC25-1`~`AC25-7`, 정책서 POL-67·POL-66·POL-31(바뀐 문장)·POL-16·POL-17·POL-55, QA 보고서 `docs/qa/KAN-54/qa-report-8b.md`.

## PR 8b KAN-54 PR #68 (`agent/dev-KAN-54-8b`, 중간 PR)

대상: Dev 커밋 4개(`4285974` 브리핑 문장·푸시 글, `668789c` `run_due`(+조립 한 줄, 리뷰 이월 7b R-1·8a R-4), `27f9cc0` 확인 작업·`main`·프롬프트, `3a4ccf1` 상태 파일), QA 커밋 2개(`fe260de` 인수 테스트·보고서, `d14eebe` CI 결과), 리뷰 커밋(spec Review 정리 R-1~R-4, 이 보고서, 상태 파일). base main `5de16cc`(#65 8a), 리뷰 시점 main 그대로라 merge 없음(`mergeable_state: clean`), 쌓인 PR 아님. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 브리핑 설정 화면·이용 안내(11b), 앱 밖 알림 화면(11a, #67), 평가 세트 시나리오(KAN-55 4b), #66.

### 1. 결론

**merge 가능.** `run_due`(6.1)는 후보를 읽기 트랜잭션에서 읽고 닫은 뒤, 사용자마다 쓰기 트랜잭션 하나에서 조건부 갱신으로 그날을 잡고 같은 트랜잭션에 `role = notice` 메시지를 남겨 커밋한다. 푸시는 모든 사용자의 커밋이 끝난 뒤 모아서 보내고(`PushNotifier`는 사용자마다 읽기 트랜잭션을 닫은 뒤 보냄), 보내는 동안 쥔 트랜잭션이 없다. 늦음은 `t − scheduled > 3시간`만 `LATE`(정확히 3시간은 보냄, W-13). 한 사용자의 실패는 그 트랜잭션만 되돌리고 로그(예외 이름만) 뒤 다음 사용자로 가며, 순번 충돌은 한 번만 다시 한다. 로그는 사용자 id와 개수만이고 할 일 제목·브리핑 문장·푸시 글·주소가 없다. 프롬프트 한 줄은 "화면에서 켜고 끌 수 있다, 대화로는 켜거나 바꿀 수 없다"로 비서가 켤 수 있다고 말하지 않는다. 차단 0, 주요 0, 경미 4(R-1~R-4, 모두 spec 문구를 리뷰 커밋에서 맞춤, 코드 변경 없음). 크기 `app/` 242줄(예상 173의 1.40배)로 400 미만. QA 결함 0, spec 질문 0, 하네스 요청 0, QA 참고 2건은 R-1·R-4로 반영. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 2** (R-1 `not_yet` 칸과 그 원인 문장, R-2 `LATE`·`EMPTY` 잡기 0행이면 `skipped`. 둘 다 코드가 이미 하는, 기획서와 맞는 쪽으로 문구를 맞춤). R-3(리뷰 이월 두 건의 문서화)·R-4(QA 참고 1, I-28 행)는 리드 지시·QA 실제와 맞춘 것이라 넣지 않았다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-54/spec.md` 6.1 ②-1·2·③ (`app/application/morning_brief_service.py:61`·`:157`) | spec 6.1, QA 참고 2 | spec 6.1-2는 `not_yet`을 "①과 ② 사이 설정이 바뀐 경우"라고 했지만 `scheduled`를 어느 분으로 계산하는지 정하지 않았다. 코드는 ①에서 읽은 후보의 분(`cand.minute`)으로 계산하므로, ①의 후보 조건(`minute <= now_minute`) 때문에 ②가 같은 한국 날짜면 `t < scheduled`가 생기지 않는다. 실제로 `not_yet`은 ①과 ② 사이에 한국 날짜가 바뀐 이론상 경우만 거르고(Dev 단위 `test_not_yet_is_counted_but_not_logged`가 그 꼴), 설정 변경은 3·6·7의 조건부 갱신(`enabled`, `minute = :m`)이 0행으로 걸러 `skipped`가 된다(Dev `test_settings_changed_between_read_and_claim_is_skipped`, QA `skipped + not_yet == 1`). 또 ③ `BriefRunResult`에 `not_yet` 칸이 없었다(Dev 해석: 끝에 더하고 로그 줄에서 뺌). 어느 쪽이든 메시지가 가지 않아 동작은 같다 | **spec 고침(리뷰 커밋, Review 정리 R-1)**: ②-1 "minute은 ①의 값, 다시 읽지 않음", ②-2 원인 문장 바로잡음, ③에 `not_yet`(12장 로그 제외) |
| R-2 | 경미 | `docs/specs/KAN-54/spec.md` 6.1 ②-3·6 (`morning_brief_service.py:161`·`:171`) | spec 6.1, 9.4 | spec ②-3·6은 `LATE`·`EMPTY` 잡기 뒤 "커밋, late/empty"만 적어 잡기가 0행(다른 확인이 먼저 잡음, ①과 ② 사이 설정 바뀜)일 때를 정하지 않았다. Dev는 0행이면 롤백·`skipped`·로그 없음으로 했다(②-7 `SENT`와 같은 규칙). 0행인데 `late`/`empty`로 세고 `morning brief skipped … reason=late` 로그를 남기면 하지 않은 일을 기록하게 되므로 Dev 쪽이 맞다. QA `test_ac25_2_two_runs_mark_a_skipped_day_once[empty·late]`(`[sqlite]`·`[pg]`)가 "한 번만 셈"을 본다 | **spec 고침(리뷰 커밋, Review 정리 R-2)**: ②-3·6에 "0행이면 롤백, skipped" |
| R-3 | 경미 | `docs/specs/KAN-54/spec.md` 5.2·12장·6.4-1·9.3 (`app/application/push_notifier.py:69`, `app/adapters/outbound/persistence/repositories.py:1036`, `morning_brief_service.py:101`) | 7b 리뷰 R-1, 8a 리뷰 R-4, 리드 지시 | 리뷰 이월 두 건이 코드에 들어왔지만 spec에 없다. (가) `PushNotifier.send` 2-a 읽기 실패 → WARNING `push subscriptions read failed reason=<예외 이름>`(`app.push`, 사용자·주소 없음) 뒤 다음 사용자, 그 사용자는 세지 않음. 12장 로그 표에 없던 줄. (나) 설정 저장 6.4-1 읽기를 `get(user, lock=True)`(PostgreSQL `FOR UPDATE`, SQLite는 SQL에 나오지 않음)로. 코드 확인: (가)는 사용자마다 새 `uow`라 실패한 세션이 다음 사용자에게 번지지 않고, 리마인더·브리핑 푸시 둘 다 같은 경로. (나)는 `Session.get(..., populate_existing=True, with_for_update=...)`이라 식별 맵에 있어도 늘 SQL을 낸다. 줄이 없을 때는 잠글 것이 없지만 두 저장 모두 "새로 켬"으로 보고 `claim`이 조건부라 결과가 같다. 테스트: `test_one_users_read_failure_does_not_skip_the_others`(로그 한 줄·주소 없음·등록 지우지 않음), `TestRacesTwoSessionsPg::test_turn_on_waits_for_an_uncommitted_turn_off_and_starts_tomorrow`(Dev가 고치기 전 코드로 실패 확인), `test_locked_get_reads_the_same_row` | **spec 고침(리뷰 커밋, Review 정리 R-3)**: 5.2 둘째 bullet, 12장 새 줄, 6.4-1 `lock=True`와 이유, 9.3 `get(user_id, lock=False)` |
| R-4 | 경미 | `docs/specs/KAN-54/spec.md` 9.4·15.1 | QA 참고 1, I-28 | (가) 9.4 "메시지 순번이 다른 파드의 메시지와 충돌" 행은 "`pg`에서 재현 어려움, 확인 못 함"이었으나 QA가 `tests.pg.hold_message_insert`로 브리핑 쪽을 두 세션에서 재현했다(`test_ac25_1_brief_seq_conflict_retries_once_pg`, 상대 커밋·되돌림 두 꼴). (나) `tests/unit/test_time_and_prompt.py::test_system_prompt_has_reminder_rules_after_delete_rule`의 기대가 바뀌었는데(6.6 줄이 알림 줄과 `- 도구 결과에 error가…` 사이에 들어감) 15.1에 행이 없다. 바뀐 테스트는 같은 연속 블록을 6.6 줄까지 넣어 보므로 약해지지 않았다 | **spec 고침(리뷰 커밋, Review 정리 R-4)**: 9.4 행의 확인 방법을 QA `pg` 테스트와 Dev 단위로(리마인더 쪽은 단위만 그대로), 15.1 행 더함 |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 8b 몫(`morning_brief_service`, `notices`, `reminder_service` 공개 이름, `system_prompt`, `reminder_job`, `container`, `main`) + 리뷰 이월(`push_notifier`, `ports`·`repositories` `get(lock)`). `morning_brief_service`는 `ports`·`notices`·`briefing_service`·`push_notifier`·`reminder_service`·`time_utils`·`domain`만 본다(application 안). 어댑터 의존 없음, `test_architecture.py` 통과. 모델 이름·비밀값 없음(grep) |
| 5.1 원칙 (브리핑 푸시) | 맞음 | ① 푸시는 루프의 모든 커밋 뒤 `notifier.send(pushes)`(`:135`). `PushItem`은 `with` 블록이 커밋으로 닫힌 뒤에만 만들어져 롤백된 사용자 푸시가 없다. ② 푸시 결과는 메시지·`SENT`를 건드리지 않음(Dev `test_push_failure_keeps_the_message_and_the_day`, QA `..._push_failures_keep_the_brief`). ③ 메시지 먼저, 푸시 끝. ④ 다시 보내지 않음 |
| 5.2 `PushNotifier.send` | 맞음 (R-3 spec 정리) | 2-a 읽기 실패 격리(7b R-1)를 더함. 나머지 그대로 |
| 5.3 브리핑 푸시 글 | 맞음 | `title` `AI 비서 아침 브리핑`, `body` `오늘 할 일 {합}개: 기한 지남 {a}, 오늘 마감 {b}, 남은 일 {c}`, `tag` `brief-{YYYY-MM-DD}`(`Briefing.today` 날짜), `kind brief`. 제목 없음(Dev `test_ac25_7_brief_push_has_counts_only`, QA AC25-7 정확히 같음). TTL 10800·`normal`은 7b `DELIVERY` |
| 6.1 확인 한 번 | 맞음 (R-1·R-2 spec 정리) | ① 읽기 트랜잭션에서 후보 100명(`BRIEF_BATCH`), 블록을 닫고 루프. ② 사용자마다 `uow_factory(write=True)` 하나, 커밋 없이 나가면 롤백(`SqlUnitOfWork.__exit__`). 순서 1~10이 spec과 같음: 늦음 → 미룸 → 브리핑 → `EMPTY` → `SENT` 잡기 → `notice_conversation(uow, user, None, t)` → 메시지(`next_seq`) → `touch` → 커밋. `SeqConflictError` 한 번 다시, 다른 예외는 그 사용자만 `failed`(리마인더 `_fire_with_retry`와 같은 꼴). LLM·도구·활동 기록 없음, `role = notice`라 한도에 안 셈(QA 99번 뒤 100번째 201·101번째 429). POL-55: 통화를 건드리지 않음 |
| 6.2 늦음 | 맞음 | `t - scheduled > BRIEF_LATE_LIMIT`(3시간)만 `LATE`, 정확히 3시간 보냄, 문장에 늦음 표시 없음. Dev 2h30·3h·3h+1s, QA 10:30·11:00:00·11:00:01·11:30, 시작 확인(lifespan 10:30 보냄·11:30 `LATE`) |
| 6.3 브리핑 문장 | 맞음 | 네 줄 `\n`, 0개 묶음은 쌍점 없이, 제목 최대 10개 + ` 외 {more}개`, 남은 일 개수만. 같은 `BriefingService.briefing`을 써서 `GET /v1/todos/briefing`과 같음(Dev·QA) |
| 6.4 설정 저장 | 맞음 (R-3 spec 정리) | 8a 그대로 + 6.4-1 `lock=True`(8a R-4) |
| 6.5 확인 작업 | 맞음 | `ReminderJob(service, interval_s, *more)`, 회차마다 차례로, 각자 `try`라 예외가 다음을 막지 않음, 로그 두 꼴(`app.reminder`). `*more` 없으면 `()`로 예전과 같음(통화 작업 `ReminderJob(..., name=, label=)` 그대로). `main._lifespan`이 `ReminderJob(container.reminders, interval, container.morning_briefs)`, 간격 0이면 둘 다 꺼짐 |
| 6.6 시스템 프롬프트 | 맞음 | 알림 줄들 뒤 한 줄, spec 문장과 글자 같음. "화면에서 켜고 끌 수 있다, 대화로는 켜거나 바꿀 수 없다"라 비서가 켤 수 있다고 말하지 않음. "물을 때만" 줄 그대로(AC10-5). 고정 블록이라 날짜 블록과 무관 |
| 9.4 경합 (브리핑 줄) | 맞음 (R-4 spec 정리) | 확인 둘: QA `test_ac25_2_two_runs_send_once`·사용자 여럿·`EMPTY`/`LATE` 한 번(`[sqlite]`·`[pg]`), Dev `TestRaces`. 확인과 저장: QA 셋 + Dev 두 세션(`TestRacesTwoSessionsPg`). 전송과 겹침: 미룸(SQLite). 순번 충돌: QA `pg` 두 세션 + Dev 단위 |
| 10장 시계·시간대 | 맞음 | 모든 "지금"은 주입 시계, `kst_today`·`kst_at`·`kst_minute`. 후보 ①과 ② 모두 시계를 다시 읽음 |
| 11장 환경 변수 | 해당 없음 | 새 설정 없음(`REMINDER_CHECK_INTERVAL_SECONDS` 공유, `CLAUDE.md` 6장 설명 한 구절) |
| 12장 로그 | 맞음 (R-3 spec 정리) | `app.morning_brief`: `sent user=`, `skipped user= reason=empty\|late`, `deferred user= reason=send_in_progress`, `failed user= reason=<예외 이름>`, `run sent= empty= late= deferred= skipped= failed=`(하나라도 0 아닐 때, `not_yet` 제외). `background job error runner= reason=`. 할 일 제목·브리핑 문장·푸시 글·주소 없음(QA DEBUG에서 `app` 로그 전체 확인, Dev 단위 `..._logs_without_titles`). 새 줄 `push subscriptions read failed`는 R-3으로 표에 |
| 13장 비기능 | 맞음 | 15초마다 후보 질의 1번(`ix_morning_brief_due`) + 보낼 사용자마다 쓰기 트랜잭션 1개. 성능 테스트 더하지 않음(spec대로) |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC25-1`~`AC25-7` | 맞음 | QA 2장 표(인수 69개), Dev `tests/api/test_morning_brief_run.py`·`test_morning_brief_startup.py`. Then을 메시지 내용 전체 동등, `fake_push.sent` 필드, `BriefRunResult` 동등, `last_result`, 로그 줄 목록으로 본다 |
| 15장 Dev 필수 단위 | 맞음 | `morning_brief_service`: 6.2 경계(3h·3h+1s), `SeqConflictError` 한 번 다시·두 번 실패 롤백(6.4 표시 규칙은 8a). `notices.morning_brief`: 0개 묶음, 제목 11개(외 1개), 5.3 푸시 글. `reminder_job`: 차례·예외 격리·로그 두 꼴·`*more` 없음 |
| 15.1 기존 테스트 영향 | 맞음 (R-4 spec 정리) | `test_reminder_job.py` 기존 테스트 그대로, `test_system_prompt_has_briefing_rules`·AC10-5 그대로. 프롬프트 알림 줄 테스트의 기대 바뀜은 R-4로 행 더함 |
| 15.2 `CLAUDE.md` 가짜 어댑터 줄 | 맞음 | Dev가 이 PR에서 넣음(spec은 "리드가 merge 때, 예시"). 표 줄은 3장이 아니라 I-38에 걸리지 않고, 내용이 코드와 같음(`BriefRunResult` 일곱 칸, 시작 확인 예, 서비스 둘 만들기). 6장 간격 설명 한 구절도 사용법 |
| 17장 8b 행 | 맞음 | 6.1~6.3·6.5·6.6, `notice_conversation` 공개, 조립. 커밋 경계 문장 → run_due → 작업·조립·프롬프트(조립 한 줄은 API 테스트 때문에 run_due 커밋에) |
| 18장 W-7·W-10~W-16 | 맞음 | W-7 TTL·급함, W-10(8a)과 이어짐, W-11 `EMPTY` 그날 다시 안 보냄, W-12 미룸, W-13 정확히 3시간, W-14 늦음 표시 없음, W-15 LLM 맥락 밖(QA), W-16 프롬프트 줄 |
| POL-67·POL-66·POL-31·POL-16·POL-17·POL-55 | 맞음 | 켠 사용자만, 하루 한 번, `OPEN` 0개면 안 보냄, 가장 최근 대화(없으면 새 대화), LLM·도구 없음, 한도에 안 셈, 3시간 안만 늦게. 푸시는 개수만. 비서가 먼저 쓰지 않음. 로그에 내용 없음. 통화 없음 |
| **크기** (D-9, I-29, I-41) | 400 미만 | 테스트를 뺀 `app/` 변경 **242줄**(+222 −20, 10개 파일, `git diff --numstat origin/main...HEAD -- app/`). spec 예상 약 173, **배수 1.40배**. 늘어난 곳: `morning_brief_service` +130 −6(예상 115, `BriefRunResult`·재시도 함수·docstring), 리뷰 이월 R-1·R-4 약 25줄(예상 밖), 작업 `*more` +13(예상 15). 커밋 경계: 문장 +40 / run_due(+조립, R-1·R-4) +155 −16 / 작업·조립·프롬프트 +27 −4. 리뷰 커밋은 `app/`을 바꾸지 않음 |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 8b 대조 |
| --- | --- |
| 로그 수준 | 맞음: 새 로그는 사용자 id·개수·예외 이름만(코드 확인), QA DEBUG에서 `app` 로그 전체에 제목·문장·주소 없음. `sqlalchemy.engine` DEBUG(`echo`)는 운영 설정 밖(QA 남은 위험 1) |
| 비용 드는 호출 | 맞음: 브리핑은 LLM·도구를 부르지 않음(`fake_llm.calls` 그대로), 푸시는 `FakePush` |
| 백그라운드 작업과 DB 연결 | 맞음: 작업 하나가 리마인더 → 브리핑 차례(QA `test_spec6_5_app_job_sends_reminder_then_brief_at_start`), 푸시 동안 트랜잭션을 쥐지 않음(QA `test_ac25_7_push_goes_after_the_brief_is_committed`: `send` 안에서 다른 연결이 커밋된 메시지를 읽고 쓰기 트랜잭션을 바로 엶). QA "확인 못 함" 없음 |
| 격리 수준과 경합 | 맞음: `[pg]` 10 + 두 세션 순번 충돌 2(QA), Dev 두 세션 2 |
| 여러 파드 | 맞음: 잡기가 조건부 갱신이라 메시지·푸시는 잡은 쪽만. 실제 두 파드 타이밍은 스레드·서비스 여럿으로 흉내(QA 남은 위험 2, 아래 남은 위험) |
| 접근 로그 | 해당 없음: 새 HTTP 경로 없음 |
| HTTPS | 해당 없음(8b는 서버 확인 작업만). SQ-4는 사람 확인 |
| 나가는 길(egress) | 해당 없음(8b). SQ-5 그대로 |
| 비밀값 | 맞음: 키 없음이면 메시지만(QA `test_ac25_7_push_unavailable_still_leaves_the_brief`) |

### 4. 테스트 읽기

- Then을 실제 값으로 본다: 메시지 `content` 전체 동등(spec 6.3 예 문장 그대로와 같은 시각 `GET /v1/todos/briefing`에서 만든 기대 문장), `BriefRunResult(...)` 동등, `last_result`, `fake_push.sent`의 `endpoint`·`ttl_s`·`urgency`·`message` 칸, 페이로드에 제목 없음, 로그 줄 목록 동등. 건너뛰기·xfail·`sleep` 없음(diff 확인). QA는 앱 코드를 읽지 않고 spec에서 기대를 따로 옮김.
- 가짜 어댑터가 가리는 것 없음: 저장소·트랜잭션은 실제 SQLite(파일)·PostgreSQL, 푸시만 `FakePush`. 실패 주입은 공개 호출 꼴(`uow_factory`, `uow.messages.add`)을 감싼다.
- AC 밖 spec 동작: 후보 100명 다음 확인, 미룸 90초 뒤 보냄, 순번 충돌 한 번 다시·두 번 실패 롤백, `not_yet`(날짜 바뀜 꼴), ①과 ② 사이 설정 변경, `EMPTY`·`LATE` 0행 한 번 셈, 푸시 읽기 실패 격리, 같은 사용자 저장 둘(`FOR UPDATE`), `*more` 없음 — 모두 테스트가 있다.
- (I-15·I-31) uuid `id` 정렬: 새 코드의 정렬은 후보의 `minute`, `user_id`(사용자 이름). 같은 사용자 등록 여럿은 `created_at`이고 테스트가 등록 사이에 시계를 옮긴다.
- (I-22) 측정·성능 테스트 없음. (I-16·I-21·I-30) 화면 없음.
- 동시 테스트: `Barrier`·`join(20)`·`wait_for_lock_wait`. QA가 동시성 파일을 5번 더 돌려 흔들림 없음.

### 5. Dev 해석 판단 (상태 파일·PR 본문 "기록할 것")

| # | 해석 | 판단 |
| --- | --- | --- |
| 1 | `BriefRunResult`에 `not_yet` 칸을 끝에 더함, 로그 줄은 spec 12장 여섯 칸 그대로 | 받아들임(리드 ①). spec 6.1-2가 "세지만 로그 없음"이라 셀 곳이 필요하다. 원인 문장도 코드에 맞게 R-1로 고침 |
| 2 | `LATE`·`EMPTY` 잡기가 0행이면 `skipped`, 메시지·로그 없음 | 받아들임(리드 ①, 보수적 해석이 맞음). 하지 않은 처리를 `late`/`empty`로 세거나 로그로 남기지 않는다. R-2로 spec에 적음 |
| 3 | `MorningBriefService(uow_factory, clock, briefing_service=None, notifier=None)`, 조립 한 줄을 run_due 커밋에 | 받아들임(리드 ①). 8a 호출 그대로 깨지지 않고, `container`가 같은 `briefing_service`·`push_notifier`를 넘겨 `GET /v1/todos/briefing`과 같은 계산·같은 푸시 경로. 커밋 경계는 API 테스트가 조립을 필요로 해서이며 17장 줄 수 배정과 어긋나지 않음. spec 6.1이 "예시"라 spec을 고치지 않음(I-34) |
| 4 | 기존 프롬프트 테스트 기대 바뀜(I-28) | 받아들임(리드 ①). 같은 연속 블록을 새 줄까지 넣어 보므로 약해지지 않음. R-4로 15.1에 행 |
| 5 | 7b 리뷰 R-1: 등록 읽기 실패 격리, 새 WARNING 줄 | 받아들임(리드 ②). 줄에 사용자·주소 없음. R-3으로 spec 5.2·12장에 적음 |
| 6 | 8a 리뷰 R-4: 설정 저장 읽기 `FOR UPDATE` | 받아들임(리드 ②). 8a 리뷰가 적은 W-10 빗나감을 막는다. `pg` 두 세션 테스트가 고치기 전 코드로 실패함을 Dev가 확인. R-3으로 spec 6.4-1·9.3에 적음. 이로써 8a R-4(제안)는 닫힘 |
| 7 | 9.4 경합 Dev 테스트 위치, 9.4 첫 줄 파일은 QA 몫 | 받아들임. QA가 `tests/acceptance/test_ac25_concurrency.py`를 만들어 9.4 첫 줄 이름(`test_ac25_2_two_runs_send_once`)과 같음 |
| 8 | "확인 못 함: 순번 충돌 두 파드 타이밍" | QA가 두 세션으로 재현해 브리핑 쪽은 닫힘(R-4). 리마인더 쪽은 기존대로 단위만 |
| 9 | `CLAUDE.md` 6장 간격 설명, 가짜 어댑터 표 줄 | 받아들임(I-38 허용 범위, 3장 아님). 내용 확인함(3장 15.2 행) |

### 6. 리드 수정·흔들린 테스트·QA 참고·남은 위험

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): 없음. 이 브랜치 CI(`fe260de`, `d14eebe`) 모두 첫 시도 success.
- QA spec 질문: 0. 하네스 요청: 0. QA 참고 1(9.4 순번 충돌 행) → R-4, 참고 2(`not_yet`의 분) → R-1.
- 남은 위험, 사람이 확인할 것:
  1. 6.6 프롬프트 줄은 배포 즉시 "알림과 기록에서 켜고 끌 수 있다"고 안내하지만 브리핑 설정 칸은 11b, 앱 밖 알림 칸은 11a(#67)에서 생긴다. 모두 중간 PR이라 11b가 merge되기 전에는 운영 배포에 이 안내가 나가지 않게 한다(마지막 PR KAN-56 12b 뒤 배포 계획대로면 문제 없음).
  2. 후보는 한 번에 100명이고 미룸·실패한 사용자는 그날 다시 후보 앞쪽에 남는다. 같은 시각대에 100명 넘게 계속 미뤄지거나 실패하면 뒤 사용자가 다음 확인들로 밀린다(3시간 넘으면 `LATE`). spec 6.1이 정한 동작이고 지금 사용자 규모에서는 생기지 않는다.
  3. 실제 두 파드 타이밍은 스레드·서비스 여럿과 두 세션으로만 확인(QA 남은 위험 2).
  4. 배포 HTTPS(SQ-4)·egress(SQ-5) — 사람, 8b와 무관.

사람 할 일: 없음(새 것). main 워크플로 최근 `CI`·`deploy`(`5de16cc`) success(I-27).

spec wiki 사본(Confluence·Notion)에도 R-1~R-4 문구를 같은 내용으로 옮겨야 한다(리드, merge 때 공용 기록과 함께).

### 7. G5

- 중간 PR(D-4). 결론 merge 가능, 사람 결정 0, QA 결함 0. merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 아침 브리핑 보내기 (#68)`).
- merge 순서: #66(KAN-56 10b, 마이그레이션 `0013`)·#67(KAN-54 11a)이 먼저 merge되면 main을 이 브랜치에 합치고 양쪽을 모두 남긴다. 이 PR은 마이그레이션이 없다. 겹치는 곳(리뷰 때 두 브랜치 diff 확인):
  - #66 `reminder_job.py`·`main.py`: #66은 모듈 `logger`를 지우고 생성자에 `logger_name`(기본 `app.reminder`)과 `self._logger`를 더한다. 합칠 때 생성자는 `*more: _Runs, name=…, label=…, logger_name=…` 꼴로 두고, 이 PR의 `background job error` 줄도 `self._logger.warning(...)`로 바꿔야 한다. 글자 충돌 없이 합쳐져도 모듈 `logger`가 사라져 예외 경로에서 `NameError`가 난다(ruff F821과 `test_one_failure_does_not_block_the_others_and_logs_two_forms`가 잡는다). 리마인더 작업은 기본 로거라 spec 12장 `app.reminder` 그대로. `main.py`는 리마인더 작업에 `container.morning_briefs`, 통화 작업에 `logger_name="app.call"`을 둘 다 남긴다. `tests/unit/test_reminder_job.py`도 양쪽 테스트를 모두 남긴다.
  - #67 `docs/specs/KAN-54/spec.md` 변경 이력·`CLAUDE.md` 표: 행을 둘 다 남긴다(날짜 순).
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), spec wiki 사본에 R-1~R-4, Jira 스토리 진행, 다음 11b(8b·11a 뒤).

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| QA `fe260de` | https://github.com/psk84/sdlc-prototype1/actions/runs/49723786849 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49723786706 (`build` success) |
| 리뷰 커밋 | PR 코멘트와 상태 파일에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

로컬(`d14eebe`, 리뷰 커밋은 문서만): `uv run pytest -m "not ui and not perf and not pg" -q` → 3508 passed, 3 skipped, 789 deselected, 2 xfailed. `TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres uv run pytest -m pg -rs -q`(로컬 PostgreSQL 16) → 381 passed, 건너뜀 0. `ruff check`·`ruff format --check` 통과.

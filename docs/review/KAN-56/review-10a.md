# KAN-56 리뷰 — PR 10a (연습 통화 진행·끝·요약)

작성: Review Agent · 2026-12-15 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` G-1·G-2·G-7·G-8 반영)의 10a 부분(2장 10a 줄, 3.1 `CallLine`, 3.2 끝난 까닭 9개, 3.5, 6.2의 5, 6.3, 6.4, 7.1~7.3, 9.8 끝난 까닭 문구, 10.1 `call_lines`, 10.2, 10.3, 10.4 #4(작업끼리)·#5, 11~15장, 16장 10a 행·경합 행, 16.2, 18장 순서 4), KAN-55 spec 5.2.3(알림 순번 충돌 한 번 다시), 기획서 S27 `AC27-2`·`AC27-5`·`AC27-6`·`AC27-8`, 정책서 POL-57·58·60·61·62·64·65, QA 보고서 `docs/qa/KAN-56/qa-report-10a.md`, 9c 리뷰 `review-9c.md`의 제안 S-1·S-3.

## PR 10a KAN-56 PR #63 (`agent/dev-KAN-56-10a`, 중간 PR)

대상: Dev 커밋 7개(`555ebb5` 줄 저장, `8ef93e7` 각본·호출 기록 상한, `7743a49` 작업·가드·끝·요약, `8fa2927` 9c S-1, `d4df6c0` 가장자리 테스트, `7553b33`·`4b28cb5` 상태 파일), QA 커밋 2개(`f74ac6a` 인수 테스트·보고서, `f665bda` CI 링크), 리뷰 커밋 3개(아래). base main `facd109`(PR 9c merge), 쌓인 PR 아님. 리뷰 시작 때 `origin/main`이 브랜치에 이미 들어 있어 merge할 것이 없었다. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): 끊기·내가 받기·기록 API, 열람 기록, 30일 지우기(10b), 화면(12a·12b).

### 1. 결론

**merge 가능.** 걸기 끝의 `advance` 한 번(6.2의 5), 통화 작업 한 번(6.3), 일반화한 `_end`와 요약(6.4), 연습 각본 다섯(7.2), 서비스 가드(7.3), `call_lines`(10.1)가 spec대로다. 리드가 짚은 여섯 가지를 코드로 모두 확인했다(5장). 차단 0, 주요 0, 경미 1(R-1, 리뷰가 고침), 제안 3(기록만, 10b에서 검토). 리드 결정 둘(① Dev 해석 둘을 spec에 기록, ② G-8 작업 이름)을 리뷰 커밋으로 반영했다. 크기는 `app/` 472줄(Dev 453 + 리뷰 G-8 19)로 400을 넘지만 Dev 453줄은 리드가 ③ 크기 예외로 받아들였고 리뷰가 더한 19줄은 리드가 지시한 G-8 반영분이다. QA 결함 0, QA spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 2** (리드 ①): (가) 스위치 꺼짐·5분 AI 마무리 줄은 `IN_PROGRESS`일 때만(6.3의 1에 적음, 8은 원래 `IN_PROGRESS` 한정), (나) 서비스가 끊는 `TIME_LIMIT`·`DISABLED`·`POLICY_STOP`·`ADAPTER_ERROR`는 연결된 통화면 `port.hang_up`을 먼저(6.3에 9를 더함). 두 가지 모두 코드가 이미 하는 일이라 동작은 바뀌지 않는다. Dev가 적은 그 밖의 선택(모르는 끝 까닭 → `ADAPTER_ERROR`, 모르는 말한 이 → 가드 위반, `needs_user_check` 200자, 작업 한 번 최대 100통, `call tick` 로그 DEBUG)은 spec 7.3·10.1·13·14장 안의 선택이거나 예시로 둔 구조라 고치지 않았다(I-34).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `scripts/check_llm.py:67` (`build_app`) | KAN-47 spec 6.5, KAN-49 리뷰 R-1, spec 12장 | 확인 스크립트의 앱은 메모리 SQLite(연결 하나)라 작업 스레드가 같은 연결로 트랜잭션을 열면 요청이 500이 될 수 있어 리마인더 작업을 `reminder_check_interval_seconds=0`으로 끄고 있다. 10a가 lifespan에 더한 통화 작업(`CALL_TICK_SECONDS` 기본 1, 스위치와 상관없이 매초 `in_progress_all`을 읽음)은 끄지 않아 같은 위험이 다시 생겼다. 테스트 환경은 `pytest_configure`가 `CALL_TICK_SECONDS=0`을 넣어 가려졌다. 운영 앱이 아니라 사람이 돌리는 확인 스크립트라 경미 | 고침 `4e33d40`: `call_tick_seconds=0`, 테스트 `test_default_app_turns_call_job_off`(`.env`가 1이어도 끔, 고치기 전 실패 확인) |
| G-8 | 리드 ② 결정 | `app/adapters/inbound/jobs/reminder_job.py`, `app/main.py` | sprint6-g2-review G-8, spec 6.3 | 통화 작업이 리마인더와 같은 스레드 이름 `reminder-job`·예외 로그 `reminder job error`를 썼다 | 반영 `4d11bc8`: `ReminderJob`에 키워드 인자 `name`·`label`(기본값은 리마인더 그대로), 통화 작업은 `call-job`·`call job error reason=<예외 이름>`. 단위 테스트 둘(`test_named_job_uses_its_own_thread_name_and_error_line`, `test_default_name_and_error_line_stay_the_reminders`), 통화 작업 스레드 테스트 이름, CLAUDE.md 10a 줄, spec 2장·6.3·13장 |
| ① | 리드 ① 결정 | `docs/specs/KAN-56/spec.md` 6.3 | PR 상태 파일 "기록할 것" 둘째·셋째 줄 | Dev의 보수적 해석 둘을 spec에 기록 | 반영(리뷰 문서 커밋): 6.3의 1 문장, 6.3의 9, 변경 이력 두 행 |

리뷰가 더한 테스트(결함은 찾지 못함): `test_switch_off_tick_reads_no_events_and_places_nothing`(`[sqlite]`·`[pg]`) — 스위치가 꺼진 작업은 포트 `events`를 부르지 않고 `place`도 하지 않으며, 진행 중 통화를 `DISABLED`로 끝내고(`hang_up` 1번, 줄은 밝힘 문장 + 끝 인사), 다음 회차는 아무것도 하지 않는다(`TickResult(0, 0, 0)`).

#### 제안 (문서 근거 없음, 기록만 — 10b에서 검토)

- S-1: `advance`는 작업 처음에 읽은 통화(스냅숏)의 상태로 마무리 줄의 말한 이(AI / SYSTEM)와 `hang_up` 여부를 고른다(`app/application/call_service.py:225-233`, `_stop` 292-306행). `_end`의 조건부 UPDATE는 진행 중 셋 모두를 받으므로, 10b의 내가 받기가 읽기와 `_end` 사이에 커밋되면 `TAKEN_OVER` 통화에 AI 줄 "통화 시간 5분이 다 되어 이만 끊을게요."(또는 스위치 꺼짐 AI 줄)와 `hang_up`이 붙을 수 있다. 10a에는 내가 받기 API가 없어 닿지 않는다(테스트의 SQL 흉내만). 사건 줄 저장(`advance_seq`)은 `status = 'IN_PROGRESS'` 조건이라 안전하다. 10b에서 `calls.end(..., from_status=call.status)`처럼 읽은 상태를 조건에 넣거나, 0행이면 다시 읽어 한 번 더 고르는 것을 검토할 만하다(경합 10.4 #4의 끊기·받기 쪽 테스트와 함께).
- S-2: `CallService._failures`(통화별 이어진 읽기 실패 수, 파드 메모리)는 성공·이 파드의 `_end`에서만 지운다. 실패가 남은 통화를 다른 파드가 끝내면 이 파드에 항목이 남는다. 통화 id 하나당 정수 하나라 작지만, 10b의 30일 지우기 회차에서 진행 중이 아닌 id를 치우면 끝없이 늘지 않는다.
- S-3: 통화 작업의 예외 로그는 이름을 갈랐지만 로거는 여전히 `app.reminder`다(`ReminderJob` 모듈 로거). 로그 수집에서 로거 이름으로 거르는 일이 생기면 `app.call`로 옮길 만하다. 지금 spec 13장은 문구만 정한다.

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (10a 줄) | 맞음 | `ports.py`(`CallRepository` 메서드 다섯), `call_service.py`(`run_due`·`advance`·`_apply`·`_guard`·`_store`·`_stop`·`_end`·`_summary`), `notices.py`(줄 문장 넷), `telephony/practice.py`(각본), `orm.py`(`CallLineRow`), `repositories.py`, 마이그레이션 `0012_call_lines`, `main.py`(lifespan), `tests/conftest.py`. `reminder_job.py`는 리뷰 G-8로 인자 둘만 더함(2장 줄 고침). `approval_service.py`는 9c S-1 한 줄 |
| 3.1 `CallLine` | 맞음 | `call_id`, `seq` 1부터, `speaker` `AI`·`CALLEE`·`SYSTEM`, `text` 500자로 자름, `at`, `needs_user_check` 200자로 자름(칼럼 길이) |
| 3.2 끝난 까닭 9개 | 맞음 | 10a가 만드는 것: `COMPLETED`·`CALLEE_DECLINED_AI`(끝 사건), `TIME_LIMIT`, `DIAL_TIMEOUT`, `POLICY_STOP`, `DISABLED`, `ADAPTER_ERROR`. `PLACE_FAILED`는 9c, `HUNG_UP`은 10b. 모르는 끝 까닭은 `ADAPTER_ERROR`(원값을 저장하지 않음) |
| 3.5 첫 문장 | 맞음 | 각본 0초 줄 = `brief.opening`, 가드도 같은 `call_rules.opening(caller_name)`으로 비교 |
| 6.2의 5 | 맞음 | `place`가 `set_placed` 커밋 뒤 상태가 `ENDED`·`TAKEN_OVER`가 아니면 `advance(current)` 한 번 → 승인 응답 직후 첫 줄 저장(QA·Dev 테스트) |
| 6.3 통화 작업 1~8 | 맞음 (1·8 해석 기록) | 1 스위치 꺼짐이 맨 먼저(사건을 읽지 않음), 2 `DIALING`·표식 없음·60초, 3 `TAKEN_OVER`는 사건을 읽지 않고 5분만, 4 `events(..., now = min(now, started + 300초))`, 실패는 파드 메모리에 세어 3번 이어지면 `ADAPTER_ERROR`, 5 가드 위반은 그 사건부터 버리고 SYSTEM 줄 + `POLICY_STOP`, 6 조건부 `advance_seq`(`event_seq = old`이고 `IN_PROGRESS`) 이긴 쪽만 줄 저장, 7 끝 사건 → `_end(그 까닭, outcome)`, 8 5분: `IN_PROGRESS`는 AI 줄 + `hang_up`, `TAKEN_OVER`는 SYSTEM 줄. 한 통의 뜻밖의 예외는 이름만 남기고 다음 통화로 |
| 6.3 작업 꼴 (SQ-2, G-8) | 맞음 (리뷰가 G-8 반영) | lifespan이 `ReminderJob(container.calls, CALL_TICK_SECONDS, name="call-job", label="call job")`을 따로 하나, 0이면 안 켬. 30일 지우기는 10b |
| 6.4 `_end`·요약 | 맞음 | 1 조건부 `end`(진행 중 셋) 0행이면 멈춤 → 이긴 쪽만 알림. 2 같은 트랜잭션에서 마무리 줄, 줄 전체로 요약, `role = notice` 알림(`ai_generated` 기본 false, LLM 맥락 제외), 대화 `touch`, `summary`·`summary_message_id`. 3 `SeqConflictError`면 새 트랜잭션으로 한 번만 다시, 두 번째는 롤백·예외 이름 로그·진행 중 그대로(단위 테스트 둘, 첫 `add`만 충돌하는 가짜). 요약 표 4줄: 상대 답은 outcome → 마지막 CALLEE 줄 → "없음", 200자, 확인 필요 " / " 최대 3개 |
| 7.1 포트 | 맞음 | 응용 계층은 `TelephonyPort`만 앎. `CallBrief`는 허용 정보(share)와 첫 문장만 |
| 7.2 연습 어댑터 | 맞음 | 각본 다섯의 시각·문장·끝이 7.2 표와 글자까지 같음(QA). `events`는 표식·brief·연결 시각만으로 정해짐(상태 없음, 새 인스턴스도 같은 사건), `at <= now`, `seq > after_seq`. 표식이 `practice:` 꼴이 아니면 `TelephonyError`(문구에 표식 없음). 호출 기록은 최근 100개, 모두 잠금 안(9c S-3). 가져오는 것: `threading`·`collections`·`datetime`·`ports` — 네트워크·LLM·키 없음 |
| 7.3 서비스 가드 | 맞음 | 첫 `line`은 AI 밝힘 문장(같은 읽기에서 CALLEE가 먼저여도 막음), AI 줄 `disclosed ⊆ share label`, seq 빈틈 앞까지만(다음 회차에 다시 읽음), 500자 자름. 어긴 사건과 그 뒤는 저장하지 않음(`_guard`가 앞의 사건만 돌려줌), 요약도 저장된 줄로 만들어 어긴 값이 남지 않음 |
| 9.8 끝난 까닭 문구 | 맞음 | `notices.CALL_END_RESULTS` 9개 그대로(9c), 요약 `결과:` 줄이 이것을 씀 |
| 10.1 `call_lines` | 맞음 | PK `(call_id, seq)`, FK `calls.id` ON DELETE CASCADE, 칼럼 길이·NULL(QA `[sqlite]`·`[pg]` 스키마 테스트). 마이그레이션의 `sa.DateTime()`은 0008과 같은 꼴(ORM `UtcDateTime`) |
| 10.2 마이그레이션 번호 | 맞음 (임시 사슬) | `0012_call_lines`(리드 배정), `down_revision = 0009…`(PR을 올릴 때 main head). 리드가 merge 때 0010·0011 뒤로 사슬을 고친다(리드 지시대로 손대지 않음). `downgrade`는 테이블을 지움, `test_migrations.py`가 덮음 |
| 10.3 저장소 메서드 | 맞음 | `in_progress_all`(사용자 상관없이 진행 중, `placed_at, id` 순, 상한), `advance_seq`(→ bool), `add_lines`, `lines(call_id, after_seq)`, 더해서 `next_line_seq`(예시 밖, I-34) |
| 10.4 #4 (작업끼리) | 맞음 | 끝내기는 `end` 조건부 UPDATE와 알림 저장이 한 트랜잭션: PostgreSQL READ COMMITTED에서 늦은 쪽 UPDATE는 앞 트랜잭션의 커밋을 기다린 뒤 조건을 다시 봐 0행 → 알림 없음. `_store`와 `_end`도 같은 `calls` 행을 먼저 잠근 뒤 `next_line_seq`를 읽어 줄 번호가 겹치지 않음. 두 파드 × 두 스레드 장벽 테스트 `[sqlite]`·`[pg]`(QA 4종, Dev `test_pg_two_pods_tick_the_same_call_once` 2종) |
| 10.4 #5 | 맞음 | `advance_seq` 조건부 + PK. 진 쪽은 줄을 넣지 않고 오류 로그 없음 |
| 10.4 #4 (끊기·받기 쪽), #6 API | 해당 없음 | 10b (제안 S-1) |
| 11장 시계 | 맞음 | 모든 시각은 주입한 `Clock`. 5분·60초는 `started_at`·`placed_at` 기준. 통화 중 20:00을 넘어도 끊지 않음(W-16, 작업은 시간대를 보지 않음) |
| 12장 환경 변수 | 맞음 | `CALL_TICK_SECONDS` 기본 1, 0이면 작업 없음(`test_default_call_tick_seconds_is_one`, `test_zero_tick_starts_no_call_job`). `pytest_configure`가 0. `CALLING_ENABLED`가 꺼져도 작업은 돌며 진행 중 통화만 `DISABLED`로 끝냄 — 걸지도, 사건을 읽지도 않음(리뷰 테스트) |
| 13장 로그 | 맞음 | 새 줄: `call tick active= advanced= ended=`(DEBUG), `call ended reason=`, `call adapter error type=`, `call advance error type=`, `call end retry/failed reason=`, `call job error reason=`(G-8). 번호·이름·용건·받아쓰기·요약·share·표식 없음(Dev `test_logs_hold_no_number_name_task_lines_summary_or_ref`, QA DEBUG 전체 검사, 끝난 까닭 다섯) |
| 14장 비기능 | 맞음 | 작업 한 번은 진행 중 통화 수만큼(최대 100). 새 라이브러리 없음. `call_service.py`는 `threading` 밖에 프레임워크를 가져오지 않음(`test_architecture.py` 통과) |
| 16장 10a 행 | 맞음 | `AC27-2`(통화), `AC27-5`(5분), `AC27-6`, `AC27-8`(진행 중), 경합 #4·#5: QA `tests/acceptance/test_ac27_call_run.py`(로컬 48 + `pg` 6), Dev `tests/unit/test_call_progress.py`, `tests/api/test_call_progress_api.py` |
| 16.1 기존 테스트 영향 | 맞음 | `pytest_configure` 행(10a). 상태 파일에 `test_migrations.py`·QA `test_qa_ac26_6_…` `HEAD` 상수와 `test_practice_telephony.py` 이름 바뀜이 적혀 있음(머리 상수·이름만, I-28 표에 올릴 만한 기대 바뀜 아님) |
| 18장 순서 4 | 맞음 | 6.2의 5, 6.3·6.4, 7.2 각본, 7.3, `call_lines`, 작업, `pytest_configure`. 나눌 곳(요약 표·`declines_ai`·`long_talk`를 10b로)은 쓰지 않음(③) |
| 크기 (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` **Dev 453줄 추가, 26줄 삭제** — spec 예상 약 365 → **1.24배**. 리뷰 G-8 반영 후 **472줄 추가, 29줄 삭제 → 1.29배**. PR 본문·상태 파일에 이유와 커밋 경계(줄 저장 128 / 각본 103 / 작업·끝·요약 220 / S-1 2, 나눈다면 231 / 222)가 있음 |

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 10a에서 | 결과 |
| --- | --- | --- |
| 스위치 | 진행 중에 끈 파드(같은 DB)의 회차 → `DISABLED`(QA `[sqlite]`·`[pg]`), 끈 작업은 걸지도 사건을 읽지도 않음(리뷰 테스트). 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 남은 위험 1 |
| 통화 작업 | 파드마다 1초, 조건부 UPDATE로 한 번(#4·#5 `pg`), 새 어댑터 인스턴스로 이어 읽기(상태 없음), lifespan 켜기·끄기(종료 뒤 `call-job` 스레드 없음). 여러 파드 실제 동작은 스테이징이 없어 확인 못 함 | 맞음 / 남은 위험 2 |
| 한 통 규칙 | 9c에서 확인. 10a는 끝난 통화가 다음 통화를 막지 않음만 | 맞음 |
| 30일 지우기 | 10b | 해당 없음 |
| `place` 실패 | 9c에서 확인 | 해당 없음 |
| 시간대 | 작업은 시간대를 보지 않음(W-16) | 맞음 |
| 진행 폴링 | 10b·12a | 해당 없음 |

### 4. QA spec 질문 처리

QA spec 질문 없음. QA 하네스 요청 없음. QA 남은 위험 2(G-8)는 리뷰가 리드 결정대로 반영했다. Dev가 쓴 CLAUDE.md "연습 통화 진행·끝 (KAN-56 10a)" 줄을 코드와 대조했다(`TickResult`, 각본 시각, `script_events`, `uow.calls.lines`, `TAKEN_OVER` 흉내, 끈 `CallService`, `_ScriptedPort`·`_FailingPort`, `calls` 100개, 작업 켜기). 맞음. 스레드 이름만 G-8에 맞춰 `call-job`으로 고쳤다.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 (코드·테스트) |
| --- | --- | --- |
| 요약은 여러 파드의 동시 회차에서도 정확히 한 번 | 맞음 | 요약 알림을 쓰는 곳은 `CallService._end` 하나. 같은 트랜잭션의 첫 문장이 `calls.end`(`WHERE id = ? AND status IN ('DIALING','IN_PROGRESS','TAKEN_OVER')`)이고 0행이면 알림 없이 돌아감. PostgreSQL에서 늦은 트랜잭션은 행 잠금을 기다렸다가 조건을 다시 봐 0행. 순번 충돌로 첫 시도가 롤백되면 다시 하는 쪽도 같은 조건부 UPDATE부터. 테스트: QA `test_race4_*` 4종 × `[sqlite]`·`[pg]`(두 파드 × 두 스레드 장벽, 사용자 메시지 동시 저장 포함), Dev `test_pg_two_pods_tick_the_same_call_once`(끝 사건·5분), 끝난 뒤 회차가 더 돌아도 1개. 리뷰가 `-m pg` 전체를 로컬 PostgreSQL 16에서 다시 돌림(6장) |
| 로그에 번호·이름·용건·share 없음 | 맞음 | 새 로그 줄은 까닭·예외 이름·개수뿐(13장 행). `TelephonyError` 문구("practice place failed", "practice ref unknown")에 표식·번호 없음. 작업 스레드 예외 로그도 예외 이름만. Dev·QA 테스트가 DEBUG 전체에서 번호 세 꼴·상대 이름·용건·share label·value·받아쓰기·요약·`[연습 통화]`·표식이 없음을 봄 |
| 가드 위반 줄은 저장되지 않음 | 맞음 | `_guard`는 위반 사건 앞까지의 사건만 돌려주고 `_store`는 그것만 저장. 그 뒤 SYSTEM 고정 문장 하나와 `POLICY_STOP`. 요약은 저장된 줄로 만듦. 첫 줄 위반이면 저장 0줄. 테스트: QA `test_ac27_6_ai_line_disclosing_*`(말하려던 값이 줄·요약 어디에도 없음), `..._first_line_that_is_not_the_ai_opening_*` 4꼴, Dev `test_first_line_must_be_the_ai_opening`, `test_ai_may_only_disclose_shared_labels` |
| 연습 어댑터에 네트워크 없음 | 맞음 | `practice.py`는 `threading`·`collections.deque`·`datetime`·`app.application.ports`만 가져옴. 각본은 코드 안의 고정 문장. LLM·HTTP·키 없음, 조립은 늘 `PracticeTelephony()` |
| 종료 때 작업이 깨끗이 멈춤 | 맞음 | lifespan `finally`가 켠 작업마다 `stop()`(이벤트 + `join(5초)`), 스레드는 daemon. `run_due`는 바깥 호출을 하지 않음(연습 어댑터는 메모리 계산). 테스트: `test_call_job_runs_with_the_app_and_ends_the_call`(앱 종료 뒤 `call-job` 스레드 없음), 리뷰 `test_named_job_uses_its_own_thread_name_and_error_line`(`stop` 뒤 살아 있지 않음), 기존 `test_stop_ends_thread_and_no_more_calls` |
| `CALLING_ENABLED` 끔이면 회차가 걸거나 진행시키지 않음 | 맞음 | `run_due`/`advance`는 포트 `place`를 부르지 않음(걸기는 승인 경로 `ApprovalService._place` → `CallService.place` 하나, 승인 때 다시 검사의 순서 1이 스위치). `advance`의 첫 분기가 스위치 꺼짐: 사건을 읽지 않고 `_stop(DISABLED)`만 — 진행 중 통화를 끝낼 뿐(spec 6.3의 1, POL-64). 리뷰 테스트 `test_switch_off_tick_reads_no_events_and_places_nothing`이 `events` 호출 0, 포트 호출 `place`(켠 상태의 처음 걸기)·`hang_up`뿐, 다음 회차 `TickResult(0,0,0)`을 고정 |

### 6. 테스트 숫자 (리뷰가 직접 실행)

리뷰 커밋 전(`f665bda`):

```bash
uv run pytest -q                                   # 2774 passed, 689 deselected
```

리뷰 커밋 뒤(`4e33d40`, 문서 커밋은 코드 바뀜 없음):

```bash
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                   # 2778 passed, 3 skipped, 687 deselected, 커버리지 99.52%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs                       # 279 passed, 3189 deselected, 건너뜀 0 (로컬 PostgreSQL 16)
uv run ruff check . && uv run ruff format --check .   # 통과
```

늘어난 4개(로컬)·1개(`pg`)는 리뷰 테스트(`test_reminder_job.py` 2, `test_check_llm.py` 1, `test_call_progress.py` 1 × `[sqlite]`·`[pg]`). 건너뜀 3개는 원래부터 있는 실제 API 키 없는 `live` 테스트. 새 테스트에 skip·xfail 없음. 화면은 바뀌지 않아 CI `ui`로 본다. `mypy app`은 CI에 없고 리뷰 전후 같은 결과(프레임워크 스텁 없음, 72건 그대로).

AC 밖 spec 동작의 테스트: `DIAL_TIMEOUT` 59/61초, 읽기 실패 실패·실패·성공·실패·실패 → 진행 중, seq 빈틈, 500자·200자 자름, 모르는 끝 까닭·말한 이, `_end` 순번 충돌 한 번·두 번, 한 통의 예외가 다른 통화를 막지 않음, `hang_up` 실패여도 끝남, 표식 없는 `IN_PROGRESS`는 5분만 봄, 9c S-1(`approval_id` 대조) — 모두 Dev 단위·QA 인수 테스트에 있다. I-31(uuid `id`로 순서 정하기): `in_progress_all`의 `ORDER BY placed_at, id`는 같은 시각의 동점 가르기일 뿐 뜻 있는 순서가 아님(회차 안 처리 순서). 줄 순서는 정수 `seq`. 흔들린 테스트(I-42): 없음(QA가 경합 테스트를 `[sqlite]`·`[pg]` 각 8번 더 돌림, 리뷰 실행도 한 번에 통과).

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인은 운영 환경이 없어 확인 못 함(15장).
2. **10a~10b 사이에도 `CALLING_ENABLED`를 켜지 않는다.** 통화는 작업으로 끝나지만 끊기·내가 받기·기록 API가 없다(10b). 스위치 기본 꺼짐이라 배포 영향은 없다(중간 PR, D-4). 작업 자체는 스위치와 상관없이 파드마다 1초에 한 번 진행 중 통화를 읽는다(`status` 조건은 `ix_calls_status_ended`의 앞 칼럼이라 색인을 탄다).
3. 마이그레이션 `0012_call_lines`의 `down_revision`은 임시 `0009_todo_user_reminder_index`. 0010(#62)·0011이 먼저 merge되면 **리드가 merge 때 사슬을 고친다**(그때 `test_migrations.py`의 0012 내리는 곳도). 그 전에 이 PR을 먼저 merge하면 사슬은 그대로 맞고 뒤 PR들이 0012 뒤로 붙어야 한다.
4. 제안 S-1(스냅숏 상태로 마무리 줄 고르기)은 10b의 내가 받기와 함께 봐야 한다.
5. 9a·9b·9c 남은 것(사람 결정 H-1 `caller_name` 금지 낱말 미검사, 결합 문자 우회, 활동 기록 대상 제목에 상대 이름, 걸기 실패의 승인 `OK`)은 그대로(막지 않음).
6. D-4: 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 리뷰 커밋의 CI 결과는 8장.

merge 방법: squash 권장(`KAN-56: 연습 통화 진행·끝·요약 (#63)` 꼴). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"과 아래 9장을 공용 표에 모으고 KAN-56 spec wiki 사본(2장 `reminder_job.py` 줄, 6.3의 1·9와 마지막 문단, 13장, 변경 이력 두 행)을 고친다. 10b는 이 merge 뒤 main에서 자른다.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 전 head `f665bda`) | `test`, `pg`, `ui`, `allure-report`, `build` 모두 success (QA 보고서 7장의 실행과 같은 워크플로) |
| CI (리뷰 커밋 `7ab394e`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49672013937 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49672013807 (`image-build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| main 워크플로 최근 결과 (I-27) | `CI`·`deploy` `facd109` success (그 앞 `61dce03`·`9c54566`·`062790e`도 success) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

### 9. 리드가 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| Dev 해석 둘(마무리 AI 줄은 `IN_PROGRESS`만, 서비스가 끊는 네 까닭은 연결된 통화면 `hang_up` 먼저)을 spec 6.3의 1·9에 기록(Dev 해석 2) | ① 문서 맞춤 | 리드 결정, 상태 파일 "기록할 것" |
| G-8: 통화 작업 스레드 `call-job`, 예외 로그 `call job error reason=<예외 이름>`(`ReminderJob` `name`·`label`) | ② 기술 결정 | sprint6-g2-review G-8, 리드 결정 |
| R-1: 확인 스크립트 앱의 통화 작업 끔 | 경미, 고침 | KAN-49 리뷰 R-1과 같은 종류 |
| 크기: `app/` Dev 453줄(1.24배) ③ 예외, 리뷰 G-8로 472줄(1.29배) | ③ | D-9, I-41 |
| 제안 S-1·S-2·S-3은 10b에서 검토 | 제안 | — |
| 10a~10b 사이 `CALLING_ENABLED`를 켜지 않는다 | 운영 메모 | 7장 2 |

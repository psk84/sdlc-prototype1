# KAN-56 리뷰 — PR 10b (끊기·내가 받기, 통화 기록 API, 열람 기록, 30일 지우기)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-56/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 10b 부분(2장 10b 줄, 3.1·3.2, 5.3~5.7, 6.3의 8·9와 끝(10분에 한 번), 6.4, 6.5, 6.6, 9.8 문구, 10.1 `call_access_logs`, 10.2, 10.3, 10.4 #4(끊기·받기 쪽)·#6·#7, 11~15장, 16장 10b 행·경합 행, 16.1, 18장 순서 5, W-9~W-15·W-19), 기획서 S27 `AC27-5`(끊기·받기)·`AC27-7`, 정책서 POL-17·55·61·62·64·65와 8장 새 코드 세 행, QA 보고서 `docs/qa/KAN-56/qa-report-10b.md`, 10a 리뷰 `review-10a.md`의 제안 S-1·S-2·S-3.

## PR 10b KAN-56 PR #66 (`agent/dev-KAN-56-10b`, 중간 PR)

대상: Dev 커밋 4개(`b546d93` 제어 API, `dff87ca` 목록·한 건·열람 기록, `d0b1a55` 30일 지우기, `7c57e77` 상태 파일), QA 커밋 2개(`7405a8c` 인수 테스트·보고서, `ddea963` CI 링크), 리뷰 커밋(아래 8장). base main `1a1a03b`(PR 10a merge), 쌓인 PR 아님. PR을 올린 뒤 main에 #64(KAN-54 7b, 마이그레이션 없음)가 `82d2c2e`로 들어와 `CLAUDE.md` "가짜 어댑터 사용법" 표가 충돌했다 → 리뷰가 `origin/main`을 합침(`813a292`, 양쪽 줄 유지: 10a 고친 줄·10b 새 줄 + main의 7b로 고친 "푸시 등록" 줄). 그 밖의 파일(`ports.py`, `notices.py`, `repositories.py`)은 자동 합침. 리드 수정 커밋 없음(I-44). 마이그레이션 사슬(`0013` → `0011`, 열린 #65의 `0012`)은 리드 지시대로 손대지 않았다. 범위 밖(지적하지 않음): 화면(12a·12b), 열람 기록 보관 기간(20.2 제안 2, 사람 결정 대기).

### 1. 결론

**merge 가능.** 끊기·내가 받기(5.5·5.6·6.5), 통화 기록 목록·한 건과 열람 기록(5.3·5.4, POL-62), 새 에러 코드 셋(5.7, 정책서 8장), 30일 지우기(6.6, W-15·W-19), `call_access_logs`(10.1)가 spec대로이고, 10a 리뷰 제안 S-1(받기 대 작업의 끝 경합)·S-2(`_failures` 치우기)·S-3(`app.call` 로거)이 모두 반영됐다(5장). 차단 0, 주요 0, 경미 2(R-1 연습 어댑터에선 영향 없는 포트 알림 빈틈 — 실제 어댑터 때 처리, R-2 작은 중복 — 기록만). QA 결함 0, QA spec 질문 3(모두 ① 문서 맞춤으로 처리), 하네스 요청 0. 사람 결정 항목 없음. 크기는 `app/` 613줄(예상 295의 2.08배)로 400을 넘지만 리드가 ③ 크기 예외로 받아들였다.

**Dev 해석으로 spec을 고친 수: 3** (리드 ①, 동작 바뀜 없음 — 코드가 이미 이렇게 함): (가) 6.3의 8·9와 10.4 #4 — 작업은 읽은 상태로만 끝내고 0행이면 한 번만 다시 고르며, 서비스가 끊는 끝의 포트 `hang_up`은 끝내기 커밋 뒤 이긴 경우만(QA 질문 1), (나) 5.4 `last_seq`의 뜻과 지운 뒤 값(QA 질문 3), (다) 5.5·5.6 응답 모양(둘 다 5.3 항목)·다시 받기(포트·줄·시각 그대로)·요약 알림 두 번 실패면 503(QA 질문 2). 그 밖에 ② 기록 하나(2장·6.3 끝: 통화 작업 로거 `app.call`, S-3).

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `app/application/call_service.py:508-526` (`hang_up`, 포트 518행), `:527-551` (`take_over`, 포트 539행) | spec 6.2의 4, 6.5, 10.4 #6, 7.4 | 끊기·내가 받기는 통화를 한 번 읽은 `provider_ref`로만 포트에 알린다. 그 읽기가 `DIALING`(표식 없음)이고, 그 뒤 `place`의 `set_placed`가 커밋되며 `place`가 아직 진행 중 상태를 본 다음에 끊기·받기의 쓰기가 커밋되면, 어느 쪽도 포트 `hang_up`·`take_over`를 부르지 않는다. 리뷰가 순서를 고정한 임시 테스트로 재현: 끊기 → `ENDED`·`HUNG_UP`, 표식 있음, 포트 호출 0 / 받기 → `TAKEN_OVER`, 포트 호출 0. 10.4 #6이 막는 꼴(끊기가 `set_placed`보다 먼저 커밋)은 맞게 동작한다(Dev `test_control_while_placing_is_passed_to_the_port_after_placing`, QA `test_race6_*`). **연습 어댑터에서는 영향 없음**: `take_over`는 아무것도 하지 않고(POL-61), 끝난 통화는 작업이 사건을 읽지 않아 `hang_up`을 안 불러도 보이는 것이 같다. 실제 어댑터에서는 끊긴 줄 아는 통화가 상대 쪽에서 이어질 수 있다. 다시 읽은 표식으로 한 번 더 알리면 좁은 겹침에서 두 번 알리게 되어(받기는 사용자 전화를 두 번 울릴 수 있음) 간단한 고침이 아니다 | 고치지 않음. 실제 어댑터(spec 7.4, 다음 스프린트) 후속: 포트에 알렸는지 DB 표시로 한 번만 알리거나, 어댑터 `hang_up`·`take_over`를 같은 표식에 멱등으로. 리드가 후속 티켓으로 기록 |
| R-2 | 경미 | `app/adapters/inbound/http/routers.py:262` (`limit … = 20`), `schemas.py` `CallDetailOut.of`, `call_service.py:520-523` | 리드 요청(중복·부푼 코드 짚기) | (가) 목록 기본값 `20`을 라우터에 글자로 다시 씀(`call_service.LIST_LIMIT_DEFAULT`와 둘. 다른 목록 경로 67·199행도 같은 꼴이라 repo 관례), (나) `CallDetailOut.of`가 지운 통화의 `share`·`lines`·`summary`를 다시 가림 — 30일 지우기가 이미 비우므로 두 군데가 같은 규칙을 가짐(해는 없음, 방어), (다) `hang_up`의 `if (\n current.is_active\n ):  # …` 꼴은 줄 끝 주석 때문에 포매터가 만든 것. 그 밖에 크게 부푼 곳은 없다: 늘어난 줄의 상당수는 spec 절을 가리키는 docstring(포트 46줄 대부분)과 5.4의 20칸 스키마(119줄) | 기록만(동작 같음). 12a·12b에서 화면과 함께 손댈 때 정리해도 됨 |

리뷰가 따로 더한 테스트는 없다. AC 밖 spec 동작(W-12 다시 받기, W-14 끊기·끝 겹침, 6.4의 3 두 번 실패 503, 표식 없는 `DIALING` 끊기·받기, `limit` 경계·틀린 커서, 정확히 `limit`개면 `next_cursor` 없음, 30일 꼭·1초 넘김 경계, 100개 넘는 지우기 한 번에, 10분 간격, 두 파드 동시 지우기 `[sqlite]`·`[pg]`, 받은 뒤 스위치 꺼짐, 두 번 바뀌면 다음 회차)은 Dev 단위·QA 인수 테스트에 모두 있다. QA 남은 위험 1(`DISABLED`와 받기가 겹치는 꼴을 결정적으로 재현 못 함)은 Dev `test_switch_off_after_a_take_over_adds_no_ai_line_and_does_not_hang_up`(`[sqlite]`·`[pg]`)이 같은 꼴을 낡은 스냅숏으로 고정한다(작업이 `IN_PROGRESS`로 읽은 통화를 받은 뒤 꺼진 서비스로 `advance` → `DISABLED`, AI 줄 없음, `hang_up` 없음).

### 3. 문서 대조표

| spec | 결과 | 확인 |
| --- | --- | --- |
| 2장 바뀌는 파일 (10b 줄) | 맞음 (리뷰가 `reminder_job.py` 줄 고침) | `errors.py` 셋, `call_service.py`(`hang_up`·`take_over`·`list_calls`·`detail`·`purge`), `orm.py` `CallAccessLogRow`, `repositories.py` `replace_content`·`take_over`·`list_placed`·`log_access`·`purge_content`·`delete_unplaced`, 마이그레이션 `0013_call_access_logs`, `schemas.py`·`routers.py` `/v1/calls`, `reminder_job.py` `logger_name`(S-3) |
| 3.2 상태·`HUNG_UP` | 맞음 | 진행 중 셋만 끊기·받기 대상, `REQUESTED`·`DENIED`·`BLOCKED`는 404(걸지 않음), `ENDED`는 409 |
| 5.3 목록 | 맞음 | `placed_at` 있는 본인 통화만, `placed_at`·`id` 내림차순, 커서(활동 기록과 같은 `encode/decode_cursor`, 틀리면 400), `limit` 1~50 기본 20, 칸 열 개(번호·용건·받아쓰기·요약 없음), 열람 기록 없음(W-10) |
| 5.4 한 건 | 맞음 (`last_seq` 문구 고침) | 20칸, 번호는 표시 형식, `after_seq`보다 큰 줄만, 음수·정수 아님 400, 404 셋(남의 것·없음·걸지 않음), 200마다 같은 트랜잭션에 열람 기록(쓰기 작업 단위 안에서 읽기·기록·커밋), 지운 뒤 `lines []`·`summary null`·`share []`·`content_deleted true`. `last_seq` = 돌려준 마지막 줄, 없으면 `after_seq` — QA 질문 3, 리뷰가 문구 정리 |
| 5.5 끊기 | 맞음 (503 한 줄 더함) | 본문 무시, 표식 있으면 포트 먼저(실패 503, 상태 그대로), `_end(HUNG_UP)`, 0행이면 끝난 통화 200(W-14), 응답 5.3 항목. 요약 알림 두 번 실패로 진행 중이면 503(다시 누를 수 있음) |
| 5.6 내가 받기 | 맞음 (응답 모양·다시 받기 문구 더함) | `DIALING`·`IN_PROGRESS` → `TAKEN_OVER`·`taken_over_at`·SYSTEM 줄을 한 트랜잭션, 이미 받음은 포트·줄·시각 그대로 200(W-12), `ENDED` 409, 포트 실패 503. 응답은 5.5와 같은 모양 — QA 질문 2 |
| 5.7 에러 | 맞음 | `CallNotFoundError` 404·`CallAlreadyEndedError` 409·`CallControlFailedError` 503, 문구 9.8과 글자까지 같음. 정책서 8장 세 행(화면 문구는 `(…)`, 7a와 같은 방식, DS-7) |
| 6.3의 8·9 | 맞음 (문구 고침) | 리뷰 10a S-1 반영: `calls.end(..., from_status)`, 0행이고 아직 진행 중이면 `_StatusMoved`로 한 번 다시 고름, 두 번째는 다음 회차, 포트 `hang_up`은 이긴 뒤 읽은 상태가 `IN_PROGRESS`이고 표식이 있을 때만. QA 질문 1·Dev ① 요청대로 spec 고침 |
| 6.3 끝 (10분에 한 번 지우기) | 맞음 | `run_due` 끝, 첫 회차 바로, 그 뒤 파드 메모리 시각으로 10분. 실패해도 시각 갱신(예외는 작업이 `call job error`로 남김). `CALL_TICK_SECONDS=0`이면 함께 멈춤(12장) |
| 6.4 `_end` | 맞음 | 끊기·받기 경합에서도 요약 알림은 이긴 쪽만 1개. 순번 충돌 한 번 다시 그대로 |
| 6.5 | 맞음 | 위 5.5·5.6. 연습 어댑터 `take_over`는 호출 기록만(POL-61). R-1은 실제 어댑터 때 |
| 6.6 30일 지우기 | 맞음 | `ENDED`·`ended_at < now − 30일`·`content_deleted_at` 없음을 100개씩, 행마다 조건부 UPDATE(`content_deleted_at IS NULL`) 이긴 경우만 줄 삭제와 요약 알림 본문 고정 문장(`replace_content`), 번호·이름·용건·상태·시각은 남김, `share '[]'`(W-19). 걸지 않은 행(`created_at` 30일 넘음) 삭제(W-15). 열람 기록 남김. 두 파드는 같은 `(ended_at, id)` 순서로 잠가 교착 없음, 진 쪽은 0행 |
| 9.8 문구 | 맞음 | 에러 문구 셋과 SYSTEM 받기 줄, 지운 요약 알림 문장 |
| 10.1 `call_access_logs` | 맞음 | `id` 36 PK, `user_id` 64, `call_id` 36(FK 없음), `viewed_at`, 색인 `(call_id, viewed_at)`. 마이그레이션 `sa.DateTime()`은 0011과 같은 꼴(ORM `UtcDateTime`). 칼럼에 번호·내용 없음(QA 스키마·값 테스트) |
| 10.2 마이그레이션 번호 | 맞음 (임시 사슬) | `0013_call_access_logs`, `down_revision = 0011_call_lines`. #65(`0012`)와의 사슬은 리드가 merge 때 고침. `downgrade`는 색인·테이블 삭제, `test_migrations.py` HEAD 상수 0013 |
| 10.3 저장소 | 맞음 | 예시의 메서드 모두, `end`에 `from_status`(예시 밖, I-34), `log_access`에 id 인자 |
| 10.4 #4 (끊기·받기 쪽) | 맞음 (기대 결과 한 줄 더함) | Dev `test_hang_up_take_over_and_time_limit_at_once_end_with_one_summary`(`[sqlite]`·`[pg]`), QA `test_race4_*`(작업 도중 받기 셋·끊기, 네 스레드 동시) `[sqlite]`·`[pg]` |
| 10.4 #6 | 맞음 | 표식 전에 끊기·받기 → `place`가 커밋 뒤 보고 포트에 알림(순서 고정 테스트 Dev 1·QA 2). 반대 순서 빈틈은 R-1 |
| 10.4 #7 | 맞음 | READ COMMITTED, 지운 뒤 보기 `content_deleted true`(QA). PostgreSQL 따로 확인 안 함(spec "아니오") |
| 11장 시계 | 맞음 | 끊기·받기·열람·지우기 시각 모두 주입한 `Clock`, API는 Z |
| 12장 환경 변수 | 맞음 | 새 변수 없음 |
| 13장 로그 | 맞음 | 새 줄 `call purge content= rows=`, `call adapter error type=`(포트 실패), 로거 `app.call`. 요청 로그는 경로 틀, `after_seq` 없음. 번호·이름·용건·받아쓰기·요약·share·표식 없음(QA DEBUG 전체 검사, 포트 실패 로그 검사) |
| 14장 비기능 | 맞음 | 지우기 100개씩, 한 건 보기는 PK·`(call_id, seq)` 범위. `call_service.py`는 프레임워크를 가져오지 않음(`test_architecture.py` 통과, 새 의존은 응용 계층 `activity_query`뿐) |
| 16장 10b 행·경합 행 | 맞음 | `AC27-5` → QA `tests/acceptance/test_ac27_call_control.py`, `AC27-7` → QA `test_ac27_call_records.py`. 경합 #4·#6은 spec이 예로 든 `test_ac27_call_races.py`·`test_call_service.py` 대신 `test_call_control.py`(Dev)·`test_ac27_call_control.py`(QA)에 있음(자리는 예시) |
| 16.1 기존 테스트 영향 | 맞음 | `test_ac27_3_there_is_no_api_to_create_an_approval` 좁힘(QA가 강화), HEAD 상수 셋 — PR 본문·상태 파일에 있음(I-28) |
| 18장 순서 5 | 맞음 | 5.3~5.7, 6.5·6.6, `call_access_logs`, 정책 8장 세 행. 커밋 단위도 18장 예시대로 |
| 크기 (D-9, I-29, I-41) | 400 넘음, 리드 ③ 예외 | 테스트를 뺀 `app/` **613줄 추가, 25줄 삭제** — spec 예상 약 295 → **2.08배**. 리뷰 커밋은 `app/` 바뀜 없음. PR 본문·상태 파일에 이유와 커밋 경계(제어 231 / 기록 248 / 지우기 136) |

#### 15장 운영 환경에서 달라지는 것 (I-45)

| 항목 | 10b에서 | 결과 |
| --- | --- | --- |
| 스위치 | 바뀜 없음. 받은 뒤 꺼짐은 `DISABLED`, AI 줄·`hang_up` 없음(Dev). 배포 뒤 사람 확인은 운영 환경 없음 | 맞음 / 남은 위험 1 |
| 통화 작업 | 끊기·받기와 두 파드 작업 동시(`pg`), 작업 도중 받기·끊기(`pg`). 여러 파드 실제 동작은 스테이징 없음 | 맞음 / 남은 위험 1 |
| 한 통 규칙 | 끊은 통화가 다음 통화를 막지 않음(QA) | 맞음 |
| 30일 지우기 | 파드마다 10분, 두 파드 동시 `[sqlite]`·`[pg]`(spec은 확인 안 한다고 했으나 Dev·QA가 더함). `CALL_TICK_SECONDS=0`이면 멈춤은 운영 설정 | 맞음 |
| `place` 실패 | 9c. 10b는 포트 끊기·받기 실패 503 | 맞음 |
| 시간대 | API Z | 맞음 |
| 진행 폴링 | API 꼴과 폴링마다 열람 기록(W-11). 로드밸런서 뒤 지연은 화면(12a) | 맞음 / 12a |

### 4. QA spec 질문과 Dev 해석 처리

| # | 질문·해석 | 결정 | 반영 위치 |
| --- | --- | --- | --- |
| Dev 1 = QA 1 | 6.3의 9 순서: 서비스가 끊는 끝의 포트 `hang_up`은 끝내기 커밋 뒤 이긴 경우만, 읽은 상태로만 끝내고 0행이면 한 번 다시 고름. 받은 통화는 끊지 않음 | 받아들임. 10a 리뷰 S-1의 목적(받은 통화를 끊지 않음)대로이고 "즉시 끊음"(1장)은 같은 회차 안이라 그대로. 제품 결정 바뀜 없음 → ① | spec 6.3의 8·9, 10.4 #4 기대 결과, 변경 이력 |
| Dev 2 = QA 3 | 5.4 "지운 뒤 `last_seq` 그대로": 칼럼이 없어 `last_seq` = 돌려준 마지막 줄, 없으면 `after_seq` | 받아들임. 폴링하던 화면(9.2·8장, `after_seq` = 앞 `last_seq`)에는 값이 그대로라 spec의 뜻(폴링이 엇나가지 않음)을 지킨다. 지운 통화는 줄이 없어 처음 보기의 0은 화면에 영향 없음(9.3은 `content_deleted`로 그림). 칼럼을 더하지 않음 → ① | spec 5.4 두 줄 |
| Dev 3 | 정책서 8장 새 행 화면 문구 `(…)` | 받아들임. 7a(`PUSH_*`)와 같은 DS-7 방식, `test_screen_texts_match_policy_table`이 `(` 행을 뺌. **12a가 `messages.js`에 넣으며 괄호를 벗기고 테스트 코드 집합에 셋을 더한다** | spec 고침 없음(12a 할 일로 기록) |
| Dev 4 = QA 2 | 5.6 응답 모양(5.5와 같음), 다시 받기는 줄·시각 그대로, 끊기 요약 알림 두 번 실패면 503 | 받아들임. W-12 "200 그대로"의 자연스러운 뜻이고, 503은 6.4의 3(진행 중 그대로)과 5.5 "다시 누를 수 있음"을 잇는 것 → ① | spec 5.5 한 문장, 5.6 문장 |
| 10a S-3 | 통화 작업 로거 `app.call` | ② 기록 | spec 2장 `reminder_job.py` 줄, 6.3 끝 문단 |

QA 하네스 요청 없음. Dev가 쓴 CLAUDE.md "끊기·내가 받기 (KAN-56 10b)" 줄과 고친 10a 줄을 코드와 대조했다(경로, 응답 칸 열 개, 409·404·503, `container.calls._port` 바꾸기, `CallAccessLogRow`, `purge(now)` 반환값, 10분·첫 회차, 경계, 로거). 맞음. main 합침에서 7b가 고친 "푸시 등록" 줄을 지키고 10b 줄을 그 앞에 둠.

### 5. 리드가 짚은 것

| 확인할 것 | 결과 | 근거 (코드·테스트) |
| --- | --- | --- |
| 10a S-1: 받기 대 작업 끝 경합, 포트 `hang_up`은 끝 커밋 뒤 이긴 경우만 | 맞음 | `_stop`(`call_service.py:417-436`): 읽은 상태로 AI 줄 여부를 정하고 `_end(..., from_status=call.status)`가 True일 때만, 읽은 상태가 `IN_PROGRESS`이고 표식이 있으면 `hang_up`. `_end`(:474-477) 0행이면 같은 트랜잭션에서 다시 읽어 진행 중이면 `_StatusMoved` → 롤백 → `advance`가 새 통화로 한 번 다시(:297-309). 모든 작업 끝내기 길(`DIAL_TIMEOUT`, 끝 사건, 5분 SYSTEM, `_stop`)이 `from_status`를 줌. 끊기(`hang_up`)·`place` 실패는 `from_status` 없이 진행 중 셋 전부(사용자·걸기 쪽이라 맞음). 테스트: Dev `test_time_limit_after_a_take_over_*`, `test_service_end_hangs_up_only_after_winning`, `test_status_moving_twice_*`, QA `test_race4_takeover_wins_*`·`_during_adapter_error_*`·`_during_policy_stop_*`(`hang_up` 0번) `[sqlite]`·`[pg]` |
| 10a S-2: `_failures` 치우기 | 맞음 | 지우기 회차(10분)에 진행 중 목록이 상한(100) 아래로 다 읽혔을 때만 진행 중이 아닌 id를 지움(`run_due` 251행, `_forget_failures` 258행). 상한에 닿은 회차는 건너뜀(덜 읽힌 진행 중 통화의 수를 지우지 않음). 테스트 `test_purge_pass_forgets_failures_*`, `test_failures_are_kept_when_the_active_list_was_cut` |
| 10a S-3: `app.call` 로거 | 맞음 | `ReminderJob(logger_name=)` 기본 `app.reminder`, `main.py` 통화 작업 `app.call`. 리마인더 로그 그대로. 테스트 `test_reminder_job.py` 둘 |
| 열람 기록·로그에 번호·받아쓰기·본문 없음 | 맞음 | `call_access_logs` 칼럼 넷(id·user·call·시각)뿐. 새 로그는 개수·예외 이름뿐. 에러 응답 문구에 번호·이름 없음. QA가 통화 둘을 요청부터 지우기까지 돌린 DEBUG 전체에서 번호 다섯 꼴·이름·용건·share·받아쓰기·요약·표식·`after_seq` 값이 없음을 확인 |
| 연습 어댑터만 | 맞음 | 조립은 늘 `PracticeTelephony()`, 10b는 어댑터 코드를 바꾸지 않음. 새 테스트는 연습 어댑터나 그 하위 클래스만 씀. 네트워크·키 없음 |
| 크기 ③ 예외, 부푼·중복 코드 | 기록 | 613줄(2.08배). 크게 부푼 곳 없음, 작은 중복 셋은 R-2 |
| main 합침 | 했음 | 충돌은 `CLAUDE.md` 한 곳. 합친 뒤 전체·`pg` 다시 돌림(6장) |

### 6. 테스트 숫자 (리뷰가 직접 실행, main 합친 뒤 `813a292`)

```bash
uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85
                                                   # 3359 passed, 3 skipped, 768 deselected, 2 xfailed, 커버리지 99.54%
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs                       # 360 passed, 3772 deselected, 건너뜀 0 (로컬 PostgreSQL 16)
uv run ruff check . && uv run ruff format --check .   # 통과
```

QA 보고서의 3213 passed·357 `pg`(합치기 전)에서 늘어난 146개·3개는 main의 #64(KAN-54 7b) 테스트. 건너뜀 3개는 원래부터 있는 실제 API 키 없는 `live` 테스트. 새 테스트에 skip·xfail 없음. 화면은 바뀌지 않아 CI `ui`로 본다. 리뷰 커밋은 문서만이라 이 숫자가 그대로다.

I-31(uuid `id`로 순서 정하기): `list_placed`의 `ORDER BY placed_at DESC, id DESC`는 spec 5.3이 정한 같은 시각 동점 가르기(커서와 짝). `purge_content`·`delete_unplaced`의 `(ended_at|created_at, id)`는 배치 순서·잠금 순서일 뿐 뜻 있는 순서가 아님. 줄 순서는 정수 `seq`. 흔들린 테스트(I-42): 없음(Dev 10번·QA 11번 더 돌림, 리뷰 실행도 한 번에 통과).

### 7. 남은 위험, 사람이 merge 전에 확인할 것

1. 스위치 기본 꺼짐의 배포 뒤 확인, 여러 파드 실제 동작은 운영·스테이징이 없어 확인 못 함(15장).
2. **화면(12a·12b) 전까지 `CALLING_ENABLED`를 켜지 않는다.** API는 생겼지만 끊기·받기 버튼이 없다.
3. 마이그레이션 `0013_call_access_logs`의 `down_revision`은 `0011_call_lines`. #65(8a, `0012`)가 먼저 merge되면 **리드가 merge 때 `0012…`로 고친다**(그때 `test_migrations.py` 등 HEAD 상수 셋도). 이 PR이 먼저면 #65가 0013 뒤로 붙어야 한다.
4. R-1: 실제 어댑터(다음 스프린트) 전에 끊기·받기와 `place`가 겹칠 때 포트 알림을 한 번만 하도록 정한다.
5. 열람 기록 보관 기간 없음(20.2 제안 2, 사람 결정 대기). 5분 통화 폴링이면 최대 150줄(W-11).
6. 12a 할 일: 정책서 8장 세 행 괄호 벗기기와 `test_screen_texts_match_policy_table` 코드 집합(Dev 3).
7. D-4: 결론 "merge 가능", 사람 결정 항목 없음, QA 결함 0. 리뷰 커밋의 CI 결과는 8장.

merge 방법: squash 권장(`KAN-56: 통화 끊기·내가 받기, 통화 기록, 30일 지우기 (#66)` 꼴). merge 뒤: 리드가 이 PR 상태 파일의 "기록할 것"과 아래 9장을 공용 표에 모으고 KAN-56 spec wiki 사본(2장 `reminder_job.py` 줄, 5.4·5.5·5.6, 6.3의 8·9와 끝 문단, 10.4 #4, 변경 이력 한 행)을 고친다.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (리뷰 전 head `ddea963`) | `test`, `pg`, `ui`, `allure-report`, `build` 모두 success |
| CI (리뷰 커밋 `ee96b46`, main 합침 `813a292` 포함) | https://github.com/psk84/sdlc-prototype1/actions/runs/49700643284 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49700643425 (`image-build` success). 이 줄을 더한 커밋도 CI를 다시 확인 |
| main 워크플로 최근 결과 (I-27) | `CI`·`deploy` `82d2c2e` success (그 앞 `1a1a03b` success) |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

### 9. 리드가 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| Dev 해석·QA 질문 셋을 spec에 기록(6.3의 8·9·10.4 #4, 5.4 `last_seq`, 5.5·5.6 응답·다시 받기·503). Dev 해석으로 spec 고친 수 3 | ① 문서 맞춤 | 4장 |
| 10a S-3: 통화 작업 로거 `app.call`(spec 2장·6.3 끝) | ② 기술 결정 | 10a 리뷰 S-3 |
| 정책서 8장 세 행 `(…)` — 12a가 괄호를 벗김 | ① (12a 할 일) | Dev 3 |
| R-1: 끊기·받기와 `place` 겹침의 포트 알림 빈틈 — 실제 어댑터 전에 후속 티켓(같은 에픽) | 경미, 후속 | 2장 |
| R-2: 작은 중복 셋(목록 기본값, 지운 내용 이중 가림, 포매터 꼴) | 경미, 기록만 | 2장 |
| 크기: `app/` 613줄(2.08배), 리뷰 커밋 바뀜 없음 | ③ | D-9, I-41 |
| main(#64 `82d2c2e`) 합침, 충돌 `CLAUDE.md` 표 한 곳 | 기록 | 리드 메모 |
| 화면 전까지 `CALLING_ENABLED=false` | 운영 메모 | 7장 2 |

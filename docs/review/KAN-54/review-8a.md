# KAN-54 리뷰 — PR 8a (아침 브리핑 설정)

작성: Review Agent · 2026-12-16 · 기준: spec `docs/specs/KAN-54/spec.md`(G2 위임 통과, `docs/specs/sprint6-g2-review.md` 반영)의 8a 부분(17장 3번째 줄: 3.3·3.4, 4.4, 6.4, 9장 브리핑 테이블·메서드, 그리고 2장, 4장 머리말·4.5, 6.1의 잡기·후보 조건, 9.4 브리핑 설정 경합, 10장, 12장 요청 로그, 14장, 15장 `AC25-4`·`AC25-5` API 행·Dev 필수 단위 `morning_brief_service`·마이그레이션, 15.1, 18장 W-10·W-18, 19장 SQ-1), 기획서 S25 `AC25-4`·`AC25-5`, 정책서 POL-67·POL-16·POL-1, Q-40, QA 보고서 `docs/qa/KAN-54/qa-report-8a.md`.

## PR 8a KAN-54 PR #65 (`agent/dev-KAN-54-8a`, 중간 PR)

대상: Dev 커밋 4개(`fa10c7c` 모델·저장소·마이그레이션 0012, `7c61b39` 서비스, `05d92be` API, `dfc95c7` 상태 파일), QA 커밋 2개(`9585ea0` 인수 테스트·보고서, `5dcfecc` CI 링크), Dev 커밋 3개(`f887fdd` main `82d2c2e`(7b) merge, `335b133` D-1 고침, `66be1c8` 상태 파일), 리뷰 커밋(QA 보고서 "D-1 재확인", spec Review 정리 R-1~R-3, 이 보고서, 상태 파일). base main `82d2c2e`, PR 안에 이미 들어 있음(`mergeable_state: clean`), 쌓인 PR 아님. 리드 수정 커밋 없음(I-44). 범위 밖(지적하지 않음): `run_due`·브리핑 문장·확인 작업 `*more`·시스템 프롬프트 한 줄·브리핑 푸시(8b), 화면(11b), PR #66·#67.

### 0. G4 재확인 (리드 ② 결정, 두 번째 QA 대신 Review가 맡음)

QA 테스트를 손대지 않고 head `66be1c8`(D-1 고침 `335b133`) 위에서 다시 돌렸다.

| 무엇 | 결과 |
| --- | --- |
| 원인 고침인가 | 맞음. `parse_brief_time`(`app/application/morning_brief_service.py:25`)이 예전에는 합친 분(`HH*60+MM`)만 30의 배수·300~660으로 봤다. 이제 분 칸(`MM`)을 먼저 따로 보고(`mins >= 60 or mins % 30`이면 400) 그다음 합친 분의 범위를 본다. spec 3.4 순서(정규식 → 분이 00이나 30 → 범위)와 같다. 시 칸은 범위가 막는다(`24:00` 1440, `99:00` 등 400) |
| D-1 네 꼴 `[minute_60]`·`[minute_90]`·`[minute_60_to_0500]`·`[minute_60_to_1100]` | 4 passed, 모두 400 `INVALID_REQUEST`, 저장 그대로 |
| `uv run pytest -q tests/acceptance/test_ac25_morning_brief.py tests/acceptance/test_qa_ac25_brief_storage.py` | 83 passed, 7 deselected, 실패 0 (QA 때 79 passed, 4 failed) |
| 다른 것이 깨지지 않음 | `not ui and not perf and not pg` 3406 passed, 3 skipped(live), 753 deselected, 2 xfailed. `-m pg -rs`(로컬 PostgreSQL 16) 345 passed, 건너뜀 0. Dev 단위 테스트 `test_parse_rejects_minutes_other_than_00_or_30` 13꼴 더함 |
| CI `66be1c8` (run 49699876763) | `test` 3406 passed·`pg` 345 passed·`ui` 407 passed·`allure-report` success, 이미지 `build`(run 49699876802) success |

**D-1 재확인 통과. 열린 코드 결함 0 → G4 통과.** QA 보고서 1장·4장에 "D-1 재확인"을 더했다.

### 1. 결론

**merge 가능.** 모델·상수(3.3), 시각 글자 검사(3.4, D-1 고침 포함), `GET`·`PUT /v1/morning-brief`(4.4: 기본값 읽기는 쓰지 않음, `StrictBool`, `time` 생략·null은 지금 값 W-18, 헤더 사용자만), 설정 저장(6.4: 쓰기 트랜잭션 하나, `last_*`를 덮지 않는 upsert, 지난 시각이면 `SET_AFTER` W-10, 그대로 다시 저장은 표시 안 함), 테이블·마이그레이션 0012(9.1·9.2), 저장소 네 메서드(9.3), 9.4 브리핑 설정 경합 둘(파일 SQLite·PostgreSQL 두 세션)이 spec대로다. 차단 0, 주요 0, 경미 3(R-1~R-3, spec 문구를 리뷰 커밋에서 맞춤), 제안 1(R-4, 기록만). 크기는 `app/` 328줄(예상 246의 1.33배)로 400 미만. QA 결함 1(D-1)은 닫힘, spec 질문 0, 하네스 요청 0. 사람 결정 항목 없음.

**Dev 해석으로 spec을 고친 수: 2** (R-1 3.4 숫자·전체 일치, R-2 6.4-3 비교 기준. 둘 다 동작은 그대로이고 spec 문구를 코드가 이미 하는, 기획서와 맞는 쪽으로 분명히 함). R-3(9.2 실제 번호, 15.1 두 행)은 리드 결정·기존 테스트 실제와 맞춘 것이라 Dev 해석 수에 넣지 않았다.

### 2. 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-54/spec.md` 3.4 (`app/application/morning_brief_service.py:22`) | spec 3.4, 기획서 Q-40 "HH:MM" | spec 정규식 `^\d{2}:\d{2}$`를 파이썬 뜻으로 읽으면 전각·아랍 숫자와 끝 줄바꿈(`"07:30\n"`)도 받는다. Dev는 `[0-9]{2}:[0-9]{2}` + `fullmatch`로 막았다(보수적 해석). QA는 문서로 기대값을 정할 수 없어 이 꼴을 테스트하지 않았다(QA 남은 위험 1). D-1(분 칸을 합친 분으로만 봄)도 spec 문장이 "분이 `00`이나 `30`"이라 맞았지만 경계 예에 없었다 | **spec 고침(리뷰 커밋, Review 정리 R-1)**: ASCII 숫자·전체 일치, 분 칸만 따로 봄, 경계 예 `"05:60"`·`"07:90"`·`"０８:００"`·`"08:00\n"`, `time`이 글자가 아니면 몸통 형식 400. 테스트는 Dev 단위(`"０８:００"`, `"٠٨:٠٠"`, `"08:00\n"`, D-1 13꼴)·API(`"０８:００"`)에 이미 있음 |
| R-2 | 경미 | `docs/specs/KAN-54/spec.md` 6.4-3 (`morning_brief_service.py:68`) | spec 6.1 ①·6.4-3, W-10 | Dev는 "지금 KST 시각 ≥ 오늘의 minute"을 초를 버린 `kst_minute(now) >= minute`로 비교하고 "08:00:30에 08:00으로 켜면 오늘 `SET_AFTER`"를 해석으로 적었다. `minute`이 정수라 `floor(지금 분) ≥ minute`과 `지금 ≥ minute분`은 늘 같다(07:59:59 거짓, 08:00:00 참) — 동작 차이 없음 | **spec 고침(리뷰 커밋, Review 정리 R-2)**: 6.4-3에 `kst_minute(now) >= minute`와 같음을 적음. 경계 테스트(07:59:59 표시 없음, 08:00:00·08:00:30 `SET_AFTER`)는 Dev·QA에 있음 |
| R-3 | 경미 | `docs/specs/KAN-54/spec.md` 9.2·15.1 | spec 9.2·15.1, SQ-1, I-28 | 9.2 예상 번호(0009·0010)가 실제(7a `0010_push_subscriptions`, 8a `0012_morning_brief_settings` down `0011_call_lines`, 리드 ①)와 다르다. 15.1 `test_db_made_by_create_all_is_stamped_then_upgraded` 행은 "준비만 바뀜 (7a, 8a)"이지만 이 테스트의 `create_all`은 예전 세 테이블만 만들어 바꿀 것이 없다(7a 리뷰가 이미 확인, 8a도 코드 확인). spec보다 늦게 생긴 QA 테스트 둘의 `HEAD`(·`LATER_TABLES`) 바뀜이 15.1에 없다 | **spec 고침(리뷰 커밋, Review 정리 R-3)**: 9.2에 실제 번호, 15.1 행을 "그대로"로, QA 테스트 행 하나 더함 |
| R-4 | 제안 | `app/application/morning_brief_service.py:62`·`:67` | spec 6.4-1·3, W-10 (PostgreSQL READ COMMITTED) | 6.4-1 `repo.get`은 잠그지 않는 읽기다. **같은 사용자의 PUT 둘**이 PostgreSQL에서 겹치면(예: 탭 X가 끄는 중, 커밋 전에 탭 Y가 같은 시각으로 켜기를 읽음) Y는 `current.enabled = True`를 읽어 "새로 켬"이 아니라고 보고 `SET_AFTER`를 잡지 않는다. Y의 upsert는 X를 기다린 뒤 켬으로 덮으므로, 이미 지난 시각이면 그날 늦은 브리핑(3시간 안)이 갈 수 있다(W-10 빗나감). SQLite는 `BEGIN IMMEDIATE`라 생기지 않고, 브리핑 확인 쪽 경합(9.4)은 `claim` 조건이 막는다. 화면(11b)은 저장 버튼 하나라 현실적 가능성은 아주 낮다. 막으려면 6.4-1을 `SELECT … FOR UPDATE`(줄이 있을 때)로 읽거나 upsert가 예전 값을 돌려주게 하면 된다 | 기록만 (spec이 정하지 않은 꼴, 해 작음) |

### 3. 문서 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 2장 바뀌는 파일·의존 방향 | 맞음 | 8a 몫 파일만(`models`, `ports`, `morning_brief_service`(설정), `time_utils`, `orm`, `repositories`, `0012`, `routers`·`schemas`, `container`). `morning_brief_service`는 `ports`·`time_utils`·`domain`만 본다. 방언별 `insert`는 어댑터에만. `test_architecture.py` 통과. 모델 이름·비밀값 없음 |
| 3.3 `MorningBrief`·`BriefResult`·상수 | 맞음 | 칸·기본(꺼짐, 480)·`BriefResult` 넷, 상수 다섯(`BRIEF_LATE_LIMIT` 포함, 8b가 씀) `domain/models.py` |
| 3.4 시각 글자 | 맞음 (R-1 spec 정리) | 13개 값 됨, spec 경계 예 여섯과 D-1 꼴 400, 같은 문구. `format_brief_time` 두 자리 24시간 |
| 4장 머리말 | 맞음 | `X-User-Id` 없으면 401·저장 없음, LLM 호출 0·하루 한도에 안 셈(QA 99번 뒤 GET·PUT 9번 → 100번째 201), 모르는 칸 무시(`user_id`, `last_result`) |
| 4.4 `GET`·`PUT /v1/morning-brief` | 맞음 | GET 줄 없으면 `{"enabled": false, "time": "08:00"}`·쓰지 않음. PUT `StrictBool`(`"true"`·1·null 400), `time` 생략·null 지금 값(W-18), 응답은 저장된 값. 경로에 사용자 없음 |
| 4.5 에러 | 맞음 | `INVALID_REQUEST` 400(3.4·몸통 형식), `UNAUTHORIZED` 401. 새 코드 없음 |
| 6.1 잡기·후보 조건 (8a가 만든 부분) | 맞음 | `claim`은 조건부 `UPDATE` 하나(`enabled AND minute = :m AND (last_date IS NULL OR last_date < :today)`), 바뀐 행 1이면 참. `candidates`는 6.1 ① 조건·`minute`, `user_id` 오름차순·`limit`. `run_due`는 8b |
| 6.4 설정 저장 | 맞음 (R-2 spec 정리, R-4 제안) | 쓰기 트랜잭션 하나: get(없으면 기본) → `save_settings` → 조건 맞으면 `claim(SET_AFTER)` → get → 커밋. 검사 실패는 트랜잭션 전에 400이라 아무것도 안 씀. "그대로 다시 저장"·끄기·꺼진 채 바꾸기는 표시 없음, 이미 그날 처리했으면 0행 |
| 9.1 테이블 | 맞음 | 칼럼·형·NULL·PK `user_id`·`ix_morning_brief_due(enabled, minute)`. DB 기본값 `false`·480도 둠(5장 #7). `_diff == []` |
| 9.2 마이그레이션 | 맞음 (R-3 spec 정리) | `0012_morning_brief_settings`, down `0011_call_lines`(리드 ①), 새 테이블만, downgrade는 인덱스·테이블. 사슬 0010 → 0011 → 0012, head 하나 |
| 9.3 저장소 메서드 | 맞음 | `get`, `save_settings`(방언별 `on_conflict_do_update(index_elements=[user_id], set_={enabled, minute, updated_at})`, `last_*`는 넣을 때만 NULL), `candidates`, `claim`. `BriefCandidate(user_id, minute)` |
| 9.4 경합 (8a 몫 두 줄) | 맞음 | 확인과 저장 겹침: `TestRaces::test_put_does_not_overwrite_claimed_day`·`test_saved_first_then_claim_misses`(`[sqlite]` 파일·`[pg]`), `TestRacesTwoSessionsPg::test_put_waits_for_claim_and_keeps_it`(커밋 전 잡기를 저장이 `wait_for_lock_wait`로 기다림). 처음 저장 둘 동시: `test_first_put_twice_concurrently`(`[sqlite]`·`[pg]`), QA도 같은 셋 + 잡기와 끄기 동시. 확인 쪽은 `run_due`(8b) 대신 저장소 `claim`으로 재현. 9.4 첫 줄(확인 둘)은 8b |
| 10장 시계·시간대 | 맞음 | `kst_minute`(초 버림), `kst_at(day, minute)` UTC, 모든 "지금"은 주입 시계. KST 23:30에 켜면 한국 날짜로 표시(`test_marks_only_today_in_kst`) |
| 11장 환경 변수 | 해당 없음 | 새 설정 없음(시각 범위는 POL 상수) |
| 12장 로그 | 맞음 | 8a는 새 로그 줄 없음. 요청 로그 한 줄, `path`는 라우트 경로, 시각 글자 없음(Dev·QA DEBUG). 브리핑 로그는 8b |
| 13장 비기능 | 맞음 | 새 API 둘은 인덱스 PK 읽기·upsert 하나. 성능 테스트 더하지 않음(spec대로) |
| 14장 운영 환경에서 달라지는 것 | 아래 표 | |
| 15장 `AC25-4`(GET)·`AC25-5`(API) | 맞음 | QA 2장 표, Dev `tests/api/test_morning_brief_api.py`. Then을 응답 JSON 동등, 저장 줄(`MorningBrief` 동등), 줄 수, 후보 목록으로 본다. 건너뛰기·xfail 없음. "보내지 않음·07:30에 보냄"은 8b |
| 15장 Dev 필수 단위 `morning_brief_service` | 맞음 (8a 몫) | 6.4 표시 규칙(새로 켬·시각 바꿈·그대로 다시 저장·이미 보낸 날·끄기·KST 날짜) 있음. 6.2 경계·`SeqConflictError`는 8b |
| 15장 Dev 필수 단위 마이그레이션 | 맞음 | `test_0012_adds_morning_brief_settings_and_downgrade_drops_it`(0011 DB → 0012, 칼럼·NULL·PK·인덱스·기본값, 왕복, 기존 행 그대로), 기존 빈 DB·두 번·왕복·`_diff` 테스트. QA `[sqlite]`·`[pg]` |
| 15.1 기존 테스트 영향 | 맞음 (R-3 spec 정리) | `test_migrations.py` `HEAD`, QA 테스트 둘 `HEAD`·`LATER_TABLES`(상태 파일 I-28). `create_all` 테스트는 바꿀 필요 없음 |
| 15.2 `CLAUDE.md` 가짜 어댑터 줄 | 해당 없음(8b 뒤) | 아침 브리핑 줄은 `run_due`가 생기는 8b 뒤 리드가 merge 때(상태 파일). 8a에서 쓸 수 있는 부분은 PR 본문 "QA에 넘길 것" |
| 17장 8a 행 | 맞음 | 3.3·3.4, 4.4, 6.4, 9 브리핑 테이블·메서드. 커밋 경계 spec대로(모델·저장소·마이그레이션 → 서비스 → API) |
| 18장 W-10·W-18 | 맞음 | W-10 지난 시각이면 그날 `SET_AFTER`(경계 07:59:59·08:00:00·08:00:30, 12:00), W-18 생략·null 유지 |
| 19장 SQ-1 | 맞음 | 리드 ① 0012 |
| POL-67·POL-16·POL-1·Q-40 | 맞음 | 기본 꺼짐·08:00, 사용자가 바꿈, 하루 한 번 기준 `last_date`(한국 날짜), 한도에 안 셈, 헤더 사용자만 |
| **크기** (D-9, I-29, I-41) | 400 미만 | 테스트를 뺀 `app/` 변경 **328줄**(+323 −5, 10개 파일, `git diff --numstat origin/main...HEAD -- app/`). spec 예상 약 246, **배수 1.33배**. 늘어난 곳: 저장소 +78(예상 65), 포트 +34(예상 25), 서비스 +73(예상 50, 시각 변환·D-1 고침 포함), 마이그레이션 36(예상 30). 커밋 경계: 모델·저장소·마이그레이션 +201 / 서비스 +85 / API +33 / D-1 +6 −2. 리뷰 커밋은 `app/`을 바꾸지 않음 |

**14장 운영 환경에서 달라지는 것 (I-45)**

| 항목 | 8a 대조 |
| --- | --- |
| 로그 수준 | 맞음: DEBUG에서도 요청 한 줄, 시각 값 없음(`test_request_log_has_path_only`, QA `..._log_one_request_line_each`). 8a 코드에 새 로그 호출 없음 |
| 비용 드는 호출 | 맞음: 외부 호출 없음, LLM 호출 0(Dev `test_no_llm_call_and_no_message`, QA) |
| 백그라운드 작업과 DB 연결 | 해당 없음(8b): 8a는 확인 작업을 연결하지 않는다(`container.morning_briefs`는 설정만). QA "확인 못 함"은 8b 몫으로 넘김 |
| 격리 수준과 경합 | 맞음: 9.4 두 줄 `[pg]`·두 세션 `pg`. READ COMMITTED에서 저장이 커밋 전 잡기를 기다리고 `last_*`를 덮지 않음. 같은 사용자 PUT 둘의 읽기 경합은 R-4 제안 |
| 여러 파드 | 맞음(8a 몫): 설정 저장은 upsert·조건부 갱신이라 파드 수와 무관. 잡기를 두 파드가 동시에 하는 것은 8b |
| 접근 로그 | 맞음: 질의 문자열 빼기 기존 그대로, `path`는 라우트 경로 |
| HTTPS | 해당 없음(8a는 서버 API만). SQ-4는 사람 확인(남은 위험) |
| 나가는 길(egress) | 해당 없음 |
| 비밀값 | 해당 없음 |

### 4. 테스트 읽기

- Dev 단위·API 테스트와 QA 인수 테스트 모두 Then을 실제 값으로 본다: 응답 JSON 전체 동등, 저장 줄 `MorningBrief` 동등(`last_date`·`last_result` 포함), `count(*)`, `candidates` 목록 동등, 에러 본문 전체. 건너뛰기·xfail·`sleep` 없음(diff 전체 확인). 새 테스트 셋은 `-W error::DeprecationWarning`으로도 통과.
- 가짜 어댑터가 가리는 것 없음: 8a는 포트 뒤 외부 호출이 없고, 저장소는 실제 SQLite·PostgreSQL로 돈다(`memory_or_pg(db)`, `[pg]`).
- AC 밖 spec 동작: 3.4 전 경계(전각·아랍 숫자·끝 줄바꿈·공백·세 자리·24:00), 몸통 형식 400 일곱 꼴과 배열 몸통, W-18, 6.4 표시 규칙 전부, `last_*`를 덮지 않음, 잡기 하루 한 번·다음 날, 후보 필터·정렬·`limit`, 마이그레이션 기본값 모두 테스트가 있다. 6.4-1 읽기 경합(R-4)은 spec이 정하지 않아 테스트 없음.
- (I-15·I-31) uuid `id` 정렬: 새 코드의 정렬은 `candidates`의 `minute`, `user_id`(사용자 id 글자, uuid 아님). 테스트의 줄 순서는 고정 사용자 이름이라 결정적.
- (I-22) 측정·성능 테스트 없음. (I-16·I-21·I-30) 화면 없음.
- 동시 테스트: `Barrier`·`join(20)`·`wait_for_lock_wait`로 차례를 정한다. QA가 경합 셋을 5번 더 돌려 흔들림 없음.

### 5. Dev 해석 판단 (상태 파일·PR 본문 "기록할 것")

| # | 해석 | 판단 |
| --- | --- | --- |
| 1 | 마이그레이션 번호 0012(down `0011_call_lines`) | 받아들임(리드 ①, SQ-1). spec 9.2 규칙("PR을 올릴 때 main의 마지막 + 1")대로. 예상 번호 문구는 R-3으로 실제에 맞춤. #66(10b, 0013)은 이 PR 뒤 리드가 사슬을 고침 |
| 2 | 기존 테스트 기대 바뀜 셋(I-28) | 받아들임(리드 ①). `HEAD` 상수 셋과 `LATER_TABLES`. 바뀐 것은 기대값뿐이고 검사는 약해지지 않음. 15.1에 행 더함(R-3) |
| 3 | 보수적 `time` 해석: ASCII 숫자만·전체 일치, 숫자·목록 `time`은 `StrictStr` 400 | 받아들임(리드 ①). 기획서·spec의 "HH:MM 두 자리" 뜻에 맞고 spec보다 엄격한 쪽. spec 3.4에 적음(R-1) |
| 4 | 6.4-3 초를 버린 분으로 비교 | 받아들임(리드 ①). 동작은 초까지 비교한 것과 같다(R-2). spec 6.4-3에 적음 |
| 5 | spec이 이름을 정하지 않은 것(`settings(user)`, `parse_brief_time`·`format_brief_time`·`TIME_MESSAGE`, `MorningBriefIn`·`MorningBriefOut`, `container.morning_briefs`) | 받아들임(리드 ①). spec 9.3·6.1이 "예시"로 둔 내부 구조라 spec을 고치지 않음(I-34). `container.morning_briefs`는 spec 6.5·15.2의 이름과 같아 8b가 `run_due`를 같은 서비스에 더하면 된다 |
| 6 | 8b가 쓸 것을 지금 넣음(`candidates`·`BriefCandidate`, `BRIEF_LATE_LIMIT`, `kst_at`) | 받아들임(리드 ①). spec 17장 8a 행(3.3, 9 메서드)과 17장 표 `time_utils 10`의 배정 그대로. 지금 앱에서 부르지 않지만 단위 테스트가 덮음(`candidates` 필터·정렬·`limit`, `kst_at`) |
| 7 | DB 기본값(`server_default false`·`480`) | 받아들임(리드 ①). spec 9.1 "기본"과 같고 앱은 늘 값을 넣는다. `compare_metadata`가 서버 기본값을 비교하지 않아 `_diff == []` 그대로이고, 마이그레이션 테스트가 기본값 줄을 직접 넣어 확인한다 |
| 8 | 저장소 `get`의 `populate_existing` | 받아들임(리드 ①). `save_settings`·`claim`이 Core 문이라 세션의 식별 맵을 고치지 않으므로, 6.4의 "읽기 → 저장 → 잡기 → 읽기"에서 응답이 낡은 값이 되는 것을 막는다. 저장소가 `MorningBriefRow` 객체를 고치는 곳이 없어 지워질 미반영 변경도 없다. `test_get_in_same_unit_of_work_sees_save_and_claim`이 덮음 |
| 9 | 9.4 경합 테스트를 저장소 `claim`으로 재현 | 받아들임(리드 ①). 8a에 `run_due`가 없고, 경합의 핵심(조건부 갱신과 upsert)은 저장소다. 8b가 `run_due`로 9.4 첫 줄을 더한다 |
| 10 | `CLAUDE.md` 가짜 어댑터 줄은 8b 뒤 | 받아들임(리드 ①, I-39). 3장은 고치지 않음(I-38) |

### 6. 리드 수정·흔들린 테스트·QA 질문·남은 위험

- 리드 수정 (I-44): 없음.
- 흔들린 테스트 (I-42): 없음. 이 브랜치 CI 세 번 중 `9585ea0`·`5dcfecc`의 `test` 실패는 D-1 네 꼴뿐(실패를 보여주는 QA 테스트, 로그 확인), `66be1c8`는 모두 첫 시도 success.
- QA spec 질문: 0. 하네스 요청: 0. QA 남은 위험 1(전각 숫자·끝 줄바꿈)은 R-1로 spec에 적고 Dev 테스트로 확인했다. 남은 위험 2·3(실제 보내기, `run_due`의 잡기)은 8b QA.
- 7b 리뷰 R-1(`PushNotifier` 2-a 읽기 실패)은 8b 참고로 남아 있다(이 PR 아님).
- 남은 위험, 사람이 확인할 것:
  1. 8a만 merge되면 켜도 브리핑이 가지 않는다(설정만 저장, 화면도 없음). 8b까지는 API로만 켤 수 있어 사용자 영향 없음.
  2. R-4: PostgreSQL에서 같은 사용자의 PUT 둘이 겹치면 W-10 표시가 빠질 수 있다(늦은 브리핑 한 번, 아주 드묾).
  3. 배포 HTTPS(SQ-4) — 사람, 8a와 무관.

사람 할 일: 없음(새 것). main 워크플로 최근 `CI`·`deploy`(`82d2c2e`) success(I-27).

spec wiki 사본(Confluence·Notion)에도 R-1~R-3 문구를 같은 내용으로 옮겨야 한다(리드, merge 때 공용 기록과 함께).

### 7. G5

- 중간 PR(D-4). 결론 merge 가능, 사람 결정 0, QA 열린 결함 0(D-1 재확인 통과). merge 조건(CI·충돌)은 리뷰 커밋의 CI로 다시 본다. squash merge 권장(`KAN-54: 아침 브리핑 설정 (#65)`).
- merge 순서: 이 PR 먼저, 그 뒤 #66(KAN-56 10b, `0013`)의 `down_revision`을 `0012_morning_brief_settings`로 리드가 맞춤.
- merge 뒤: 상태 파일 "기록할 것"을 공용 표로(리드), spec wiki 사본에 R-1~R-3, Jira 스토리 진행, 다음 8b(main에서 시작, 7b 리뷰 R-1·이 리뷰 R-4 참고).

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| Dev D-1 고침 뒤 `66be1c8` | https://github.com/psk84/sdlc-prototype1/actions/runs/49699876763 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49699876802 (`build` success) |
| 리뷰 커밋 | PR 코멘트와 상태 파일에 적음 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

로컬(`66be1c8`, 리뷰 커밋은 문서만): `uv run pytest -m "not ui and not perf and not pg" -q` → 3406 passed, 3 skipped, 753 deselected, 2 xfailed. `TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres uv run pytest -m pg -rs -q`(로컬 PostgreSQL 16) → 345 passed, 건너뜀 0. `ruff check`·`ruff format --check` 통과.

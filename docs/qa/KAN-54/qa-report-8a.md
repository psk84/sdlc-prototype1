# KAN-54 QA 보고서 — PR 8a (아침 브리핑 설정)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 3.3·3.4, 4장 머리말·4.4·4.5, 6.4, 9.1~9.4(브리핑 줄), 10장, 12장, 14장, 15장 `AC25-4`·`AC25-5` 행, 17장 8a 행, 18장 W-10·W-18. 기획서 S25 `AC25-4`·`AC25-5`, 정책서 POL-67·POL-16·POL-1, Q-40.

## PR 8a KAN-54 PR #65 (`agent/dev-KAN-54-8a`)

대상 Dev 마지막 커밋 `dfc95c7`. main(`1a1a03b`)이 움직이지 않아 merge하지 않았다. 마이그레이션은 PR 본문대로 `0012_morning_brief_settings`(down `0011_call_lines`, 리드 결정)로 봤다. 병렬 PR #66(KAN-56 10b, 0013)은 건드리지 않았다.

QA는 애플리케이션 코드(`app/**`)와 Dev 테스트(`tests/api/test_morning_brief_api.py`, `tests/unit/test_morning_brief_*`)를 읽지 않았다(변이 검사 대상 PR 아님). 공개 HTTP API, 하네스(FixedClock, FakeLlm, `db`·`pg_url`·`pg_admin` fixture, `tests/pg.py`의 `wait_for_lock_wait`), PR 본문 "QA에 넘길 것"의 `uow.morning_briefs.get`·`claim`과 `BriefResult`, spec 9.3 포트 메서드 `candidates`, 기존 QA 테스트와 같은 alembic downgrade 방식만 썼다. 기대값은 spec 문장에서 정했다.

### 1. 결론

**8a 범위 AC 2개 중 `AC25-4`(GET) 통과, `AC25-5`(API)는 실패(코드 결함 D-1). 새 인수 테스트 90개(로컬 83 + `pg` 7), 실패 4(모두 D-1), 코드 결함 1, 하네스 요청 0, spec 질문 0. G4 못 채움(열린 코드 결함) → 멈춤.**

2026-12-16 D-1 재확인 통과(Dev `335b133`, Review가 맡음, 4장 "D-1 재확인"): 열린 코드 결함 0 → **G4 통과.**

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 줄 없는 사용자 GET은 기본값, 아무것도 안 씀 | 통과. `{"enabled": false, "time": "08:00"}`, 두 번 읽어도 줄 없음 | `test_ac25_4_user_without_settings_sees_default_and_nothing_is_written` |
| 07:30으로 바꾸면 저장·되읽기, 07:30부터 후보 | 통과. 응답·GET `{"enabled": true, "time": "07:30"}`, 분 450, 06:00에 켜서 표시 없음. 후보는 449분 없음, 450분 alice | `test_ac25_5_time_changed_to_0730_is_saved_and_read_back` |
| 다른 사용자 설정은 보거나 바꿀 수 없음 | 통과. bob GET 기본값, bob PUT은 bob 줄만. 몸통 `user_id`, 질의 `?user_id=alice`, 경로 `/v1/morning-brief/alice`(404·405)로도 alice 값이 안 보이고 안 바뀜 | `test_ac25_5_other_user_cannot_see_or_change_settings`, `test_ac25_5_unknown_fields_are_ignored` |
| 시각 검사 (3.4) | **부분 실패(D-1).** 13개 값(05:00~11:00, 30분 단위) 200, 분 = HH*60+MM. 거부 26꼴 중 22꼴은 400 `INVALID_REQUEST`, 정한 문구, 저장 그대로: spec 경계 예 여섯(`"11:30"`, `"08:15"`, `"04:30"`, `"8:00"`, `"08:00:00"`, `""`)과 `11:01`·`04:59`·`07:31`·`12:00`·`00:00`·`24:00`·`0730`·`07-30`·`07.30`·앞뒤 공백·글자·음수·`PM`·세 자리 분. **4꼴은 200으로 받아 다른 시각으로 저장**: `"05:60"` → 06:00, `"07:90"` → 08:30, `"04:60"` → 05:00, `"10:60"` → 11:00 | `test_ac25_5_every_half_hour_from_0500_to_1100_is_accepted` (13), `test_ac25_5_invalid_time_is_400_and_nothing_changes` (26), `..._for_new_user_creates_no_row` (3) |
| 몸통 형식 (`enabled` 필수 `StrictBool`) | 통과. `{}`, `time`만, `enabled`가 null·`"true"`·`"false"`·1·0·목록, `time`이 숫자·목록·참·객체, 배열·문자열·null 몸통, JSON 아닌 몸통 → 400 `INVALID_REQUEST`, 줄 없음 | `test_ac25_5_malformed_body_is_400_and_nothing_stored` (15), `..._non_json_body_is_400` |
| W-18 `time` 생략·null은 지금 값 | 통과. 줄 없으면 08:00, 07:30 저장 뒤 생략·null은 07:30 유지 | `test_ac25_5_omitted_or_null_time_keeps_current_value` |
| W-10 / 6.4-3 지난 시각이면 내일부터 | 통과. 09:00에 켬(08:00) → 그날 `SET_AFTER`, 그날 후보 아님, 다음 날 480분부터 후보. 기본 시계(12:00)는 11:00도 `SET_AFTER`. 경계 07:59:59 표시 없음, 08:00:00·08:00:30 `SET_AFTER`. 켠 채 시각을 지난 시각으로 바꾸면 `SET_AFTER`, 안 지난 시각이면 없음. 그대로 다시 저장(생략·null 포함)은 없음. 끄기·꺼진 채 바꾸기는 없음, 다시 켜면 `SET_AFTER` | `test_ac25_5_turning_on_*` (5), `..._changing_time_to_one_already_passed_starts_tomorrow`, `..._saving_the_same_settings_again_does_not_block_today`, `..._turning_off_never_marks_and_turning_on_again_later_does` |
| 6.4-2 저장은 `last_*`를 덮지 않음 | 통과. 그날 `SENT`로 잡은 뒤 늦춤·지난 시각·끄기·다시 켜기에도 `SENT`·12-13 그대로, 그날 후보 아님. 다음 날 지난 시각으로 바꾸면 그날 `SET_AFTER` | `test_ac25_5_saving_does_not_overwrite_a_day_already_sent` |
| 9.4 경합 (8a 몫) | 통과. 저장이 먼저면 예전 시각·꺼진 줄·줄 없는 사용자 잡기는 `False`, 아무것도 안 씀. 처음 저장 둘이 동시에 → 둘 다 200, 한 줄, 둘 중 하나의 값(5회). 잡기와 끄기가 동시에 → 끝은 꺼짐, `SENT`는 잡기가 성공했을 때만(5회). PostgreSQL 두 세션: 커밋 전 잡기를 저장이 기다리고(`wait_for_lock_wait`), 끝난 뒤 `SENT` 그대로·시각 10:00 | `test_ac25_5_claim_after_settings_changed_misses`, `test_qa_ac25_brief_storage.py`의 `..._first_put_twice_concurrently_keeps_one_row`, `..._claim_and_turning_off_together` (각 `[sqlite]`·`[pg]`), `..._put_waits_for_uncommitted_claim_and_keeps_it_pg` |
| 마이그레이션 up/down (SQLite·PostgreSQL) | 통과. head `0012_morning_brief_settings`. 칼럼·형·NULL·PK `user_id`·`String(64)`·`last_result String(10)`·`ix_morning_brief_due(enabled, minute)`가 9.1과 같고 ORM 차이 없음. `0011_call_lines`로 내리면 이 테이블만 사라지고 대화·푸시 등록 그대로, 다시 올리면 테이블·인덱스가 돌아오고 API가 돎. 빈 DB 두 번 올리기. 사용자당 한 줄을 DB가 막음 | `test_qa_ac25_brief_storage.py` 4개 (각 `[sqlite]`·`[pg]`) |
| 한도·LLM·헤더·로그 | 통과. 99개 보낸 뒤 GET·PUT 9번 → LLM 호출 수 그대로, 100번째 201, 101번째 429. 헤더 없으면 401 `UNAUTHORIZED`, 저장 없음. DEBUG에서 요청마다 `app.request` 한 줄(path `/v1/morning-brief`), 시각 글자 없음 | `test_ac25_5_settings_paths_do_not_call_llm_or_count_toward_daily_limit`, `..._both_paths_need_user_header`, `..._settings_paths_log_one_request_line_each` |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC25-4` (GET) | `test_ac25_morning_brief.py::test_ac25_4_*` (3) | 통과 | 기본값 읽기, 끈 사용자, 줄 없는·끈 사용자는 6.1 ① 후보 아님. "시각이 되면 보내지 않는다"는 8b `run_due` |
| `AC25-5` (API) 저장·되읽기·다른 사용자 | `test_ac25_5_time_changed_to_0730_*`, `..._other_user_cannot_*`, `..._unknown_fields_are_ignored`, `..._both_paths_need_user_header` | 통과 | |
| `AC25-5` (API) 시각 검사 3.4 | `..._every_half_hour_*` (13), `..._invalid_time_is_400_and_nothing_changes` (26), `..._invalid_time_for_new_user_creates_no_row` (3) | **실패 4/26 (D-1)** | 1장 표 넷째 줄 |
| `AC25-5` (API) 몸통 형식 4.4 | `..._malformed_body_is_400_and_nothing_stored` (15), `..._non_json_body_is_400` | 통과 | |
| `AC25-5` W-18 | `..._omitted_or_null_time_keeps_current_value` | 통과 | |
| `AC25-5` 6.4 저장 규칙 (W-10) | `..._turning_on_*` (5), `..._changing_time_*`, `..._saving_the_same_*`, `..._turning_off_*`, `..._saving_does_not_overwrite_*`, `..._claim_after_settings_changed_misses` | 통과 | "07:30이 지나면 보낸다"는 8b |
| `AC25-5` 9.4 경합 | `test_qa_ac25_brief_storage.py` 경합 셋 (`[sqlite]`·`[pg]` + `pg` 두 세션) | 통과 | 로컬에서 5번 더 돌려 모두 통과(흔들림 없음) |
| 4장 공통 (한도·LLM·로그) | `..._do_not_call_llm_or_count_toward_daily_limit`, `..._log_one_request_line_each` | 통과 | |
| 저장소·마이그레이션 9.1·9.2 | `test_qa_ac25_brief_storage.py` 4개 (각 `[sqlite]`·`[pg]`) | 통과 | |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| `AC25-1`·`AC25-2`·`AC25-3`·`AC25-6`·`AC25-7`, `AC25-4`(보내지 않음), `AC25-5`(07:30에 보냄), `run_due`, 확인 작업 `*more`, 시스템 프롬프트 한 줄, 9.4 첫 줄(확인 둘 동시) | 8b |
| `AC25-5` (화면) | 11b |

### 4. 결함·질문·하네스 요청·남은 위험

**코드 결함**

| ID | 심각도 | 내용 | 재현 | 기대 (문서) |
| --- | --- | --- | --- | --- |
| D-1 | 낮음 (계약 위반, 저장 값은 범위 안의 다른 시각) | 분이 `00`·`30`이 아닌데 `HH*60+MM`이 30의 배수이고 300~660이면 받아서 다른 시각으로 저장한다. `"05:60"` → 200 `06:00`, `"07:90"` → `08:30`, `"04:60"` → `05:00`, `"10:60"` → `11:00`. 사용자가 보낸 값과 다른 시각에 브리핑이 가게 되고, 범위 밖 시(`04`)도 통과한다 | `test_ac25_5_invalid_time_is_400_and_nothing_changes[minute_60]`, `[minute_90]`, `[minute_60_to_0500]`, `[minute_60_to_1100]` | spec 3.4 "정규식 → **분이 `00`이나 `30`** → 300 ≤ minute ≤ 660. 하나라도 어기면 `INVALID_REQUEST`(400) `time은 05:00부터 11:00까지 30분 단위로 적어 주세요.`" |

D-1은 실패하는 테스트를 그대로 커밋했다(건너뛰기·xfail 없음). 고친 뒤 같은 테스트를 다시 돌린다.

**D-1 재확인** (2026-12-16, Review가 G4 재확인을 맡음, 리드 ② 한 번 왕복을 줄이려고): Dev 고침 `335b133`(head `66be1c8`, main `82d2c2e` 합친 뒤) 위에서 QA 테스트를 손대지 않고 다시 돌렸다. 원인 고침이 맞다: `parse_brief_time`이 분 칸(`MM`)을 먼저 따로 보고(60 미만이고 00이나 30) 그다음 합친 분의 범위(300~660)를 본다. `uv run pytest -q tests/acceptance/test_ac25_morning_brief.py tests/acceptance/test_qa_ac25_brief_storage.py` → 83 passed, 7 deselected(실패 0, QA 때 79 passed·4 failed). D-1 네 꼴 `[minute_60]`·`[minute_90]`·`[minute_60_to_0500]`·`[minute_60_to_1100]`만 따로 → 4 passed, 모두 400 `INVALID_REQUEST`·저장 그대로. 다른 것이 깨지지 않음: `uv run pytest -m "not ui and not perf and not pg" -q` → 3406 passed, 3 skipped(live), 753 deselected, 2 xfailed. `TEST_PG_URL=… uv run pytest -m pg -rs -q`(로컬 PostgreSQL 16) → 345 passed, 건너뜀 0. CI(`66be1c8`) https://github.com/psk84/sdlc-prototype1/actions/runs/49699876763: `test`(3406 passed)·`pg`(345 passed)·`ui`(407 passed)·`allure-report` success, 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49699876802 `build` success. **D-1 재확인 통과. 열린 코드 결함 0 → G4 통과.**

- 하네스 요청: 없음. PR 본문 "QA에 넘길 것"(`get`, `claim`, `BriefResult`)과 spec 9.3 `candidates`로 모두 재현했다.
- spec 질문: 없음.
- 남은 위험 (결함 아님):
  1. 전각 숫자(`"０７:３０"`)와 끝 줄바꿈(`"07:30\n"`)은 spec 정규식(`\d`, `$`)을 파이썬 뜻으로 읽으면 받을 수도 있는 값이다. Dev는 400으로 막는 보수적 해석을 했고(상태 파일 "기록할 것"), QA는 문서로 기대값을 정할 수 없어 테스트하지 않았다.
  2. "AC25-4 보내지 않음"과 "AC25-5 07:30에 보냄"은 8a에서 저장소 `candidates` 수준까지만 봤다. 실제 메시지는 8b QA가 `run_due`로 본다.
  3. 잡기(`claim`)는 8b 전이라 저장소를 직접 불러 흉내 냈다. 8b의 `run_due`가 같은 조건부 갱신을 쓰는지는 8b QA가 본다.

### 5. 운영 환경 점검 (spec 14장)

| 항목 | 8a에서 |
| --- | --- |
| 로그 수준 | 설정 경로 범위: `test_ac25_5_settings_paths_log_one_request_line_each`(DEBUG에서도 요청 한 줄, 시각 글자 없음). 브리핑 보내기 로그는 8b |
| 비용 드는 호출 | 8a는 외부 호출 없음. LLM 호출 수 그대로(`test_ac25_5_settings_paths_do_not_call_llm_or_count_toward_daily_limit`) |
| 백그라운드 작업과 DB 연결 | 확인 못 함: 확인 작업 연결이 8b부터 |
| 격리 수준과 경합 | `test_ac25_5_first_put_twice_concurrently_keeps_one_row[pg]`, `test_ac25_5_claim_and_turning_off_together[pg]`, `test_ac25_5_put_waits_for_uncommitted_claim_and_keeps_it_pg` |
| 여러 파드 | 8a는 설정 저장만. 두 세션 경합은 위 `pg` 테스트. 잡기를 두 파드가 동시에 하는 것은 8b(9.4 첫 줄) |
| 접근 로그 | 요청 로그 path가 라우트 경로(`test_ac25_5_settings_paths_log_one_request_line_each`). 질의 문자열 빼기는 기존 그대로 |
| HTTPS | 해당 없음(8a는 서버 API만). 확인 못 함: 배포 주소, 사람 확인(SQ-4) |
| 나가는 길(egress) | 해당 없음(8a는 외부 호출 없음) |
| 비밀값 | 해당 없음(8a는 새 설정·비밀값 없음) |

### 6. 실행 명령과 숫자

```bash
uv run pytest -q tests/acceptance/test_ac25_morning_brief.py tests/acceptance/test_qa_ac25_brief_storage.py
                                                                  # 79 passed, 4 failed (D-1), 7 deselected
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres \
  uv run pytest -q -m pg -rs tests/acceptance/test_qa_ac25_brief_storage.py
                                                                  # 7 passed, 건너뜀 0 (로컬 PostgreSQL 16)
uv run pytest -m "not ui and not perf and not pg" -q              # 3243 passed, 4 failed (D-1), 3 skipped (live, 원래부터), 750 deselected, 2 xfailed
TEST_PG_URL=… uv run pytest -m pg -rs -q                          # 342 passed, 건너뜀 0
uv run ruff check . && uv run ruff format --check .               # 통과
```

화면 테스트(`-m ui`)는 이 PR이 화면을 바꾸지 않아 CI `ui` 결과로 본다(세션에 브라우저 없음).

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 커밋 `9585ea0`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49694941322: `test` failure(D-1 4개뿐: 4 failed, 3243 passed, 3 skipped, 750 deselected, 2 xfailed), `pg` success(342 passed, 건너뜀 0), `ui` success(407 passed), `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49694941358 `build` success |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

# agent/dev-KAN-54-8a (KAN-54, PR 8a)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-16), 결론 merge 가능. D-1 재확인 통과(G4 통과). G5 대기(중간 PR, D-4) |
| 담은 것 | spec 3.3·3.4(`MorningBrief`, `BriefResult`, 브리핑 시각 상수, `"HH:MM"` 글자), 4.4(`GET`·`PUT /v1/morning-brief`), 6.4(`MorningBriefService.update`, 켠 때 이미 지난 시각이면 `SET_AFTER`, W-10·W-18), 9.1~9.3 브리핑(테이블 `morning_brief_settings`·마이그레이션 `0012_morning_brief_settings`·저장소 `get`·`save_settings`·`candidates`·`claim`), 9.4 브리핑 설정 경합 둘, 10장 `kst_minute`·`kst_at` |
| AC | `AC25-4`(GET), `AC25-5`(API) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov`: 3164 passed, 3 skipped, 743 deselected, 2 xfailed, 커버리지 99%(새·바뀐 파일 100%). `-m pg`(로컬 PostgreSQL 16, `TEST_PG_URL`): 335 passed, 건너뜀 0. 화면은 바뀌지 않음 |
| 마이그레이션 | `0012_morning_brief_settings`(down_revision `0011_call_lines`, 리드 결정). 사슬 0010 → 0011 → 0012. KAN-56 10b가 0013 |
| 크기 | `app/` +323 −5(10개 파일, D-1 고침 +6 −2 포함. spec 예상 약 246의 1.3배, 400 미만). 커밋 경계: 모델·저장소·마이그레이션 +201 / 서비스 +85 / API +33 |
| QA | 2026-12-16 QA 끝, **G4 못 채움(코드 결함 D-1)**. Dev `dfc95c7`, main 그대로라 merge 없음. 인수 테스트 90개 더함: 새 `tests/acceptance/test_ac25_morning_brief.py`(77, 8b가 이어 씀), 새 `tests/acceptance/test_qa_ac25_brief_storage.py`(로컬 6 + `pg` 7, 마이그레이션·PK·9.4 경합). `AC25-4`(GET) 통과, `AC25-5`(API) 실패: D-1(낮음) 분이 `00`·`30`이 아닌 시각 4꼴(`05:60`·`07:90`·`04:60`·`10:60`)을 400 대신 200으로 받아 다른 시각(06:00·08:30·05:00·11:00)으로 저장(spec 3.4 "분이 00이나 30"). W-10·W-18·6.4-2·9.4 경합(SQLite 파일·PostgreSQL 두 세션)은 통과. 하네스 요청 0, spec 질문 0. `not ui and not perf and not pg`: 3243 passed, 4 failed(D-1), 3 skipped, 750 deselected, 2 xfailed. `-m pg -rs`(로컬 PostgreSQL 16): 342 passed, 건너뜀 0. 보고서 `docs/qa/KAN-54/qa-report-8a.md`. CI(`9585ea0`): `test` D-1 4개만 실패, `pg` 342 passed, `ui` 407 passed, `allure-report`·`build` success |
| D-1 고침 | 2026-12-16. main(`82d2c2e`, KAN-54 7b)을 합침(`f887fdd`, `app/container.py` 충돌은 `morning_briefs`·`push_notifier` 둘 다 둠, 7b는 마이그레이션 없음이라 0012 사슬 그대로). 원인: `parse_brief_time`이 합친 분(`HH*60+MM`)만 30의 배수·300~660으로 봐서 분 칸이 60 이상인 `05:60`이 06:00으로 통과. 고침(`335b133`): 분 칸을 먼저 따로 보고(60 미만, 00이나 30) 그다음 범위. 단위 테스트 `test_parse_rejects_minutes_other_than_00_or_30`(13꼴: 05:60·07:90·04:60·10:60·06:90·05:99, 07:01·07:15·07:29·07:31·07:45·07:59·11:01) 더함. QA 인수 테스트는 그대로, D-1 4개 통과. `not ui and not perf and not live and not pg`: 3406 passed, 756 deselected, 2 xfailed. `-m pg -rs`(로컬 PostgreSQL 16): 345 passed, 건너뜀 0. ruff check·format 통과 |
| 리뷰 | 2026-12-16 Review: **D-1 재확인 통과**(리드 ②, 두 번째 QA 대신 Review): `335b133`이 원인 고침(분 칸을 먼저 따로, 그다음 범위). QA 테스트 그대로 83 passed(D-1 네 꼴 400), `not ui and not perf and not pg` 3406 passed, 3 skipped, 753 deselected, 2 xfailed, `-m pg -rs` 345 passed·건너뜀 0, CI `66be1c8` 모두 success → 열린 결함 0, G4 통과. 결론 **merge 가능**(차단 0, 주요 0, 경미 3 R-1~R-3 spec 문구를 리뷰 커밋에서 맞춤, 제안 1 R-4 기록만, Dev 해석으로 spec 고친 수 2). R-1 spec 3.4 ASCII 숫자·전체 일치·분 칸 따로·경계 예, R-2 spec 6.4-3 `kst_minute(now) >= minute`(초까지 비교와 동작 같음), R-3 spec 9.2 실제 번호·15.1 `create_all` 행 그대로·QA 테스트 `HEAD` 행. R-4: PostgreSQL에서 같은 사용자 PUT 둘이 겹치면 6.4-1 읽기가 낡아 W-10 표시가 빠질 수 있음(기록만, 8b·후속 참고). Dev 기록할 것 10줄 모두 받아들임(리드 ①). 크기 `app/` 328줄(+323 −5, 예상 246의 1.33배). 보고서 `docs/review/KAN-54/review-8a.md` |
| 남은 일 | 8b(`run_due`, 브리핑 문장, 확인 작업 `*more`, 시스템 프롬프트 한 줄, 브리핑 푸시). 8b 전에는 켜도 브리핑이 가지 않는다(설정만 저장). 화면은 11b |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | 마이그레이션 번호 `0012_morning_brief_settings`(down_revision `0011_call_lines`). spec 9.2 예상 0010과 다름 | 리드 ① | 리드 지시, spec 9.2·SQ-1 |
| 2026-12-16 | 기존 테스트 기대 바뀜(I-28) 셋: `tests/unit/test_migrations.py`·`tests/acceptance/test_qa_ac26_6_reminder_overview_query.py`·`tests/acceptance/test_qa_ac24_push_storage.py`의 `HEAD`를 `0012_morning_brief_settings`로. 마지막 파일은 0009로 내릴 때 함께 지워지는 `LATER_TABLES`에 `morning_brief_settings`를 더함. QA 파일 둘은 spec 15.1에 없던 줄(spec보다 늦게 생긴 테스트) | 리드 ① (I-28) | 리드 지시, spec 15.1 |
| 2026-12-16 | 보수적 해석: `time`의 숫자는 ASCII `0`~`9`만(spec 정규식 `\d`는 파이썬에서 전각·아랍 숫자도 받음), 전체 일치(`$`는 끝 줄바꿈을 받음). `time`이 숫자·목록이면 몸통 형식 400(`StrictStr`) | 리드 ① (보수적 해석) | spec 3.4·4.4 |
| 2026-12-16 | "지금 KST 시각 ≥ 오늘의 minute"(6.4-3)은 초를 버린 KST 분으로 비교: 08:00 설정을 08:00:30에 켜면 오늘은 `SET_AFTER`. 6.1 후보 조건 `minute <= now_minute`와 같은 기준 | 리드 ① | spec 6.1·6.4 |
| 2026-12-16 | spec이 이름을 정하지 않은 것: 보기 메서드 `MorningBriefService.settings(user)`(줄 없으면 기본값, 쓰지 않음), 시각 변환 `parse_brief_time`·`format_brief_time`·`TIME_MESSAGE`(`morning_brief_service.py`), 컨테이너 칸 `container.morning_briefs`(spec 15.2 이름), 스키마 `MorningBriefIn`·`MorningBriefOut` | 리드 ① | spec 4.4·6.4·15.2 |
| 2026-12-16 | 8b가 쓸 것을 spec 배정대로 8a에 넣음: 저장소 `candidates`(9.3), `BriefCandidate`, 상수 `BRIEF_LATE_LIMIT`(3.3), `kst_at`(10장). 지금은 테스트만 부른다 | 리드 ① | spec 17장 8a "3.3·3.4, 9 브리핑 테이블·메서드" |
| 2026-12-16 | 테이블 기본값을 DB에도 둠: `enabled` `server_default false`, `minute` `server_default 480`(spec 9.1 "기본"). 앱은 늘 값을 넣는다. `compare_metadata`는 서버 기본값을 비교하지 않아 `_diff == []` 그대로 | 리드 ① | spec 9.1 |
| 2026-12-16 | `save_settings`·`claim`은 SQL 문(`INSERT … ON CONFLICT DO UPDATE`, 조건부 `UPDATE`)이라 저장소 `get`은 같은 세션에서도 늘 다시 읽음(`populate_existing`). 6.4가 한 트랜잭션에서 읽기 → 저장 → 잡기 → 읽기를 하기 때문 | 리드 ① | spec 6.4·9.3 |
| 2026-12-16 | 9.4 경합 테스트: `tests/api/test_morning_brief_api.py`의 `TestRaces`(`test_put_does_not_overwrite_claimed_day`, `test_saved_first_then_claim_misses`, `test_first_put_twice_concurrently`, 파일 SQLite + `[pg]`)와 `TestRacesTwoSessionsPg::test_put_waits_for_claim_and_keeps_it`(`pg`, 커밋 전 잡기를 붙잡고 저장이 잠금을 기다림을 `wait_for_lock_wait`로 확인). 확인 쪽은 `run_due`(8b) 대신 저장소 `claim`으로 재현 | 리드 ① | spec 9.4, I-43 |
| 2026-12-16 | `CLAUDE.md` 가짜 어댑터 표의 아침 브리핑 줄(spec 15.2)은 8b 뒤 리드가 merge 때. 8a에서 쓸 수 있는 부분: `PUT /v1/morning-brief {"enabled": true}`, 상태 `with container.uow_factory() as uow: uow.morning_briefs.get("alice").last_result` | 리드 ① | spec 15.2, I-39 |
| 2026-12-16 | Review 정리 R-1~R-3: spec 3.4(ASCII 숫자·전체 일치·분 칸 따로·경계 예), 6.4-3(비교 기준), 9.2(실제 번호), 15.1(`create_all` 행 그대로, QA 테스트 `HEAD` 행). 동작 변경 없음. spec wiki 사본(Confluence·Notion)에 같은 문구를 옮길 것 | 리드 ① | 리뷰 R-1~R-3 |
| 2026-12-16 | R-4(제안, 기록만): PostgreSQL에서 같은 사용자의 PUT 둘이 겹치면 6.4-1 `get`이 잠그지 않아 W-10 `SET_AFTER`가 빠질 수 있음. 8b 또는 후속에서 `FOR UPDATE` 읽기 검토 | 리드 ② | 리뷰 R-4 |

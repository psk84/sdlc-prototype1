# KAN-56 QA 보고서 — PR 12b (통화 기록 화면, 공용 화면 바뀜, 12a 리뷰 S-1)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 9.3(통화 기록), 9.4(상태 문구), 9.5(다시 읽기), 9.6(경합 꼴), 9.7(선택자), 9.8(문구), 9.9(공용 화면 바뀜), 5.3·5.4(목록·한 건, 열람 기록), 6.6(30일 지우기), 8장(폴링), 15장, 16장 12b 행, 16.1 12b 행, 18장 7번 행. 기획서 S27 `AC27-7`, 정책서 POL-62·65와 8장 화면 문구. `docs/review/KAN-56/review-12a.md` S-1. 리드 결정 D-12 ①·③과 기존 테스트 셋 수락.

## PR 12b KAN-56 PR #72 (`agent/dev-KAN-56-7`) — 스프린트 6 마지막 PR

대상 Dev 마지막 커밋 `1b9f9cb`(Dev CI `test`·`pg`·`ui` 620 passed·`allure-report`·`build` 모두 success). 데이터베이스 바뀜 없음, 서버는 `notices.py` 한 줄.

QA는 애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev 화면 테스트(`tests/ui/test_ac27_call_records_ui.py`, `tests/ui/test_ac27_call_ui.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 예외 둘: 리드가 확인을 맡긴 Dev의 기존 테스트 셋 바뀜(3장)은 diff만 읽었고, 열람 기록을 세는 ORM 클래스 `CallAccessLogRow`는 CLAUDE.md "가짜 어댑터 사용법" 10b·12b 줄대로 import만 했다(이름 확인 한 줄 외에는 `orm.py`를 읽지 않음). 선택자는 spec 9.7 표와 PR #72 "QA에 넘길 것" 선택자 표만 썼다. 준비는 공개 HTTP API, FakeLlm 각본, 연습 통화 어댑터, `container.calls.run_due()`·`purge()`, 12a 픽스처 `live_server_calling`과 QA 12a 도우미로 했다. 서버 값(받아쓰기 줄, 요약)은 열람 기록을 더 남기지 않도록 API 대신 저장소(`uow.calls.get`, `uow.calls.lines`)에서 읽었다. 응답 순서·실패는 `page.route`로 붙잡거나 `route.fulfill`로 정했다. 기대값은 spec·정책서 문장에서 정했다. 모든 통화는 연습 어댑터뿐이고 실제 통화·외부 호출은 없다.

**브라우저:** 이 세션도 `uv run playwright install chromium`이 다운로드 실패로 막혀 화면 테스트를 로컬에서 돌리지 못했다(수집만 확인). 화면 테스트는 CI `ui`로 판정했다. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서 먼저 돌리기"는 12a와 같은 까닭(서비스 CI는 `pull_request`·main push만, 수동 실행·경로 필터 없음)으로 하지 못하고 PR 브랜치에 push해 판정했다. 첫 CI에서 QA 화면 테스트 31개 모두 통과했다.

### 1. 결론

**`AC27-7` 화면 부분과 9.3 기록 화면, 9.5 통화 끝 → 기록 목록 다시 읽기, 9.6 경합 (가)(라), 9.9 도구 이름·안내 문단, 12a 리뷰 S-1 모두 통과. 12a 화면(`AC27-1`·`2`·`4`·`5`)도 `dom.js` 옮김 뒤 그대로 통과(QA 12a 47개·Dev 화면 테스트 전부 CI `ui` 통과). 새 화면 인수 테스트 31개(새 `tests/ui/test_qa_ac27_12b_call_records.py` 23, `tests/ui/test_qa_ac27_12b_shared_and_window.py` 8, 도우미 `tests/ui/qa_kan56_12b_helpers.py`). 코드 결함 0, 하네스 요청 0, 열린 spec 질문 0(메모 2, 4장). Dev가 바꾼 기존 테스트 셋은 뜻이 그대로다(3장).**

리드가 짚은 것:

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| 번호는 기록 창의 번호 칸에만, 목록 줄에는 없음 | 통과. 목록만 보일 때 기록 보기 전체에 번호 꼴(표시 형식·숫자만) 0개, 번호 칸 0개. 창을 열면 `#call-dialog dd[data-field=phone]` 한 곳에만 "010-1234-5678", 그 칸을 뺀 기록 보기·창(제목, 받아쓰기, 요약, 목록 줄)에는 번호 꼴 0개. 지운 통화 창도 같음 | `test_ac27_7_phone_number_only_in_dialog_phone_field`, `test_ac27_7_row_shows_badge_text_kst_time_and_no_number`, `test_ac27_7_purged_call_stays_listed_dialog_shows_deleted_notice` |
| 카드 위 줄 "전화 걸기 · {상대}" | 통과. `.approval-what` "전화 걸기 · 정비소", 화면 어디에도 "request_call" 글자 없음. 활동 기록 줄도 "전화 걸기 · 승인 대기" | `test_spec_9_9_card_top_line_reads_call_tool_name`, `test_spec_9_9_activity_record_reads_call_tool_name` |
| 열람 기록: 상세 읽기마다 한 줄, 목록은 0 | 통과. 목록을 읽은 뒤 0줄, 창 열기 → 상세 GET 1번·1줄, 닫고 다시 열기 → 2번·2줄, 기록 보기를 두 번 더 열어(목록 GET) 그대로 2줄. 상세 GET 실패(응답을 정함)는 서버에 닿지 않아 0줄 | `test_ac27_7_every_open_reads_once_and_logs_once_list_logs_none`, `test_ac27_7_dialog_shows_five_fields_lines_and_summary`, `test_ac27_7_detail_failure_shows_notice_and_no_dialog[…]` |
| 창이 보기 떠남·사용자 바꿈에 닫힘 | 통과. 대화 보기로 가면 닫히고 돌아와도 닫힌 채. 창을 연 채 bob으로 바꾸면 닫힘, bob 기록 보기에는 bob 통화만(목록 GET은 bob 머리글), alice 줄은 DOM에도 없음. 닫기 버튼(`aria-label="통화 기록 닫기"`)과 Esc(기존 `side-dialog` 꼴)로도 닫힘 | `test_ac27_7_dialog_closes_when_leaving_records_view`, `test_ac27_7_other_user_sees_only_own_rows_and_switch_closes_dialog`, `test_ac27_7_close_button_and_escape_close_dialog` |
| 상세 GET 실패 → 문구, 창 안 열림 | 통과. 404 `CALL_NOT_FOUND` → `#call-records-notice`(`role="alert"`) "통화 기록을 찾을 수 없어요.", 500 → "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."(정책서 8장), 창 숨김 | `test_ac27_7_detail_failure_shows_notice_and_no_dialog[CALL_NOT_FOUND·INTERNAL_ERROR]` |
| S-1: 끊은 뒤 끝난 상태 응답이 올 때까지 다음 회차·탭이 보일 때 다시 읽음 | 통과. (1) 끊기 뒤 요약 폴링이 500 → 요약 빈 채, 2초 뒤 다음 회차가 다시 읽어 서버 요약, 그 뒤 10초 폴링 0. (2) 끊기 뒤 폴링 응답이 낡은 `IN_PROGRESS` → 상태는 끝남 그대로(9.6 나), 요약 없음, 다음 회차에 요약, 그 뒤 멈춤. (3) 탭이 숨은 채 끊기(그 사이 폴링은 실패하게 함) → 숨은 동안 10초 폴링 0, 요약 빔. 보이자마자(시계 안 움직임) 한 번 읽어 요약, 그 뒤 폴링 0 | `test_s1_failed_summary_read_after_hangup_retries_next_tick`, `test_s1_non_ended_response_after_hangup_keeps_reading`, `test_s1_hidden_tab_reads_summary_when_visible` |
| 9.9 안내 줄 순서 | 통과. 안내 창 절 5개 그대로, "AI가 하는 일" 마지막 `li` = 9.9 문단 글자 그대로, 바로 앞 = KAN-54 브리핑 줄, 전화 걸기 문단은 한 번만 | `test_spec_9_9_guide_call_line_is_last_of_ai_section_after_brief_line` |
| 30일 지우기 반영 | 통과(spec대로). 끝난 지 30일 + 1분 뒤 지우기 → 목록 줄은 남고(6.6의 3: 번호·상대·용건·상태·시각은 통화 기록 목록을 위해 남김) 창에는 지운 안내 "받아쓰기와 요약은 30일이 지나 지웠어요.", 받아쓰기 0줄, 요약 없음, 정보 칸 "없음", 번호 칸은 남음. 29일은 줄·요약 그대로. 걸지 않은 요청(거부)은 처음부터 목록에 없음. **"30일 지난 기록이 안 보임"은 받아쓰기·요약에만 해당하고 목록 줄은 남는 것이 spec(6.6·5.3)이다** — 4장 메모 1 | `test_ac27_7_purged_call_stays_listed_dialog_shows_deleted_notice`, `test_ac27_7_call_29_days_old_still_shows_lines_and_summary`, `test_ac27_7_request_never_placed_is_not_listed` |
| D-12 ① 기록 창 칸 다섯 | 결함 아님(리드 결정). 창의 `dl.call-card`는 `phone`·`callee`·`purpose`·`share`·`caller` 다섯 칸이 9.1 순서·dt 이름 그대로, `opening`·`estimate` 없음 | `test_ac27_7_dialog_shows_five_fields_lines_and_summary`, `test_ac27_7_dialog_taken_over_call_with_caller_and_no_share` |
| `dom.js` 옮김 뒤 `AC27-1`·`2`·`4`·`5` 화면 | 회귀 없음. QA 12a 화면 테스트 47개(`test_qa_ac27_12a_call_screen.py` 39, `test_qa_ac27_12a_call_races.py` 8: 카드 칸·배지·버튼, 통화 창 줄·상태·폴링, 막힘 알림, 끊기·받기, 경합)와 리뷰 12a 테스트, 안내 창 위치(`test_qa_ac20_5c_layout.py`)가 이 PR 위에서 CI `ui` 통과 | CI `ui` 651 passed |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-7` 절 자리·제목·설명 | `test_ac27_7_section_after_reminders_with_title_and_description` | 통과 | `#view-records`의 최상위 절 순서에서 `#call-section`이 `#reminder-section` 바로 다음, 제목 "통화 기록", 설명 9.3 문장 그대로, `#call-records-notice` `role="alert"` |
| `AC27-7` 빈 목록 | `test_ac27_7_no_calls_shows_empty_text_and_no_more`, `test_ac27_7_request_never_placed_is_not_listed` | 통과 | "아직 건 통화가 없어요.", 줄 0, 더 보기 숨김. 거부한 요청은 줄 없음(5.3 걸기 시작한 통화만) |
| `AC27-7` 줄 | `test_ac27_7_row_shows_badge_text_kst_time_and_no_number` | 통과 | `data-call-id` = 통화 id, 배지 "연습 통화", `.call-what` "정비소 · 문의 · 끝남 · 통화를 마쳤어요.", `.call-time` "12월 12일 오후 12:00", 목록 GET은 alice 머리글, 상세 GET 0·열람 기록 0, 번호 꼴 없음 |
| `AC27-7` 상태·용건 문구 | `test_ac27_7_row_status_text_per_state_and_purpose` | 통과 | 응답을 정해 진행 셋(9.4 문구)·끝남 아홉(9.8)·용건 셋, 줄 순서 = 응답 순서, 한국 시간(UTC 16:00 → "12월 12일 오전 1:00", 09:30 → "오후 6:30", 시 앞 0은 둘 다 허용 — 4장 메모 2) |
| `AC27-7` 다시 읽기·순서 | `test_ac27_7_rows_newest_first_and_reread_on_each_open` | 통과 | 열 때마다 목록 GET 1번(커서 없음), 새 통화(치과)가 맨 위 |
| `AC27-7` 더 보기 | `test_ac27_7_more_appends_next_page_and_reopen_starts_over` | 통과 | 첫 쪽 20 + `next_cursor` → "더 보기" → 그 커서로 GET, 22줄(뒤에 붙음), 커서 없으면 숨김. 다시 열면 커서 없이 처음 쪽만 |
| `AC27-7` 기록 창 | `test_ac27_7_dialog_shows_five_fields_lines_and_summary`, `test_ac27_7_dialog_taken_over_call_with_caller_and_no_share` | 통과 | 제목 "{상대} 통화", 다섯 칸 값(010·02 번호, "문의 · 수리 끝났는지 묻기"·"예약 · 진료 예약", "차량 번호: 12가3456"·"없음", "비워 둠 (고객님으로 불러요)"·"홍길동"), 받아쓰기 = 서버 줄(말한 이 `data-speaker`·이름·글자, 순서, 받은 통화는 `SYSTEM` 줄 포함), 요약 = 서버 요약, 지운 안내 없음 |
| `AC27-7` 번호 자리 | `test_ac27_7_phone_number_only_in_dialog_phone_field` | 통과 | 1장 표 |
| `AC27-7` 열람 기록 | `test_ac27_7_every_open_reads_once_and_logs_once_list_logs_none` | 통과 | 1장 표 |
| `AC27-7` 닫기 | `test_ac27_7_close_button_and_escape_close_dialog`, `test_ac27_7_dialog_closes_when_leaving_records_view` | 통과 | 1장 표 |
| `AC27-7` 본인만 | `test_ac27_7_other_user_sees_only_own_rows_and_switch_closes_dialog` | 통과 | 1장 표. bob 창 번호 "02-1234-5678", alice 번호 없음, 열람 기록은 각자 1줄 |
| `AC27-7` 상세 실패 | `test_ac27_7_detail_failure_shows_notice_and_no_dialog[…]` 2 | 통과 | 1장 표 |
| `AC27-7` 30일 | `test_ac27_7_purged_call_stays_listed_dialog_shows_deleted_notice`, `test_ac27_7_call_29_days_old_still_shows_lines_and_summary` | 통과 | 1장 표 |
| 9.6 (가) 목록 | `test_race_ga_older_list_response_after_newer_is_dropped` | 통과 | 첫 목록 GET을 붙잡은 채 떠났다 다시 열어 둘째(실제) 목록 → 늦게 온 첫 응답(빈 목록)이 줄을 지우지 않음 |
| 9.6 (가) 상세 | `test_race_ga_older_detail_response_after_newer_row_is_dropped` | 통과 | 정비소 상세를 붙잡은 채 치과를 눌러 치과 창 → 늦게 온 정비소 응답 뒤에도 치과 창·칸·줄 그대로 |
| 9.6 (라) 보기 전환 | `test_race_ra_late_detail_after_view_leave_does_not_open` | 통과 | 상세를 붙잡은 채 대화 보기로 → 늦은 응답에 창이 열리지 않음, 돌아와도 닫힘 |
| 9.6 (라) 사용자 바꿈 | `test_race_ra_late_detail_after_user_switch_is_dropped`, `test_race_ra_late_list_after_user_switch_is_dropped` | 통과 | alice 상세·목록 응답이 bob으로 바꾼 뒤 와도 창 안 열림, alice 번호·줄 없음, bob 목록은 빈 목록 |
| 9.6 (나)(다) | — | 해당 없음 | 기록 화면은 상태를 바꾸는 버튼·편집이 없다. 끊기 뒤 낡은 폴링 응답의 (나)는 S-1 테스트 (2)와 12a 경합 테스트 |
| 9.5 통화 끝 → 목록 | `test_spec_9_5_call_end_rereads_list_when_records_view_open`, `test_spec_9_5_call_end_in_chat_view_reads_list_on_next_open` | 통과 | 기록 보기가 열려 있으면 폴링이 `ENDED`를 받자 목록 GET 1번, 줄이 "통화 중 (AI 비서가 말하고 있어요)" → "끝남 · 통화를 마쳤어요.", 그 뒤 더 읽지 않음. 대화 보기면 목록 GET 0, 열 때 읽어 끝난 줄 |
| 9.9 도구 이름 | `test_spec_9_9_card_top_line_reads_call_tool_name`, `test_spec_9_9_activity_record_reads_call_tool_name` | 통과 | 1장 표 |
| 9.9 안내 | `test_spec_9_9_guide_call_line_is_last_of_ai_section_after_brief_line` | 통과 | 1장 표 |
| S-1 | `test_s1_failed_summary_read_after_hangup_retries_next_tick`, `test_s1_non_ended_response_after_hangup_keeps_reading`, `test_s1_hidden_tab_reads_summary_when_visible` | 통과 | 1장 표 |
| `AC27-1`·`2`·`4`·`5` 화면 회귀 | QA 12a 47개, Dev·리뷰 12a 화면 테스트 | 통과 | `dom.js`로 옮긴 `callCard`·받아쓰기 줄·안내 창 위치 맞춤을 쓰는 화면 모두 CI `ui` |

### 3. Dev가 바꾼 기존 테스트 셋 (리드 수락, 뜻 확인)

| 테스트 | 바뀜 | 뜻 |
| --- | --- | --- |
| `tests/unit/test_approval_service.py::test_tool_labels_cover_registered_tools` | 등록 도구 이름 = 할 일 도구 ∪ 통화 도구(`call_tools.definitions`) | 그대로. `set(notices.TOOL_LABELS) == 등록 도구 이름`의 같음 비교(빠진 이름·남는 이름 모두 실패)는 바뀌지 않았고, 9b부터 등록된 `request_call`이 비교 집합에 들어갔을 뿐이다. `CallService`는 도구 정의를 얻으려고만 만든다 |
| `tests/unit/test_guide_numbers.py::test_guide_has_brief_and_push_lines_from_spec` | 브리핑 줄 위치 `[-1]` → `[-2]` | 그대로. 브리핑 줄을 KAN-54 spec 문장과 글자 대조하는 것은 같고, 9.9가 "AI가 하는 일" 끝에 전화 걸기 문단을 더하므로 자리만 한 칸 앞. 새 `test_guide_has_call_line_from_spec_at_end_of_ai_section`이 `[-1]` = 9.9 문단을 spec 문서에서 읽어 대조해 두 줄 순서가 함께 고정된다. 숫자 테스트는 `call_rules` 상수에서 만든 숫자를 더하고 16.1의 "5", "9", "8", "30"을 포함하는지도 본다 |
| `tests/ui/test_ac25_brief_settings.py::test_guide_tells_brief_rule_and_push_storage` | 첫 절의 `li.last` → 끝에서 둘째 | 그대로. 같은 브리핑 문장을 같은 절에서 보고 위치만 9.9대로. `count()`는 대화 상자가 보인 뒤 부르므로 줄이 다 그려진 뒤다. QA 테스트 `test_spec_9_9_guide_call_line_is_last_of_ai_section_after_brief_line`이 같은 순서를 독립적으로 확인 |

`tests/unit/test_tool_labels.py`(7 → 8)와 `test_guide_has_no_other_numbers`는 spec 16.1 12b 행 그대로다.

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. CLAUDE.md 12a·12b 줄(픽스처, `run_calls`, `purge`, `CallAccessLogRow`)로 모두 재현했다.
- spec 질문: 없음(D-12 ①은 리드가 정함).
- 메모(막지 않음, 질문 아님):
  1. 리드 메모의 "30일 지난 기록은 안 보임"은 spec과 조금 다르다. spec 6.6의 3과 5.3은 번호·상대·용건·상태·시각을 통화 기록 목록을 위해 **남기고** 받아쓰기·요약(과 정보)만 지운다. QA 테스트는 spec대로 "줄은 남고 창에 지운 안내"를 본다. 목록에서 사라지는 것은 만든 지 30일 지난 걸지 않은 요청 행뿐인데 그 행은 처음부터 목록에 없다.
  2. 9.3 시각 꼴 "12월 12일 오후 12:00"은 한 자리 시(예: 오전 1시)를 "1:00"으로 쓸지 "01:00"으로 쓸지 정하지 않는다. QA는 둘 다 받아들였다. 필요하면 9.3에 예시 하나를 더하는 문서 맞춤(①)으로 충분하다.
- 남은 위험 (결함 아님):
  1. 9.3은 기록 **목록** GET 실패 때 무엇을 보이는지 적지 않았다(`#call-records-notice`는 있음). QA는 상세 실패만 리드 해석대로 봤다. 다음 spec에서 한 줄 정하기를 권한다.
  2. 실제 로드밸런서 뒤 폴링 지연·여러 파드는 확인 못 함(스테이징 없음).
  3. 휴대폰 화면 폭은 CI 데스크톱 크로뮴만.
  4. 12b로 통화 화면이 모두 생겼지만 연습 어댑터뿐이므로 실제 통화 어댑터 전까지 `CALLING_ENABLED=false` 권장(Dev 운영 메모와 같음).
- Jira: 이 세션은 Jira에 쓰지 않았다(리드가 스토리 코멘트를 남김).

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 12b에서 |
| --- | --- |
| 스위치 | 바뀜 없음. 화면 테스트는 `live_server_calling`(켬)만. 꺼진 배포의 동작은 9b·9c(`AC27-8`). 배포 뒤 사람 확인은 확인 못 함: 운영 환경 없음 |
| 통화 작업 | 바뀜 없음. 화면 테스트는 `run_due()`를 직접 부름. 여러 파드 실제 동작은 확인 못 함: 스테이징 없음 |
| 한 통 규칙 | 12b 범위 아님(12a 화면, 9c `pg`) |
| 30일 지우기 | 화면 쪽: `test_ac27_7_purged_call_stays_listed_dialog_shows_deleted_notice`, `test_ac27_7_call_29_days_old_still_shows_lines_and_summary`(SQLite, `purge()` 직접). PostgreSQL 동시 지우기는 spec대로 따로 확인 안 함 |
| `place` 실패 | 기록 줄의 `PLACE_FAILED` 문구 `test_ac27_7_row_status_text_per_state_and_purpose`(응답을 정해 봄). 실제 어댑터 실패는 다음 스프린트 |
| 시간대 | 기록 줄 시각 한국 시간: `test_ac27_7_row_shows_badge_text_kst_time_and_no_number`, `test_ac27_7_row_status_text_per_state_and_purpose`(UTC 16:00 → 다음 날 오전 1시) |
| 진행 폴링 | S-1 다시 읽기(다음 회차, 탭 보일 때, 끝난 상태 뒤 멈춤): `test_s1_*` 셋. 로드밸런서 뒤 운영 지연은 확인 못 함 |
| 접근 로그·열람 기록 | 화면 쪽 열람 기록: 상세 읽기마다 1줄, 목록 0줄 `test_ac27_7_every_open_reads_once_and_logs_once_list_logs_none`. 요청 로그의 경로 틀·질의 빠짐은 서버 바뀜이 없어 10b 테스트(`test_ac27_7_logs_hold_no_number_transcript_or_summary`) 그대로 |

### 6. 실행 명령과 숫자

```bash
uv run pytest -m "not ui and not perf and not pg" -q
                      # 3756 passed, 3 skipped(live, 원래부터), 1091 deselected (Dev 숫자와 같음: QA 새 테스트는 모두 ui)
uv run pytest -m ui --collect-only -q tests/ui/test_qa_ac27_12b_call_records.py tests/ui/test_qa_ac27_12b_shared_and_window.py
                      # 31 collected (로컬 실행 못 함, 브라우저 다운로드 막힘 → CI ui)
uv run ruff check . && uv run ruff format --check .    # 통과
```

CI `ui`(QA 커밋 `202e24f`): 651 passed(Dev 620 + QA 12b 31), 실패 0, 첫 실행에서 모두 통과. 알려진 흔들리는 테스트(`test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`, `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`)는 이 실행에서 실패하지 않았다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (Dev 커밋 `1b9f9cb`) | PR #72 본문: `test`·`pg`·`ui`(620 passed)·`allure-report`·`build` success |
| CI (QA 커밋 `202e24f`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49805054336 (`test`, `pg`, `ui` 651 passed, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49805054329 (`build` success). 이 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

# KAN-56 QA 보고서 — PR 12a (통화 승인 카드, 통화 창)

기준: spec `docs/specs/KAN-56/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 8장(폴링), 9.1·9.2·9.4·9.5·9.6·9.8, 5.4~5.7(응답 모양·에러 문구), 6.7(알림 문장), 3.5(첫 문장), 16장 12a 행, 18장 6번 행. 기획서 S27 `AC27-1`·`AC27-2`·`AC27-4`·`AC27-5`의 화면 부분, 정책서 POL-56·61·65와 8장 통화 에러 세 행.

## PR 12a KAN-56 PR #71 (`agent/dev-KAN-56-6`)

대상 Dev 마지막 커밋 `c726393`(Dev CI `test`·`pg`·`ui`·`allure-report`·`build` 모두 success). 데이터베이스 바뀜 없음.

QA는 애플리케이션 코드(`app/**`, 화면 HTML·JS·CSS)와 Dev 테스트(`tests/ui/test_ac27_call_ui.py`, `tests/unit/test_call_screen_texts.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 선택자는 spec 9.7 표와 PR #71 "QA용 선택자"만 썼다. 준비는 공개 HTTP API, FakeLlm 각본, 연습 통화 어댑터(`container.telephony`), `container.calls.run_due()`, Dev 하네스의 `live_server_calling` 픽스처와 시각 상수(`tests/ui/call_helpers.py`의 `BEFORE_EIGHT`·`AT_EIGHT`)로 했다(CLAUDE.md "가짜 어댑터 사용법" 9b·9c·10a·10b·12a 줄). 응답 순서는 `page.route`로 붙잡거나 `route.fulfill`로 정했고, 브라우저 시계는 멈춰 두고 폴링 회차를 `page.clock.run_for`로 돌렸다. 기대값은 spec 문장에서 정했다. 모든 통화는 연습 어댑터뿐이고 실제 통화·외부 호출은 없다.

**브라우저:** 이 세션은 `uv run playwright install chromium`이 다운로드 실패(Chrome for Testing 다운로드 차단)로 막혀 화면 테스트를 로컬에서 돌리지 못했다. 화면 테스트는 CI `ui`로 판정했다. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서 먼저 돌리기"는 하지 못했다: 서비스 CI는 `pull_request`와 main push로만 돌고 수동 실행 워크플로·경로 필터가 없으며, 임시 브랜치는 PR을 하나 더 열어야 해서 리드 지시대로 PR 브랜치에 push해 판정했다. 첫 CI에서 QA 테스트 12개가 테스트 결함으로 실패해 고쳤다(6장).

### 1. 결론

**12a 범위 AC 4개(`AC27-1`·`AC27-2`·`AC27-4`·`AC27-5` 화면)와 9.4 상태 표, 9.5 다시 읽기, 9.6 경합 (가)~(라), 8장 폴링(2초, 응답 뒤 다음 회차, 탭 숨김 멈춤) 모두 통과. 새 화면 인수 테스트 47개(새 `tests/ui/test_qa_ac27_12a_call_screen.py` 39, `tests/ui/test_qa_ac27_12a_call_races.py` 8, 도우미 `tests/ui/qa_kan56_12a_helpers.py`). 코드 결함 0, 하네스 요청 0, QA spec 질문 2(막지 않음, 4장).**

리드가 짚은 것:

| 확인할 것 | 결과 | 테스트 |
| --- | --- | --- |
| Dev 해석: 폴링 응답은 요청 순번으로 마지막 것만, 버튼 응답은 상태 순위로 거름 | spec 9.6 문장을 채운다. (가) 폴링 A가 걸린 사이 "내가 받기" → 바로 폴링 B. B가 먼저 오고 A(낡은 `IN_PROGRESS`, `last_seq` 1)가 뒤에 와도 "사용자가 받음" 그대로, 줄은 서버와 같고 두 번 그리지 않으며, 다음 폴링의 `after_seq`는 B의 마지막 줄 번호(낡은 A로 되돌지 않음). (나) 끊기 응답(`ENDED`) 뒤 그 전에 보낸 폴링(`IN_PROGRESS`)이 와도 끝남·닫기 그대로, 폴링 다시 시작 안 함. 받기 응답(`TAKEN_OVER`)이 폴링으로 본 끝남(`COMPLETED`)보다 늦게 와도 끝남 그대로. **추가로** 마지막 요청의 폴링 응답이 더 낮은 순위(`TAKEN_OVER` 뒤 `IN_PROGRESS`)로 와도 상태는 그대로이고 새 줄은 붙는다 — spec (나) "상태 순위가 내려가는 응답은 상태를 바꾸지 않는다(줄은 합침)"를 폴링 응답에도 채운다 | `test_race_ga_older_poll_answered_after_newer_is_dropped`, `test_race_ga_lines_merged_by_seq_never_drawn_twice`, `test_race_na_poll_sent_before_hangup_arrives_after_it`, `test_race_na_lower_rank_poll_after_takeover_keeps_taken_over`, `test_race_button_response_lower_than_polled_end_keeps_ended` |
| 409 `CALL_ALREADY_ENDED`는 문구 + 한 번 폴링 | 통과. 서버에서 이미 끝난(화면은 모름) 통화에 끊기·내가 받기 → `#call-notice` "이미 끝난 통화예요.", 폴링 정확히 1번, 끝남 "통화를 마쳤어요."·닫기, 그 뒤 폴링 없음 | `test_ac27_5_already_ended_409_shows_text_and_polls_once[hangup·takeover]` |
| 창이 세 보기 모두에 보임 | spec 9.2 "대화 화면, `#approval-area` 바로 아래"와 맞다고 판단. `#call-panel`의 앞 형제가 `#approval-area`, 위치가 그 아래, 할 일·알림과 기록·대화 보기 모두에서 창이 보이고 폴링이 이어짐 | `test_ac27_2_status_and_attrs_of_window`, `test_ac27_2_window_and_polling_in_every_view` |
| 카드 위 줄 "request_call · {상대 이름}" | 12b(`TOOL_LABELS`, 9.9)에서 고칠 것이라 결함 아님. QA 테스트는 `.approval-what` 글자를 보지 않는다 | — |
| Dev가 바꾼 QA 도우미 `_later_spec_new_files`(I-28) | 뜻이 그대로다. 두 테스트는 "정적 파일 = spec 2.1 표 ∪ 뒤 spec이 새로 더한 파일"의 위 경계를 본다. KAN-56 spec 2장 `inbound/web/static/` 줄의 `이름(새)` 둘(`view-call.js`, `view-call-records.js`)을 spec 문서에서 읽어 더할 뿐이고 2.1 표 쪽 아래 경계·하위 폴더 없음 검사는 그대로다. 12b 파일(`view-call-records.js`)이 미리 허용 목록에 있지만 spec이 적은 파일이라 경계가 느슨해지지 않는다. spec 줄이 없으면 `None.group`으로 크게 실패해 조용히 넓어지지도 않는다 | `test_later_spec_new_files_are_read`, `test_ac20_4_static_files_equal_spec_2_1_table_after_6b`, `test_ac20_4_static_files_follow_spec_2_1_table` (로컬 통과) |
| 탭 숨김 멈춤 | 통과. 숨긴 동안 20초를 돌려도 폴링 0번, 보이자마자(시계 안 움직임) 1번, 그동안 생긴 줄이 붙고, 그 2초 뒤 다음 회차 | `test_ac27_2_hidden_tab_pauses_polling_and_visible_polls_at_once` |
| 끝날 때 다시 읽기 | 통과. 폴링이 `ENDED`를 받으면 열린 대화 메시지를 다시 읽어 요약 알림(첫 줄 `[연습 통화]`)이 한 번 보이고, 폴링이 멈춘다. 끝난 창을 보던 화면을 다시 열면 창이 뜨지 않고 폴링도 없다 | `test_ac27_2_lines_arrive_by_polling_then_summary_and_close`, `test_spec_9_2_reload_after_end_shows_no_window` |
| 연습 어댑터만 | 모든 테스트가 `PracticeTelephony`만 쓰고 포트 호출 목록으로 `place`·`hang_up` 수를 본다 | — |

### 2. AC별 결과

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC27-1` 카드 칸·배지·버튼 | `test_ac27_1_card_badge_fields_in_order_and_two_choices` | 통과 | `data-kind="CALL"`, 배지 "연습 통화"가 `dl` 위, dt 일곱 이름·dd `data-field` 순서가 9.1 그대로, 값: "010-1234-5678", "정비소", "문의 · 수리 끝났는지 묻기", "차량 번호: 12가3456", "비워 둠 (고객님으로 불러요)", 3.5 밝힘 문장, "약 3분 · 0원". 버튼은 "한 번 허용"·"거부" 둘, "이 대화 동안 허용" 없음, `place` 0번 |
| `AC27-1` 칸 갈래 | `..._card_with_caller_name_no_share_other_purpose_and_number`, `..._card_share_lines_and_confirmation_purpose` | 통과 | 서울 번호 "02-1234-5678"·대표번호 "1588-1234", 예약·확인 용건 이름, 정보 없음 "없음", 정보 둘은 줄 둘, 내 이름 있으면 그 이름과 "홍길동 님을 대신해…" 첫 문장, "약 5분 · 0원" |
| `AC27-1` 배지 조건 | `test_ac27_1_badge_only_when_practice` | 통과 | 응답 `practice: false`면 배지 없음(응답을 바꿔 봄) |
| `AC27-1` 할 일 카드와 함께 | `test_ac27_1_tool_card_keeps_three_choices_next_to_call_card` | 통과 | 할 일 승인은 버튼 셋(기존 문구), 통화 칸 없음, `data-kind`가 `CALL` 아님 |
| `AC27-1` 결정 중 잠금 | `test_ac27_1_card_buttons_locked_until_decision_response` | 통과 | 응답이 올 때까지 두 버튼 막힘, 강제로 다시 눌러도 결정 요청 1번, 응답 뒤 카드 사라지고 창 열림 |
| `AC27-2` 거부 | `test_ac27_2_deny_removes_card_places_nothing_and_shows_notice` | 통과 | 카드 사라짐, 열린 대화에 "통화 요청을 거부했어요: 정비소", 창 안 열림, `place` 0번 |
| `AC27-2` 허용 → 창 | `test_ac27_2_allow_opens_window_with_first_ai_line` | 통과 | `place` 1번(그 통화 id), 제목 "정비소에게 거는 통화", "연습 통화 · 실제로 전화가 걸리지 않아요", "통화 중 (AI 비서가 말하고 있어요)", 첫 줄 `data-seq=1`·`AI`·"AI 비서"·밝힘 문장, 끊기·내가 받기 보임, 닫기·요약 숨김. 열린 대화에 "연습 통화를 걸었어요: 정비소", 9.5: 승인 목록 다시 읽기, `GET /v1/calls?limit=1`(alice 머리글) |
| `AC27-2` 창 속성 | `test_ac27_2_status_and_attrs_of_window` | 통과 | `#call-status` `role=status`·`aria-live=polite`, `#call-notice` `role=alert`, 창은 `#approval-area` 바로 다음 |
| `AC27-2` 폴링으로 줄·끝·요약 | `test_ac27_2_lines_arrive_by_polling_then_summary_and_close` | 통과 | 각본 6초 뒤 폴링 1번(`after_seq` = 화면 마지막 줄 번호) → 상대 줄 붙음, 화면 줄 = 서버 줄(`seq`·말한 이·글자, 두 번 그림 없음). 11초 뒤 "끝남 · 통화를 마쳤어요.", 요약 줄바꿈 그대로 = 서버 요약, 닫기만 보임, 열린 대화를 다시 읽어 요약 알림 1개, 그 뒤 12초 폴링 0번, 닫기 → 창 숨김 |
| `AC27-2` 8장 간격 | `test_ac27_2_poll_every_2s_after_response_never_overlapping` | 통과 | 1999ms 폴링 없음, 2000ms 1번. 응답을 붙잡은 동안 10초 폴링 없음(겹침 없음), 응답 뒤 1999ms 없음·2000ms 1번. 모두 그 통화 경로·alice 머리글 |
| `AC27-2` 8장 탭 숨김 | `test_ac27_2_hidden_tab_pauses_polling_and_visible_polls_at_once` | 통과 | 1장 표 |
| `AC27-2` 세 보기 | `test_ac27_2_window_and_polling_in_every_view` | 통과 | 1장 표 |
| `AC27-2` 맨 아래로 | `test_ac27_2_new_lines_scroll_to_bottom` | 통과 | 줄 40개 → 마지막 줄이 `#call-lines` 보이는 칸 안, 스크롤 칸이면 맨 아래 |
| 9.2 진행 중 찾기 | `test_spec_9_2_open_finds_call_in_progress`, `..._reload_after_end_shows_no_window`, `..._no_call_no_window` | 통과 | 열 때 `GET /v1/calls?limit=1`(alice), API로 건 통화면 창·상태·줄. 끝난 통화만·통화 없음이면 창 없음·폴링 0 |
| 9.4 진행 중 세 상태 | `test_spec_9_4_status_text_and_buttons_while_active[DIALING·IN_PROGRESS·TAKEN_OVER]` | 통과 | "거는 중…"·"통화 중 (…)"·"사용자가 받음 (…)", 끊기·내가 받기·닫기 보임·눌림이 표 그대로(응답을 정해 봄) |
| 9.4·9.8 끝남 아홉 | `test_spec_9_4_ended_text_per_reason_and_close_only[COMPLETED … ADAPTER_ERROR]` | 통과 | "끝남 · {9.8 문구}" 아홉, 닫기만 보임, 요약 줄 그대로, 폴링 멈춤 |
| `AC27-4` 시간 밖 | `test_ac27_4_blocked_allow_shows_notice_and_places_nothing` | 통과 | 19:59 요청 → 20:00 허용: `#approval-notice` "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소", 대화에도 같은 알림, 카드 사라짐, 창·폴링 없음, `place` 0번 |
| `AC27-4` 진행 중 있음 | `test_ac27_4_blocked_by_call_in_progress_keeps_the_open_window` | 통과 | 대기 중이던 둘째 요청(치과) 허용 → "진행 중인 통화가 있어 걸지 않았어요: 치과", 창은 정비소 통화 그대로, 폴링도 정비소만, `place` 1번 |
| `AC27-5` 끊기 | `test_ac27_5_hangup_ends_with_summary_and_stops_polling` | 통과 | "끝남 · 사용자가 끊었어요.", 바로 폴링 1번 → 요약 = 서버 요약("결과: 사용자가 끊었어요."), 닫기만 보임, 포트 `hang_up` 1번, 그 뒤 폴링 없음, 닫기 → 숨김 |
| `AC27-5` 내가 받기 | `test_ac27_5_takeover_shows_taken_over_system_line_and_keeps_hangup` | 통과 | "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)", 내가 받기 숨김·끊기 보임, 바로 폴링 → 마지막 줄 `SYSTEM` "안내" 5.6 문장, 폴링 이어짐, 받은 뒤 끊기 → "끝남 · 사용자가 끊었어요." |
| `AC27-5` 요청 중 잠금·두 번 누름 | `test_ac27_5_buttons_locked_while_request_runs_and_polling_goes_on`, `test_race_da_double_hangup_sends_one_request` | 통과 | 9.2 `callBusy`·9.4: 두 버튼 막힘, 상태 그대로, 그 사이 폴링 1번 나감. 두 번 눌러도 끊기 POST 1번, 포트 `hang_up` 1번 |
| `AC27-5` 409 | 1장 표 | 통과 | |
| `AC27-5` 503·404 | `test_ac27_5_control_errors_show_policy_text_and_keep_state[hangup-503·takeover-503·hangup-404]` | 통과 | "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요."·"통화 기록을 찾을 수 없어요.", 상태·버튼 그대로, 다시 누르면 실제 서버로 가서 바뀜 |
| 9.6 (가)(나) | 1장 표 | 통과 | |
| 9.6 (라)·9.5 사용자 바꿈 | `test_race_ra_old_users_poll_after_switch_is_dropped`, `test_race_ra_switch_to_user_with_own_call_polls_only_that_call` | 통과 | alice 폴링이 걸린 사이 bob으로 바꿈 → 창 숨김, bob 머리글로 진행 중 찾기, 늦게 온 alice 응답(새 줄)은 버림, 그 뒤 alice 통화 폴링 0. alice로 돌아오면 창이 다시 열리고 서버 줄만. bob에게도 통화가 있으면 창은 bob(치과) 통화, 폴링은 bob 머리글로 bob 통화만 |

### 3. 이 PR 밖 (다음 PR, 결함 아님)

| 항목 | 어디서 |
| --- | --- |
| 카드 위 줄 "request_call · {상대 이름}" → "전화 걸기", 안내 창 문단, 9.9 숫자 테스트 | 12b (D-10) |
| 통화 기록(`#call-section`, `dialog#call-dialog`, 지운 통화), 끝난 뒤 기록 목록 다시 읽기(9.5 둘째 줄의 뒤 절반) | 12b (`AC27-7` 화면) |

### 4. 결함·질문·하네스 요청·남은 위험

- 코드 결함: 없음.
- 하네스 요청: 없음. `live_server_calling`, `call_helpers.py`의 시각 상수, `container.calls.run_due()`, `container.telephony.calls`로 모두 재현했다.
- spec 질문(QA, 막지 않음):
  1. 9.5 "통화 승인 한 번 허용·거부 → 대화 메시지(기존, 알림)": QA는 허용 뒤 열린 대화에 "연습 통화를 걸었어요: 정비소"가 보이는 것만 확인했다. 그것이 메시지 목록 GET으로 오는지 결정 응답의 알림을 붙이는지는 spec이 "기존"으로만 적어 정하지 않았다(첫 CI에서 QA가 GET을 기대한 단언은 테스트 결함으로 뺐다, 6장). 9.5에 "결정 응답의 알림 메시지를 붙인다(기존)"처럼 한 마디를 제안한다.
  2. 9.5 "끊기·내가 받기 응답": 끊기 응답으로 끝남이 되었을 때 열린 대화의 요약 알림을 다시 읽는지 spec이 정하지 않았다("폴링 응답이 `ENDED`로 바뀜"만 다시 읽기를 적음). 그래서 QA는 끊기 뒤 대화 다시 읽기를 보지 않았다. 끊기로 끝난 통화의 요약 알림도 대화에 바로 보여야 한다면 9.5 표에 한 줄을 제안한다.
- 남은 위험 (결함 아님):
  1. 실제 로드밸런서 뒤 폴링 지연·여러 파드(15장 "진행 폴링")는 확인 못 함: 스테이징 없음. 화면은 `live_server` 한 프로세스.
  2. (가)를 낳는 두 요청은 "내가 받기 뒤 바로 폴링"으로만 만들 수 있었다. 타이머 폴링끼리는 겹치지 않으므로(8장, `test_ac27_2_poll_every_2s_after_response_never_overlapping`) 다른 꼴은 생기지 않는다고 봤다.
  3. 휴대폰 화면 폭은 CI 데스크톱 크로뮴만.
  4. 12a 뒤에도 기록 화면·안내가 없어 계속 `CALLING_ENABLED=false` 권장(Dev 운영 메모와 같음).

### 5. 운영 환경 점검 (spec 15장)

| 항목 | 12a에서 |
| --- | --- |
| 스위치 | 바뀜 없음. 화면 테스트는 `live_server_calling`(켬)만. 꺼진 배포에서 카드가 안 생기는 것은 9b·9c(`AC27-8`). 배포 뒤 사람 확인은 확인 못 함: 운영 환경 없음 |
| 통화 작업 | 바뀜 없음. 화면 테스트는 작업 스레드 없이 `run_due()`를 직접 부름. 여러 파드 실제 동작은 확인 못 함: 스테이징 없음 |
| 한 통 규칙 | 화면 쪽: 진행 중일 때 둘째 허용이 `CALL_IN_PROGRESS` 알림만 보이고 창을 바꾸지 않음 `test_ac27_4_blocked_by_call_in_progress_keeps_the_open_window` |
| 30일 지우기 | 12a 범위 아님(12b `AC27-7` 화면) |
| `place` 실패 | 화면에서 `PLACE_FAILED` 문구는 `test_spec_9_4_ended_text_per_reason_and_close_only[PLACE_FAILED]`(응답을 정해 봄). 실제 어댑터 실패는 다음 스프린트 |
| 시간대 | 시간 밖 막힘 화면 `test_ac27_4_blocked_allow_shows_notice_and_places_nothing`(서버 FixedClock 20:00 KST). 화면은 시각을 표시하지 않음(12a) |
| 진행 폴링 | 2초·응답 뒤·겹침 없음·탭 숨김 멈춤·끝나면 멈춤: `test_ac27_2_poll_every_2s_after_response_never_overlapping`, `..._hidden_tab_pauses_polling_and_visible_polls_at_once`, `..._lines_arrive_by_polling_then_summary_and_close`. 로드밸런서 뒤 운영 지연은 확인 못 함 |
| 로그·접근 로그 | 12a는 서버 코드를 바꾸지 않음. 폴링 경로의 로그는 10b에서 확인(`test_ac27_7_logs_hold_no_number_transcript_or_summary`) |

### 6. 실행 명령과 숫자

```bash
uv run pytest -m "not ui and not perf and not pg" -q
                      # 3749 passed, 3 skipped(live, 원래부터), 1041 deselected (Dev 숫자와 같음: QA 새 테스트는 모두 ui)
uv run pytest -m ui --collect-only -q tests/ui/test_qa_ac27_12a_call_screen.py tests/ui/test_qa_ac27_12a_call_races.py
                      # 47 collected (로컬 실행 못 함, 브라우저 다운로드 막힘 → CI ui)
uv run ruff check . && uv run ruff format --check .    # 통과
```

CI `ui`(QA 둘째 커밋 `9ccc5f4`): 601 passed(그중 QA 12a 47), 실패 0. 알려진 흔들리는 테스트(`test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`, `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`)는 두 번의 실행에서 실패하지 않았다.

첫 CI(QA 커밋 `3ae4336`) `ui`: 589 passed, 12 failed — 모두 QA 테스트 결함이라 고쳤다:
1. 화면 줄 도우미가 `page.evaluate`의 목록(list)을 그대로 돌려줘 서버 줄(tuple)과 비교가 늘 달랐다(10개). tuple로 바꿈. 이 실패 가운데 상태·버튼 단언은 모두 그 앞에서 통과했다.
2. 승인이 없으면 `#approval-area`가 숨어 위치가 `None`(1개). 숨었을 때는 형제 순서만 본다.
3. 허용 뒤 메시지 목록 GET을 기대한 단언(1개): spec 9.5는 "기존"이라고만 해 GET을 정하지 않는다(알림은 보였다). 단언을 빼고 spec 질문 1로 올렸다.

### 7. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (Dev 커밋 `c726393`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49772403545 (`test`·`pg`·`ui`·`allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49772402294 |
| CI (QA 커밋 `3ae4336`, 첫 실행) | https://github.com/psk84/sdlc-prototype1/actions/runs/49776674555 (`ui` failure 12 — 6장, `test`·`pg` success) |
| CI (QA 커밋 `9ccc5f4`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49778887322 (`test`, `pg`, `ui`, `allure-report` success), 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49778887312 (`build` success). 이 보고서 커밋에서도 CI를 다시 확인 |
| 테스트 리포트 | CI `allure-report` 잡 산출물 |

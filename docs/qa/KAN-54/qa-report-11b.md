# KAN-54 QA 보고서 — PR 11b (아침 브리핑 설정 화면, KAN-55 후속 R-7·본 알림 정리, 11a 리뷰 R-3)

기준: spec `docs/specs/KAN-54/spec.md`(G2 승인, `docs/specs/sprint6-g2-review.md` 반영) 8.1(브리핑 묶음), 8.6, 8.8, 8.9, 8.10, 8.11, 14장, 15장 `AC25-5` 화면 행, 17장 11b 행. KAN-55 spec `docs/specs/KAN-55/spec.md` 6.1(R-7, `AC26-7`), 6.2(본 알림 정리, `AC26-8`), 6.3·6.4, 11장. 끊김 뒤 확인과 폴링 규칙은 KAN-48 spec 5.5·5.6·7.4·10장. 기획서 S25 `AC25-5`, S26 `AC26-7`·`AC26-8`, 정책서 POL-40·POL-67과 8장 화면 문구. 11a 리뷰 `docs/review/KAN-54/review-11a.md` R-3.

## PR 11b KAN-54 PR #69 (`agent/dev-KAN-54-11b`)

대상 Dev 마지막 커밋 `8e9ba96`(main `1ea4d36` 위). 작업 중 main은 움직이지 않았고 PR은 충돌 없음(`clean`), merge하지 않았다.

QA는 애플리케이션 코드(`app/**`, `static/*.js` 포함)와 Dev 화면·정적·단위 테스트(`tests/ui/test_ac25_brief_settings.py`, `test_ac26_7_send_right_after_select.py`, `test_ac26_8_seen_pruning.py`, `tests/api/test_web_static.py`, `tests/unit/test_web_seen.py`)를 읽지 않았다(변이 검사 대상 PR 아님). 쓴 것: PR 본문 "QA용 선택자" 표, spec 8.1 HTML 예시의 id·역할·이름, CLAUDE.md 7장 하네스(`install_fake_push`, `live_server_push_off`, `live_server.app.state.container.morning_briefs.run_due()`, `seed_reminder`·`send_due`, `pause_page_clock`·`next_poll`), 앞선 QA 도우미(`FETCH_STUB`·`HeldStream`, `ReminderFeed`, `change_user`), 공개 HTTP API. 기대 문구는 spec 8.6·8.8과 정책서 8장에서 다시 옮겼다(Dev 상수를 쓰지 않음). Dev가 고친 기존 테스트 두 개는 읽고 판단했다(5장).

**브라우저:** 이 세션은 `uv run playwright install chromium`이 다운로드 실패(Chrome for Testing 다운로드 차단)로 막혀 화면 테스트를 로컬에서 돌리지 못했다. 화면 테스트는 CI `ui`로 판정했다. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서 먼저 돌리기"는 하지 못했다: 서비스 CI는 `pull_request`와 main push로만 돌고 수동 실행 워크플로·경로 필터가 없으며, 임시 브랜치는 PR을 하나 더 열어야 해서 리드 지시대로 PR 브랜치에 push해 판정했다. 첫 CI에서 QA 테스트 1개가 테스트 결함으로 실패해 고쳤다(7장).

### 1. 결론

**11b 범위 AC 3개(`AC25-5` 화면, `AC26-7`, `AC26-8`)와 11a 리뷰 R-3 모두 통과. 새 화면 인수 테스트 35개(CI `ui` 532 passed, 실패 0), 코드 결함 0, 하네스 요청 0, spec 질문 0.**

리드가 짚은 것:

| 확인할 것 | 판단 |
| --- | --- |
| 화면 테스트는 CI `ui`로 | 그렇게 함. 첫 실행(`c59467d`) 531 passed 1 failed(QA 테스트 결함), 고친 뒤(`c9cf39a`) 532 passed |
| `test_ac20_design.py::test_ac20_5_keyboard_only` Tab 한도 3 → 6 | **의미 유지.** 고칠 것 없음(5장) |
| QA 파일 `test_qa_ac21_6b2_reminder_section.py` 두 번째 가짜 응답 | **의미 유지, 오히려 바로잡힘.** 고칠 것 없음(5장) |
| 알려진 흔들리는 테스트 `test_ac15_4_conversation_scope_shows_scope_prefix` | QA 실행 두 번에서는 나오지 않았다 |
| main 이동 시 merge | main `1ea4d36` 그대로라 merge하지 않음. #70은 건드리지 않음 |

### 2. AC별 결과

화면 테스트 파일: `tests/ui/test_qa_ac25_11b_brief_screen.py`(20), `tests/ui/test_qa_ac26_7_baseline_read.py`(10), `tests/ui/test_qa_ac26_8_seen_pruning.py`(4), `tests/ui/test_qa_ac24_7_11b_start_user_switch.py`(1). 도우미 `tests/ui/qa_kan54_11b_helpers.py`.

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC25-5` 배치 (8.1) | `test_ac25_5_brief_group_follows_push_group_in_notify_section` | 통과 | `#notify-section` 안 `.notify-push` 다음, `#reminder-section` 앞에 `group` "아침 브리핑"(같은 이름 제목). 체크 상자 "아침 브리핑 받기" = `#brief-enabled`, 라벨 "시각" = `#brief-time`, 버튼 "저장" = `#brief-save`(`type=button`), `#brief-state` `role=status`, `#brief-notice` `role=alert`(숨김). 옵션 13개 `05:00`…`11:00`, 30분마다, `value` = 글자 |
| `AC25-5` 기본값 (8.6, POL-67) | `test_ac25_5_default_setting_is_drawn_from_server` | 통과 | 설정 없는 사용자: 꺼짐, `08:00`, "꺼져 있어요.". GET 1번(`X-User-Id` alice), PUT 0 |
| `AC25-5` 화면 행 (15장) | `test_ac25_5_check_choose_0730_and_save_then_reload_keeps_it` | 통과 | 체크·`07:30`·저장 → PUT 1번, 몸통 정확히 `{"enabled": true, "time": "07:30"}`, `#brief-state` "매일 07:30에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요.", 서버 GET 같은 값, 다시 열어도 같은 값 |
| `AC25-5` Then "07:30이 지나면 그때 보낸다" | `test_ac25_5_brief_saved_on_screen_is_sent_after_0730` | 통과 | 12-13 06:00 KST에 **화면에서** 07:30으로 켜고 저장 → 07:29:59 `run_due()` 0개, 07:30:05 1개, 가장 최근 대화에 `notice` 하나(`ai_generated` 거짓) |
| `AC25-5` 끄기 (8.6) | `test_ac25_5_turning_off_saves_false_and_shows_off` | 통과 | PUT `{"enabled": false, "time": "07:30"}`, "꺼져 있어요."(안내 덧붙임 없음), 서버 같은 값 |
| `AC25-5` "다른 사용자의 설정은 보거나 바꿀 수 없다", 8.9 사용자 바꾸기 | `test_ac25_5_other_user_neither_sees_nor_changes_the_setting` | 통과 | bob으로 바꾸면 bob 헤더로 GET, bob 화면은 기본값(alice 값 안 남음). bob이 09:00으로 저장해도 alice는 07:30 그대로, alice로 돌아오면 07:30 |
| 8.6 서버 값으로만 그림 (I-23) | `test_ac25_5_state_text_is_drawn_only_from_server_values` | 통과 | 저장 전 입력을 바꿔도 상태 글자 그대로. PUT 응답이 입력과 달라도(가로채 `06:00`) 응답으로 상태·입력을 다시 그림 |
| 8.6 저장 중 잠김 | `test_ac25_5_inputs_locked_while_saving` | 통과 | PUT을 붙잡은 동안 체크 상자·시각 `disabled`, 상태 글자 그대로. 응답 뒤 풀리고 다시 그림 |
| 8.6 저장 실패 | `test_ac25_5_save_failure_shows_notice_and_keeps_inputs[500·400]` | 통과 | `#brief-notice`에 정책서 8장 `INTERNAL_ERROR`·`INVALID_REQUEST` 문구, 입력값 그대로(체크, 07:30), 입력 풀림, 상태 글자는 서버 값 "꺼져 있어요.", 서버에 저장 안 됨 |
| 8.9 저장은 다시 읽지 않음 | `test_ac25_5_save_does_not_reread` | 통과 | 저장 뒤 `GET v1/morning-brief` 0번 |
| 8.6 앱 밖 알림 안내 | `test_ac25_5_saving_on_while_push_is_off_adds_push_hint`, `..._no_push_hint_when_push_is_on`, `..._unavailable`, `..._unsupported` | 통과 | `off`에서 켜고 저장 → 상태 글자 **뒤에** "앱 밖 알림을 켜면 브라우저 알림으로도 받아요."(사이 공백은 spec이 정하지 않아 0개 이상 허용). 끄고 저장하면 안 붙음. `on`·`unavailable`·`unsupported`면 안 붙음(상태 글자 정확히 한 문장) |
| 8.10 (가) | `test_ac25_5_late_brief_read_of_previous_user_is_not_drawn` | 통과 | alice의 GET(켜짐 07:30)을 bob으로 바꾼 뒤 놓아도 bob 화면은 기본값 그대로 |
| 8.10 (다) | `test_ac25_5_late_read_does_not_overwrite_inputs_being_edited` | 통과 | 첫 GET 전에 시각을 09:00으로 바꾸면 늦은 응답(07:30)은 상태 글자만 그리고 시각은 09:00 그대로, 저장은 09:00으로 감 |
| 키보드 (KAN-48 3.8, `AC20-5`를 새 칸에도) | `test_ac25_5_brief_controls_work_by_keyboard` | 통과 | Tab으로 받기·시각·저장에 닿고 초점 고리 실선, Space로 체크, Enter로 저장 → PUT `{"enabled": true, "time": "08:00"}` |
| 8.6 GET 실패 (spec에 없음, Dev 기록) | `test_ac25_5_brief_read_failure_does_not_break_push_group` | 통과 | GET 500이어도 앱 밖 알림 칸은 `off`로 그려지고, 브리핑 상태 글자는 서버 값 없이 "매일…"·"꺼져 있어요."를 그리지 않음(I-23) |
| 8.8 이용 안내 (POL-40, W-19) | `test_spec_8_8_guide_has_brief_and_push_lines_and_five_matches_server` | 통과 | "AI가 하는 일" 섹션에 아침 브리핑 줄, "저장하는 데이터" 섹션에 앱 밖 알림 줄(spec 글자 그대로, 각 1번), 섹션 5개 그대로. 줄의 "5개"를 글자에서 꺼내 6번 등록하면 서버에 5개 남음(POL-66) |
| `AC26-7` 본 동작 (KAN-55 6.1 테스트 1) | `test_ac26_7_old_same_text_is_not_taken_as_saved` | 통과 | X의 첫 목록 읽기를 붙잡은 채 예전과 같은 "안녕"을 보냄 → 스트림 전에 X 목록 기준 읽기 1번(6.1-1). `status` 뒤 끊김 → 확인 읽기가 예전 두 메시지만 받음 → 65초 뒤 `LLM_UNAVAILABLE`, 입력 "안녕" 그대로, 스트림 1번, 서버 메시지 2개 그대로. 고칠 때의 목록이 늦게 와도 화면은 서버 2개 |
| `AC26-7` 진짜 저장은 찾음 | `test_ac26_7_new_same_text_saved_during_check_is_still_found` | 통과 | 기준 읽기 뒤 서버에 같은 "안녕"과 답이 새 id로 저장되면 2.1초 확인에서 저장으로 봄: 입력 비움, 안내 없음, 목록 4개, 보낼 수 있음(예전 것만 거르고 이번 것은 놓치지 않음) |
| `AC26-7` 순서 (6.1-1·4) | `test_ac26_7_baseline_read_runs_before_draft_and_stream` | 통과 | 기준 읽기를 붙잡은 동안 스트림 요청 0, 초안 0. 놓으면 스트림. 기준 읽기 응답은 화면 목록에 그리지 않음 |
| `AC26-7` 추가 읽기 없음 (6.1-2) | `test_ac26_7_no_extra_read_when_list_loaded`, `..._when_send_creates_conversation` | 통과 | 목록을 받은 뒤 보내기, 보내기가 대화를 새로 만든 경우 모두 스트림 전 `GET …/messages` 0 |
| `AC26-7` 기준 읽기 실패 (6.1-3) | `test_ac26_7_baseline_read_failure_keeps_input`, `..._404_forgets_conversation`, `..._401_goes_to_user_id_dialog` | 통과 | 500: `INTERNAL_ERROR` 문구, 입력 그대로, 스트림 0, 보내는 상태 풀림. 404: 대화가 목록에서 빠지고 "대화를 찾을 수 없어요. 목록을 새로 고쳤어요.", 입력 그대로, 스트림 0. 401: 사용자 ID 대화 상자, 스트림 0 |
| `AC26-7` 경합 6.4 (가) | `test_ac26_7_other_conversation_chosen_during_baseline_read_stops_send`, `..._user_switch_during_baseline_read_stops_send` | 통과 | 기준 읽기 중 다른 대화 Y를 고르면 그만둠: 스트림 0, 입력 그대로, 잠기지 않아 바로 Y로 보낼 수 있음(스트림은 Y로). 사용자를 바꿔도 스트림 0, 서버 저장 0 |
| `AC26-8` 긴 세션 (KAN-55 6.2 표 3행, QA판) | `test_ac26_8_long_session_with_real_server_counts_each_reminder_once` | 통과 | 실제 서버로 알림 셋을 2분 간격으로 보내고 서버 시계를 폴링마다 10초씩 옮겨 40회. 각 알림이 `since` 창 안에서 여러 번 다시 오고 창 밖에서 지워짐. 배지 3, 최근 알림 3줄(서로 다른 할 일), `.is-new` 3 |
| `AC26-8` 경계·다시 셈 (6.2-2·3·5) | `test_ac26_8_boundary_keep_120s_and_pruned_item_counts_again` | 통과 | 응답 `now`(서버 시각) − 120000ms보다 작은 것만 지움: 1ms 앞은 지우고, 같은 것·미래 시각은 남김. 정리는 배지를 줄이지 않음. 셋이 다시 오면 지운 하나만 새것(배지 3 → 4). 브라우저 시계는 멈춰 있어 `now`를 쓰는지도 가림 |
| `AC26-8` 센 뒤에 지움 (6.2-2) | `test_ac26_8_prune_runs_after_counting_after_hidden_tab` | 통과 | 탭이 6분 숨었다 보이면(W-15) `since` = 앞서 받아들인 `now` − 60초라 서버가 이미 본 알림을 다시 줌. 이번 `now` 기준 120초보다 오래됐어도 새것이 아님(배지 1 그대로) |
| `AC26-8` 버린 응답 (6.4 (다)) | `test_ac26_8_dropped_out_of_order_response_is_not_used_for_pruning` | 통과 | 붙잡은 폴링 뒤 W-7 다시 읽기가 먼저 받아들여지고, 늦게 온 버릴 응답(`now` 한 시간 뒤)은 정리에도 쓰이지 않음 → 다음 폴링에 본 알림이 다시 와도 배지 1 |
| 11a 리뷰 R-3 (8.5, 8.10 (라)) | `test_r3_user_switch_during_first_list_read_does_not_open_query_conversation` | 통과 | `/?conversation=A`(alice)로 열고 alice의 첫 대화 목록을 붙잡은 채 bob으로 바꾸고 놓음 → bob은 자기 첫 대화가 열리고 `#notice` 없음, `GET …/A/messages` 0번(alice·bob 모두), A는 bob 목록에 없음 |

`AC26-8`의 "본 알림 모음이 끝없이 늘지 않는다"(모음 크기)는 화면 밖에서 보이지 않아 Dev 단위 테스트(`tests/unit/test_web_seen.py`, spec 6.2 표 1·2행)가 맡는다(spec 6.2 "화면에 시험용 고리를 두지 않는다"). QA는 정리가 맞는 것만 지우는지를 "다시 세지 않음 / 지운 것은 다시 오면 새것" 두 쪽에서 배지로 확인했다.

### 3. 결함·질문·하네스 요청

- 코드 결함: 없음.
- spec 질문: 없음.
- 하네스 요청: 없음.

### 4. 남은 위험 (결함 아님)

1. 8.10 (다)의 `briefDirty`는 두 입력을 함께 본다. 첫 GET 전에 시각만 바꾸면 체크 상자도 기본값(꺼짐)으로 남아, 서버가 켜짐이어도 그대로 저장하면 끄게 된다. 상태 글자는 서버 값(켜짐)을 보이고 체크 상자는 꺼짐으로 보여 사용자가 볼 수는 있다. spec대로이며 창이 아주 좁다(첫 GET 동안). 입력마다 따로 보려면 spec 8.10 (다)에 한 줄(리드 판단).
2. 저장(PUT)과 앞서 보낸 늦은 GET의 순서는 spec이 정하지 않았다(Dev는 저장 때 읽기 순번을 올려 GET을 버림, 기록됨). QA 테스트 없음.
3. 8.6 안내 덧붙임의 "앱 밖 알림을 켜면 바로 빠지고 끄면 다시 붙는다", 다시 열면 붙이지 않음은 Dev 해석이라 QA는 보지 않았다(spec은 "켠 상태로 저장하면"만).
4. `AC25-5` 화면 테스트의 "07:30에 보냄"은 `run_due()` 직접 호출이다. 실제 확인 작업 주기(15초)와 휴대폰 알림은 8b·11a 보고서와 사람 확인(SQ-3·SQ-4).
5. 휴대폰 브라우저(8.12)는 CI 데스크톱 크로뮴만.

### 5. Dev가 고친 기존 테스트 둘 판단

- `tests/ui/test_ac20_design.py::test_ac20_5_keyboard_only`(Tab 한도 3 → 6): 이 도우미 `_tab_until`은 한도 안에 목표에 닿고, 닿은 목표의 초점 고리가 실선인지 본다. 알림 칸 앞에 받기·시각·저장 세 정지점이 생겼으니 +3은 정확히 그만큼이고, 목표("끄기")에 키보드로 닿아 Enter로 끄는 검사는 그대로다. 지나는 정지점(새 칸 셋 포함)의 초점 고리는 이 테스트가 원래 보지 않았고, QA의 `test_qa_ac21_6b2_reminder_section.py` 키보드 테스트(모든 정지점이 실선)와 이번 `test_ac25_5_brief_controls_work_by_keyboard`가 본다. 고칠 것 없음.
- `tests/ui/test_qa_ac21_6b2_reminder_section.py::test_spec_3_3_reminder_texts_contrast_including_new_highlight`(QA 파일): 두 번째 가짜 응답(now 03:00:30, 앞 응답 now 03:00:01 → since 02:59:01)이 since 앞의 "old"(02:50:00)를 다시 주던 것은 서버(`fired_at > since`)가 하지 않는 응답이었다. 정리(6.2) 뒤 "old"는 지워졌다가 새것으로 다시 세지므로(6.2-3, QA `test_ac26_8_boundary_keep_120s_and_pruned_item_counts_again`이 정한 동작) 새 알림 줄이 2개가 되는 것이 맞다. Dev가 서버처럼 "old"를 뺀 것이 옳다. 이 테스트의 목적(새 알림 강조 줄·"새 알림" 글자·지난 알림 상태 글자·다가오는 알림의 대비 4.5 이상)은 그대로다: "old" 줄은 화면이 모아 둔 최근 알림 목록에 남아 대비 대상에 그대로 있고, 새 줄 1개 기대도 그대로다. 고칠 것 없음.

### 6. 운영 환경 점검 (spec 14장)

11b는 서버 코드를 바꾸지 않는다(화면 정적 파일만). 서버 쪽 항목은 7a·7b·8a·8b 보고서 그대로이고, 이 PR에서 본 것만 적는다.

| 항목 | 11b에서 |
| --- | --- |
| 로그 수준 | 해당 없음(서버 변경 없음). 화면 쪽 로그 없음은 KAN-48 15장 |
| 비용 드는 호출 | 화면 테스트는 `FakeLlm`·`FakePush`·가짜 구독·가짜 스트림만. 바깥으로 나가는 요청 없음 |
| 백그라운드 작업과 DB 연결 | 해당 없음. 브리핑 보내기는 `run_due()` 직접 호출(`test_ac25_5_brief_saved_on_screen_is_sent_after_0730`) |
| 격리 수준과 경합 | 해당 없음(서버). 화면 경합은 8.10 (가)·(다), KAN-55 6.4 (가)·(다) 테스트 |
| 여러 파드 | 해당 없음 |
| 접근 로그 | 해당 없음(새 경로 없음) |
| HTTPS | 확인 못 함: 배포 주소(SQ-4, 사람). 브리핑 칸은 앱 밖 알림 `unsupported`에서 안내를 붙이지 않음만 확인(`test_ac25_5_no_push_hint_when_push_unsupported`) |
| 나가는 길(egress) | 확인 못 함(SQ-5). 화면과 무관 |
| 비밀값 | 해당 없음(브리핑 칸은 키를 다루지 않음). 키 없는 서버에서 안내를 붙이지 않음은 `test_ac25_5_no_push_hint_when_push_unavailable` |

### 7. 실행 명령과 숫자

QA 커밋 기준(Dev `8e9ba96` + QA `c59467d`·`c9cf39a` + 이 보고서):

```bash
uv run pytest -m "not ui and not perf and not pg" -q   # 3681 passed, 3 skipped, 972 deselected, 2 xfailed (Dev와 같음, 새 QA 테스트는 모두 ui)
uv run ruff check . && uv run ruff format --check .    # 통과
uv run pytest -m ui tests/ui/test_qa_ac25_11b_brief_screen.py tests/ui/test_qa_ac26_7_baseline_read.py \
  tests/ui/test_qa_ac26_8_seen_pruning.py tests/ui/test_qa_ac24_7_11b_start_user_switch.py   # 로컬 실행 못 함 → CI ui
```

CI `ui`: `c59467d` 531 passed 1 failed(`test_ac26_7_new_same_text_saved_during_check_is_still_found`: 저장 확인 뒤 입력이 비어 보내기 버튼이 잠긴 것을 "잠기지 않음"으로 본 테스트 결함. 빈 입력에서 잠기는 것은 기존 `AC6-4` 동작이라 글자를 넣고 보도록 고침) → `c9cf39a` **532 passed, 실패 0**(기존 497 + QA 35). 알려진 흔들리는 테스트 `test_ac15_4`는 두 실행 모두 통과. CI `test` 3681 passed. 건너뛰기·xfail로 통과시킨 QA 테스트 없음.

### 8. CI 실행·리포트 링크

| 무엇 | 링크 |
| --- | --- |
| CI (QA 테스트 고친 커밋 `c9cf39a`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49747564098: `test` 3681 passed, `ui` 532 passed, `pg` 1 passed, `allure-report` success. 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49747564096 `build` success |
| CI (첫 QA 커밋 `c59467d`, ui 1 실패) | https://github.com/psk84/sdlc-prototype1/actions/runs/49745822928: `test`·`pg`·`allure-report` success, `ui` failure(QA 테스트 결함). 이미지 https://github.com/psk84/sdlc-prototype1/actions/runs/49745822917 `build` success |
| 테스트 리포트 | CI `allure-report` 잡 산출물(같은 실행). 화면 실패 스크린샷은 `allure-results-ui` 산출물 |
| CI (보고서 커밋) | PR #69 check-runs에서 확인(문서만 바뀜) |

# agent/dev-KAN-54-11b (KAN-54, PR 11b)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-16), PR 열림. CI 결과는 아래 "CI" 줄 |
| 담은 것 | spec 8.1(아침 브리핑 묶음)·8.6(받기·시각 13개·저장, 상태 글자는 서버 값으로만, 앱 밖 알림 안내)·8.8(이용 안내 두 줄)·8.9·8.10(가·다), 8.11 KAN-55 후속 둘(KAN-55 spec 6.1 R-7 기준 목록 읽기 `view-chat.js`, 6.2 본 알림 정리 `format.js` `pruneSeen`·`view-reminders.js` `Map`). 11a 리뷰 R-3(`app.js` `start()` 세대 비교) |
| AC | `AC25-5`(화면), `AC26-7`, `AC26-8` |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" -q`: 3681 passed, 3 skipped, 937 deselected, 2 xfailed. 새 화면 테스트 `tests/ui/test_ac25_brief_settings.py` 16개(파라미터 포함), `tests/ui/test_ac26_7_send_right_after_select.py` 5개, `tests/ui/test_ac26_8_seen_pruning.py` 1개, `tests/ui/test_ac24_push_screen.py`에 R-3 1개. 이 세션은 브라우저를 설치할 수 없어 화면 테스트는 CI `ui`로 판단 |
| CI | 1차(a3c62dd): build·test(3681 passed, 커버리지 99.56%)·pg·allure-report 성공, ui 2개 실패(495 passed) → 기존 화면 테스트 두 개 준비만 바꿈(아래). 2차(e3cfc11): build·test·pg 성공, ui 1개 실패(496 passed) — 흔들리는 테스트 `test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`(I-42, 1차에서는 통과). 잡 다시 돌리기 권한 없음(403)이라 이 줄 커밋의 CI로 다시 봄 |
| 마이그레이션 | 없음 |
| 크기 | `app/` +184 −16(10개 파일, spec 예상 약 181과 비슷, 400 미만). 커밋 경계: 브리핑 칸(+R-3) / 이용 안내 / KAN-55 후속 |
| 남은 일 | QA(`AC25-5` 화면, `AC26-7`, `AC26-8`), 리뷰 |
| QA | 2026-12-16 QA 끝, 결함 0. 화면 인수 테스트 35개 더함(CI `ui`, 도우미 `tests/ui/qa_kan54_11b_helpers.py`): `tests/ui/test_qa_ac25_11b_brief_screen.py` 20개(`AC25-5` 배치·기본값·07:30 저장과 다시 열기·화면에서 저장한 07:30에 `run_due()`로 보냄·끄기·다른 사용자·서버 값으로만 그림·저장 중 잠김·저장 실패 500/400·저장은 다시 읽지 않음·안내 덧붙임 `off`/`on`/`unavailable`/`unsupported`·8.10 (가)·(다)·키보드·8.8 이용 안내 두 줄·GET 실패), `test_qa_ac26_7_baseline_read.py` 10개(`AC26-7` 예전 같은 글자를 저장으로 보지 않음, 진짜 저장은 찾음, 기준 읽기 순서·추가 읽기 없음 둘·실패 500/404/401·경합 다른 대화/사용자 바꾸기), `test_qa_ac26_8_seen_pruning.py` 4개(`AC26-8` 실제 서버 긴 세션, 120초 경계와 지운 것 다시 셈, 숨김 뒤 센 다음 지움, 버린 응답은 정리에 안 씀), `test_qa_ac24_7_11b_start_user_switch.py` 1개(11a 리뷰 R-3). 모두 통과. Dev가 고친 기존 테스트 둘(`test_ac20_5` Tab 한도, QA `test_qa_ac21_6b2_reminder_section.py` 두 번째 가짜 응답)은 의미 유지로 판단(고칠 것 없음). 세션에 브라우저가 없어(다운로드 막힘) CI `ui`로 판정: 첫 실행(`c59467d`) 1 실패(QA 테스트 결함, 빈 입력에서 보내기 버튼 잠김) → 고친 뒤(`c9cf39a`) `ui` 532 passed, `test` 3681 passed. 알려진 흔들리는 `test_ac15_4`는 두 실행 모두 통과. 하네스 요청 0, spec 질문 0. 보고서 `docs/qa/KAN-54/qa-report-11b.md` |
| 리뷰 | 2026-12-16 리뷰 끝: **merge 가능**. 차단 0, 주요 0, 경미 2(R-1 고침, R-2 spec 정리), 제안 2(R-3·R-4 spec 기록). R-1: 8.10 (다) 건드림 깃발을 입력마다 따로(첫 GET 전에 시각만 바꿔 저장해도 서버 켜짐이 꺼짐으로 바뀌지 않음, QA 남은 위험 1) — 리뷰 커밋 `65164d9`(`view-notify.js` +14 −16, Dev 화면 테스트 기대 바꿈 1·더함 1). Dev 해석으로 spec을 고친 수 7. 크기 `app/` 200줄(예상 181의 1.10배), 리뷰 뒤 198줄. 로컬 3681 passed, 3 skipped, 973 deselected, 2 xfailed. 보고서 `docs/review/KAN-54/review-11b.md`. 리뷰 고침 `65164d9` CI: build·test(3681 passed)·pg·ui(533 passed)·allure-report success, 흔들리는 `test_ac15_4` 안 나옴 |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | 8.6 앱 밖 알림 안내: 이 사용자가 이 화면에서 **저장한 뒤**에만, 브리핑이 켜져 있고 앱 밖 알림 상태가 `off`일 때만 `#brief-state` 뒤에 한 칸 띄고 붙인다(`loading`·`unavailable`·`unsupported`·`on`이면 안 붙임). 앱 밖 알림을 켜면 바로 빠지고 끄면 다시 붙는다. 다시 열면(저장 전) 붙이지 않음 | 리드 ① | spec 8.6 "켠 상태로 저장하면", `loading`은 정하지 않음 |
| 2026-12-16 | 8.1 HTML 예시의 라벨 글자 자리: 받기 라벨 안 `<span id="brief-enabled-text">`, 시각 라벨 `id="brief-time-label"`을 두고 JS가 `NOTIFY_TEXTS`에서 넣음(11a R-1과 같은 방식). 접근 이름은 그대로 `아침 브리핑 받기`·`시각` | 리드 ① | spec 8.1·8.7 |
| 2026-12-16 | 저장 중에는 체크 상자·시각에 더해 `#brief-save`도 막음(두 번 저장 방지). 저장을 보낼 때 읽기 순번을 늘려 앞서 보낸 GET의 늦은 응답을 버림 | 리드 ① | spec 8.6, 8.10 (가) |
| 2026-12-16 | 첫 `GET v1/morning-brief` 전에는 입력이 기본값(꺼짐, 08:00)이고 막지 않으며 상태 글자는 비움. GET 실패는 `#brief-notice`에 `messageFor(code)`(401은 사용자 ID 대화 상자), 상태 글자 비움 | 리드 ① | spec 8.6에 없음 |
| 2026-12-16 | 11a 리뷰 R-3: `start()`가 처음에 세대를 잡고 알림 주소의 대화 id를 바로 꺼내 둔다. 첫 목록을 읽는 동안 사용자가 바뀌면 앞 `start()`는 아무것도 열지 않고, 새 사용자도 그 id를 열지 않는다(그 id는 앞 사용자의 것). 화면 테스트 `test_query_conversation_not_opened_for_user_changed_during_first_read` | 리드 ① | 리뷰 11a R-3, spec 8.5·8.10 (라) |
| 2026-12-16 | 11a 리뷰 R-4(워커 메시지로 연 대화가 404면 첫 대화로 가지 않음): spec 8.5가 메시지 경로의 404 뒤 동작을 정하지 않아 고치지 않음. 정하려면 spec 8.5에 한 줄 | 리드 ① (spec 결정) | 리뷰 11a R-4 |
| 2026-12-16 | KAN-55 6.1-4 "세대가 바뀌었으면 그만둔다"와 6.4 (가) "다른 대화를 고름 → 세대가 바뀌어 그만둠": 화면의 세대(`state.generation`)는 사용자 바꾸기에만 바뀌어, 기준 읽기 뒤 `state.selectedId !== conversationId`도 함께 보고 그만둔다(POST 없음, 입력 그대로). 화면 테스트 `test_baseline_read_dropped_when_other_conversation_chosen` | 리드 ① | KAN-55 spec 6.1·6.4 |
| 2026-12-16 | `AC26-7` 404 테스트: 실제 서버에는 대화를 지우는 길이 없어, 기준 읽기를 404로 바꾸고 다시 읽는 대화 목록에서 그 대화를 빼는 가로채기로 "그새 지워진 대화"를 만든다 | 리드 ① (QA 참고) | KAN-55 spec 6.1 테스트 표 |
| 2026-12-16 | 기존 화면 테스트 `tests/ui/test_ac20_design.py::test_ac20_5_keyboard_only`: "알림과 기록" 탭에서 다가오는 알림 "끄기"까지 Tab 한도 3 → 6. 알림 칸 앞에 브리핑 칸(받기·시각·저장, 8.1)이 생겨 Tab이 셋 늘었다. 준비만 바뀜. spec 15.1은 `test_ac20_*`를 "그대로"로 적어 빠뜨림 | 리드 ① (spec 15.1 표에 한 줄) | spec 8.1, 15.1 |
| 2026-12-16 | QA 화면 테스트 `tests/ui/test_qa_ac21_6b2_reminder_section.py::test_spec_3_3_reminder_texts_contrast_including_new_highlight`: 두 번째 가짜 응답(now 03:00:30)이 since(02:59:01) 앞의 "old"(02:50:00)를 다시 돌려줘, 본 알림 정리(KAN-55 6.2-3 "지운 항목이 다시 와도 새것으로 센다") 뒤 새 알림이 2개가 됐다. 서버(`fired_at > since`)처럼 두 번째 응답에서 "old"를 뺌. "old" 줄은 화면이 모아 둔 목록에 남아 대비 검사는 그대로. 준비만 바뀜(QA 파일) | 리드 ① (KAN-55 spec 11장 표에 한 줄, QA 참고) | KAN-55 spec 6.2 |
| 2026-12-16 | 흔들린 테스트 다시 나옴(I-42): `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`가 e3cfc11 CI에서 실패(기대 "승인 범위로 허용", 실제 첫 줄 "승인으로 허용"), a3c62dd에서는 통과. 이 PR은 활동 기록·승인 화면을 바꾸지 않음. review-7a가 "다시 나오면 후속 티켓 후보"로 적음 → 후속 티켓 후보 | 리드 ① (후속 티켓) | review-7a I-42 |
| 2026-12-16 | `static/`에 새 파일 없음. QA 정적 파일 허용 목록(KAN-54 spec 2장 읽기)은 그대로 | 기록 | 리드 지시 |
| 2026-12-16 | 이 세션은 화면 브라우저를 설치할 수 없어 화면 테스트를 CI `ui`로만 확인 | 리드 ① | 개발자 skill 3장 8, D-14 |
| 2026-12-16 | QA: 이 세션은 브라우저를 받지 못해 화면 인수 테스트를 CI `ui`로만 판정. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서"는 못 함(11a와 같은 까닭). 첫 CI에서 QA 테스트 1개 결함을 잡아 고침 | 리드 ① (CI에 `workflow_dispatch` 검토, 11a와 같음) | qa skill I-42, D-14 |
| 2026-12-16 | QA 남은 위험: 8.10 (다) `briefDirty`가 두 입력을 함께 봐서, 첫 GET 전에 시각만 바꾸면 체크 상자는 기본값(꺼짐)으로 남아 서버가 켜짐이어도 그대로 저장하면 꺼짐. spec대로이고 창은 첫 GET 동안뿐. 입력마다 따로 보려면 spec 8.10 (다)에 한 줄 | 리드 ① (spec 판단) | spec 8.10 (다), QA 보고서 11b 4장 |
| 2026-12-16 | 리뷰 R-1(동작 바뀜): 8.10 (다) `brief.dirty`를 `{enabled, time}`로. GET 응답은 사용자가 건드린 입력만 덮지 않고 건드리지 않은 입력은 서버 값으로 채움. spec 8.10 (다) 문구 고침 | 리드 ① (리뷰 고침) | QA 11b 남은 위험 1, review-11b R-1 |
| 2026-12-16 | 리뷰 R-2: Dev 해석(안내 조건, 라벨 id, 저장 잠김·늦은 GET 버림, 첫 GET 전 기본값·GET 실패, KAN-55 6.1-4·6.4 (가) 고른 대화 비교, `AC26-7` 404 가로채기)과 기존 테스트 둘(15.1 `test_ac20_5`, KAN-55 11.1 QA 알림 칸)을 spec에 적음. 동작 그대로 | 리드 ① (spec 정리) | review-11b R-2 |
| 2026-12-16 | 리뷰 R-3·R-4(기록만): spec 8.5에 11a R-3 고친 방식과 11a R-4 지금 동작(워커 메시지로 연 대화가 404면 안내·목록만, 첫 대화로 가지 않음), 8.6에 첫 GET 전 저장 실패 때 상태 글자 빈 채 | 리드 ① (spec 기록) | review-11b R-3·R-4 |
| 2026-12-16 | spec wiki 사본에 KAN-54 Review 정리 PR 11b R-1~R-3, KAN-55 Review 정리 KAN-54 PR 11b R-2 옮기기 | 리드 (merge 때) | review-11b 7장 |

# agent/dev-KAN-56-6 (KAN-56, PR 12a)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-16), 결론 merge 가능. G5 (중간 PR, D-4) |
| 담은 것 | spec 9.1 통화 승인 카드(`li.approval-row[data-kind="CALL"]`, 연습 통화 배지, `dl.call-card` 칸 7개, 버튼은 응답의 `choices`에서, 막힌 허용은 응답 알림을 `#approval-notice`에), 9.2 통화 창(새 `view-call.js`, `#call-panel`은 `#approval-area` 바로 아래), 9.4 상태별 표시, 9.5 다시 읽기(허용 → 창 열기와 `GET /v1/calls?limit=1`, 끝남 → 열린 대화 메시지, 사용자 바꿈 → 창 닫고 진행 중 통화 찾기), 9.6 경합 (가)~(라), 9.8 문구(`CALL_PURPOSES`, `CALL_END_REASONS`, `CALL_STATUSES`, `CALL_SPEAKERS`, `CALL_TEXTS`, `CALL_CARD_TEXTS`, 에러 문구 셋), 8장 2초 폴링(응답 뒤 다음 회차, 탭이 숨으면 멈춤, 끝나면 한 번 읽고 멈춤). 데이터베이스 바뀜 없음 |
| 10b 뒤 넘어온 것 | ① 정책서 8장 `CALL_NOT_FOUND`·`CALL_ALREADY_ENDED`·`CALL_CONTROL_FAILED` 화면 문구 칸의 괄호를 벗기고 변경 이력 한 줄, `tests/api/test_web_static.py::test_screen_texts_match_policy_table` 코드 집합에 셋을 더함 ② QA 정적 파일 허용 목록 도우미 `_later_spec_new_files`(`tests/acceptance/test_qa_kan48_6b2_static.py`, `tests/acceptance/test_qa_ac20_5b_design_tokens.py`)가 KAN-56 spec 2장 `inbound/web/static/` 줄의 `이름(새)`도 읽음(`view-call.js`, `view-call-records.js`). Dev 목록 `SPEC_STATIC_FILES`에 `view-call.js` |
| 커밋 | 카드 `5e194ab` → 통화 창 `6e097b4` → 폴링 `6596493` → 상태 파일 (spec 18장 커밋 단위) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3749 passed, 3 skipped(실제 API 키 없는 live 3개, 원래부터), 994 deselected, 커버리지 99.54%. 새 단위 테스트 `tests/unit/test_call_screen_texts.py`(6개: 용건·끝난 까닭 표를 서버 `notices`와, 카드 칸·상태 문구·말한 이·창 문구를 spec 9.1·9.2·9.4·9.8과 대조). 새 화면 테스트 `tests/ui/test_ac27_call_ui.py` 21개(CI `ui`만, 로컬은 브라우저를 설치할 수 없어 수집만 확인). 화면 픽스처 `live_server_calling`, 도우미 `tests/ui/call_helpers.py` |
| 크기 | `app/` 390줄 추가, 14줄 삭제 (spec 예상 약 380). 400 안 |
| 마이그레이션 | 없음 |
| 남은 일 | QA(`AC27-1`·`2`·`4`·`5` 화면), 리뷰. 통화 기록 화면·도구 이름·안내는 12b |
| QA | 2026-12-16 QA 끝(Dev `c726393` 기준). 화면 인수 테스트 47개 더함: 새 `tests/ui/test_qa_ac27_12a_call_screen.py`(39), `tests/ui/test_qa_ac27_12a_call_races.py`(8), 도우미 `tests/ui/qa_kan56_12a_helpers.py`. `AC27-1`(카드 칸·배지·버튼 둘·잠금), `AC27-2`(거부, 허용 → 창, 2초 폴링·응답 뒤·겹침 없음·탭 숨김 멈춤, 끝 → 요약·대화 다시 읽기·폴링 멈춤), `AC27-4`(시간 밖·진행 중 막힘 알림), `AC27-5`(끊기·내가 받기·409 한 번 폴링·503·404), 9.4 상태 표(진행 셋·끝난 까닭 아홉), 9.6 경합 (가)~(라) 모두 통과. Dev 해석(폴링은 순번, 버튼은 순위)이 spec 9.6을 채움을 확인, 마지막 폴링 응답의 순위 내림도 상태를 안 바꿈. Dev가 바꾼 QA 도우미 `_later_spec_new_files` 둘은 뜻 그대로(I-28). 코드 결함 0, 하네스 요청 0, QA spec 질문 2(막지 않음, 아래 "기록할 것"). 로컬 브라우저 설치 실패로 CI `ui`로 판정, 첫 CI에서 QA 테스트 결함 12개 고침. `uv run pytest -m "not ui and not perf and not pg"`: 3749 passed, 3 skipped(live). CI(QA 커밋 `9ccc5f4`): https://github.com/psk84/sdlc-prototype1/actions/runs/49778887322 `test`·`pg`·`ui`(601 passed)·`allure-report` success, `build` success. 보고서 `docs/qa/KAN-56/qa-report-12a.md` |
| 리뷰 | 2026-12-16 리뷰 끝. 결론 **merge 가능**(차단 0, 주요 0, 경미 2 고침, 제안 1 기록). Dev 해석 넷(9.6 순번은 폴링만·버튼은 순위만·폴링 실패 조용히, 9.5 버튼 409 한 번 폴링·그 밖 문구만, 9.2 창은 승인 영역 층·세 보기 공통, 9.1 위 줄 12b 전 "request_call · …")과 QA 질문 둘(9.5 결정 알림은 응답에서 붙임, 끊기 응답으로 끝나도 대화 다시 읽음)을 spec 9.1·9.2·9.5·9.6과 변경 이력에 기록(① 동작 바뀜 없음). R-1: 끊기 응답 끝의 대화 다시 읽기는 코드가 이미 함 → 화면 테스트 `test_hangup_response_end_reloads_open_conversation_summary` 더함. R-2: CLAUDE.md 12a 줄 두 마디(`ask_call`의 `conversation_id`, `decide_via_api` 위치). S-1(기록만): 끝난 뒤 요약 폴링 한 번이 실패하면 창 요약이 빔. 넘어온 일 넷 확인. 크기 `app/` 386·-11(1.02배). `uv run pytest -m "not ui and not perf and not pg" --cov`: 3749 passed, 3 skipped(live), 커버리지 99.54%. 보고서 `docs/review/KAN-56/review-12a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | 정책서 8장 통화 에러 세 행의 화면 문구 괄호를 벗기고 `test_screen_texts_match_policy_table` 코드 집합에 셋을 더함(10b 리뷰에서 넘어온 일) | ① | DS-7, spec 5.7·9.8 |
| 2026-12-16 | QA 정적 파일 허용 목록 도우미 둘이 KAN-56 spec 2장도 읽게 함. KAN-56 spec 2장은 KAN-54처럼 파일마다 "새:" 줄이 아니라 `inbound/web/static/` 한 줄에 `view-call.js(새)`·`view-call-records.js(새)`로 적혀 있어 그 꼴을 읽음. 기대 집합 테스트(`test_later_spec_new_files_are_read`)는 넷이 됨(10b 리뷰에서 넘어온 일) | ① | spec 2장, AC20-4 |
| 2026-12-16 | 통화 카드의 위 줄(`.approval-what`)은 기존 꼴 그대로 `{도구 이름} · {상대 이름}`이라 12b가 `TOOL_LABELS`에 `request_call: "전화 걸기"`를 더하기 전까지 "request_call · 정비소"로 보인다(9.9가 12b, D-10). 스위치 기본 꺼짐이라 배포 화면에는 나오지 않음 | ① (12b에서 풀림) | spec 9.1·9.9 |
| 2026-12-16 | 해석(9.6 가·나): 폴링 응답은 요청 순번(`poll.seq`)으로 마지막 것만 쓰고, 끊기·내가 받기 응답은 순번을 쓰지 않고 상태 순위로만 막는다(끊기 응답 뒤 바로 새 폴링을 보내므로 그 전 폴링 응답은 순번으로 버려짐). 폴링·진행 중 찾기 실패는 리마인더 폴링처럼 조용히 넘기고(ID 오류만 처리) 다음 회차에 다시 읽음. spec에 폴링 실패 문구가 없어서 | ② | spec 8장·9.6 |
| 2026-12-16 | 해석(9.5): "끊기"·"내가 받기"가 409 `CALL_ALREADY_ENDED`면 문구와 함께 한 번 폴링하고(9.6 다), 503·404 등 그 밖의 실패는 문구만 보이고 상태·폴링 회차는 그대로 둔다 | ② | spec 9.5·9.6 |
| 2026-12-16 | 통화 창의 위치: spec 9.2 "대화 화면, `#approval-area` 바로 아래"를 승인 영역과 같은 층(보기 탭 아래, 세 보기 공통)에 둠. 승인 영역이 보기와 상관없이 보이는 것과 맞춤 | ② | spec 9.2, KAN-48 spec 2.1 |
| 2026-12-16 | 12a 뒤 운영 메모: 통화 카드·창은 생겼지만 기록 화면과 안내는 12b. 계속 `CALLING_ENABLED=false` 권장 | 운영 메모 | spec 18장 |
| 2026-12-16 | QA spec 질문 1: 9.5 "통화 승인 → 대화 메시지(기존, 알림)"가 메시지 목록 GET인지 결정 응답의 알림을 붙이는지 정하지 않음. 화면은 알림을 보임(QA는 보이는 것만 확인). 9.5에 "결정 응답의 알림을 붙인다(기존)" 한 마디 제안 | ① | qa-report-12a 4장 |
| 2026-12-16 | QA spec 질문 2: 9.5는 "폴링 응답이 `ENDED`로 바뀜"에만 대화 다시 읽기를 적음. 끊기 응답으로 끝났을 때 열린 대화의 요약 알림을 다시 읽을지 정하지 않음(QA는 보지 않음). 필요하면 9.5 표에 한 줄 | ① | qa-report-12a 4장 |
| 2026-12-16 | 리뷰(PR 12a): Dev 해석 넷·QA 질문 둘을 spec 9.1·9.2·9.5·9.6·변경 이력에 기록. Dev 해석으로 spec 고친 수 4. 동작 바뀜 없음 | ① | review-12a 4장 |
| 2026-12-16 | 리뷰 R-1(화면 테스트 더함)·R-2(CLAUDE.md 12a 줄 두 마디), S-1 기록만(끝난 뒤 요약 폴링 실패 시 창 요약 빔, 12b에서 볼 수 있음) | 경미·제안 | review-12a 2장 |
| 2026-12-16 | 크기: `app/` 386 추가·11 삭제(예상 380의 1.02배). PR 본문 390·14와 조금 다름, 리뷰 숫자가 실제 | 기록 | D-9, I-41 |

# agent/dev-KAN-56-7 (KAN-56, PR 12b)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝(merge 가능), D-13 분석 에이전트 기다림. PR #72 (sprint 6 마지막 PR) |
| 담은 것 | spec 9.3 통화 기록 화면(새 `view-call-records.js`, "알림과 기록" 보기의 `#call-section`은 리마인더 다음·활동 기록 앞, `GET /v1/calls?limit=20`과 "더 보기" 커서, 줄은 연습 배지·`{상대} · {용건} · {상태 문구}`·KST 시각, 줄을 누르면 `GET /v1/calls/{id}`를 한 번 읽어 `#call-dialog`(9.1 칸, 받아쓰기, 요약, 지운 뒤 안내), Esc·닫기·보기 떠남·사용자 바꿈에 닫힘, 늦은 응답 버림), 9.9 공통 바뀜(서버·화면 `TOOL_LABELS`에 `request_call: "전화 걸기"`, 이용 안내 "AI가 하는 일" 끝에 전화 걸기 한 줄), 9.5 통화 끝 → 기록 보기면 목록 다시 읽기, 12a 리뷰 S-1(끝난 뒤 요약 읽기가 실패하거나 탭이 숨어 있으면 다음 회차·탭이 보일 때 다시 읽음). 공통 조각 셋(`placeBelowTopbar`, `callCard`, `callLineItem`)을 `dom.js`로 옮김. 데이터베이스 바뀜 없음, 서버는 `notices.py` 한 줄 |
| 커밋 | 기록 화면 `e9d8599` → 공통 화면 `7df0a38` → S-1 `873099e` → 브리핑 안내 화면 테스트 맞춤 → 상태 파일·CLAUDE.md 사용법 줄 |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3756 passed, 3 skipped(실제 API 키 없는 live 3개, 원래부터), 1060 deselected, 커버리지 99.52%. 새·바뀐 단위 테스트: `test_call_screen_texts.py`(9.3 문구), `test_web_format.py`(통화 시각 둘), `test_tool_labels.py`(7 → 8), `test_guide_numbers.py`(통화 숫자·안내 줄), `test_approval_service.py`(도구 이름에 통화 도구), `test_web_static.py`(정적 파일·화면 뼈대·`listCalls` 커서). 새 화면 테스트 `tests/ui/test_ac27_call_records_ui.py` 16개, `tests/ui/test_ac27_call_ui.py`에 S-1 2개(CI `ui`만, 로컬은 브라우저를 설치할 수 없어 수집만 확인) |
| 크기 | `app/` 339줄 추가, 59줄 삭제 (spec 예상 약 197, 1.72배). 400 안. 까닭은 "기록할 것" |
| 마이그레이션 | 없음 |
| 남은 일 | QA(`AC27-7` 화면, 9.9), 리뷰 |
| QA | 2026-12-16 QA 끝(Dev `1b9f9cb` 기준). 화면 인수 테스트 31개 더함: 새 `tests/ui/test_qa_ac27_12b_call_records.py`(23), `tests/ui/test_qa_ac27_12b_shared_and_window.py`(8), 도우미 `tests/ui/qa_kan56_12b_helpers.py`. `AC27-7` 화면(절 자리·제목·설명, 빈 목록, 줄 배지·문구·한국 시각, 진행 셋·끝남 아홉 문구, 다시 읽기·순서, 더 보기, 기록 창 다섯 칸(D-12 ①)·받아쓰기·요약, 번호는 창 번호 칸에만, 열람 기록 상세마다 1줄·목록 0, 닫기·Esc·보기 떠남·사용자 바꿈에 닫힘, 본인 것만, 상세 실패 문구·창 안 열림, 30일 지우기 뒤 줄은 남고 지운 안내, 29일은 그대로), 9.6 (가)(라), 9.5 통화 끝 → 기록 목록 다시 읽기, 9.9 "전화 걸기"(카드 위 줄·활동 기록)·안내 문단 순서, 12a 리뷰 S-1(실패·낡은 응답 뒤 다음 회차, 숨은 탭은 보일 때) 모두 통과. `dom.js` 옮김 뒤 12a 화면 회귀 없음(QA 12a 47개 등 CI `ui` 통과). Dev가 바꾼 기존 테스트 셋은 뜻 그대로. 코드 결함 0, 하네스 요청 0, spec 질문 0(메모 2: 30일 뒤 목록 줄은 spec대로 남음, 시각의 한 자리 시 꼴). 로컬 브라우저 설치 실패로 CI `ui`로 판정, 첫 CI에서 모두 통과. `uv run pytest -m "not ui and not perf and not pg"`: 3756 passed, 3 skipped(live). CI(QA 커밋 `202e24f`): https://github.com/psk84/sdlc-prototype1/actions/runs/49805054336 `test`·`pg`·`ui`(651 passed)·`allure-report` success, `build` success. 보고서 `docs/qa/KAN-56/qa-report-12b.md` |
| 리뷰 | 2026-12-16 리뷰 끝(QA `ea30885` 기준). 결론 **merge 가능**(차단 0, 주요 0, 경미 2 고침, 제안 1, 사람 결정 항목 없음). R-1: 사용자를 바꾸면 닫힌 기록 창 DOM에 남던 앞 사용자의 번호·받아쓰기·요약을 지움(`resetCallRecords`, 화면 테스트 1). R-2: `view-approvals.js` 빈 줄. S-1(제안): 기록 창은 열 때 한 번만 읽음(spec대로). spec 9.3·8장·9.4·16장·16.1·18장·2장 문서 맞춤(Dev 해석으로 spec 고친 수 6, D-12 ①·③). `dom.js` 옮김은 12a 동작 바뀜 없음, 번호는 기록 창 번호 칸에만, S-1 고침 맞고 끝없는 폴링 없음, CLAUDE.md 12b 줄은 7장 표에 있고 정확함. 크기 리뷰 뒤 `app/` 344·-60(1.75배, ③). `uv run pytest -m "not ui and not perf and not pg" --cov`: 3756 passed, 3 skipped, 1091 deselected, 99.54%. CI(리뷰 커밋 `cfa2bcf`): https://github.com/psk84/sdlc-prototype1/actions/runs/49815183295 `test`·`pg`·`ui`(652 passed)·`allure-report` success, `build` success. 보고서 `docs/review/KAN-56/review-12b.md`. merge는 D-6 + D-13 분석 에이전트 뒤 |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | spec 질문(막지 않음): 9.3은 기록 창이 "9.1과 같은 칸"을 보인다고 하지만 5.4 상세 응답(`CallDetailOut`)에는 첫 마디(`opening`)와 예상 요금(`estimated_cost_won`)이 없다. API를 바꾸지 않고 응답에 있는 다섯 칸(번호, 상대, 용건, 공유, 거는 사람)만 보임. 두 칸을 보이려면 5.4에 두 필드를 더하는 spec 바뀜이 필요 | 리드 ① (D-12. 처음에 "사람 결정 / ①"로 적었으나 리뷰·spec이 리드 결정으로 정리, 기록 표도 ①) | spec 5.4·9.1·9.3 |
| 2026-12-16 | spec 16.1에 없는 기존 테스트 둘을 고침: `tests/unit/test_approval_service.py::test_tool_labels_cover_registered_tools`(등록 도구에 통화 도구가 더해져 이름 집합을 할 일 도구 ∪ 통화 도구로), `tests/unit/test_guide_numbers.py::test_guide_has_brief_and_push_lines_from_spec`(브리핑 줄이 "AI가 하는 일"의 끝에서 둘째가 됨). 첫 CI `ui`에서 같은 까닭으로 `tests/ui/test_ac25_brief_settings.py::test_guide_tells_brief_rule_and_push_storage`도 끝에서 둘째 줄을 보게 고침. 16.1 12b 행에 셋을 더하기 제안 | ① | spec 9.9·16.1 |
| 2026-12-16 | 해석(9.3): 줄의 "상태 문구"는 9.4 상태 문구(끝남은 `CALL_TEXTS.ended(끝난 까닭)`)와 같음. 창은 기록 보기를 떠날 때와 사용자 바꿀 때 닫힘. 상세 GET 실패는 `#call-records-notice`에 문구를 보이고 창을 열지 않음. 줄을 누를 때마다 상세를 한 번 읽음(열람 기록 1줄) | ② | spec 9.3·9.6 |
| 2026-12-16 | 해석(코드 자리): 보기끼리 import하지 않는 규칙에 따라 승인 카드의 `callCard`, 통화 창의 받아쓰기 줄, 안내 창의 위치 맞춤을 `dom.js`로 옮겨 기록 창과 함께 씀. `callCard`는 값이 없는 칸(상세 응답의 첫 마디·예상 요금)을 건너뜀 | ② | spec 9.3, 기존 구조 |
| 2026-12-16 | 크기: `app/` 339 추가·59 삭제(예상 197의 1.72배, 1.5배 넘음). `view-call-records.js` 167줄(예상 약 130), 공통 조각 옮김 +64·-51, `app.js` 연결 24, S-1 약 15. 나눌 자리는 커밋(기록 화면 / 공통 화면 / S-1) | ③ | spec 16.1·18장 |
| 2026-12-16 | 12a 리뷰 S-1 고침: 끝난 통화의 요약 읽기를 한 번 성공할 때까지 다음 회차에 다시 하고, 탭이 숨어 있었으면 보일 때 읽음. 화면 테스트 둘 | 경미 (12a 제안) | review-12a S-1 |
| 2026-12-16 | 운영 메모: 12b로 통화 카드·창·기록·안내가 모두 생김. 연습 통화 어댑터만 있으므로 실제 통화 어댑터가 오기 전까지 `CALLING_ENABLED`는 계속 끔 권장 | 운영 메모 | spec 18장 |
| 2026-12-16 | 리뷰: D-12 ① 기록 창 다섯 칸, Dev 해석 다섯, QA 메모 둘, 목록 GET 실패 지금 동작을 spec 9.3에 기록. S-1을 8장·9.4·18장에, 기존 테스트 셋을 16.1에, 크기 예외를 18장에. 후속 후보: 5.4에 `opening`·`estimated_cost_won` 더하기 | ① | review-12b 4장 |
| 2026-12-16 | 리뷰 R-1(경미, 고침): 사용자 바꿈 때 닫힌 기록 창 내용 지움 + 화면 테스트. R-2(경미, 고침): 빈 줄. S-1(제안, 기록만): 기록 창은 열 때 한 번만 읽음 | 경미 / 제안 | review-12b 2장 |
| 2026-12-16 | 크기(리뷰 뒤): `app/` 344·-60, 예상 197의 1.75배 | ③ | D-9, I-41 |

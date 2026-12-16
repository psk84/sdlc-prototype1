# agent/dev-KAN-54-11a (KAN-54, PR 11a)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-16), PR #67. CI 모두 통과(`test`·`ui`·`pg`·`allure-report`·`build`), G3 조건 충족 |
| 담은 것 | spec 8.1(앱 밖 알림 칸)·8.2~8.5·8.7·8.9·8.10·8.12: 서비스 워커 `static/sw.js`, 알림 받기 칸 `static/view-notify.js`(켜기·끄기, 권한은 켜기 때만), `NOTIFY_TEXTS`, `api.js` 푸시 세 경로, `/?conversation=<id>`와 서비스 워커 메시지로 대화 열기 |
| AC | `AC24-1`(화면), `AC24-4`(화면), `AC24-5`(화면), `AC24-7` |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov`: 3219 passed, 3 skipped, 741 deselected, 2 xfailed, 커버리지 99%. 화면 `tests/ui/test_ac24_push_screen.py` 31개(이 세션은 브라우저 설치가 막혀 CI `ui`로 확인). CI `ui`: 438 passed(첫 실행은 1 실패: 테스트의 `page.unroute`가 붙잡은 요청을 놓음 → 테스트만 고침 `c85e475`) |
| 마이그레이션 | 없음 |
| 크기 | `app/` +378 −0(8개 파일, spec 예상 약 285의 1.33배, 400 미만). 커밋 경계: `sw.js` 63 / 칸과 켜기·끄기 290 / 대화 열기 25 |
| 남은 일 | QA(`AC24-1`·`AC24-4`·`AC24-5`·`AC24-7` 화면), 리뷰. 사람: VAPID 키를 배포 비밀값으로 등록(이 PR merge 전), HTTPS·443·휴대폰 확인(SQ-3~5) |
| QA | 2026-12-16 QA 끝, 결함 0. 인수 테스트 41개 더함: 화면 `tests/ui/test_qa_ac24_11a_push_screen.py` 36개(CI `ui`, 도우미 `tests/ui/qa_kan54_11a_helpers.py`), 로컬 `tests/acceptance/test_qa_ac24_11a_static.py` 5개. `AC24-1`(누르기 전 묻지 않음, 켜기 등록·`on`, 거부·닫음·막힘, 잠김, 서버 키 바뀜, 실패 갈래, 다시 열기, 경합 (가)·(라)), `AC24-4`(끄기 DELETE·구독 풀기·푸시 안 감, 404 성공, 500 `on`, 다른 사용자, 주소 옮김), `AC24-5`(`unavailable` 우선, 켜는 중 409, `unsupported`, `loading`), `AC24-7`(워커 안에서 `push`·`notificationclick` 이벤트를 보내 실제 리스너로: 알림 인자, 열린 화면에서 그 대화, 창 없으면 `openWindow(<서버>/?conversation=<id>)`, 첫 쪽 밖 대화, W-22) 모두 통과. Dev의 `aiboOpenConversation` 직접 호출만으로는 리스너 연결을 못 봐 QA가 이벤트로 보강했다(실제 OS 알림 누름은 사람 확인). Dev가 고친 QA 정적 테스트 둘은 의미 유지로 판단(고칠 것 없음, 새 파일 있음 검사는 QA 로컬 테스트가 채움). 세션에 브라우저가 없어(다운로드 막힘) CI `ui`로 판정: 첫 실행 1 실패(QA 테스트 결함, ID 바꾸기 뒤 보기) → 고친 뒤 `ui` 474 passed. `not ui and not perf and not pg`: 3224 passed, 3 skipped, 777 deselected, 2 xfailed. 하네스 요청 0, spec 질문 0. 보고서 `docs/qa/KAN-54/qa-report-11a.md` |
| 리뷰 | 2026-12-16 리뷰 끝: **merge 가능**. 차단 0, 주요 0, 경미 3(R-1·R-2 spec 문구를 코드에 맞춤, R-3 `app.js` `start()` 시작 중 사용자 전환 + `?conversation=` 좁은 경합은 11b에서 고침), 제안 1(R-4). Dev 해석으로 spec을 고친 수 5. 보안(같은 출처 주소만·id 인코딩, 페이로드 형 검사, 키 없음, 권한은 켜기 때만, 콘솔 로그 없음) 모두 지킴. main `5de16cc`(8a) 합침(`87e2004`, 충돌 없음), `not ui and not perf and not pg` 3420 passed, 3 skipped, 820 deselected, 2 xfailed. 크기 `app/` 378(1.33배). 보고서 `docs/review/KAN-54/review-11a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | 사람 할 일 ④: VAPID 키(`scripts/make_vapid_keys.py`)와 `WEB_PUSH_SUBJECT`를 배포 비밀값으로 등록. **이 PR merge 전**. 화면은 공개 키를 `GET /v1/push`로만 받는다(코드에 키 없음) | 사람 할 일 | CLAUDE.md 3장 ④, spec 17장 |
| 2026-12-16 | QA 인수 테스트 `test_qa_kan48_6b2_static.py`·`test_qa_ac20_5b_design_tokens.py`가 KAN-48 spec 2.1 표 밖 파일을 막아 `sw.js`·`view-notify.js`로 깨짐(spec 15.1에 빠짐). KAN-54 spec 2장의 `static/… 새:` 줄을 읽어 허용하도록 고침. KAN-48 표 파일이 모두 있어야 하는 검사는 그대로 | 리드 ① | spec 15.1(I-28) |
| 2026-12-16 | 제목 `알림 받기`·`앱 밖 알림`은 HTML에 쓰지 않고 `NOTIFY_TEXTS`에서 JS가 넣음(8.1 HTML 예시와 8.7 사이) | 리드 ① | spec 8.1·8.7 |
| 2026-12-16 | 첫 `GET v1/push` 실패 때 상태는 `loading`(버튼 숨김) 그대로, `#push-notice`에 `messageFor(code)` | 리드 ① | spec 8.2에 없음 |
| 2026-12-16 | `aiboNotification`: `title`·`body`·`tag`·`conversation_id` 중 하나라도 문자열이 아니면 기본 알림 | 리드 ① | spec 8.4 "칸이 없으면" |
| 2026-12-16 | 화면이 `navigator.serviceWorker.startMessages()`를 부름(범위 밖 화면도 워커 메시지를 받게) | 리드 ① | spec 8.5 |
| 2026-12-16 | 등록에 이미 `active` 워커가 있으면 그대로 씀(새 워커 대기 안 함) | 리드 ① | spec 8.3-4 |
| 2026-12-16 | `AC24-7` 합성 `notificationclick`은 하지 않음(스크립트 이벤트는 `isTrusted` 거짓이라 `waitUntil` 예외, 알림 표시는 실제 권한 필요). 같은 처리 함수 `aiboOpenConversation(id)`를 워커 안에서 직접 불러 확인 | 리드 ① (QA 참고) | spec 15장 `AC24-7` |
| 2026-12-16 | 이 세션은 `playwright install chromium` 다운로드가 막혀 화면 테스트를 CI `ui`로만 확인 | 리드 ① | 개발자 skill 3장 8, D-14 |
| 2026-12-16 | 사용법 갱신: `CLAUDE.md` 7장 가짜 어댑터 표에 "앱 밖 알림 화면 (KAN-54 11a)" 줄. 3장은 고치지 않음 | 리드 ① | I-38·I-39 |
| 2026-12-16 | QA: 이 세션은 브라우저를 받지 못해 화면 인수 테스트를 CI `ui`로만 판정. skill I-42의 "push 전 바뀐 화면 테스트 파일만 CI에서"는 못 함(CI가 `pull_request`·main push로만 돌고 수동 실행·경로 필터 없음, 임시 브랜치는 PR이 하나 더 필요). 첫 CI에서 QA 테스트 1개 결함을 잡아 고침 | 리드 ① (CI에 `workflow_dispatch` 검토) | qa skill I-42, D-14 |
| 2026-12-16 | QA: `test_qa_kan48_6b2_static.py`·`test_qa_ac20_5b_design_tokens.py`의 정적 파일 허용 목록은 KAN-54 spec 2장만 읽는다. KAN-56 PR 12 등이 `static/`에 새 파일을 더하면 같은 함수에 그 spec을 더해야 함 | 리드 ① | QA 보고서 11a 5장 |
| 2026-12-16 | QA 제안(막지 않음): 하네스 가짜 구독이 다시 열기 뒤 사라져 QA 도우미가 `localStorage`로 되살림(`restore_fake_subscription`). 하네스에 넣을지 | 리드 ① | QA 보고서 11a 4장 |
| 2026-12-16 | 리뷰: spec Review 정리 R-1(8.1 글자는 JS가, 8.2 첫 GET 실패, 8.3-4 활성 워커, 8.4 칸 뜻, 8.5 `startMessages()`)·R-2(15장 `AC24-7` 합성 이벤트 방법, 15.1 QA 정적 테스트 두 행). 동작 변경 없음. wiki 사본도 고칠 것 | 리드 ① | 리뷰 11a R-1·R-2 |
| 2026-12-16 | 리뷰 R-3(경미, 후속 11b): `app.js` `start()`가 `Promise.all` 뒤 세대를 보지 않아, `/?conversation=` 첫 읽기 중 사용자를 바꾸면 앞 `start()`가 새 사용자로 그 대화를 열어 안내가 뜨고 첫 대화가 안 열릴 수 있음(남의 데이터 노출 없음). 11b에서 세대 비교 한 줄과 화면 테스트 | 리드 ① (11b Dev 참고) | 리뷰 11a R-3 |
| 2026-12-16 | 리뷰 R-4(제안, 기록만): 워커 메시지로 연 대화가 404면 첫 대화로 가지 않음(spec 8.5가 정하지 않음) | 기록 | 리뷰 11a R-4 |
| 2026-12-16 | 사람 할 일 ④(재확인): VAPID 배포 키·`WEB_PUSH_SUBJECT` 등록은 코드를 막지 않음(키가 없으면 화면은 `unavailable` 안내로 안전하게 꺼짐). 운영에서 쓰려면 이 PR merge 전 등록 | 사람 할 일 | 리뷰 11a 7장 |
| 2026-12-16 | 리뷰: main `5de16cc`(8a #65)를 합침(`87e2004`, 충돌 없음, 리뷰 spec 고침이 8a의 spec 끝과 겹치지 않게) | 리드 ① | 리뷰 11a |

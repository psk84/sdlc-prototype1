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

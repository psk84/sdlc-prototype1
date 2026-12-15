# agent/dev-KAN-56-2 (KAN-56, PR 9b)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-15), PR 열림. CI 확인 뒤 G3 |
| 담은 것 | spec 10.1 `calls` 테이블·마이그레이션 `0008_calls`(main의 다음 빈 번호, `down_revision = 0007_todo_reminder`), 10.3 `CallRepository`(`add`, `get`, `get_by_approval`, `active`, `count_placed`), 4장 `request_call` 도구·규칙 0·규칙 4 제외·미리 보기·초안(30분, `tool_input = {"call_id"}`)·적용 때 통화 행 저장, 4.6 프롬프트 고정 문장, 16.1 9b 행 |
| 테스트 | `uv run pytest -q`: 2341 passed, 522 deselected (main 2282 → +59). 커버리지 99%(`call_service.py`·`call_tools.py`·`registry.py`·`policy.py` 100%). `-m pg`(로컬 PostgreSQL 16): 111 passed. 화면 바뀜 없음(CI `ui`로 확인, 세션에 브라우저 설치 실패) |
| 크기 | `app/` 496줄 추가, 13줄 삭제 (spec 예상 약 370, 1.34배, 400 넘음). 커밋 경계: 저장소·마이그레이션 263 / 게이트·레지스트리 85 / 도구·미리 보기 131 / 대화 저장·프롬프트 17 |
| 남은 일 | 9c(승인 분기·걸기). 9c 전에는 통화 승인을 허용해도 걸지 않고 결과 코드 `CALLING_DISABLED`(스위치 기본 꺼짐이라 배포 영향 없음) |
| QA | 2026-12-15 QA 끝(Dev `63a30d7` 기준, `origin/main` `f4d28bb` merge). 인수 테스트 `tests/acceptance/test_ac27_call_request.py` 97개(로컬 83 + `pg` 14, 로컬 PostgreSQL 16 통과). 9b 범위 `AC27-1`(요청)·`AC27-3`·`AC27-4`(요청)·`AC27-8`(요청)·`AC27-9` 모두 통과. 코드 결함 0, 하네스 요청 0, spec 질문 1(SQ-9b-1, 막지 않음 제안). `uv run pytest -q`: 2432 passed, 536 deselected. `-m pg`: 125 passed. CI(QA 커밋 `2b90f35`): `test`·`pg`·`ui`·`allure-report`·`build` success. 보고서 `docs/qa/KAN-56/qa-report-9b.md` |
| 리뷰 | 2026-12-15 리뷰 끝: **merge 가능**(차단 0, 주요 0, 경미 1 R-1 문서 고침). `origin/main` `062790e`(KAN-55 PR 2) 충돌 없이 merge. spec 정리 `caddc85`(SQ-9b-1 18장 "9c~12a", 16.1 `test_messages.py` 행). `uv run pytest -q`: 2452 passed, 554 deselected. `-m pg`: 143 passed. Dev 해석으로 spec을 고친 수 0. 보고서 `docs/review/KAN-56/review-9b.md`. 리뷰 커밋 `8230ab8` CI: https://github.com/psk84/sdlc-prototype1/actions/runs/49585556111 (`test`·`pg`·`ui`·`allure-report` success), `image-build` success |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | 마이그레이션 번호 `0008_calls`(브랜치를 자른 main `578f307`의 다음 빈 번호). KAN-55 PR 3·KAN-54 7a가 먼저 merge되면 번호가 겹쳐 `test_migrations.py` `HEAD` 줄에서 충돌. 나중 PR이 다음 번호로 다시 정함 | ① | spec 10.2, G2 검토 G-14 |
| 2026-12-15 | `app/` 496줄로 400줄 넘음(예상 370의 1.34배). spec 18장 나눌 곳(`system_prompt`·`call_tools`를 9c로, 약 100줄)은 쓰지 않음: 그러면 9b의 AC(`AC27-1`·`3`·`4`·`8`·`9` 요청 때)를 9b에서 시험할 수 없음. 리드가 받아들이지 않으면 위 커밋 경계 셋째·넷째를 9c로 옮김 | ③ | D-9, spec 18장 I-41 |
| 2026-12-15 | `calls.approval_id` UNIQUE를 이름 있는 유일 색인 `ux_calls_approval`로 둠(기존 `ux_approvals_activity`와 같은 꼴, 마이그레이션·ORM 비교가 SQLite·PostgreSQL 모두 깔끔) | ① | spec 10.1 "UNIQUE" |
| 2026-12-15 | `CallRepository`는 9b가 쓰는 5개 메서드만. `claim`·`block`·`deny`·`set_placed`·`end` 등은 쓰는 PR(9c·10a·10b)에서 더함 | ① | spec 10.3 "예시", 18장 9b 포트 15줄 |
| 2026-12-15 | `request_call`의 실행기(`run`)는 9c 전까지 `CALLING_DISABLED`를 결과로 냄(승인 API가 기존 실행 경로로 부르면 걸지 않게). 9c가 승인 분기(6.1)로 바꾸면 이 경로는 쓰이지 않음 | ① (보수적 해석) | spec 18장 "9b~12a 사이" |
| 2026-12-15 | spec 16.1에 없던 기존 테스트 기대 바뀜 1건: `tests/api/test_messages.py::test_llm_receives_tools_and_timeout`의 도구 이름 집합에 `request_call`. `tests/acceptance/test_ac18_real_model.py` 159행(7 → 8)은 spec 16.1대로 9b에서 고침(이 테스트는 `live`가 아닌 것도 같은 기대를 씀) | ① (I-28 빠짐) | spec 16.1 |
| 2026-12-15 | 9a 리뷰 S-1: `CallRejectedError`(InvalidRequestError, 400)를 레지스트리 `_run`이 미리 보기·실행 모두에서 도구 결과 `{"error": 코드, "message"}`로 바꿈. 단위·API 테스트로 확인 | ① | review-9a S-1 |
| 2026-12-15 | 9a H-1(`caller_name` 금지 낱말 미검사)은 그대로 둠 | 사람 결정(막지 않음) | 리드 지시 |
| 2026-12-15 | QA SQ-9b-1: spec 18장 "9b~12a 사이 '이 대화 동안 허용'은 400"과 5.2 표 "(PR 9c)"가 다름. 9b는 통화 승인에 `CONVERSATION`·`ONCE` 모두 200·`CALLING_DISABLED`·통화 `REQUESTED`(걸지 않음, 대화 범위 허용은 다음 요청에 안 쓰임). 18장 문장을 "9c~12a 사이"로 맞추기 제안(막지 않음) | ① | `docs/qa/KAN-56/qa-report-9b.md` 4장 |
| 2026-12-15 | 리뷰 R-1: spec 16.1에 `tests/api/test_messages.py` 행(9b 기대 바뀜)을 더함 | ① (I-28) | `docs/review/KAN-56/review-9b.md` 2장, `caddc85` |
| 2026-12-15 | SQ-9b-1 결정: spec 18장 "9b~12a" → "9c~12a", 9b 동작 한 문장(두 허용 모두 200·걸지 않음). wiki 사본은 merge 뒤 리드가 고침 | ① (리드 결정) | `caddc85`, 리뷰 4장 |

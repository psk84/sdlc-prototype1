# agent/dev-KAN-54-7a (KAN-54, PR 7a)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-15), 결론 merge 가능. G5 대기(중간 PR, D-4) |
| 담은 것 | spec 3.1·3.2(`PushSubscription`, `push_rules`), 4.1~4.3·4.5(`GET /v1/push`, `POST`·`DELETE /v1/push/subscriptions`, 새 에러 코드 둘), 7.1(있음 여부·공개 키)·7.2(있음 여부)·7.3(`DisabledPush`), 9.1~9.3 푸시(테이블·마이그레이션 `0010_push_subscriptions`·저장소), `cryptography` 추가, 정책서 8장 두 줄, `JIRA_KEYS`·`PATH_JIRA_KEYS`, 15.1 해당 줄 |
| AC | `AC24-1`(API), `AC24-4`(API), `AC24-5`(API: GET·POST), `AC24-6` |
| 테스트 | `uv run pytest --cov`: 2643 passed, 605 deselected (main 2536 → +107), 커버리지 99%(새 파일 모두 100%). `-m pg`(로컬 PostgreSQL 16, `TEST_PG_URL`): 194 passed. 화면은 바뀌지 않음(`tests/ui/conftest.py`가 `FakePush()`를 넘김). 세션에서 Playwright 브라우저 설치 실패 → CI `ui`로 확인 |
| 마이그레이션 | `0010_push_subscriptions`(down_revision `0009_todo_user_reminder_index`). 사슬 0007 → 0008 → 0009 → 0010 |
| 크기 | `app/` +569 −6(15개 파일, spec 예상 약 398의 1.44배, 400 넘음). 커밋 경계: 모델·규칙 131 / 저장소·마이그레이션 196 / 서비스·어댑터 131 / API·조립 117 |
| 남은 일 | 7b(보내기, 실제 어댑터, 키 설정·`build_push`, `.env.example`, 키 스크립트). 7b 전에는 운영에서 `GET /v1/push`가 `available: false`(꺼진 푸시) |
| QA | 2026-12-15 QA 끝, **G4 못 채움(코드 결함 D-1)**. Dev `a010e7a`에 `origin/main` `facd109`(KAN-56 9c)를 merge(`8927e46`, 충돌 셋 `routers.py`·`repositories.py`·`container.py`는 양쪽 살림). 인수 테스트 115개 더함: `tests/acceptance/test_ac24_push.py`(로컬 101), 새 `tests/acceptance/test_qa_ac24_push_storage.py`(로컬 7 + `pg` 7, 마이그레이션·유일 인덱스·동시 등록). `AC24-4`(API)·`AC24-5`(API)·`AC24-6` 통과, `AC24-1`(API) 실패: D-1(중간) 주소 `urlsplit`의 `ValueError`(짝 없는 대괄호, NFKC로 `#`·`@`가 되는 전각 글자) 4꼴이 400 대신 500 `INTERNAL_ERROR`(저장 없음, 로그에 값 없음). 하네스 요청 0, spec 질문 0. `not ui and not perf and not pg`: 2885 passed, 4 failed(D-1), 3 skipped, 663 deselected. `-m pg -rs`(로컬 PostgreSQL 16): 255 passed, 건너뜀 0. 보고서 `docs/qa/KAN-54/qa-report-7a.md` |
| D-1 고침 | 2026-12-15 Dev: `push_rules._check_endpoint`에서 `urlsplit`·`port`·`hostname`을 한 `try`로 감싸 `ValueError`는 모두 400 `INVALID_REQUEST`(메시지 `endpoint를 확인해 주세요.`, 값 없음). 그 앞에 NFKC로 바뀌는 주소(전각 `＃`·`＠`·글자·숫자·마침표, 위 첨자 등)도 같은 400. 단위 테스트 10꼴 더함(`test_order_2_parse_errors_and_nfkc_changes_are_400_not_500`, 고치기 전 9개 실패 확인). QA 테스트는 손대지 않음. `not ui and not perf and not pg`: 2899 passed, 3 skipped, 663 deselected. G4 다시 확인 필요 |
| 리뷰 | 2026-12-15 Review: G4 재확인(리드 ②) — QA 테스트 `cf9e03c`에서 108 passed·`pg` 7 passed, D-1 닫힘. **merge 가능**(차단 0, 주요 0, 경미 1 R-1 고침, 제안 2 기록만, Dev 해석으로 spec 고친 수 0). R-1: `trim`이 시각이 같거나 앞선 새 등록을 uuid 순서로 지울 수 있던 것을 `trim(..., protect=new.id)`로 막고 테스트 2개. `CLAUDE.md` 가짜 어댑터 표 푸시 줄(spec 15.2, 리드 지시로 지금). 크기 `app/` 573줄(예상 398의 1.44배, 리드 ③). `not ui and not perf and not pg`: 2901 passed, 3 skipped, 664 deselected. `-m pg`: 256 passed. 보고서 `docs/review/KAN-54/review-7a.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-15 | 마이그레이션 번호 `0010_push_subscriptions`(down_revision `0009_todo_user_reminder_index`). spec 9.2는 0009를 예상했으나 KAN-55 PR 3이 0009를 씀. 리드가 정한 스프린트 번호(7a=0010, 8a=0011, 10a=0012, 10b=0013) | 리드 ① | 리드 지시, spec 9.2·SQ-1 |
| 2026-12-15 | `app/` 575줄로 400줄 넘음(예상 398의 1.44배). spec 17장 나눌 곳(7a-1 저장소·서비스 / 7a-2 API)을 쓰면 7a-1이 약 458줄로 그것도 400을 넘어 나누지 않음. 줄의 상당 부분은 포트·저장소 설명 주석. 받아들이지 않으면 위 커밋 경계 넷째(API·조립 117)를 7a-2로 | 리드 ③ | D-9, spec 17장 I-41 |
| 2026-12-15 | spec 15.1에 없던 기존 테스트 기대 바뀜 1건: `tests/acceptance/test_qa_ac26_6_reminder_overview_query.py`의 `HEAD` 상수 0009 → 0010(spec보다 늦게 생긴 KAN-55 QA 테스트). 색인 검사는 그대로 | 리드 ① (I-28 빠짐) | spec 15.1 |
| 2026-12-15 | `test_migrations.py::test_db_made_by_create_all_is_stamped_then_upgraded`는 고치지 않음(이 테스트의 `create_all`은 예전 세 테이블만 만들어 새 테이블과 무관). spec 15.1 "준비만 바뀜"과 다름 | 리드 ① | spec 15.1 |
| 2026-12-15 | 보수적 해석: `endpoint` 안쪽의 공백·제어 문자도 순서 2에서 400(spec은 "앞뒤 공백"만). `urlsplit`이 탭·줄바꿈을 말없이 지워 검사한 주소와 저장·전송할 주소가 달라지기 때문. 빈 조각(`#`만)과 호스트 없음도 순서 2 | 리드 ① (보수적 해석) | spec 3.2 |
| 2026-12-15 | 키는 끝 `=`를 뗀 base64url로 저장(spec 3.1 "여백 없음"). 입력의 `=`는 받는다 | 리드 ① | spec 3.1·3.2 |
| 2026-12-15 | 같은 주소 유일 위반은 커밋이 아니라 `add`의 flush에서 잡아 포트 예외 `PushEndpointTakenError`로 올리고 서비스가 처음부터 한 번 다시 함. 두 번째는 그대로 올라가 500 `INTERNAL_ERROR` | 리드 ① | spec 9.3 |
| 2026-12-15 | 저장소는 7a가 쓰는 메서드만(`delete_ids`는 7b). `FakePush`도 있음 여부·공개 키만(보낸 기록·잠금은 7b) | 리드 ① | spec 7.2·9.3 "예시" |
| 2026-12-15 | 조립: `create_app`·`build_container`의 `push`(안 넘기면 `DisabledPush`), 컨테이너 칸 `container.push`(포트)·`container.push_subscriptions`(`PushService`). `build_push(settings)`와 `WEB_PUSH_*` 설정은 7b | 리드 ① | spec 7.2·7.3·17장 |
| 2026-12-15 | 두 새 에러의 API 메시지는 spec에 없어 정함: `이 서버는 앱 밖 알림을 보낼 수 없어요.`(409), `알림 등록을 찾을 수 없어요.`(404). 화면 문구 칸은 spec 4.5대로 `(`로 시작 | 리드 ① | spec 4.5 |
| 2026-12-15 | `CLAUDE.md` 가짜 어댑터 표의 푸시 줄(spec 15.2)은 spec대로 리드가 merge 때 넣음 | 리드 ① | spec 15.2, I-39 |
| 2026-12-15 | QA가 `origin/main` `facd109`(KAN-56 9c)를 merge하며 충돌 셋을 양쪽 모두 살려 풂(승인 결정 경로는 main의 통화 칸 붙이기, 그 뒤 푸시 경로 셋. import `PushEndpointTakenError`·`ActiveCallConflictError`, 컨테이너 칸 `push`·`push_subscriptions`·`telephony`). 앱 동작 바뀜 없음, 전체 테스트 통과(D-1 제외) | 리드 ① | QA 지시 |
| 2026-12-15 | D-1 고침에 보수적 해석 하나: NFKC 정규화로 바뀌는 `endpoint`는 순서 2에서 400(spec 3.2에 없음). 브라우저가 주는 푸시 주소는 ASCII라 정상 등록에 영향 없음. NFKC로 안 바뀌는 비ASCII 호스트(`。`, 그리스 `ο`)는 지금처럼 순서 3에서 `지원하지 않는 푸시 서비스예요.` | 리드 ① (보수적 해석) | QA D-1, spec 3.2 |
| 2026-12-15 | R-1 고침에 포트 시그니처 바뀜: `PushSubscriptionRepository.trim(user_id, keep, protect=None)`(spec 9.3 시그니처는 예시, I-34로 spec 안 고침) | 리드 ① | spec 9.3, `AC24-6`, I-31 |
| 2026-12-15 | 흔들린 테스트(I-42): `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix` QA `6b51bfb` CI 1회 실패, `cf9e03c`에서 통과. 이 PR과 무관, 고치지 않음 | 리드 ① | 리뷰 6장 |
| 2026-12-15 | `CLAUDE.md` 가짜 어댑터 표 푸시 줄을 merge 전 리뷰 커밋에서 넣음(spec 15.2는 merge 때). 앞 줄 "리드가 merge 때 넣음"을 대신함 | 리드 ① | 리드 지시, spec 15.2 |

# agent/dev-KAN-54-7b (KAN-54, PR 7b)

| 항목 | 값 |
| --- | --- |
| 단계 | 리뷰 끝 (2026-12-16), 결론 merge 가능. G5 대기(중간 PR, D-4) |
| 담은 것 | spec 5장(`PushNotifier`, 커밋 뒤 보내기, 만료 지우기, 30초 예산, 리마인더 연결), 7.1~7.2 보내기(`PushOutcome`·`PushTarget`·`PushMessage`·`PushPort.send`, `FakePush` 기록·`gone`·`failing`·`payloads`, `DisabledPush.send`), 7.4 `WebPushSender`·`build_push`, 7.6 `scripts/make_vapid_keys.py`, 11장 `WEB_PUSH_*` 설정, `.env.example` 이름만, 저장소 `delete_ids`. 7a 리뷰 R-2(호스트 글자 LDH) |
| AC | `AC24-2`, `AC24-3`, `AC24-4`(끈 뒤 보내지 않음), `AC24-5`(키 없음은 메시지만) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov`: 3040 passed, 3 skipped, 665 deselected, 2 xfailed (main `e89046c` 2960 passed → +80), 커버리지 99%(`push_notifier` 100%, `webpush` 97%, `fake`·`disabled` 100%). `-m pg`(로컬 PostgreSQL 16, `TEST_PG_URL`): 257 passed. 화면은 바뀌지 않음(브라우저 없는 세션, CI `ui`로 확인) |
| 마이그레이션 | 없음 |
| 크기 | `app/` +487 −20 = 507줄(11개 파일, spec 예상 약 332의 1.53배, 400 넘음). 커밋 경계: R-2 4 / 7b-1 보내기(가짜) 271 / 7b-2 실제 어댑터·설정·조립 232 |
| 남은 일 | QA(`AC24-2`·`AC24-3`·`AC24-4`·`AC24-5` 인수 테스트), 리뷰. 사람: VAPID 키를 만들어 배포 비밀값으로 등록(화면 PR 11a merge 전), 배포 HTTPS·443 나가는 길 확인(SQ-4·SQ-5) |
| QA | 2026-12-16 QA 끝, 결함 0. PR이 main과 `CLAUDE.md`에서 충돌해 CI가 돌지 않아 `origin/main` `1a1a03b`(KAN-56 PR 10a)를 merge(`ac2110c`, 가짜 어댑터 표의 10a 줄과 이 PR의 푸시 줄을 둘 다 살림). 인수 테스트 69개 더함: `tests/acceptance/test_ac24_push.py` 7b 장(로컬 22), 새 `tests/acceptance/test_qa_ac24_push_sending.py`(로컬 45 + `pg` 2: 실제 어댑터를 기록용 `transport`로 끝까지 보내 브라우저 키로 풀어 봄, 응답 대응 13꼴, 리다이렉트 안 따름, 30초 예산, 키 설정·시작 로그, 키 스크립트, 트랜잭션 쥐지 않음, 동시 확인). `AC24-2`·`AC24-3`·`AC24-4`(보내지 않음)·`AC24-5`(메시지만)와 7a가 넘긴 `AC24-6`(밀린 주소) 모두 통과. 12장 로그 줄 꼴과 값 없음 확인. 푸시 서비스로 요청 0, 키는 실행 때 만듦. 하네스 요청 0, spec 질문 0. `not ui and not perf and not pg`: 3211 passed, 3 skipped, 710 deselected, 2 xfailed. `-m pg -rs`(로컬 PostgreSQL 16): 302 passed, 건너뜀 0. 보고서 `docs/qa/KAN-54/qa-report-7b.md` |
| 리뷰 | 2026-12-16 Review: **merge 가능**(차단 0, 주요 0, 경미 1 R-4 고침, 제안 3 R-1~R-3 기록만, Dev 해석으로 spec 고친 수 0). 7a R-2 반영 확인. 보안: 등록 때 허용 목록·LDH, 리다이렉트 안 따름(127.0.0.1 301~308), 시간 제한, RFC 8291 부록 A 바이트 일치, VAPID `aud`·`exp` 12시간·`sub`, 로그에 값 없음, 보내는 동안 트랜잭션 없음, 커밋된 키는 RFC 공개 벡터뿐. Dev 해석 7줄 모두 받아들임(리드 ①). R-4: `test_webpush.py` 겹친 매개 변수 한 줄 지움. 크기 `app/` 507줄(예상 332의 1.53배, 리드 ③). `not ui and not perf and not pg`: 3210 passed, 3 skipped, 710 deselected, 2 xfailed. `-m pg`: 302 passed. 보고서 `docs/review/KAN-54/review-7b.md` |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-16 | `app/` 507줄(+487 −20)로 400 넘음(예상 332의 1.53배). 한 PR로 두고 커밋 경계를 spec 17장대로 둠: 7b-1 `5b9d2bc`(보내기·가짜, 271) / 7b-2 `37c6c45`(실제 어댑터·설정·`build_push`, 232). 받아들이지 않으면 7b-2 커밋을 따로 PR로 | 리드 ③ | D-9, spec 17장 I-41 |
| 2026-12-16 | `PushTarget`에 `subscription_id`를 더함(spec 7.1 예시는 `endpoint`·`p256dh`·`auth`). 12장 로그 `push send failed subscription=<id> reason=<http_n\|timeout\|network\|error>`는 이유를 아는 어댑터가 남기는데 어댑터는 등록 id를 몰라서 | 리드 ① | spec 7.1(예시)·12장 |
| 2026-12-16 | 만료 등록 지우기 실패 때 WARNING `push subscription remove failed reason=<예외 이름>` 한 줄(spec 5.2 "로그만 남긴다", 12장 표에 꼴이 없어 정함) | 리드 ① | spec 5.2·12장 |
| 2026-12-16 | 7a 리뷰 R-2 반영: 호스트가 영문자·숫자·하이픈·마침표 밖 글자를 가지면 순서 3에서 400 `지원하지 않는 푸시 서비스예요.`(허용 이름으로 끝나도). 단위 테스트 8꼴 | 리드 ① | review-7a R-2, spec 3.2 |
| 2026-12-16 | JWT를 1시간 다시 쓰는 것(spec 7.4 "선택, 예시")은 넣지 않음. 보낼 때마다 서명 | 리드 ① | spec 7.4 |
| 2026-12-16 | `tests/unit/test_webpush.py`에 RFC 8291 부록 A 시험 벡터(공개 문서의 예시 키·salt·결과)를 그대로 둠. 이 서비스의 키가 아님. VAPID 키는 모두 테스트 실행 때 만듦 | 리드 ① | spec 15장 Dev 필수 단위 테스트 |
| 2026-12-16 | 컨테이너 칸 `container.push_notifier`(8b 브리핑이 같은 것을 씀). VAPID `exp`는 `time.time`(주입 가능) | 리드 ① | spec 5.4·10장 |
| 2026-12-16 | 사용법 갱신: `CLAUDE.md` 6장 웹 푸시 환경 변수 문단, 7장 가짜 어댑터 표 푸시 줄(보내기), `docs/deploy.md` 운영 환경 변수 표 한 줄. 3장은 고치지 않음 | 리드 ① | I-38·I-39 |
| 2026-12-16 | 리뷰 R-1(제안): `PushNotifier.send`의 등록 읽기 DB 예외가 남은 사용자 푸시를 건너뛰고 `run_due` 밖으로 나감(메시지는 그대로). 8b에서 사용자별로 잡아 로그 한 줄로 | 리드 ① (8b Dev 참고) | review-7b R-1, spec 5.2 |

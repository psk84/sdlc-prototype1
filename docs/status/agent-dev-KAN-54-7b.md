# agent/dev-KAN-54-7b (KAN-54, PR 7b)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-16), PR 올림. CI 확인 뒤 G3 |
| 담은 것 | spec 5장(`PushNotifier`, 커밋 뒤 보내기, 만료 지우기, 30초 예산, 리마인더 연결), 7.1~7.2 보내기(`PushOutcome`·`PushTarget`·`PushMessage`·`PushPort.send`, `FakePush` 기록·`gone`·`failing`·`payloads`, `DisabledPush.send`), 7.4 `WebPushSender`·`build_push`, 7.6 `scripts/make_vapid_keys.py`, 11장 `WEB_PUSH_*` 설정, `.env.example` 이름만, 저장소 `delete_ids`. 7a 리뷰 R-2(호스트 글자 LDH) |
| AC | `AC24-2`, `AC24-3`, `AC24-4`(끈 뒤 보내지 않음), `AC24-5`(키 없음은 메시지만) |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov`: 3040 passed, 3 skipped, 665 deselected, 2 xfailed (main `e89046c` 2960 passed → +80), 커버리지 99%(`push_notifier` 100%, `webpush` 97%, `fake`·`disabled` 100%). `-m pg`(로컬 PostgreSQL 16, `TEST_PG_URL`): 257 passed. 화면은 바뀌지 않음(브라우저 없는 세션, CI `ui`로 확인) |
| 마이그레이션 | 없음 |
| 크기 | `app/` +487 −20 = 507줄(11개 파일, spec 예상 약 332의 1.53배, 400 넘음). 커밋 경계: R-2 4 / 7b-1 보내기(가짜) 271 / 7b-2 실제 어댑터·설정·조립 232 |
| 남은 일 | QA(`AC24-2`·`AC24-3`·`AC24-4`·`AC24-5` 인수 테스트), 리뷰. 사람: VAPID 키를 만들어 배포 비밀값으로 등록(화면 PR 11a merge 전), 배포 HTTPS·443 나가는 길 확인(SQ-4·SQ-5) |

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

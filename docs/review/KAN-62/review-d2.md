# KAN-62·KAN-60 PR D2 리뷰

작성: 리뷰 agent (Dev·QA와 다른 agent) · 2026-12-21 · PR #82 `agent/dev-KAN-60-d2` · 기준: KAN-62 spec 4·5·6·7·9·10·11·12장, KAN-54 spec 12·13장, review-7b R-2·R-3, review-9a H-1·S-2

## 결론

**수정 후 merge.** 차단 0, 주요 0, 경미 4, 제안 2. 경미 R-3·R-4는 테스트 두 곳만 고치면 되고(앱 코드 안 바뀜), R-2는 이번 PR이나 후속 중 리드가 고른다. Dev 해석으로 spec을 고친 수: 1(5.2·7장 스레드 문구, R-1, 리드 ①). 사람 결정 없음. QA 보고서는 리뷰 시점에 아직 없음(QA 동시 진행) → G4 재확인 해당 없음.

코드는 spec 4·5장대로다. `caller_name` 검사(요청·승인), NFKD → M*·채움 문자 빼기 → NFC, 보내기 직전 `check_endpoint`(건너뜀·등록 유지·주소 없는 로그), 전송 함수 `https` 검사, 풀 + `future.result(timeout)` 전체 상한, `CallDetail` 두 칸(볼 때 포트 계산)이 들어왔다.

## 확인한 것

- 되돌림 검사(관련 8파일 564개, 별도 작업 트리): ① M* 빼기 뺌 → 13 실패 ② 채움 문자 뺌 → 16 ③ `check_static`의 `caller_name` 뺌 → 11 ④ `check_saved`에서 뺌 → 1 ⑤ 보내기 전 다시 검사 뺌 → 6 ⑥ 전송 scheme 검사 뺌 → 3 ⑦ 상한 없이 `result()` → 2 ⑧ 비용을 상수 0 → **0 실패**(R-4) ⑨ `opening(None)` → 1. 원래 코드 564 passed.
- SSRF: 다시 검사는 등록과 같은 `check_endpoint`라 scheme `https`, 사용자 정보(`@`) 없음, 포트 없음·443, 조각 없음, NFKC로 바뀌는 주소(전각·IDN 꼴) 거절, 호스트 LDH만(IP v6 리터럴·`%` 거절), 허용 이름 꼬리(IPv4 리터럴·끝 마침표 거절). 리다이렉트는 `_NoRedirect` 그대로. 하위 도메인 전체 허용·DNS 결과 IP 검사 없음은 R-6.
- 로그(POL-17): 새 줄 `push send skipped subscription=<id> reason=invalid_endpoint`, 요약 줄 `skipped=`, 전송 거절은 `reason=error`(예외 글 안 남김). 인수 테스트가 주소 조각·제목 없음을 본다.
- 4.2 우회·오탐: NFKD+NFC는 NFKC와 같은 결과에 M*·채움 문자만 더 뺀다. 한글 자모(Lo)는 남아 다시 붙는다. 보이지 않는 글자는 Cf·M*·S*(U+2800 등)·채움 넷으로 덮임. 오탐(결합 문자로 꾸민 정상 낱말, `caller_name` "송금" 같은 이름)은 W-4가 받아들인 것.
- SQ-D2: 비용은 `get_detail`이 트랜잭션 밖에서 `estimate_cost_won(expected_minutes)`로 계산. 30일 지우기는 `summary`·`share`만 지워 `opening`이 남는다(인수 테스트 있음).
- 종료 대기 실측: Python 3.12에서 3초 작업을 둔 풀은 `shutdown(wait=False)` 뒤에도 종료가 3.1초 걸렸다(작업 스레드를 종료 때 기다림). spec 7장 예시는 효과가 없다 → R-1.

## 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-62/spec.md` 5.2, 7장 "백그라운드 스레드" | spec 7장, 외부 검수, 실측 | 7장은 `shutdown(wait=False)` 또는 데몬 풀을 고르라 했지만 표준 풀은 어느 쪽도 종료 대기를 없애지 못한다. Dev의 "끄지 않음"은 결과가 같고 PR 본문에 적혀 있어 spec 미충족이 아니라 spec 예시가 틀렸다. 5.2 "소켓 제한으로 결국 끝난다"도 DNS(`getaddrinfo`)에는 맞지 않는다. 영향: DNS가 안 풀리면 스레드 4개가 리졸버 제한만큼 묶이고, 그동안 다른 보내기는 상한에서 `timeout`(5.2가 받아들인 동작), 종료도 그만큼 늦다. 허용 호스트가 큰 회사 넷이라 낮음 | **리뷰가 spec 고침**(5.2·7장 문구). 리드 ① |
| R-2 | 경미 | `app/adapters/outbound/push/webpush.py:37`·`:130` | spec 3.4 "운영 코드에 시험용 갈고리를 두지 않는다" | `_SCHEME`은 시험이 바꾸려고 둔 보안 검사 값이다. 흐름을 끼워 넣는 3.4 갈고리와 같은 종류는 아니지만 주석이 "시험이 바꾼다"고 말하는 바꿀 수 있는 전역이다. 시험 쪽 https 서버는 인증서 검증 때문에 또 다른 주입이 필요해 낫지 않다. 나은 방법: `urllib_transport` = scheme 검사 + `_post(url, …)`로 나누고 리다이렉트 시험 둘은 `_post`를 직접 부른다(상수 없앰, app 약 3줄) | Dev: 이번 PR 권장, 리드가 후속으로 돌려도 됨 |
| R-3 | 경미 | `tests/acceptance/test_ac31_call_rules.py:132-146` | spec 4.3 "지금 동작 그대로 기대값을 적음" | 모든 줄이 `{code, CALL_INVALID_NUMBER}` 중 하나면 통과해 `112`가 `CALL_INVALID_NUMBER`로 바뀌어도 모른다. `+82 112`의 기대도 실제(`INVALID`)와 다르게 적혀 있다 | Dev: `112`·`119`·`1588` → `CALL_EMERGENCY_NUMBER`, `+82 112` → `CALL_INVALID_NUMBER`를 `==`로 |
| R-4 | 경미 | `tests/acceptance/test_ac31_call_record_fields.py` | spec 4.4, SQ-D2 | 연습 어댑터가 늘 0원이라 `estimated_cost_won`을 상수 0으로 바꿔도 모두 통과(되돌림 ⑧) | Dev: 분 수에 비례한 값을 주는 시험 포트로 `GET /v1/calls/{id}`가 `estimate_cost_won(expected_minutes)` 값을 주는지 보는 테스트 하나 |
| R-5 | 제안 | `tests/acceptance/test_ac31_call_rules.py` | 외부 검수 | 외부 검수는 `caller_name` 경로의 결합·채움 문자 테스트가 없다고 했으나 **사실 아님**: `test_ac31_2_combining_marks_and_fillers_are_blocked`가 `caller_name` 칸으로 9꼴을 보고 되돌림 ③에서 실패한다. 다만 숫자 먼저·보통 이름 두 테스트는 되돌려도 통과(그 자체 목적엔 맞음) | 기록만 |
| R-6 | 제안 | `app/application/push_rules.py` | 없음(KAN-54 W-1 범위 밖) | 허용 이름의 하위 도메인 전체 허용, DNS 결과(사설·loopback IP) 검사 없음(외부 검수). 허용 이름이 구글·모질라·애플·MS 도메인이라 지금 악용은 어렵다 | 기록만 |

## Dev가 물은 것

1. `_SCHEME`: R-2(경미). 3.4가 금지한 갈고리와 같은 종류는 아님. https 시험 서버보다 `_post` 분리가 낫다.
2. 모듈 풀: 막히는 전송이 4개 넘으면 다음 보내기는 줄 서다 같은 상한으로 `FAILED reason=timeout`(굶음은 있으나 쌓이지 않음, 줄 선 작업은 `cancel`됨, 5.2가 받아들임). `future.result(timeout)`은 DNS·느린 본문까지 호출자를 실제로 막는다(되돌림 ⑦, 스레드는 계속 돎). 종료는 남은 전송만큼 늦다. spec 7장 예시는 효과가 없어 spec을 고쳤다(R-1). 코드 고칠 것 없음.
3. `+82 112` → `CALL_INVALID_NUMBER`: spec 4.3이 허용(두 코드 중 하나, 걸지 않음). 다만 테스트 기대를 실제 값으로 고정(R-3).
4. 표 밖 기대 바뀜(로그 `skipped=0` 4파일, 리다이렉트 시험 2곳, UI 도우미 파일): 5.1 요약 줄 형식 변경의 직접 결과이고 약해진 검사 없음, 주석 있음. 맞음. spec 6장 표 누락은 기록만.

## spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 4.1 `caller_name` | 맞음 | `check_static`·`check_saved` 둘 다, 숫자 먼저 |
| 4.2 정규화 | 맞음 | 표 모든 줄 테스트, 되돌림 ①② |
| 4.3 대표번호 | 맞음(테스트 R-3) | 코드 바뀜 없음 |
| 4.4 두 칸 | 맞음(테스트 R-4) | 모든 상태·지운 뒤, 목록 그대로 |
| 5.1 다시 검사·scheme | 맞음 | 건너뜀·등록 유지·로그, 되돌림 ⑤⑥ |
| 5.2 전체 상한 | 맞음 → spec 문구 고침 | R-1 |
| 5.3 로그 | 맞음 | 주소·제목 없음 |
| 6 AC 매핑 | 맞음 | 이름 그대로. 4.2 단위는 `tests/unit/test_call_rules.py` 대신 인수 파일에서 `_squash` 직접 |
| 6 바뀌는 기존 테스트 | 맞음 | 표 밖 5곳은 위 4번 |
| 7 통화·DB 경합·비용 호출·저장 데이터·접근 로그 | 맞음 / 해당 없음 | D2 범위 밖 또는 새 길 없음 |
| 7 로그 수준 | 맞음 | WARNING, 주소 없음 |
| 7 백그라운드 스레드 | 다름 → spec 고침 | R-1 |
| 9 환경 변수 | 맞음 | 새 변수 없음 |
| 10 크기 | 맞음 | `app/` 69줄(+58 −11), 예상 99의 0.70배, 400(D-9) 안. 1.5배 보정 적용 안 함, 나눌 곳 필요 없음(I-50) |
| 10 T-4 | 맞음 | 겸임 아님, QA·리뷰 따로 |
| D-10 화면 파일 | 맞음 | `static/` 0줄 |
| SQ-D3 일곱 칸 | 맞음 | UI 두 곳 기대, CI ui 통과 |
| KAN-54 12장 로그 표 | 다름(기록) | `skipped` 칸·건너뜀 줄은 KAN-62 5.1에만 있음 |

## 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| spec 5.2·7장 스레드 문구 고침(Review 정리 D2 R-1). wiki 사본이 있으면 같이 | 리드 ① | R-1 |
| KAN-54 spec 12장 로그 표에 `skipped=` 칸과 `push send skipped …` 줄 더하기 | 리드 ① | 대조표 |
| R-2를 이번 PR에서 할지 후속으로 돌릴지 | 리드 ② | R-2 |
| DNS·느린 머리로 풀 스레드가 오래 묶이는 위험, 하위 도메인·DNS 결과 검사(R-6) | 남은 위험 | R-1, R-6 |

## CI 실행·리포트 링크

Dev head `6a34d1c` CI run 50716863634 전체 통과(lint, test 2샤드, ui 3샤드, pg, perf, coverage, build, allure-report). 충돌 없음(MERGEABLE). 리뷰 커밋 뒤 다시 확인.

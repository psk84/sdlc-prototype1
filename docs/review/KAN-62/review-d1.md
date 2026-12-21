# KAN-62·KAN-58 PR D1 리뷰

작성: 리뷰 agent (Dev·QA와 다른 agent) · 2026-12-21 · PR #81 `agent/dev-KAN-58-d1` · 기준: KAN-62 spec 0~3장·6장·10장, KAN-56 spec 5.5·5.6·6.3·6.5·10.3·10.4, review-10b R-1, KAN-66 spec 5.3·5.5, sprint7 G2 H-3

## 결론

**merge 가능.** 차단 0, 주요 0, 경미 2, 제안 2. Dev 해석으로 spec을 고친 수: 1(3.4 #12 문구, R-1, 리드 ①). 사람 결정 없음. QA 결함 0(QA spec 질문 1 = R-1로 처리).

외부 검수의 주요 지적(낡은 끊기가 `TAKEN_OVER → ENDED`로 한 번 더 바꿈, 두 요청 모두 200, 포트에 `take_over`·`hang_up` 둘 다)은 **사실로 재현했다**(임시 단위 테스트, 커밋 안 함: 두 누름 모두 `DIALING`을 읽음 → 걸기 커밋 → 받기 쓰기 → 끊기 쓰기 → 받기 200 `TAKEN_OVER`, 끊기 200 `ENDED`, 포트 `place, take_over, hang_up`, 요약 1). 그러나 코드 결함이 아니라 spec 3.4 #12 문구가 KAN-56 5.5보다 좁게 쓰인 것이다. 결과는 "받기 → 끊기"를 차례로 누른 것과 같고(기존 `test_ac27_5_hangup_after_takeover_ends_the_call`이 보는 동작), 같은 동작이 포트에 두 번 가는 길은 없다. 상태 두 번 바뀜은 10b부터 있던 동작이고 D1은 그 마무리 상태에 맞는 알림을 더했을 뿐이다(main에선 이 순서에서 포트 호출 0 = review-10b R-1).

## 확인한 것

- 같은 트랜잭션 다시 읽기: `_end`는 요약 저장 뒤 커밋 전에 `calls.get`(506행), `take_over`는 조건부 UPDATE가 이긴 트랜잭션 안에서 `get`(563행). UoW마다 새 세션이고 그 세션에서 `CallRow`를 UPDATE 전에 읽은 적이 없어 identity map의 낡은 값이 아니라 새 SELECT다(R-4).
- PostgreSQL READ COMMITTED: `end`·`take_over`·`set_placed`는 모두 같은 행 UPDATE라 행 잠금으로 직렬. 기다린 UPDATE는 최신 행으로 다시 평가되므로 같은 트랜잭션의 다시 읽기는 먼저 커밋된 표식을 본다. SQLite는 쓰기 UoW가 `BEGIN IMMEDIATE`라 직렬. spec 3.2 "왜 정확히 한 번인가"와 맞다.
- 두 번 알림: 늦은 알림은 첫 읽기에 표식이 없고 쓰기가 이겼을 때만, `place` 알림은 `set_placed` 트랜잭션이 `ENDED`·`TAKEN_OVER`를 볼 때만이라 같은 동작에서 서로 배타. 작업(`_stop`·`_advance`·`_apply`)은 `won`만 쓴다.
- 빠진 알림: 순번 충돌 두 번이면 `won=False` → 503 → 다시 누르면 표식으로 먼저 알림. 받기가 이겼는데 다시 읽기 전 끊기가 끝냄 → 받기 409·알림 없음, 끊기 쪽이 알림. 빠지는 꼴 없음(프로세스가 커밋과 알림 사이에 죽는 경우는 SQ-D1 "다시 시도 없음"의 범위).
- `hang_up` 503 순서: `_end` → 다시 읽기 → 진행 중이면 503 → 늦은 알림. 503이면 `won=False`라 알릴 것이 없다. 맞음.
- 늦은 알림 실패 로그: `call port notify failed action=… type=…`(WARNING), 번호·표식 없음. 단위 테스트가 `caplog`로 번호·표식 없음 확인.
- 되돌림 검사(로컬 `[sqlite]`, 관련 5파일 119개): ① main의 `call_service.py` → 6 실패 ② `hang_up`의 "첫 읽기 표식 없음" 조건 뺌 → 5 실패 ③ `take_over` 같은 조건 뺌 → 2 실패 ④ `_end`가 첫 읽기 표식을 돌려줌 → 3 실패 ⑤ `take_over`가 첫 읽기 표식 씀 → 3 실패 ⑥ 실패 삼키기 뺌 → 2 실패. 모두 잡힌다. 원래 코드 119 passed.
- 크기·화면: 아래 대조표. `app/adapters/inbound/web/static/` 바뀜 0(D-10).

## 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `docs/specs/KAN-62/spec.md` 3.4 #12 | KAN-56 5.5(진행 중에 `TAKEN_OVER` 포함), 10.4 #4, Dev 상태 파일 spec 질문, QA 보고서 3장, 외부 검수 | "상태는 한 번만 바뀜, 포트 알림은 이긴 쪽 동작으로 최대 1번"은 받기가 먼저 커밋된 뒤 (낡은) 끊기가 받은 통화를 끝내는 기존 동작과 안 맞는다. 코드를 바꾸면(끊기에 `from_status`) 사용자가 누른 끊기를 버려 KAN-56 5.5가 바뀌므로 문구를 고친다 | **리뷰가 spec 고침**(#12: "커밋 순서대로 차례로 한 것과 같음, 포트 알림은 동작마다 많아야 1번, 도착 순서는 정하지 않음", 13장에 E1 점검 한 줄). 리드 ① |
| R-2 | 경미 | `tests/unit/test_call_control.py`, `tests/acceptance/test_ac31_call_dialing_race.py` | spec 3.4 #12(고친 문구) | "둘 다 `DIALING`을 읽음 → 걸기 커밋 → 받기 쓰기 → 끊기 쓰기"(늦은 알림 두 개) 꼴을 고정한 테스트가 없다. Dev #12는 걸기를 멈춰 둬 표식이 안 생기고, QA 순서 고정 넷은 한쪽이 걸기 커밋 뒤에 읽는다 | Dev: 단위 테스트 하나(받기 200·`TAKEN_OVER`, 끊기 200·`ENDED`, 포트 `take_over` 1 + `hang_up` 1, 요약 1, SYSTEM 줄 1). 이번 PR 또는 D2 |
| R-3 | 제안 | — (E1) | KAN-66 spec 5.3, 5.5, H-3 | 늦은 알림 두 개는 도착 순서가 정해지지 않는다(받기의 다시 읽기와 알림 사이에 끊기가 커밋·알림 가능). `hang_up`이 먼저 가면 `take_over`(전환)는 끝난 통화라 실패 → WARNING, 받기 응답 200. 실제 통화에서 해롭지는 않다(마무리는 사용자가 누른 끊기, H-3은 서비스가 5분에 끊지 않는 규칙이라 해당 없음). 다만 전환(`afterTransfer=terminate`) 뒤 `hang_up`이 이어받은 쪽 통화를 끊는지는 [확인 필요]이고 이는 차례로 누른 경우에도 같다 | spec 13장에 적음 → E1(KAN-66) |
| R-4 | 제안 | `app/adapters/outbound/persistence/repositories.py:800-802`, `call_service.py:506·563` | 없음 | 다시 읽기는 `Session.get`(identity map)이고 UPDATE는 `synchronize_session=False`다. 지금은 그 세션에서 처음 읽어 맞지만, 나중에 같은 트랜잭션에서 UPDATE 전에 통화를 읽게 바꾸면 낡은 표식을 돌려준다. 주석 한 줄 또는 `populate_existing` | 기록만 |

## spec 대조표

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 1 `DIALING` 경합 결정 | 맞음 | 같은 트랜잭션 다시 읽기, `place` 그대로 |
| 2 바뀌는 파일 (D1 줄) | 맞음 | `call_service.py`, `allure_support.py` + 테스트 |
| 3.1 빈틈 | 맞음 | main으로 되돌리면 #9·#10 실패 |
| 3.2 `hang_up` | 맞음 | 538행: 표식 없음 ∧ `won` → 늦은 알림 |
| 3.2 `take_over` | 맞음 | 563·569행 |
| 3.2 `place` | 맞음 | 바뀜 없음 |
| 3.2 두 번 알림 막기 | 맞음 | 되돌림 ②③ |
| 3.2 늦은 알림 실패 (SQ-D1) | 맞음 | 200, 상태 유지, WARNING, 번호 없음 |
| 3.2 `_Ended` (예시) | 맞음 | `won`, `provider_ref` |
| 3.3 저장소·마이그레이션 | 맞음 | 새 칼럼·마이그레이션 없음, `0016` 반납 |
| 3.4 #9·#10 | 맞음 | `[sqlite]`·`[pg]` |
| 3.4 #11 | 맞음 | `[pg]`만 |
| 3.4 #12 | 다름 → spec 고침 | R-1, 테스트 빈틈 R-2 |
| 3.4 #6 (기존) | 맞음 | `test_race6_*` 등 그대로 |
| 6 `AC31-1` 매핑 | 맞음 | 이름 그대로, QA 8개 추가 |
| 7 통화 / 운영 DB 경합 / 로그 수준 | 맞음 | 시험 포트 호출 수, CI `pg`, `caplog` |
| 7 백그라운드 스레드·비용·저장 데이터·접근 로그 | 해당 없음 | D2 |
| 10 크기 | 맞음 | `app/` 62줄(+49 −13), 예상 70의 0.89배, 1.5배 상한 105·400(D-9) 안. 나눌 곳 필요 없음(I-50) |
| 10 T-4 | 맞음 | 겸임 아님(상태 머신), QA·리뷰 따로 |
| D-10 화면 파일 | 맞음 | 0줄 |
| KAN-56 5.5·5.6·6.5 | 맞음 | 표식 있으면 포트 먼저·503 그대로 |
| KAN-56 6.3의 9 | 맞음 | 작업 끝내기는 `from_status`, `won`만 씀 |

## 기록할 것

| 무엇 | 분류 | 근거 |
| --- | --- | --- |
| spec 3.4 #12 문구 고침, 13장 E1 점검 한 줄 더함(Review 정리 R-1). wiki 사본이 있으면 같이 | 리드 ① | R-1 |
| 늦은 알림 두 개의 순서·전환 뒤 `hang_up` 효과 → E1(KAN-66) | 리드 ② → E1 | R-3 |
| R-2 테스트: 이번 PR 또는 D2 | 리드 ② | R-2 |

## CI 실행·리포트 링크

PR head `a1e0e35`(QA 커밋) CI run 50711000195: `pg`·`lint`·`perf`·`build` 통과, 나머지 진행 중(리뷰 커밋 뒤 다시 확인). Dev head CI run 50710034984 전체 통과.

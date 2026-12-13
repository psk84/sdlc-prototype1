# Review 보고서 — KAN-13 할 일 수정·삭제 (Dev PR 1/2)

작성: Review Agent · 2026-12-13 · 대상: PR #9 (`agent/dev-KAN-13-1` → `main`), 리뷰 시작 커밋 `aeece01` · 기준: `docs/planning/01-policy.md`(POL-13·16·17·24~27), `docs/specs/KAN-13/spec.md`(1~5장, 7~11장), `docs/specs/KAN-4/spec.md`(4.1, 4.1.1), `docs/qa/KAN-13/qa-report.md`, `CLAUDE.md` 7장 · skill: reviewer 0.3.0

범위: S7 KAN-18(도구·시스템 프롬프트), S8 KAN-19(API), KAN-11 AC1-5 인수 테스트. S9 KAN-20(화면, spec 6장)은 PR 2 범위라 이번 대조에서 "해당 없음"이다.

## 결론

**merge 가능.** AC·POL 위반, 보안 문제(남의 할 일 접근, 로그에 제목·기한), 거짓으로 통과하는 테스트가 없다(차단 0, 주요 0). spec이 정했지만 AC 밖이라 테스트가 없던 동작 4가지에 테스트를 더했고(R-1), 모두 처음부터 통과해 코드 결함은 나오지 않았다. 경미 2건(R-2, R-3)은 문서 문구·후속 작업 문제라 사람에게 넘기고, 제안 1건(R-4)은 기록만 했다.

시작 시점 확인: 커밋 `aeece01`의 CI `test`·`ui` 성공, PR은 충돌 없이 합칠 수 있음(`MERGEABLE`, base `main`, 쌓인 PR 아님).

## 지적 목록

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `tests/api/` (없던 테스트) | spec 4.2(커밋은 호출한 쪽), 7장(로그), 11장 W-1·W-4, QA 보고서 6장 "남은 위험" | AC 밖 spec 동작에 테스트가 없었다: (1) 대화로 `update_todo`·`delete_todo`를 실행한 뒤 LLM이 실패(503)하면 수정·삭제도 롤백 (2) `PATCH`·`DELETE` 요청 로그에 제목·기한 없음 (3) 같은 값으로 수정 200 (4) 과거 날짜 기한 허용 | 테스트 함수 3개(매개변수 포함 실행 4개) 추가: `test_limits_and_logging.py::test_update_delete_tool_rolls_back_when_llm_fails_later`, `::test_patch_delete_log_has_no_title_or_due`, `test_todo_update_delete.py::test_patch_same_values_is_200_and_past_due_is_accepted` (`27285f8`). 모두 통과, 코드 결함 없음 |
| R-2 | 경미 | `app/adapters/inbound/http/logging.py:49` ↔ spec 7장 | spec 7장, POL-17 | spec 7장은 로그 `path`의 예로 "`/v1/todos/0b6c…`, 할 일 id 포함"을 든다. 코드는 기존대로 라우트 틀(`/v1/todos/{todo_id}`)을 남겨 id가 로그에 없다. POL-17(ID는 남겨도 됨)을 어기지 않고 더 보수적이며, 기존 경로(`/v1/conversations/{conversation_id}/messages`)와 같은 방식이다 | 코드 그대로(R-1 로그 테스트가 틀 경로를 고정). spec 7장 예시 문구를 "라우트 틀(`/v1/todos/{todo_id}`), id 미포함"으로 고칠지 사람 확인(아래). 이번 지시 범위상 Review가 spec을 고치지 않았다 |
| R-3 | 경미 | (없는 테스트) | spec 9장, KAN-4 spec 비기능 표 | spec 9장은 "기존 성능 테스트 방식에 PATCH·DELETE를 더한다"고 하지만, repo에 기존 p95 성능 테스트가 없다(KAN-4 spec에서 "선택"). 더할 대상이 없어 PR 1에 없다 | 후속으로 남김. 하네스 트랙(KAN-21/KAN-23) 또는 별도 티켓에서 성능 측정 방식을 만들 때 함께 다루기를 제안. merge를 막지 않는다 |
| R-4 | 제안 | `app/application/todo_service.py:19` | spec 4.2 | spec은 `_UNSET`(비공개)이라 적었지만 라우터·도구가 함께 써야 해서 코드는 공개 이름 `UNSET`이다. 동작 차이 없음 | 기록만 |

## 문서 대조표 (spec 절별)

| spec 절 | 결과 | 근거 |
| --- | --- | --- |
| 1. 결정 요약 | 맞음 | 스택 그대로, 행 삭제(`session.delete`), `PATCH`는 보낸 필드만, 마이그레이션 없음. 화면 확인은 PR 2 |
| 2. 바뀌는 파일 | 맞음 (PR 1 부분) | `ports.py`, `todo_service.py`, `assistant_tools.py`, `system_prompt.py`, `repositories.py`, `schemas.py`, `routers.py`만 바뀜. `domain/models.py` 무변경. `static/*`·정책서 8장 표는 PR 2. 의존 방향(`test_architecture.py`) 통과, 라우터는 application의 `UNSET`·`parse_status`만 import |
| 3. 도메인 규칙 | 맞음 | 바꿀 필드 title·due_date뿐(status 무시), title strip 1~200자·`null`/공백/201자 거절, due_date 패턴 또는 null, 바꿀 값 없음 `NO_CHANGES`, 같은 값 200(R-1), DONE 고쳐도 status·created_at·completed_at 그대로(`save`가 completed_at을 받은 값 그대로 씀), 삭제 후 모든 경로 없음, `todo_id`+`user_id`로만 찾음, 수정·삭제 API는 사용량 미사용(AC8-6) |
| 4.1 TodoRepository | 맞음 | `delete(todo_id, user_id) -> bool`, `id`와 `user_id`를 함께 걸러 남의 행을 못 지움(`test_todo_repository.py`). spec은 `DELETE ... WHERE` 문을 예로 들었고 코드는 ORM 조회 후 삭제 — 결과 같음 |
| 4.2 TodoService | 맞음 | 순서 (1) NO_CHANGES (2) 값 검증 (3) 찾기 (4) 주어진 필드만 저장. 검증이 찾기보다 먼저(`test_update_validation_before_lookup`). `delete`는 지우기 전 Todo 반환. 커밋은 호출한 쪽(라우터 `uow.commit()`, 메시지 흐름은 LLM 실패 시 롤백 — R-1 테스트) |
| 4.3 도구 | 맞음 | 5개, 설명 문장이 spec 표와 글자 그대로 같음, 입력 스키마에 `user_id` 없음, `due_date` `["string","null"]`, 키가 있으면 null도 넘김(`args.get(k, UNSET)`), 실패 결과 `{"error","message"}`, `delete_todo` 성공은 `{"deleted": ...}` |
| 4.4 시스템 프롬프트 | 맞음 | 바꿈 1줄·더함 3줄, "완료하거나 고치거나 지울지" 한 줄로 합침. AC7-5 unit 테스트가 문구 조각 확인 |
| 5. API 계약 | 맞음 | `PATCH` 200 Todo, `DELETE` 204 빈 본문, 401 → 400 → 404 순서, 모르는 필드 무시(`{"status":"OPEN"}` → 400), 타입 오류·배열 본문 400 `INVALID_REQUEST`, message는 서비스 문장, 404 `TODO_NOT_FOUND` "할 일을 찾을 수 없어요.", 한 UnitOfWork. KAN-4 spec 4.1 행과 변경 이력 갱신됨. `PUT /v1/todos` 여전히 405 |
| 6. 화면 | 해당 없음 | PR 2 |
| 7. 로그 | 맞음 (R-2 문구 차이) | 기존 요청 로그 그대로, 제목·기한 없음(R-1 테스트). path는 id가 아닌 라우트 틀 |
| 8. AC 매핑 | 맞음 | AC7-1~AC7-5, AC8-1~AC8-6, AC1-5 모두 테스트 있음(아래). AC9-*는 PR 2 |
| 9. 비기능 | 부분 (R-3) | 커버리지 99%(85% 이상). p95 측정 테스트는 기존에 없어 추가되지 않음 |
| 10. PR 분할 | 맞음 | PR 1 범위 그대로, 커밋 순서 저장소 → 서비스 → 도구·프롬프트 → API. KAN-11 AC1-5 함께 담음(SQ-1) |
| 11. W-1~W-6 | 맞음 (PR 1 부분) | W-1·W-4 R-1로 테스트, W-2 AC8-2 테스트, W-3 AC8-4 테스트. W-5·W-6은 화면(PR 2) |
| 12. SQ-1·SQ-2 | 맞음 | SQ-1 같은 PR, SQ-2 대화로 기한 지우기 허용(AC7-1 null 테스트) |

## 정책 대조

| POL | 결과 | 코드 위치 |
| --- | --- | --- |
| POL-13 소유 | 맞음 | `TodoService._find`(`uow.todos.get(todo_id, user_id)`), `SqlTodoRepository.delete`(`id`+`user_id`). 남의 것·없는 것·지운 것 모두 같은 404/`TODO_NOT_FOUND`. API·도구·저장소 세 층 모두 테스트 |
| POL-16 한도 | 맞음 | `PATCH`·`DELETE` 라우터는 사용량 저장소를 쓰지 않음. AC8-6이 한도 소진 뒤 성공·사용량 불변 확인 |
| POL-17 로그 | 맞음 | 요청 로그 필드에 본문 없음, path는 라우트 틀. 도구 실행은 로그를 남기지 않음. R-1 테스트로 고정 |
| POL-24 경로 수준 오류 | 맞음 | 새 경로가 생겨도 `/v1/todos`의 PUT·PATCH·DELETE는 405, `/v1/todos/abc/extra`는 404(AC1-5) |
| POL-25 수정 | 맞음 | 위 3장 |
| POL-26 영구 삭제 | 맞음 | 행 삭제, 되돌리기 없음, 다시 지우거나 고치면 404 |
| POL-27 삭제 조건 | 맞음 (문구) | 시스템 프롬프트와 도구 설명에 "분명히 말했을 때만", "지우지 말고 되물어", "지운 할 일의 제목". 실제 모델이 따르는지는 FakeLlm으로 볼 수 없음(남은 위험) |

## 테스트 검토

- AC 매핑표의 테스트는 Then을 실제로 검사한다: 저장값을 `GET /v1/todos`로 다시 읽어 제목·기한·상태·시각을 비교하고, 실패 경우 "그대로"를 확인하며, 도구 결과는 FakeLlm이 받은 tool 메시지에서 꺼내 본다. 상태 코드만 보는 테스트는 없다.
- FakeLlm은 도구 실행 경로(`AssistantTools.execute`)를 가리지 않는다. 각본은 LLM 응답만 바꾸고 도구는 실제 서비스·SQLite로 돈다.
- 건너뛰기·xfail 없음. 1 skipped는 기존 실제 API 테스트(키 없음).
- Dev 단위·API 테스트가 spec 4.2의 검증 순서, `None`/정수 `todo_id`, 롤백(커밋 없이 끝난 삭제)까지 덮는다.

## QA spec 질문 처리

QA spec 질문 없음(QA 보고서 4장).

## QA 하네스 요청 처리

| 요청 | 확인 | 반영 |
| --- | --- | --- |
| HR-3 (선택) | `app/adapters/outbound/llm/fake.py`의 `DEFAULT_REPLY = "알겠어요."`(각본이 비면 이 답변), `GET /v1/todos`는 `status`가 없으면 `SqlTodoRepository.list`가 상태 조건을 걸지 않아 전체를 돌려줌 — 코드로 확인 | `tests/acceptance/helpers.py`의 `send()`·`todos()` 위에 주석(`221b6f1`). `CLAUDE.md` 7장 표에는 기본 답변이 이미 적혀 있음 |

## 숫자 (실제 실행 결과)

```bash
uv run pytest -q -m "not ui" --cov=app   # 235 passed, 1 skipped, 24 deselected · TOTAL 966 stmts, 5 miss, 99%
uv run ruff check .                      # All checks passed!
uv run ruff format --check .             # 80 files already formatted
```

QA 시점 231 passed에 Review 테스트 실행 4건(함수 3개)을 더해 235. 화면 테스트 24개(CI `ui`, 이번 PR 무변경).

## 남은 위험

1. POL-27은 지시문으로만 지켜진다. 실제 모델이 모호한 요청에 삭제 도구를 부를 위험은 테스트로 막을 수 없다(되돌리기 없음, POL-26). 하네스 트랙(KAN-21)에서 실제 모델 평가를 고려.
2. 분석 리포트(`docs/analysis/2026-12-13-report.md`)의 기존 높음 2건(LLM 대기 중 SQLite 잠금, 동시 전송 경쟁)은 그대로이며, 대화로 수정·삭제하는 경로도 같은 트랜잭션 안에서 돈다. 이 PR이 새로 만든 문제는 아니다.
3. 성능(p95) 확인 없음(R-3).

## merge 전 사람이 확인할 것 (G5)

1. **R-2 문구**: spec 7장 로그 예시("할 일 id 포함")를 코드(라우트 틀, id 없음)에 맞춰 고칠지. 코드 쪽이 POL-17에 더 보수적이라 코드 변경은 권하지 않는다. 고친다면 Spec 담당이 spec 변경 이력·wiki 사본과 함께.
2. **R-3**: p95 측정을 후속 티켓으로 둘지(권장) 또는 PR 1에 넣을지.
3. merge 방법: squash 권장. 제목 `KAN-13: Todo update/delete API and assistant tools (PR 1) (#9)` 형식. 쌓인 PR 아님.
4. merge 뒤: KAN-18·KAN-19·KAN-11 Jira 완료 전환과 merge 커밋 코멘트, main 기준 `CLAUDE.md`·`README.md` 상태 갱신, PR 2 `agent/dev-KAN-13-2`를 main에서 시작.

## G5 결정 (2026-12-13, 사람)

| 항목 | 결정 |
| --- | --- |
| R-2 | spec 7장을 코드에 맞춘다(라우트 틀, id 없음). 코드는 그대로 |
| R-3 | p95 측정은 후속 작업 KAN-24(백로그, `next-sprint`) |
| merge | squash merge ("제안대로 진행" 지시) |


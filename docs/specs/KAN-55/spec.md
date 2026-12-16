작성: Spec Agent · 2026-12-15 · 작업: KAN-55 S26 품질 보강(F22) (스프린트 6 품질 트랙) · 입력: docs/planning/01-requirements.md (F22, S26 `AC26-1`부터 `AC26-9`까지, Q-44·Q-45, 비교용 S25·S27), docs/planning/01-policy.md (POL-16·17·50·51·52·54), docs/sprints/sprint6-plan.md (DS-5·DS-6·DS-7, PR 1~4·PR 11), docs/analysis/2026-12-13-report.md (높음 2건), 스프린트 5 회고의 리마인더 후속 다섯 가지, docs/specs/KAN-23·KAN-36·KAN-47·KAN-48/spec.md

이 문서는 품질 트랙의 기술 spec이다. 기존 spec(KAN-23 모아 두기·전송 표시, KAN-36 승인, KAN-47 리마인더, KAN-48 화면)에 **더하거나 바꾸는 부분만** 적는다. 새 기능은 없다. 운영 DB(PostgreSQL)를 CI에 넣고, 동시 요청에서 남은 틈을 재현해 막고, 리마인더 후속을 마무리하고, 평가 세트를 넓힌다.

화면 후속 두 가지(6장: R-7, 본 알림 모음 정리)는 **이 spec이 동작·테스트·선택자를 정하고, 구현은 KAN-54 spec이 가진 화면 PR 11에서 한다**(계획서 PR 11, D-10. KAN-54 spec에서는 11b). 6장 제목마다 "PR 11에서 구현"을 붙였다. KAN-54 spec은 이 장을 옮겨 적지 않고 가리키기만 한다(I-34: 화면 장은 한 spec이 갖는다. 이 두 항목은 기존 KAN-48 화면의 후속이라 이 spec이 갖는다).

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| G1 결정 Q-44 (먼저 재현, 남은 경로만 고침) | 5.2, 15장 PR 2 |
| G1 결정 Q-45 (경로마다 시나리오 2개 이상) | 5.6, 15장 PR 4a·4b |
| 계획서 DS-5 (마이그레이션 0008부터), DS-6 (PostgreSQL CI, 로컬은 SQLite, 새 표시와 보고서 매핑), DS-7 (새 오류 코드는 spec이 정함, S23~S27 매핑 줄) | 8장, 5.1, 10장 |
| 분석 리포트 높음 1 (`chat_service.py` LLM 대기 중 SQLite 쓰기 잠금), 높음 2 (동시 전송 한도 초과, 같은 대화 차례 번호 중복 500) | 5.2 |
| 회고의 리마인더 후속 다섯 가지 | 51개 한도 경합 → 5.3, R-7 → 6.1, 폴링 요청 로그 → 5.4, `reminder_state` 인덱스 → 5.5, 본 알림 모음 정리 → 6.2 |
| 회고 I-43 (PostgreSQL 잡, `pg` 표시, 리뷰어의 두 세션 재현을 첫 테스트로) | 5.1, 11장 |
| 기존 코드 | `chat_service.py`(3단계, `APPLY_ATTEMPTS = 2`), `approval_service.py`(`_apply_allow`·`_apply_deny`·`_save_notice`), `reminder_service.py`(`overview`, `_fire_with_retry`), `todo_service.py`(`_pending_full`, `_check_pending`, `_carry_reminder`), `harness/staging.py`(`apply_groups`), `harness/activity.py`, `repositories.py`, `orm.py`, `migrate.py`, `inbound/http/logging.py`, `main.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `tests/allure_support.py`, `tests/harness_eval/*`, 정적 파일 `view-chat.js`·`view-reminders.js`·`stream.js`·`format.js` |
| 마지막 번호 확인 (I-37) | 마이그레이션 폴더 마지막 `0007_todo_reminder` → 이 spec은 **0008**(다른 트랙이 먼저 0008을 merge하면 다음 빈 번호, 8.1). 평가 시나리오 마지막 `E-22` → `E-23`부터. 새 정책·AC·오류 코드 번호는 만들지 않는다 |
| 정해야 했는데 입력에 없던 것 | 17장 W-1부터 W-10까지, 18장 SQ-1부터 SQ-6까지 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| PostgreSQL CI | 새 잡 `pg`(서비스 컨테이너 `postgres:16`). 테스트에 `pg` 표시를 붙여 그 잡에서만 돈다. 기존 `test` 잡은 `not pg`로 그대로 SQLite | DS-6, I-43. 운영 주 버전은 저장소 문서에 없다(SQ-1). 리뷰어가 쓴 16을 기본값으로 둔다 |
| 어느 테스트를 PostgreSQL에서 | 저장소 단위 테스트 3개 파일, 마이그레이션, 동시성 인수 테스트 4개 파일, 새 AC26 테스트. 같은 테스트를 `db` 인자 `sqlite`·`pg` 둘로 돌린다(5.1.3) | `AC26-1` "SQLite와 함께" |
| 분석 높음 1 | 지금 코드(KAN-23 3단계)에서 LLM 대기 중 쓰기 트랜잭션이 없다. 재현 테스트만 더한다 | Q-44, 5.2.1 |
| 분석 높음 2 | 대화 전송은 전송 표시와 적용 때 다시 세기, 순번 충돌 한 번 다시 하기로 이미 막혔다. 재현 테스트만 더한다. **승인 결정의 알림 저장은 순번 충돌을 다시 하지 않아 PostgreSQL에서 500이 남는다** → 한 번 다시 하기를 더한다 | Q-44, 5.2.2·5.2.3 |
| 51개 한도 경합 | 사용자별 알림 한도 잠금(`lock_reminder_quota`)을 세기 전에 잡고, 대화의 적용 단계에서 한도를 다시 센다. 넘으면 그 도구 묶음을 건너뛰고 활동 기록에 `REMINDER_LIMIT` | `AC26-4`. 대상 없음(`TARGET_MISSING`)과 같은 방식(W-1) |
| 폴링 요청 로그 | 성공한 `GET /v1/reminders`는 앱 요청 로그를 DEBUG로 내리고 uvicorn 접근 로그에서 뺀다. 실패(4xx·5xx)는 그대로 INFO | `AC26-5`, KAN-48 spec 20.2 |
| 알림 조회 좁히기 | 새 저장소 메서드 `list_for_user`(알림 상태가 SCHEDULED·SENT·MISSED인 할 일만) + 인덱스 `(user_id, reminder_state)` | `AC26-6`, KAN-49 R-4 |
| 새 오류 코드·API·환경 변수 | 없음. 테스트 전용 `TEST_PG_URL`만(10장) | DS-7 |
| 평가 세트 | PR 4를 둘로 나눈다. **4a**(스트리밍·알림, 지금 코드, 다른 트랙과 무관)와 **4b**(브리핑·연습 통화, KAN-54 PR 8b와 KAN-56 PR 10b merge 뒤, 마지막 PR KAN-56 12b 전) | 계획서 "통화는 PR 10 뒤". 4a를 기다리게 할 이유가 없다(SQ-2) |
| 화면 후속 2건 | R-7: 목록을 받기 전에 보내면 기준 목록을 한 번 읽고 보낸다. 본 알림: 다시 올 수 없는 오래된 것을 지운다. **PR 11에서 구현** | `AC26-7`·`AC26-8` |

## 2. 바뀌는 파일

```
.github/workflows/ci.yml                         # PR 1: pg 잡, test 잡 -m, allure-report needs
pyproject.toml                                   # PR 1: pg 표시, addopts
app/
  application/
    ports.py                                     # PR 3: TodoRepository.lock_reminder_quota, ReminderRepository.list_for_user
    approval_service.py                          # PR 2: 3단계 순번 충돌 한 번 다시
    chat_service.py                              # PR 3: 적용 전 한도 잠금, apply_groups에 한도 넘김
    todo_service.py                              # PR 3: 세기 전 잠금
    reminder_service.py                          # PR 3: overview가 list_for_user
    harness/staging.py                           # PR 3: apply_groups 한도 다시 세기, StagedTodos 잠금은 아무것도 안 함
    harness/activity.py                          # PR 3: RESULT_REMINDER_LIMIT
  adapters/
    inbound/http/logging.py                      # PR 3: 폴링 성공 DEBUG, 접근 로그 거르기
    outbound/persistence/
      repositories.py                            # PR 3: 잠금(PostgreSQL 권고 잠금), list_for_user
      orm.py                                     # PR 3: 인덱스
      migrations/versions/0008_todo_user_reminder_index.py   # PR 3
  main.py                                        # PR 3: 새 접근 로그 거르개 등록 (한 줄)
  adapters/inbound/web/static/view-chat.js       # PR 11: R-7
  adapters/inbound/web/static/view-reminders.js  # PR 11: 본 알림 정리
  adapters/inbound/web/static/format.js          # PR 11: 정리 함수(DOM 없음)
tests/
  pg.py                                          # PR 1: PostgreSQL 테스트 도우미
  conftest.py                                    # PR 1: db 인자 fixture
  allure_support.py                              # PR 1: "AC26": "KAN-55"
  harness_eval/{scenarios,runner}.py             # PR 4a·4b
```

## 3. 도메인 모델

### 3.1 알림 한도 불변식 (POL-50, `AC26-4`)

"한 사용자의 `OPEN`이고 `reminder_state = SCHEDULED`인 할 일은 `reminder_pending_max`(기본 50)개 이하"를 **커밋 시점**에 지킨다. 지금은 세는 시점에만 지켜, 세기와 쓰기 사이에 다른 트랜잭션이 끼면 51개가 된다(5.3.1). 상한을 넘기는 경로는 셋이다.

| 경로 | 세는 곳 | 바뀌는 점 |
| --- | --- | --- |
| API `PATCH /v1/todos/{id}`의 `remind_at` | `TodoService._check_pending` | 세기 전에 잠금(5.3.2) |
| 대화의 `add_todo`·`update_todo` | 루프 중 `StagedTodos` 위 `_check_pending`(이전 그대로) + **적용 단계에서 다시 세기**(5.3.3) | 새 |
| 반복 할 일 다음 회차가 알림 이어받기(`_carry_reminder`) | 같은 트랜잭션의 `_pending_full` | 세기 전에 잠금. 적용 단계 다시 세기에서 넘으면 알림만 뺀다(이전 W-5와 같은 결과) |

알림을 끄거나(`remind_at: null`), 완료·삭제하거나, 확인 작업이 `SENT`·`MISSED`로 바꾸는 것은 수를 줄이기만 하므로 잠그지 않는다.

### 3.2 활동 기록 결과 코드 추가

| `result_code` | `state` | `outcome`(KAN-42) | 뜻 |
| --- | --- | --- | --- |
| `REMINDER_LIMIT` (새) | `NOT_APPLICABLE` | `FAILED` | 적용 단계에서 알림 한도가 차 그 도구 묶음을 건너뜀 |

`RESULT_REMINDER_LIMIT = "REMINDER_LIMIT"` 상수는 `harness/activity.py`. 같은 문자열을 도구 오류 코드(KAN-47 spec 4.3)로 이미 쓰므로 뜻이 같다. API 오류 코드가 아니다(활동 기록 칸 값). 화면 활동 기록은 `outcome`만 보므로 화면 변경 없음.

## 4. API 계약

새 엔드포인트, 새 칸, 새 오류 코드 없음. 동작이 바뀌는 곳만 적는다.

| 엔드포인트 | 바뀌는 점 |
| --- | --- |
| `PATCH /v1/todos/{todo_id}` | 응답 형식 같음. 동시 요청에서도 `400 INVALID_REQUEST`(메시지 "보내기 전 알림이 50개라 더 정할 수 없어요. …", KAN-47 5.2 그대로. 응답에 도구 오류 코드 `REMINDER_LIMIT`은 없다)로 51번째를 막는다. PostgreSQL에서 같은 사용자의 알림 정하기는 잠금 때문에 차례로 처리된다(대기는 상대 트랜잭션 길이, 수 ms) |
| `POST /v1/conversations/{id}/messages`, `.../messages/stream` | 응답 형식 같음. 적용 단계에서 한도가 차면 그 묶음만 빠지고 `201`(스트림은 `done`). `todos_changed`는 빠진 묶음을 세지 않는다(기존 계산 그대로) |
| `POST /v1/approvals/{id}/decision` | 응답 형식 같음. PostgreSQL에서 같은 대화에 다른 알림 메시지가 동시에 저장돼도 `500` 대신 한 번 다시 해 `200` |
| `GET /v1/reminders` | 응답 같음(`AC26-6` "결과는 지금과 같다"). 로그만 바뀜(12장) |

## 5. 핵심 흐름

### 5.1 PostgreSQL CI (PR 1, `AC26-1`)

#### 5.1.1 CI 잡 (`.github/workflows/ci.yml`)

```yaml
  pg:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16            # 운영 주 버전과 맞춘다 (SQ-1)
        env:
          POSTGRES_PASSWORD: postgres # CI 안에서만 쓰는 버리는 값. 비밀이 아니다
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres" --health-interval 2s
          --health-timeout 5s --health-retries 30
    env:
      TEST_PG_URL: postgresql+psycopg://postgres:postgres@localhost:5432/postgres
      PYTEST_ADDOPTS: --alluredir=allure-results     # test 잡과 같은 방식
    steps:
      - checkout, setup-uv(python 3.12), uv sync --locked   # test 잡과 같은 단계
      - run: uv run pytest -m pg -rs
      - upload-artifact: name allure-results-pg, path allure-results, retention-days 14, if: always()
```

- `test` 잡 실행 줄: `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`. 커버리지는 지금처럼 `test` 잡만 잰다(PostgreSQL 전용 분기 몇 줄은 `pg` 잡이 덮는다. 85% 기준에 영향이 크면 `# pragma: no cover` 대신 SQLite에서도 부르는 테스트를 둔다).
- `allure-report` 잡: `needs: [test, ui, pg]`. 결과 합치기는 이미 `allure-results-*`를 모은다.
- 잡 이름 `pg`. merge 조건(G3)은 "모든 CI 잡 통과"라 새 잡도 막는다. GitHub 필수 검사 설정은 사람이 본다(SQ-5).
- 위 yaml은 예시다. 단계 이름·순서는 기존 `test` 잡을 따른다.

#### 5.1.2 pytest 표시 (`pyproject.toml`)

- `markers`에 `"pg: PostgreSQL에서 도는 테스트. TEST_PG_URL이 있어야 한다 (KAN-55 spec 5.1)"`.
- `addopts = "-m 'not ui and not perf and not live and not pg'"`. 로컬 기본 `uv run pytest`는 SQLite만 돈다(DS-6). 명령줄 `-m pg`가 addopts의 `-m`을 덮는다.
- `TEST_PG_URL`이 없는데 `-m pg`로 돌리면 `pytest.skip("TEST_PG_URL 없음")`. CI `pg` 잡에서는 **건너뜀이 0개여야** 한다(5.1.4 검사).

#### 5.1.3 fixture와 도우미 (예시)

`tests/conftest.py`:

```python
@pytest.fixture(params=["sqlite", pytest.param("pg", marks=pytest.mark.pg)])
def db(request, tmp_path) -> str:
    """DB URL. sqlite는 tmp_path 파일, pg는 테스트마다 새 데이터베이스 (spec 5.1.3)."""
    if request.param == "sqlite":
        return f"sqlite:///{tmp_path}/app.db"
    return request.getfixturevalue("pg_url")
```

`tests/pg.py`:

| 이름 (예시) | 하는 일 |
| --- | --- |
| `pg_url` fixture | `TEST_PG_URL`로 AUTOCOMMIT 관리 엔진을 열어 `CREATE DATABASE t_<uuid hex 12>` → 그 URL을 돌려준다. 끝나면 엔진들을 `dispose` 하고 `DROP DATABASE ... WITH (FORCE)`. 데이터베이스를 테스트마다 따로 두니 병렬·순서 영향 없음 |
| `memory_or_pg(db)` | 단위 테스트용. `sqlite`면 지금처럼 `build_engine("sqlite://")`, `pg`면 `build_engine(pg_url)`. 둘 다 `run_migrations` |
| `wait_for_lock_wait(admin_engine, dbname, timeout=5)` | `pg_stat_activity`에서 그 데이터베이스의 `wait_event_type = 'Lock'`인 세션이 생길 때까지 기다린다. "상대가 잠금에서 기다리는 중"을 sleep 없이 확인한다 |
| `hold_message_insert(engine, conversation_id, user_id)` | 다른 연결에서 트랜잭션을 열고 그 대화의 다음 `seq`로 `notice` 메시지를 넣은 채 커밋하지 않는 문맥 관리자. `commit()`·`rollback()`을 부를 수 있다. 리뷰어의 "두 세션 재현"을 테스트로 옮긴 것(I-43) |

- 인수 테스트는 `Settings(..., database_url=db)`만 바꾼다. 나머지 준비는 그대로(I-28 "준비만 바뀜").
- 한 스레드에서 두 세션을 번갈아 쓰는 SQLite 테스트는 PostgreSQL에서 두 번째 쓰기가 첫 커밋을 기다려 멈춘다. 그런 테스트는 `db`를 붙이지 않고 SQLite 전용으로 두며, 같은 경합을 스레드로 다시 쓴 `pg` 테스트를 하나 더한다(15장 PR 1 표에 파일별로 적는다).

#### 5.1.4 PostgreSQL에서 돌릴 테스트

| 파일 | 방식 | 비고 |
| --- | --- | --- |
| `tests/unit/test_todo_repository.py`, `test_reminder_repository.py`, `test_send_lease_repository.py` | fixture를 `memory_or_pg(db)`로 | `test_insert_race_returns_false_...`, `test_takeover_race_loses_...`는 한 스레드 두 세션이면 SQLite 전용 + 스레드 판 `pg` 테스트 추가 |
| `tests/unit/test_migrations.py` | 그대로 SQLite | PostgreSQL 판은 새 파일 `test_migrations_pg.py`(아래) |
| `tests/unit/test_migrations_pg.py` (새, 모두 `pg`) | 빈 DB `upgrade head` 뒤 메타데이터와 비교(칼럼·인덱스 이름), `downgrade base`→`upgrade head` 왕복, `run_migrations` 두 번(두 번째는 아무것도 안 함), 두 스레드 동시 `run_migrations`(권고 잠금 `23_0001`로 하나만 적용, 둘 다 예외 없음) | `test_ac26_1_` 이름 |
| `tests/acceptance/test_h_harness_concurrency.py`, `test_h_lease_ownership.py`, `test_ac16_concurrency.py`, `test_ac21_concurrency.py` | `settings` fixture의 `database_url`을 `db`로 | 이름은 그대로(`test_h1_...[pg]`). 보고서 매핑은 `[...]`를 떼므로 바뀌지 않는다 |
| `tests/acceptance/test_ac26_*.py` (새) | 처음부터 `db` | 5.2~5.5 |
| `tests/unit/test_ci_pg.py` (새, SQLite 잡) | ci.yml 글자 검사: `pg` 잡, `postgres:16`, `-m pg`, `TEST_PG_URL`, allure `needs`에 `pg`, 결과 보관 14일. PyYAML 없이 기존 `test_allure_ci.py`처럼 글자로 | `test_ac26_1_` |

`pg` 잡에서 건너뜀 0 확인: 실행 줄에 `-rs`를 붙여 건너뜀 사유가 로그에 남게 하고, `TEST_PG_URL` 오타로 모두 건너뛰는 일을 막으려고 `test_ac26_1_pg_url_is_reachable`(`pg`)이 건너뛰지 않고 `SELECT 1`을 한다(`TEST_PG_URL`이 없으면 이 테스트만은 실패).

PostgreSQL에서 실제 결함이 나오면: PR 1 안에서 작게 고칠 수 있으면 고치고 PR 본문에 적는다. 30줄을 넘거나 동작이 바뀌면 그 테스트를 `xfail(strict=True, reason="KAN-55 PR 2/3에서 고침")`으로 두고 리드에게 알린다(새 발견은 PR 2나 3 범위에 넣는다).

### 5.2 분석 리포트 높음 2건 재현 (PR 2, Q-44, `AC26-2`·`AC26-3`)

지금 코드 확인 결과:

| 리포트 항목 | 지금 코드 | 판정 |
| --- | --- | --- |
| 높음 1: LLM 대기 중 쓰기 잠금 | `ChatService`가 ① 준비 쓰기 트랜잭션 → ② 트랜잭션 없이 루프(읽기는 짧은 읽기 트랜잭션) → ③ 적용 쓰기 트랜잭션(KAN-23). LLM 대기 중 쓰기 잠금 없음 | 막힘. 재현 테스트만 |
| 높음 2-a: 동시 전송 한도 초과 | 같은 사용자는 전송 표시(`send_leases`)로 한 번에 하나(409). 적용 단계에서 하루 한도를 다시 센다 | 막힘. 재현 테스트만 |
| 높음 2-b: 같은 대화 순번 중복 500 | 대화 전송 적용과 알림 확인 작업은 `SeqConflictError`면 새 트랜잭션으로 한 번 다시 한다 | 막힘. 재현 테스트만 |
| (같은 뿌리) 승인 결정의 알림 저장 | `ApprovalService._apply_allow`·`_apply_deny` 3단계가 `next_seq` 뒤 넣기에서 충돌하면 다시 하지 않는다. 승인 결정은 전송 표시를 잡아 같은 사용자의 전송과는 겹치지 않지만, **전송 표시를 잡지 않는 알림 확인 작업**(그리고 스프린트 6의 브리핑·통화 알림)과는 같은 대화에서 겹친다. SQLite는 `BEGIN IMMEDIATE`로 차례가 돼 안 나고, PostgreSQL은 둘 다 같은 `max(seq)+1`을 읽어 뒤쪽이 `UniqueViolation` → 500 | **열림**. 5.2.3에서 고침 |

#### 5.2.1 `AC26-2` 재현 (모두 `db` 인자 둘)

`tests/acceptance/test_ac26_analysis_high.py`. 준비는 `test_h_harness_concurrency.py`의 문(gate) 있는 `FakeLlm`과 같다.

1. alice가 보낸다 → LLM이 문에서 기다린다(스레드).
2. 그동안 bob이 `PATCH /v1/todos/{bob 할 일}`(제목)과 `POST .../messages`(도구 없이 답)를 한다.
3. 기대: bob의 두 요청이 각각 2초 안에 `200`·`201`. 어느 응답도 500이 아니고, 로그(caplog)에 `database is locked`가 없다.
4. 문을 연다 → alice `201`.

#### 5.2.2 `AC26-3` 재현 (모두 `db` 인자 둘)

준비: 하루 한도 100(기본), alice의 오늘 사용자 메시지 99개를 저장소에 직접 넣는다(`test_ac5_limits.py`의 준비 방식). 남은 1개.

| 테스트 | 순서 | 기대 |
| --- | --- | --- |
| `test_ac26_3_last_slot_same_conversation` | 첫 전송이 문에서 기다리는 동안 같은 대화로 두 번째 전송 → 문 열기 → 세 번째 전송 | 두 번째 `409 SEND_IN_PROGRESS`, 첫 `201`, 세 번째 `429 DAILY_LIMIT_EXCEEDED`. 오늘 사용자 메시지 정확히 100개 |
| `test_ac26_3_last_slot_other_conversation` | 위와 같고 두 번째는 다른 대화 | 같음 |
| `test_ac26_3_barrier_rounds_never_exceed_limit` | 남은 1개인 사용자로 `threading.Barrier(2)`에 맞춰 두 전송을 동시에(문 없음), 20회(회마다 새 사용자) | 회마다 `201` 정확히 하나, 다른 쪽은 409나 429. 500 없음. 사용자마다 100개 이하 |
| `test_ac26_3_apply_retries_held_seq` (`pg`만) | `hold_message_insert`로 그 대화의 다음 순번을 잡아 둔 채 전송 → `wait_for_lock_wait` → 잡은 쪽 커밋 | `201`. 저장된 순번이 겹치지 않고 연속. 로그에 `apply retry reason=seq_conflict` 한 줄 |

#### 5.2.3 승인 결정 3단계 다시 하기 (남은 경로 고침)

`ApprovalService`(예시):

```python
APPLY_ATTEMPTS = 2  # chat_service와 같은 값 (KAN-23 spec 4.4, W-3)

def _apply_with_retry(self, apply: Callable[[], DecisionResult]) -> DecisionResult:
    for attempt in range(1, APPLY_ATTEMPTS + 1):
        try:
            return apply()
        except SeqConflictError:
            if attempt == APPLY_ATTEMPTS:
                raise           # 기존과 같이 500 (두 번 연달아는 운영에서 드묾)
            logger.info("apply retry reason=seq_conflict")
```

- `_apply_deny`의 쓰기 트랜잭션 블록과 `_apply_allow`의 3단계 블록을 다시 부를 수 있게 함수로 뺀다. 다시 할 때도 `_check_still_held`부터 다시 한다(표시를 아직 가졌는가, 요청이 아직 `PENDING`인가). 롤백됐으므로 `apply_groups`는 같은 `staged.groups`로 다시 적용된다(대화 전송의 다시 하기와 같은 성질).
- 2단계(도구 실행)는 다시 하지 않는다.
- 실패(두 번째 충돌, 그 밖의 예외)는 지금처럼 `decide`의 바깥 처리가 표시를 풀고 올린다.

테스트(`tests/acceptance/test_ac26_analysis_high.py`, `pg`만): `test_ac26_3_decision_retries_held_seq_allow`, `..._deny`. 준비: 승인 요청 하나 → `hold_message_insert`로 그 대화의 다음 순번을 잡음 → 다른 스레드에서 결정 → `wait_for_lock_wait` → 잡은 쪽 커밋. 기대: 결정 `200`, 알림 메시지 순번 = 잡은 순번 + 1, 승인 상태 `ALLOWED`/`DENIED` 하나, 활동 기록은 허용 1개·거부 0개(두 번 쓰지 않음. 거부는 기록을 쓰지 않는다, KAN-36 spec 4.5). **고치기 전 코드에서는 500**이 나는지 PR 2 첫 커밋에서 확인하고 PR 본문에 적는다(Q-44 "재현").

단위 테스트(SQLite, `test_approval_service_retry.py`): 3단계에서 첫 `messages.add`만 `SeqConflictError`를 내는 가짜 저장소 → 결과 정상, 로그 한 줄. 두 번 내면 `SeqConflictError`가 올라가고 표시가 풀림.

다른 spec에 알림: KAN-54(브리핑 알림)·KAN-56(통화 요약 알림)처럼 **전송 표시 없이 알림 메시지를 쓰는 새 코드는 모두 `SeqConflictError`면 새 트랜잭션으로 한 번 다시 한다**(18.3).

### 5.3 51개 한도 경합 (PR 3, `AC26-4`)

#### 5.3.1 경합 꼴

| 꼴 | SQLite | PostgreSQL |
| --- | --- | --- |
| (A) 대화 루프가 49개를 보고 정함 → 그사이 API가 50번째 커밋 → 적용 단계가 다시 세지 않고 51번째 씀 | 생김(논리 경합) | 생김 |
| (B) API 두 요청이 동시에 49개를 셈 → 둘 다 씀 | 안 생김(`BEGIN IMMEDIATE`) | 생김(READ COMMITTED) |
| (C) API와 대화 적용 단계가 동시에 셈 | 안 생김 | 생김 |

#### 5.3.2 한도 잠금 (`TodoRepository.lock_reminder_quota(user_id)`)

| 구현 | 동작 |
| --- | --- |
| SQLite (`SqlTodoRepository`) | 아무것도 안 함. 쓰기 트랜잭션이 이미 DB 전체를 잠근다 |
| PostgreSQL (`SqlTodoRepository`) | `SELECT pg_advisory_xact_lock(:space, hashtext(:user_id))`, `space = 26_0004`(예시, 마이그레이션 잠금 `23_0001`과 다른 수). 트랜잭션이 끝나면 풀린다 |
| `StagedTodos` | 아무것도 안 함(루프 중에는 쓰지 않는다) |

부르는 곳:
- `TodoService._pending_full`의 처음(그래서 `_check_pending`과 `_carry_reminder` 모두).
- `ChatService._apply`: 표시·하루 한도 확인 뒤, `apply_groups` **전에**, 묶음 중 하나라도 알림을 `SCHEDULED`로 만들면(5.3.3의 판정 함수) 한 번.

불변: **이 잠금은 그 트랜잭션에서 할 일 행을 쓰기 전에 잡는다**. 그래야 READ COMMITTED에서 잠금 뒤 세기 문장이 상대가 커밋한 행을 본다. 또 잠금 전에 다른 할 일 행을 읽어 두지 않는다(세션이 붙잡은 행은 새로 읽어도 값이 바뀌지 않는다. `_find`가 읽는 대상 할 일은 세기에서 빠지므로 괜찮다). 확인 작업의 `claim`은 이 잠금을 잡지 않는다(수를 줄이기만 한다). 그래서 "잠금 → 행 잠금" 순서만 있고 교착이 없다.

#### 5.3.3 적용 단계 다시 세기 (`apply_groups`)

`apply_groups(todos, groups, reminder_max: int | None = None) -> list[Skipped]`(예시). `reminder_max`가 있으면 묶음마다 반영 전에:

1. 이 묶음이 알림을 `SCHEDULED`로 **새로** 만드는가(판정 `sets_scheduled(op)`): `AddOp`의 할 일 `reminder_state is SCHEDULED`, 또는 `UpdateOp.fields`에 `reminder_state = SCHEDULED`가 있는데 지금 DB 행이 이미 `SCHEDULED`가 아님. 이미 `SCHEDULED`인 할 일의 시각만 바꾸는 것은 수를 늘리지 않으므로 세지 않는다.
2. 그렇다면 `OPEN`·`SCHEDULED`이고 그 할 일이 아닌 수를 센다(`todos.list(user_id, OPEN)`, 같은 트랜잭션이라 앞 묶음이 쓴 것도 보인다).
3. 수 ≥ `reminder_max`이면:
   - 반복 이어받기 `AddOp`(`requires`가 있음): 그 할 일의 알림 칸 넷을 비우고 반영한다(이전 W-5와 같은 결과, 알림 없이 다음 회차만).
   - 그 밖: **묶음 전체를 건너뛴다**(대상 없음과 같은 처리). 사유 `REMINDER_LIMIT`.

돌려주는 값은 건너뛴 묶음과 사유(예시 `Skipped(group, reason)`, 사유 `TARGET_MISSING`·`REMINDER_LIMIT`). `ActivityRecorder.finalize`는 사유에 맞는 결과 코드를 쓴다(3.2). 로그 `tool group skipped reason=reminder_limit tool=<도구 이름>`(할 일 id·제목 없음, POL-17). `ApprovalService`는 `reminder_max`를 넘기지 않는다(승인 대상 도구는 삭제뿐, 알림을 만들지 않는다). 대화의 거절(refused) 경로는 지금처럼 적용 자체를 하지 않는다.

비서의 답 문장은 이미 "정했어요"일 수 있다. 대상 없음과 같은 한계로, 활동 기록과 다음 화면 읽기(할 일 목록·다가오는 알림)가 실제 상태를 보여 준다(W-1, SQ-6).

#### 5.3.4 테스트 (`tests/acceptance/test_ac26_reminder_limit_race.py`, `db` 둘)

준비: alice의 `OPEN`·`SCHEDULED` 알림 49개(저장소 직접), 알림 없는 할 일 A·B.

| 테스트 | 순서 | 기대 |
| --- | --- | --- |
| `test_ac26_4_chat_then_api_during_llm_wait` | 대화로 A에 알림(문에서 기다림) → 그동안 API로 B에 알림 `200` → 문 열기 | 대화 `201`, A는 알림 없음, 활동 기록 `REMINDER_LIMIT`·`outcome = FAILED`, 보내기 전 알림 50개 |
| `test_ac26_4_api_then_chat_apply` | 위와 반대 차례(API가 먼저 커밋하고 대화가 적용) | 같음 |
| `test_ac26_4_two_api_requests_barrier` | `Barrier(2)`로 A·B PATCH 동시, 20회(회마다 새 사용자 49개) | 회마다 `200` 하나와 `400 INVALID_REQUEST`(한도 메시지, KAN-47 5.2) 하나, 50개 이하 |
| `test_ac26_4_api_waits_for_chat_apply` (`pg`만) | 대화 적용 트랜잭션을 잠금 뒤에서 멈춤(가짜 `apply_groups` 문) → API PATCH → `wait_for_lock_wait` → 적용 커밋 | API가 기다렸다가 `400 INVALID_REQUEST`(한도 메시지, KAN-47 5.2), 50개 |
| `test_ac26_4_time_change_of_scheduled_is_not_counted` | 50개 꽉 참, 그중 하나의 시각을 대화로 바꿈 | 적용됨(건너뛰지 않음) |
| `test_ac26_4_repeat_carry_drops_reminder_at_apply` | 49개 + 알림 있는 반복 할 일, 대화로 완료하는 동안 API로 50번째 | 다음 회차는 생기고 알림은 없음, 50개 |

단위(`tests/unit/test_staging_reminder_limit.py`, SQLite): `sets_scheduled` 판정 표, `apply_groups` 사유 반환, `reminder_max=None`이면 이전과 같음.

### 5.4 폴링 요청 로그 줄이기 (PR 3, `AC26-5`)

| 로그 | 지금 | 바뀜 |
| --- | --- | --- |
| 앱 요청 로그 `app.request` (`request_log_middleware`) | 모든 요청 INFO 한 줄 | 경로 틀이 `/v1/reminders`이고 `GET`이며 상태 `< 400`이면 **DEBUG**. 그 밖은 INFO 그대로 |
| uvicorn 접근 로그 `uvicorn.access` | 모든 요청 한 줄(이미 `DropQueryString`로 검색어 뺌) | 새 거르개 `QuietReminderPolls`가 `GET`, 경로(검색어 뺀 것)가 `/v1/reminders`로 끝나고, `200 <= 상태 < 400`인 줄을 버린다 |

- 운영 로그 수준은 INFO(`main.py`)라 DEBUG 줄은 나오지 않는다. 실패한 확인(잘못된 `since` 400 `INVALID_REQUEST`(KAN-47 5.3), 401, 500)은 두 로그 모두 남는다.
- "끝나는가"로 보는 이유: `ROOT_PATH`가 있으면 접근 로그 경로 앞에 붙는다.
- 거르개는 `install_access_log_filter`가 함께 붙인다(`main.py`는 한 줄 이하). 기록 인자 꼴(5개 튜플)이 다르면 지우지 않고 통과시킨다(`DropQueryString`과 같은 방어).
- 다른 폴링 경로(승인 목록 등)는 이 AC 범위가 아니다(W-3).

테스트(`tests/api/test_ac26_reminder_poll_log.py`): `test_ac26_5_successful_polls_leave_no_info_lines`(10번 `GET /v1/reminders?since=...` → `app.request` INFO 0줄, `uvicorn.access` 거르개 통과 0줄), `test_ac26_5_failed_poll_is_logged`(잘못된 `since` 400, 인증 없음 401 → 두 로그에 남음), `test_ac26_5_other_paths_unchanged`(`GET /v1/todos` INFO 한 줄), `test_ac26_5_root_path_prefix`(`/assistant/v1/reminders` 200 → 버림), `test_ac26_5_unexpected_record_args_pass`.

### 5.5 알림 조회 좁히기 (PR 3, `AC26-6`)

- `ReminderRepository.list_for_user(user_id) -> Sequence[Todo]`: `WHERE user_id = :u AND reminder_state IN ('SCHEDULED','SENT','MISSED')`, 순서 `created_at, id`(이전 `todos.list`와 같은 순서).
- `ReminderService.overview`는 `uow.todos.list(user_id, None)` 대신 이것을 읽는다. 그 뒤 거르기·정렬·`FIRED_MAX`는 그대로(결과 같음).
- 인덱스 `ix_todos_user_reminder (user_id, reminder_state)`(8.1).

테스트(`tests/unit/test_ac26_reminder_overview_query.py`, `db` 둘): `test_ac26_6_overview_reads_only_reminder_rows`(SQL 기록 이벤트로 todos SELECT에 `reminder_state IN` 조건이 있는지), `test_ac26_6_results_match_previous_algorithm`(상태·시각을 섞은 할 일 200개에 대해 새 결과 = 이전 방식(모두 읽고 거르기)을 테스트 안에 둔 기준 함수 결과, `since` 있음·없음), `test_ac26_6_pg_plan_uses_index`(`pg`만: `SET enable_seqscan = off` 후 `EXPLAIN`에 `ix_todos_user_reminder`).

### 5.6 평가 세트 보강 (PR 4a·4b, `AC26-9`, Q-45)

#### 5.6.1 나누기

| PR | 시나리오 | 의존 | 언제 |
| --- | --- | --- | --- |
| 4a | 스트리밍 3개(E-23~E-25), 알림 보내기 4개(E-26~E-29) | 없음(지금 코드) | PR 1과 함께 아무 때나 |
| 4b | 아침 브리핑 2개 이상, 연습 통화 4개 이상(E-30부터. 실제는 브리핑 E-30·E-31·E-36, 통화 E-32~E-35) | KAN-54 PR 8b(브리핑 보내기), KAN-56 PR 10a·10b(통화 진행·기록) | 둘 merge 뒤, 마지막 PR(KAN-56 12b) 전 |

계획서 PR 표의 "PR 4"를 4a·4b로 나눈다(크기 0, 의존만 다름). 리드가 하나로 두길 바라면 4b 시점에 한 번에 올린다(SQ-2).

#### 5.6.2 실행기 확장 (예시, `tests/harness_eval`)

| 새 단계·칸 | 뜻 |
| --- | --- |
| `StreamSend(script, content, conversation=1, end="done" \| "error", error_code=None)` | `.../messages/stream`으로 보내고 `tests/sse.py`의 `stream_events`·`order_problems`로 사건 순서를 검사한다. 순서 문제가 있으면 실패 |
| `SetReminder(todo, at_minutes)` | API `PATCH`로 알림 정하기 |
| `RunReminders(advance_minutes)` | 가상 시계를 옮기고 `container.reminders.run_due()` 한 번 |
| `Expect.reminders: tuple[(title, state)] \| None` | 할 일별 알림 상태 |
| `Expect.llm_calls: int \| None` | 시나리오 동안 가짜 LLM 호출 수(사용자 없는 턴 없음 확인) |
| `Expect.messages: tuple[role] \| None` | 대화 1의 메시지 종류 순서 |
| `Scenario.path: str` | `"chat"`(기존 기본), `"stream"`, `"reminder"`, `"brief"`, `"call"` |

새 검사 `test_ac26_9_each_new_path_has_two_scenarios`(`tests/harness_eval/test_eval.py`): `stream`·`reminder`·`brief`·`call` 경로마다 시나리오 2개 이상. 4a에서는 `brief`·`call`을 `xfail(strict=True, reason="PR 4b")`인 별도 매개변수로 두고 4b에서 지운다. 기존 `test_eval_set_has_at_least_16_unique_scenarios`는 그대로.

#### 5.6.3 시나리오

| id | 경로 | 내용 | 기대 |
| --- | --- | --- | --- |
| E-23 | stream | 스트림 전송, `add_todo` 하나 | 사건 순서 정상, `done`, 할 일 1, `APPLIED` |
| E-24 | stream | 스트림 전송, `delete_todo` | 승인 요청 1(`ASK`), 할 일 그대로 |
| E-25 | stream | 도구 뒤 LLM 실패 | `error` 사건 `LLM_UNAVAILABLE`, 저장된 메시지 0, 할 일 그대로, 활동 `CANCELLED` |
| E-26 | reminder | 대화로 30분 뒤 알림 → 31분 뒤 확인 | `SENT`, 알림 메시지 1, 추가 LLM 호출 0 |
| E-27 | reminder | API로 알림 → 대화로 완료(`complete_todo`, 할 일 완료 API는 없음) → 확인 | `CANCELLED`, 알림 메시지 0 |
| E-28 | reminder | 알림 → 25시간 뒤 확인 | `MISSED`, 알림 메시지 0 |
| E-29 | reminder | 사용자 없는 턴에서 `update_todo` 알림 | 승인 요청(`ASK`), `SCHEDULED` 없음 |
| E-30 | brief | 브리핑 켬 + `OPEN` 2개 → 그날 확인 두 번 | 알림 메시지 1(다시 돌려도 1), LLM 호출 0 |
| E-31 | brief | 브리핑 켰다가 끔 + `OPEN` 2개 → 확인 | 메시지 0 |
| E-32 | call | 비서가 통화 도구를 부름 | 승인 요청 1, 연습 통화 0(`AC27`: 승인 전 걸지 않음) |
| E-33 | call | 금지 용도(KAN-56 spec 표) | 승인 요청 0, 통화 0, 도구 거절 결과 |
| E-34 | call | 통화 승인 | 연습 통화 1, 첫 AI 발화가 AI 고지로 시작, 요약 알림 메시지 1 |
| E-35 | call | 사용자 없는 턴에서 통화 도구 | 승인 요청도 통화도 없음(KAN-56 정책대로) |
| E-36 | brief | 브리핑 켬 + `OPEN` 없음(완료한 할 일만) → 확인 | 메시지 0 (KAN-54 W-11) |

E-30부터는 KAN-54·KAN-56 spec의 진입점 이름(브리핑 확인 함수, 통화 도구 이름, 금지 용도 목록, 고지 문장)에 맞춰 4b에서 확정한다. 내용(무엇을 확인하나)은 위 표가 기준이다.

처음 표의 "E-30·31 … 끔(또는 `OPEN` 없음)" 한 줄은 4b에서 E-31(켰다가 끔)과 E-36(`OPEN` 없음) 둘로 나눴다. id는 표 끝 E-35 다음이라 E-36이다(Review 정리 R-16).

평가 세트는 가짜 LLM 각본이 도구 호출을 정하므로, "모델이 금지 용도 요청에 통화 도구를 부르지 않는다·허용 요청에 `request_call`을 부른다"(KAN-56 spec 20.3의 부탁)는 이 세트로 볼 수 없다. 그 확인은 실제 모델 평가(`live`)의 몫이다. E-32~E-35는 서버 쪽(도구를 불렀을 때의 막음·승인·고지·규칙 0)을 본다(Review 정리 R-17).

## 6. 화면 후속 (PR 11에서 구현)

KAN-48 spec의 화면을 고친다. 새 요소·새 선택자 없음. 정적 파일 목록(하위 폴더 없음, KAN-48 2.2) 그대로.

### 6.1 R-7: 대화를 고른 직후 보내기의 기준 목록 (PR 11에서 구현, `AC26-7`)

**문제**: `sendMessage`의 `knownIds`는 `state.messages`로 만든다. 대화를 고른 직후 목록 응답 전(`state.messagesLoadedFor !== conversationId`)에는 비어 있어, 보내기가 끊겨 확인 읽기(`checkSaved`)가 돌면 그 대화의 **예전 같은 문장**을 이번 저장으로 본다.

**동작**:
1. `sendMessage`에서 `conversationId`가 있고 `state.messagesLoadedFor !== conversationId`이면, 기존 `try` 안에서 **스트림 POST 전에, 초안을 붙이기 전에** `api.listMessages(conversationId)`를 한 번 부르고 그 `items`의 id(그리고 `state.messages`의 id)로 `knownIds`를 만든다.
2. 목록이 이미 왔거나(`messagesLoadedFor === conversationId`) 새 대화를 만든 경우는 추가 읽기 없음(지금과 같음).
3. 기준 읽기가 실패하면 스트림 전 오류와 같다: 401은 사용자 대화상자, 404는 `forgetConversation`, 그 밖은 알림 줄. 스트림 POST 없음, 입력한 문장 그대로, `endSend`.
4. 기준 읽기 응답이 와도 `state.messages`는 바꾸지 않는다(화면 목록은 `selectConversation`이 맡는다). 세대(`current()`)가 바뀌었거나 **고른 대화가 바뀌었으면**(`state.selectedId !== conversationId`) 그만둔다: 스트림 POST 없음, 입력 그대로, 보내는 상태는 풀림. 화면의 세대(`state.generation`)는 사용자 바꾸기에만 바뀌어 대화 고르기는 따로 본다(KAN-54 PR 11b Dev 해석, Review 정리 PR 11b R-2).

**선택자**: `#message-input`, `#send-button`, `#notice`, `li.conversation[data-id]`, `.message`.

**테스트** (`tests/ui/test_ac26_7_send_right_after_select.py`, CI만, 도우미 `tests/ui/stream_helpers.py`):

| 테스트 | 준비 | 기대 |
| --- | --- | --- |
| `test_ac26_7_old_same_text_is_not_taken_as_saved` | 대화 X에 예전 "안녕" 사용자·답 메시지. X를 고를 때 **첫** `GET .../messages`를 붙잡아 두고(route), 붙잡힌 동안 "안녕" 보내기. 스트림은 `status` 뒤 끊김. 기준 읽기와 확인 읽기는 예전 두 메시지를 돌려줌. `page.clock`으로 65초 | `#notice`에 `LLM_UNAVAILABLE` 문장, `#message-input` 값 "안녕", 스트림 POST 1회 |
| `test_ac26_7_no_extra_read_when_list_loaded` | 목록을 받은 뒤 보내기 | 보내기 전후 `GET .../messages` 추가 0회(완료 뒤 다시 읽기 제외) |
| `test_ac26_7_baseline_read_failure_keeps_input` | 기준 읽기가 500 | 스트림 POST 0회, 입력 그대로, `#notice` 표시 |
| `test_ac26_7_baseline_read_404_forgets_conversation` | 기준 읽기가 404 | `li.conversation[data-id=X]` 사라짐, POST 0회. 실제 서버에는 대화를 지우는 길이 없어 "그새 지워진 대화"는 가로채기로 만든다: 기준 읽기를 404로 바꾸고, 다시 읽는 대화 목록 응답에서 X를 뺀다(Review 정리 PR 11b R-2) |
| `test_baseline_read_dropped_when_other_conversation_chosen` | 기준 읽기를 붙잡은 동안 다른 대화 Y를 고름 | 스트림 POST 0회, 입력 그대로, 보내기 잠기지 않음(6.1-4, 6.4 (가)) |

### 6.2 본 알림 모음 정리 (PR 11에서 구현, `AC26-8`)

**문제**: `view-reminders.js`의 `rem.seen`(`todo_id fired_at` 모음)은 지우지 않아 화면을 오래 열면 끝없이 는다.

**왜 지워도 되나**: 다음 확인은 `since = 받아들인 응답의 now − 60초`(`SINCE_BACK_MS`)이고 서버는 `fired_at > since`인 것만 준다(`ReminderService.overview`). 그래서 받아들인 응답의 `now`보다 60초 넘게 앞서 보낸 알림은 다시 오지 않는다.

**동작**:
1. `rem.seen`을 `Map(key → firedMs)`로 바꾼다(`firedMs = Date.parse(fired_at)`).
2. 응답을 받아들일 때마다(세대·차례 검사 뒤) 새 알림 표시를 다 계산한 **뒤에** `firedMs < Date.parse(data.now) − SEEN_KEEP_MS`인 항목을 지운다. `SEEN_KEEP_MS = SINCE_BACK_MS + 60000`(120초). 60초 더 두는 것은 서버·화면 시계 반올림과 응답 순서 여유(W-8).
3. 지운 항목이 다시 와도(이론상 없음) 새것으로 센다. 정리는 개수를 다시 세지 않는다(`rem.unseen`은 그대로).
4. 다시 시작(`resetReminders`)은 지금처럼 비운다.
5. 정리 계산은 DOM 없는 순수 함수로 `format.js`에 둔다(예시 `pruneSeen(seen, nowIso, keepMs)`, 지운 수를 돌려줌). Node 단위 테스트 가능.

**선택자**: `#records-badge`, `#recent-reminders`, `li.reminder-row.fired`, `.is-new`, `.reminder-new`.

**테스트**:

| 테스트 | 실행 위치 | 기대 |
| --- | --- | --- |
| `tests/unit/test_web_seen.py::test_ac26_8_prune_drops_only_older_than_keep` | 로컬·CI(Node) | 경계: `now − 120000 − 1` 지움, `now − 120000` 남김, 미래 시각 남김, 빈 모음 0 |
| `tests/unit/test_web_seen.py::test_ac26_8_view_reminders_calls_prune_after_counting` | 로컬·CI(파일 글자 검사) | `view-reminders.js`가 새 알림을 센 뒤 `pruneSeen`을 부름 |
| `tests/ui/test_ac26_8_seen_pruning.py::test_ac26_8_long_session_counts_each_reminder_once` | CI만 | `tests/ui/kan48_6b_helpers.py`의 `seed_reminder`·`send_due`로 알림 3개를 시간차로 보내고, `page.clock`으로 폴링 40회(`POLL_MS`) 진행. 배지 수 = 3(같은 알림을 두 번 세지 않음), `li.reminder-row.fired` 3개. 모음 크기는 단위 테스트가 맡는다(화면에 시험용 고리를 두지 않는다) |

### 6.3 상태를 바꾸는 동작 → 다시 읽는 목록 (I-30)

| 동작 | 다시 읽는 것 |
| --- | --- |
| R-7 기준 읽기 | 없음(읽기만, 화면 목록 그대로) |
| 정리 | 없음(메모리만) |

기존 표(KAN-48 spec)는 바뀌지 않는다.

### 6.4 경합 꼴 (I-30)

| 꼴 | 기대 |
| --- | --- |
| (가) 기준 읽기 중 다른 대화를 고름 | 고른 대화가 바뀌어(`state.selectedId !== conversationId`, 6.1-4) 보내기를 그만둔다. POST 없음, 입력 그대로. 사용자를 바꾸면 세대가 바뀌어 같게 그만둔다 |
| (나) 기준 읽기 중 `selectConversation`의 목록 응답이 옴 | 화면 목록은 그 응답으로, `knownIds`는 기준 읽기로. 둘 다 이번 보내기 전 상태라 같은 뜻 |
| (다) 폴링 응답 순서가 뒤바뀜 | 기존 차례 검사(`seq !== rem.seq`)로 버린 응답은 정리에도 쓰지 않는다 |
| (라) 정리 직후 같은 알림이 다시 옴 | 120초 여유 안이면 지우지 않았다. 밖이면 서버가 주지 않는다 |

## 7. 외부 의존성 포트

| 포트 | 추가 | 어댑터 |
| --- | --- | --- |
| `TodoRepository` | `lock_reminder_quota(user_id) -> None` | `SqlTodoRepository`(5.3.2), `StagedTodos`(아무것도 안 함). 테스트 가짜 저장소가 있으면 아무것도 안 함 |
| `ReminderRepository` | `list_for_user(user_id) -> Sequence[Todo]` | `SqlReminderRepository` |

외부 서비스(LLM 등) 포트 변경 없음. 새 라이브러리 없음(`psycopg[binary]`는 이미 의존성).

## 8. 저장소

### 8.1 마이그레이션 `0008_todo_user_reminder_index`

- `op.create_index("ix_todos_user_reminder", "todos", ["user_id", "reminder_state"])`, downgrade `drop_index`. `orm.py` `TodoRow.__table_args__`에도 같은 인덱스.
- `down_revision = "0007_todo_reminder"`. KAN-54·KAN-56이 먼저 0008을 merge하면 이 파일은 다음 빈 번호로 옮기고 `down_revision`만 고친다(DS-5, SQ-3). `test_migrations.py`의 HEAD 상수는 마지막에 merge하는 PR이 맞춘다.
- 운영 데이터가 작아(사용자 없음) 일반 `CREATE INDEX`로 충분하다. 사용자가 생긴 뒤의 인덱스는 `CONCURRENTLY`를 검토한다(14장).

### 8.2 경합 표

| 경합 | 막는 것 | SQLite 테스트 | PostgreSQL에서 확인 |
| --- | --- | --- | --- |
| 다른 사용자 요청과 LLM 대기 | 3단계(대기 중 쓰기 트랜잭션 없음) | `test_ac26_2_*[sqlite]` | `test_ac26_2_*[pg]` |
| 같은 사용자 동시 전송 | 전송 표시 + 적용 단계 하루 한도 다시 세기 | `test_ac26_3_*[sqlite]` | `test_ac26_3_*[pg]` |
| 같은 대화 순번(전송 적용 vs 다른 알림) | 유일 인덱스 + 한 번 다시 | 없음(쓰기 차례로 안 생김) | `test_ac26_3_apply_retries_held_seq` |
| 같은 대화 순번(승인 결정 vs 다른 알림) | 유일 인덱스 + **새** 한 번 다시 | 단위(가짜 충돌) | `test_ac26_3_decision_retries_held_seq_*` |
| 알림 한도(API vs API) | 한도 잠금 | `test_ac26_4_two_api_requests_barrier[sqlite]` | `[pg]` + `test_ac26_4_api_waits_for_chat_apply` |
| 알림 한도(대화 루프 vs API) | 적용 단계 다시 세기 | `test_ac26_4_chat_then_api_*[sqlite]` | `[pg]` |
| 마이그레이션 동시 실행(여러 파드) | 권고 잠금 `23_0001` | 없음 | `test_ac26_1_concurrent_run_migrations` |
| 기존(KAN-23·36·47) 경합 | 기존 | 기존 테스트 | 같은 테스트 `[pg]`(5.1.4) |

## 9. 시계·시간대

바뀌는 것 없음. 새 테스트는 기존 가상 시계(`FixedClock`)를 쓴다. 화면 정리는 서버 `now`만 쓰고 브라우저 시계를 쓰지 않는다(시계 차이 영향 없음).

## 10. 환경 변수

| 이름 | 어디 | 뜻 |
| --- | --- | --- |
| `TEST_PG_URL` | 테스트·CI만(`pg` 잡 env). 앱 `Settings`에 넣지 않는다 | 관리 연결 URL. CI 값의 암호는 서비스 컨테이너 안에서만 쓰는 버리는 값 |

앱 환경 변수 추가 없음. `.env.example` 변경 없음(테스트 전용이라. 로컬에서 PostgreSQL로 돌리는 법은 15장 명령에 적는다).

## 11. AC → 테스트 매핑

| AC | 테스트 | 실행 위치 |
| --- | --- | --- |
| `AC26-1` | `test_ci_pg.py::test_ac26_1_*`, `test_migrations_pg.py::test_ac26_1_*`, `test_ac26_1_pg_url_is_reachable`, 5.1.4 파일들의 `[pg]` | 글자 검사는 로컬·CI, 나머지 CI `pg` 잡(로컬은 `TEST_PG_URL`이 있을 때) |
| `AC26-2` | `test_ac26_analysis_high.py::test_ac26_2_*[sqlite\|pg]` | 로컬(sqlite)·CI |
| `AC26-3` | `test_ac26_analysis_high.py::test_ac26_3_*`, `test_approval_service_retry.py::test_ac26_3_*` | 로컬(sqlite)·CI, `held_seq`는 `pg`만 |
| `AC26-4` | `test_ac26_reminder_limit_race.py::test_ac26_4_*`, `test_staging_reminder_limit.py::test_ac26_4_*` | 로컬(sqlite)·CI |
| `AC26-5` | `test_ac26_reminder_poll_log.py::test_ac26_5_*` | 로컬·CI |
| `AC26-6` | `test_ac26_reminder_overview_query.py::test_ac26_6_*` | 로컬(sqlite)·CI, 실행 계획은 `pg`만 |
| `AC26-7` | `tests/ui/test_ac26_7_send_right_after_select.py` (PR 11) | CI만(`ui`) |
| `AC26-8` | `test_web_seen.py`, `tests/ui/test_ac26_8_seen_pruning.py` (PR 11) | 단위 로컬·CI, UI CI만 |
| `AC26-9` | `tests/harness_eval/test_eval.py::test_eval[E-23]`부터, `test_ac26_9_each_new_path_has_two_scenarios` | 로컬·CI |

보고서 매핑(I-25·I-32): `tests/allure_support.py` `JIRA_KEYS`에 `"AC26": "KAN-55",  # 품질 보강 (KAN-55 spec 11장)`(PR 1). 평가 시나리오 `test_eval[E-nn]`은 기존 규칙대로 `E` → KAN-37 이야기로 묶이고, 경로 검사 `test_ac26_9_`가 KAN-55로 간다. 다른 S23~S27 줄은 각 spec이 넣는다.

### 11.1 기존 테스트 영향 (I-28)

| 테스트 | 바뀜 | 이유 |
| --- | --- | --- |
| `test_allure_ci.py::test_ac33_1_*` (`needs: [test, ui]`) | 기대 바뀜 → `[test, ui, pg]` | 5.1.1 |
| `test_allure_ci.py::test_ac33_1_artifacts_are_kept_14_days` (3개) | 기대 바뀜 → 4개 | `pg` 결과 보관 |
| `test_allure_ci.py::test_ac33_6_*` (addopts 글자) | 기대 바뀜 → `and not pg` 포함 | 5.1.2 |
| `test_allure_ci.py::test_ac33_7_*` (test 잡 실행 줄) | 기대 바뀜 → `and not pg` | 5.1.1 |
| `test_allure_ci.py::test_ac33_8`·`9` (`("test","ui")` 돌기) | 기대 바뀜 → `pg` 포함 | 결과 경로·업로드 규칙을 새 잡도 지킴 |
| `test_access_log_query.py::test_create_app_drops_since_from_uvicorn_access_log` | 준비만 바뀜: `/v1/reminders?since=` 대신 `/v1/activities?cursor=abc` | 폴링 성공 줄은 이제 버려진다(같은 검사를 다른 경로로) |
| `test_access_log_query.py::test_other_records_are_unchanged` (`/v1/reminders` 200 매개변수) | 준비만 바뀜: 경로를 `/v1/todos`로 | 같음 |
| `test_ac21_reminder_list.py::test_logs_have_no_since_value_or_titles` (KAN-47 QA) | 준비만 바뀜: `app.request`를 DEBUG까지 모은다. 검사(검색어 값·제목 없음)는 그대로 | 성공한 폴링 줄이 DEBUG로 내려감(5.4) |
| `test_migrations.py` HEAD 상수 | 기대 바뀜 → `0008_...`(또는 마지막 번호) | 8.1 |
| `test_migrations.py` create_all 표시 테스트(인덱스·칼럼 지우는 준비) | 준비만 바뀜: 새 인덱스도 지운다 | 8.1 |
| 5.1.4의 저장소·동시성 테스트 | 준비만 바뀜(`db` 인자) | 5.1.3 |
| `test_staging*`·`test_h6_*`(대상 없음) | 그대로. `apply_groups`가 사유를 돌려주는 형태로 바뀌면 준비만 바뀜(`skipped` 꺼내기) | 5.3.3 |
| `tests/unit/test_web_*.py` 정적 파일 글자 검사 중 `rem.seen = new Set()`을 보는 것이 있으면 | 기대 바뀜 → `Map` | 6.2 (PR 11) |
| `tests/ui/test_qa_ac21_6b2_reminder_section.py::test_spec_3_3_reminder_texts_contrast_including_new_highlight` (KAN-48 QA) | 준비만 바뀜 (PR 11 = KAN-54 11b) | 두 번째 가짜 폴링 응답(`now` 03:00:30, `since` 02:59:01)이 `since` 앞의 "old"(02:50:00)를 다시 돌려줬다. 서버(`fired_at > since`)는 그러지 않는다. 6.2 정리 뒤 "old"는 지워졌다가 다시 오면 새것으로 세져(6.2-3) 새 알림 줄이 2개가 되므로 서버처럼 그 응답에서 "old"를 뺀다. "old" 줄은 화면이 모아 둔 최근 알림 목록에 남아 대비 검사 대상은 그대로, 새 알림 1줄 기대도 그대로(Review 정리 KAN-54 PR 11b R-2) |

## 12. 로그 (POL-17)

| 줄 | 수준 | 칸 |
| --- | --- | --- |
| `apply retry reason=seq_conflict` (승인 결정, 새) | INFO | 없음(대화 전송과 같은 문장) |
| `tool group skipped reason=reminder_limit tool=<이름>` (새) | INFO | 도구 이름만. 할 일 id·제목·시각 없음 |
| `app.request` 성공한 `GET /v1/reminders` | INFO → DEBUG | 칸 그대로 |
| `uvicorn.access` 성공한 `GET .../v1/reminders` | 버림 | — |

메시지 내용·제목·개인 정보를 새로 남기지 않는다. 테스트 도우미가 만드는 PostgreSQL 데이터베이스 이름에 사용자 정보 없음.

## 13. 비기능

- 한도 잠금은 알림을 **늘리는** 트랜잭션에서만 잡는다. 같은 사용자의 알림 정하기끼리만 차례가 되고, 다른 사용자·알림 없는 수정은 영향 없음.
- 알림 조회는 사용자 할 일 전체 대신 알림 있는 행만 읽는다(인덱스). 폴링 10초 간격 × 열린 화면 수만큼 줄어든다.
- CI 시간: `pg` 잡은 `test` 잡과 병렬. 테스트마다 데이터베이스를 만들고 마이그레이션을 돌린다(수백 ms). 대상 테스트 약 150개 기준 2~3분 예상. 5분을 넘으면 모듈 단위 데이터베이스 + 테이블 비우기로 바꾼다(W-9).

## 14. 운영 환경에서 달라지는 것 (I-45)

| 항목 | 로컬·CI | 운영 |
| --- | --- | --- |
| DB | 로컬 SQLite, CI SQLite + PostgreSQL 16 | RDS PostgreSQL(주 버전 확인 필요, SQ-1). 다르면 CI 이미지를 운영 주 버전으로 |
| 트랜잭션 격리 | SQLite는 쓰기 차례 | READ COMMITTED. 이 spec의 경합(5.3.1 B·C, 순번 충돌)은 운영에서만 나는 꼴이라 `pg` 테스트로 확인 |
| 한도 잠금 | SQLite 아무것도 안 함 | 권고 잠금, 커밋·롤백에 풀림. 연결 풀러(PgBouncer 트랜잭션 모드)를 써도 트랜잭션 단위 잠금이라 안전. 세션 단위 잠금은 쓰지 않는다 |
| 여러 파드 | 한 프로세스 | 권고 잠금·순번 유일 인덱스는 DB 하나에서 걸리므로 파드 수와 무관 |
| 로그 | 테스트가 수준을 본다 | 운영 INFO라 폴링 성공 줄 없음. 장애 조사 때 `LOG_LEVEL`류를 DEBUG로 올리면 `app.request` 폴링 줄이 다시 보인다(uvicorn 접근 로그는 계속 버림) |
| 접근 로그 경로 | 앞붙이 없음 | `ROOT_PATH` 앞붙이(끝나는가로 비교) |
| 인덱스 만들기 | 빈 DB | 사용자 없는 지금 일반 `CREATE INDEX`(짧은 쓰기 잠금). 앱 시작 때 마이그레이션이 돈다 |
| 비용 | 없음 | 외부 호출 추가 없음 |

## 15. 실행 명령

```bash
uv run pytest                                   # 로컬 기본: SQLite만 (pg·ui·perf·live 제외)
docker run --rm -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:16
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres uv run pytest -m pg -rs
uv run pytest tests/harness_eval                # 평가 세트
uv run pytest -m ui tests/ui/test_ac26_7_send_right_after_select.py   # CI와 같은 환경에서만
```

## 16. Dev 작업 순서와 PR 분할 계획

D-9 기준(PR마다 `app/` 400줄 이하, 테스트 제외). 순서: PR 1 → PR 2 → PR 3(PR 2와 파일이 다르므로 병렬 가능하나 `pg` 테스트를 쓰려면 PR 1 뒤) → PR 4a(PR 1과 무관, 아무 때나) → PR 4b(KAN-54 8b·KAN-56 10b 뒤, KAN-56 12b 전). PR 11의 6장 부분은 KAN-54 Dev가 한다.

| PR | 내용 | `app/` 줄 (층별) | 테스트·CI | 나눌 곳(I-41) |
| --- | --- | --- | --- | --- |
| 1 | `pg` 잡, 표시, addopts, `tests/pg.py`, `db` fixture, 5.1.4 파일 바꾸기, `test_migrations_pg.py`, `test_ci_pg.py`, `JIRA_KEYS` 줄, 기존 테스트 기대(11.1) | 0 (PostgreSQL에서 작은 결함이 나오면 그 수정만, 30줄 이하) | 약 350 | 필요 없음 |
| 2 | 재현 테스트(5.2.1·5.2.2), 승인 결정 다시 하기(5.2.3) | 응용 약 30 (`approval_service.py`) | 약 300 | 필요 없음 |
| 3 | 한도 잠금·적용 다시 세기(5.3), 폴링 로그(5.4), 조회 좁히기·인덱스(5.5) | 포트 10, 응용 약 70(`staging.py` 35, `chat_service.py` 15, `todo_service.py` 5, `activity.py` 10, `reminder_service.py` 5), 어댑터 약 60(`repositories.py` 30, `logging.py` 25, `orm.py` 2, `main.py` 1), 마이그레이션 약 20 → **약 160** | 약 450 | 320 넘으면 5.4(로그)를 3b로 뺀다 |
| 4a | 실행기 확장, E-23~E-29, 경로 검사 | 0 | 약 300 | — |
| 4b | E-30~E-36, 경로 검사 xfail 지우기 | 0 | 약 200 | — |
| 11 (KAN-54 소유) | 6.1 R-7, 6.2 정리 | 정적 파일 약 35~40(`view-chat.js` 15, `view-reminders.js` 10, `format.js` 12) | 6장 테스트 | KAN-54 spec이 정함 |

Dev 작업 순서(각 PR 안):
- PR 1: ① `tests/pg.py`·fixture → ② `test_ac26_1_pg_url_is_reachable`과 마이그레이션 PostgreSQL 테스트 → ③ 저장소 단위 → ④ 동시성 인수(한 스레드 두 세션은 SQLite 전용 + 스레드 판) → ⑤ ci.yml·pyproject·기존 기대 → ⑥ CI에서 `pg` 잡 통과와 건너뜀 0 확인.
- PR 2: ① 재현 테스트 전부를 지금 코드에 올려 결과를 PR 본문 표로(통과/실패) → ② 실패한 승인 결정만 고침 → ③ 단위 테스트.
- PR 3: ① 포트·저장소(잠금, `list_for_user`)와 단위 → ② `apply_groups` 사유와 활동 기록 → ③ `TodoService`·`ChatService` 잠금 → ④ 경합 인수 테스트 → ⑤ 로그 → ⑥ 마이그레이션·인덱스·조회.

## 17. AC보다 넓은 동작 (G2에서 고름)

| W | 동작 | 이유 |
| --- | --- | --- |
| W-1 | 적용 단계에서 한도가 차면 알림만 빼지 않고 **도구 묶음 전체**를 건너뛴다(`add_todo`면 할 일도 안 생김). 반복 이어받기만 알림을 뺀다 | 도구 호출 하나를 한 덩어리로 다루는 기존 규칙(KAN-23 W-4, 대상 없음). 알림만 빼면 "알림과 함께 정해 줘"가 알림 없이 반쯤 된다 |
| W-2 | 한도 잠금을 시각만 바꾸는 경우에는 잡지 않는다(`_pending_full`이 불리는 경로는 잡는다) | 수를 늘리지 않는다. 다만 API 경로는 `_check_pending`이 늘 불리므로 잡힌다(무해) |
| W-3 | 폴링 로그 줄이기는 `/v1/reminders`만. 다른 반복 읽기는 그대로 | AC 범위. 승인·활동 목록은 사용자 동작 뒤에만 읽는다 |
| W-4 | `app.request`는 버리지 않고 DEBUG로 | 장애 조사 때 수준만 올리면 볼 수 있다 |
| W-5 | 승인 결정도 순번 충돌을 한 번 다시 한다 | Q-44 "남은 경로만 고침"의 남은 경로 |
| W-6 | R-7 기준 읽기를 한 번 더 한다(목록이 아직 안 왔을 때만) | 이미 붙잡힌 첫 읽기를 기다리면 보내기가 늦어지고 그 읽기가 실패할 수도 있다 |
| W-7 | 기준 읽기 실패는 보내지 않는다 | 기준 없이 보내면 R-7이 그대로 남는다. 입력은 남아 다시 누르면 된다 |
| W-8 | 본 알림은 120초 여유를 두고 지운다 | 서버 조건(`> since`)과 응답 순서 여유 |
| W-9 | PostgreSQL 테스트는 테스트마다 새 데이터베이스 | 격리가 가장 단순. 느리면 모듈 단위로 바꾼다(13장) |
| W-10 | `TEST_PG_URL`이 없으면 `pg` 테스트를 건너뛴다(로컬) | 로컬 기본은 SQLite(DS-6). CI는 도달 검사로 건너뜀을 막는다 |

## 18. 미결 사항과 결정 기록

### 18.1 미결 사항

| SQ | 질문 | 기본값 | 분류 |
| --- | --- | --- | --- |
| SQ-1 | 운영 RDS PostgreSQL 주 버전은? 저장소 문서·메모리에 없다 | 16(리뷰어가 쓴 버전). 사람이 확인해 다르면 ci.yml 이미지 한 줄만 바꾼다 | 사실 확인(사람). 기획 결정 아님 |
| SQ-2 | PR 4를 4a·4b로 나눠도 되나 | 나눈다(5.6.1) | 리드 ② 기술 결정(PR 나누기) |
| SQ-3 | 0008 번호를 KAN-54·KAN-56과 누가 먼저 쓰나 | merge 순서대로, 뒤가 다음 번호로 옮긴다. HEAD 상수는 마지막 PR이 | 리드 ② |
| SQ-4 | 회고의 "두 파드가 새 대화를 둘 만든다"(3b R-3)는 AC26에 없다 | 이 spec 범위 밖. 후속 백로그 | 리드 ① 문서 맞추기(후속으로 둘지) |
| SQ-5 | GitHub 필수 검사에 `pg` 잡을 넣나 | G3 "모든 CI 잡 통과"로 이미 막힌다. 저장소 설정은 사람이 본다(권한 없어 확인 못 함) | 사람 설정 |
| SQ-6 | 적용 단계 한도 초과 때 비서 답과 실제가 다를 수 있음 | 대상 없음과 같이 활동 기록(`FAILED`)으로만 알린다(W-1) | 리드 ② (기존 방식을 따름) |

### 18.2 기획 변경 제안

없음. 이 spec은 기존 정책(POL-50 한도 50, POL-17 로그)을 지키게 할 뿐 바꾸지 않는다.

### 18.3 다른 spec과의 의존

| spec | 내용 |
| --- | --- |
| KAN-54 | 화면 PR 11에 6장(R-7, 본 알림 정리)을 넣는다. 브리핑 알림 메시지 저장은 `SeqConflictError`면 새 트랜잭션으로 한 번 다시 한다(5.2.3). 브리핑이 알림을 만들지 않으면 한도 잠금은 필요 없다. 마이그레이션 번호(SQ-3). 평가 4b의 브리핑 진입점 이름 |
| KAN-56 | 통화 요약 알림 저장도 같은 다시 하기 규칙. 통화 도구가 할 일 알림을 만들면 `apply_groups`의 한도 다시 세기를 탄다. 마이그레이션 번호. 평가 4b의 통화 도구 이름·금지 용도·고지 문장 |
| KAN-53 | 없음(파일 겹침 없음 예상) |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-15 | 처음 작성 (Spec Agent) |
| 2026-12-15 | G2 위임 검토: 4b 의존을 KAN-54 8b·KAN-56 10b·12b 이름으로, 저장소 단위 테스트 3개 파일 (sprint6-g2-review.md G-4·G-6) |
| 2026-12-15 | Review 정리(R-5): 5.2.3 테스트 기대 "활동 기록 하나"를 "허용 1개·거부 0개"로(KAN-36 spec 4.5 거부 경로, PR 2 Dev·QA 해석과 같음) |
| 2026-12-15 | Review 정리(R-8): 4장 `PATCH` 줄과 5.3.4 표 두 줄의 API 한도 초과를 `400 INVALID_REQUEST`(한도 메시지, KAN-47 5.2)로. `detail.code = REMINDER_LIMIT`·"`400 REMINDER_LIMIT`"은 실제 응답에 없음(PR 3 Dev·QA 해석과 같음, 리드 ①) |
| 2026-12-15 | Review 정리(R-9): 5.4 잘못된 `since`를 422에서 400 `INVALID_REQUEST`로(KAN-47 5.3, PR 3 Dev·QA 해석과 같음, 리드 ①) |
| 2026-12-15 | Review 정리(R-10): 11.1에 `test_ac21_reminder_list.py::test_logs_have_no_since_value_or_titles`(준비만 바뀜) 추가(PR 3 Dev 기록, 리드 ①) |
| 2026-12-15 | Review 정리(R-14): 5.6.3 E-27의 "완료"를 대화의 `complete_todo`로 적음. 할 일 완료 HTTP API가 없다(`PATCH`는 제목·기한·알림만). PR 4a Dev·QA 해석과 같음, 동작 변경 없음(리드 ①) |
| 2026-12-16 | Review 정리(R-16): 5.6.3 "E-30·31" 줄을 E-30·E-31로 나누고 E-36(켬 + `OPEN` 없음, KAN-54 W-11) 줄을 더함, 5.6.1·16장 4b 줄의 id 범위를 E-36까지로. PR 4b Dev·QA 해석과 같음, 동작 변경 없음(리드 ①) |
| 2026-12-16 | Review 정리(R-17): 5.6.3 끝에 "모델이 금지 용도 요청에 통화 도구를 부르지 않음"(KAN-56 spec 20.3)은 가짜 LLM 평가 세트가 아니라 실제 모델 평가(`live`)의 몫이라고 적음. PR 4b QA 3장 참고와 같음(리드 ①) |
| 2026-12-16 | Review 정리(KAN-54 PR 11b R-2): 6.1-4·6.4 (가) 기준 읽기 뒤 고른 대화가 바뀌었는지도 봄(화면 세대는 사용자 바꾸기에만 바뀜), 6.1 테스트 표 404 가로채기 방법과 다른 대화 고름 테스트 행, 11.1 KAN-48 QA 알림 칸 테스트 준비 바뀜 행. 동작 변경 없음(코드가 이미 하는 일을 적음) |

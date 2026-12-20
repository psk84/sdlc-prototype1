작성: Spec Agent · 2026-12-20 · 트랙 C 품질 (F26, S30 `AC30-1`~`AC30-4`) · 티켓 KAN-61(I-56 포함)·KAN-59 · 입력: 기획서 S30, 계획서 PR C1·C2, gates "0.8.4 규칙", `ci.yml`, review-9a·7a·11b, qa-report-7a

새 기능은 없다. CI와 테스트만 바꾼다. 두 PR 모두 `app/` 0줄. **테스트를 건너뛰게 하거나 끄거나 격리해서 초록을 만들지 않는다.**

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 수동 실행 | `ci.yml`에 `workflow_dispatch`와 `manual` 작업 하나. 입력은 브랜치·테스트 경로·표시·반복 수 | `AC30-2`, I-55. 반복 수로 `AC30-1`(20번)을 CI에서 잰다 |
| 10분 넘는 작업 | `test`(11분 51초)·`ui`(12분 54초)를 matrix 샤드로 나눈다. 새 의존성 없이 파일 단위 고정 배정 스크립트 | `AC30-3`, I-56. 샤드마다 다른 VM이라 화면 테스트끼리 CPU를 다투지 않는다 |
| 검사 이름 | `test`·`ui`는 샤드 결과를 모으는 집계 작업 이름으로 남긴다 | 브랜치 보호·D-1(CI 초록)·`deploy.yml`(워크플로 결론)이 그대로 동작 |
| 흔들린 테스트 둘 | 원인을 고친다(2장). 기다림은 상태 확인으로 | `AC30-1`, KAN-59 |

## 2. 흔들린 테스트 원인과 고침 (PR C2)

### 2.1 `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`

- 원인: `streaming.run_stream`은 `done`을 큐에 넣은 **뒤에** `stream end …` 로그를 남긴다. 클라이언트는 `done`을 받으면 스트림을 닫고, 테스트는 곧바로 `caplog`를 읽는다. 작업자 스레드가 로그 줄에 닿기 전이면 `next(...)`가 `StopIteration`(review-9a: 8번 중 2번). `caplog.at_level` 블록을 나온 뒤 로그가 남으면 로거 수준이 돌아가 기록이 버려지기도 한다.
- 근거: 같은 꼴의 `test_ac22_3_send_in_flight_…`·`test_ac22_streaming.py::test_ac22_5_*`는 `join_all`로 기다려 흔들리지 않는다(파일 머리말 규칙).
- 고침(테스트만): `app` 픽스처를 받아 `with caplog.at_level(...)` **안에서** `assert app.state.stream_runner.join_all(JOIN_S)` 뒤에 로그를 읽는다. 기대 문장은 그대로(준비만 바뀜).
- 로그를 `done` 앞으로 옮기지 않는다(앱 바뀜, `events` 수 뜻이 바뀜).

### 2.2 `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`

- 실패(qa-report-7a, review-11b): 기대 "승인 범위로 허용", 첫 줄 "승인으로 허용 · 실행됨". 원인: "이 대화 동안 허용" 결정 응답이 대화에 알림 메시지 `할 일 "보고서"을(를) 지웠어요.`(`notices.allowed`)를 붙인다. 다음 줄 `expect(messages(page).last).to_contain_text("지웠어요.")`가 **이 알림으로 바로 통과**해, "회의록 지워줘" 스트림이 끝나기(chat ③ 커밋) 전에 기록 보기를 연다. 기록 보기는 열 때 한 번만 읽으므로(`openActivity`) 그 GET이 ③보다 먼저면 회의록 줄이 없고 첫 줄은 보고서의 `APPROVED` 기록이다. `expect`가 다시 시도해도 목록은 다시 읽지 않는다.
- 사실: 스트림 중 초안은 `#stream-list`에만, 사용자 메시지·답은 `done` 뒤 `finishSaved`에서 `#message-list`에 붙는다.
- 고침(테스트만): 보낸 메시지가 저장될 때까지 기다리는 도우미를 `tests/ui/ac6_helpers.py`에 둔다(예시 `wait_sent(page, "회의록 지워줘")`: `#message-list`에 그 사용자 메시지가 1개 + `#stream-list` 숨김). 기록 보기는 그 뒤에 연다.
- 같은 꼴: `tests/ui/test_qa_ac16_approval.py::test_ac16_4_allow_for_conversation_on_screen_skips_next_request`(223행)도 알림으로 먼저 통과한다. 뒤의 `todo_rows_titled` 기다림이 지금은 막아 주지만 같은 도우미로 바꾼다(준비만 바뀜). 그 밖에 `to_contain_text("지웠`는 두 곳뿐이다.

### 2.3 표시와 기록 (I-54, `AC30-4`)

- `pyproject.toml` `markers`에 `flaky`(두 번 흔들린 테스트 표시, 건너뛰지 않음) 등록. 고친 둘에는 달지 않는다.
- `docs/status/README.md` 틀에 "흔들린 테스트" 표(이름, 처음 본 PR, 원인 추정, 후속 티켓). C2 상태 파일에 KAN-59 두 줄.

## 3. CI 바꿈 (PR C1)

### 3.1 수동 실행 `workflow_dispatch` (`AC30-2`)

입력(예시 이름):

| 입력 | 꼴 | 기본 |
| --- | --- | --- |
| `branch` | 문자열, 필수 | `main` |
| `tests` | 문자열, 필수. 공백으로 나눈 1~5개 `tests/…` 경로(`::테스트이름` 허용) | — |
| `marker` | 선택: `default`, `ui`, `pg`, `perf` | `default` |
| `repeat` | 1~20 정수 | `1` |

- 수동 실행이면 `manual` 작업만 돈다. 다른 작업은 모두 `if: github.event_name != 'workflow_dispatch'`.
- `manual`: `actions/checkout`에 `ref: ${{ inputs.branch }}`, `postgres:16` 서비스(늘 둠), `marker == ui`일 때만 브라우저 설치.
- 입력은 `env:`로만 넘기고 `run:` 안에 `${{ inputs.* }}`를 직접 쓰지 않는다(명령 주입 방지). 셸에서 `tests`를 `^tests/[A-Za-z0-9_./-]+(::[A-Za-z0-9_-]+)?$` 꼴로 하나씩 검사하고, `repeat`은 1~20 정수인지 본다. 어긋나면 바로 실패.
- 표시 → `-m`: `default` → 기본 실행 식(`pyproject` addopts와 같음), 나머지는 이름 그대로(`pg`는 `TEST_PG_URL`도). **`live`(유료)는 고를 수 없다.** 비밀값 없음.
- `repeat`번 돌리고 통과 수를 `$GITHUB_STEP_SUMMARY`에 "통과 n/N"으로 적는다. 하나라도 실패면 작업 실패.
- 커버리지·Allure 없음. `deploy.yml`은 `event == 'push'`만 봐서 배포를 부르지 않는다.

### 3.2 작업 나누기 (`AC30-3`)

| 작업 | 바꾼 뒤 |
| --- | --- |
| `lint` | `ruff check`, `ruff format --check` |
| `test-part` (matrix 2) | 샤드마다 `pytest -m "not ui and not perf and not pg" --cov --cov-report=` + 샤드 파일 목록, `COVERAGE_FILE=.coverage.<샤드>` 올림 |
| `coverage` | 샤드 커버리지를 받아 `coverage combine` → `coverage report --fail-under=85` |
| `perf` | `pytest -m perf -p no:cacheprovider`, `perf-report` 올림(지금과 같음) |
| `test` (집계) | `needs: [lint, test-part, coverage, perf]`, `if: always()`, 하나라도 성공이 아니면 실패 |
| `ui-part` (matrix 3) | 브라우저 설치 후 `pytest -m ui` + 샤드 파일 목록 |
| `ui` (집계) | `needs: [ui-part]`, 같은 규칙 |
| `pg`, `allure-report` | 그대로(`needs: [test, ui, pg]`). 결과 이름 `allure-results-test-<n>`·`-ui-<n>`은 기존 `pattern`으로 합쳐짐 |

- 샤드 배정: 새 `scripts/ci_shard.py --root <폴더> --index i --total n`(예시). `test_*.py`를 경로순으로 정렬하고 파일의 `def test_` 수를 무게로 욕심쟁이 배정(무거운 것부터 가장 가벼운 샤드에). 같은 입력이면 같은 결과. `ui`는 `tests/ui`, `test`는 `tests/unit tests/api tests/acceptance tests/harness_eval`.
- `pyproject.toml` `[tool.coverage.run]`에 `relative_files = true`.
- 샤드·집계 작업 모두 `timeout-minutes: 20`(멈춘 테스트가 6시간 기본을 쓰지 않게).
- 새 작업에 작업별 `permissions`를 두지 않는다(기존 `test_ac33_8_…` 규칙: 쓰기 권한은 `allure-report`만).
- 샤드 수는 C1에서 잰 시간으로 바꿀 수 있다(SQ-C1). 판정: 샤드마다 작업 시간 < 10분, 그리고 그룹 벽시계(첫 샤드 시작 → 집계 끝) < 10분.

## 4. AC → 테스트 매핑

| AC | 준비 → 실행 → 기대 | 테스트 위치 | 실행 위치 | PR |
| --- | --- | --- | --- | --- |
| `AC30-1` | C2 merge 전 head에서 수동 실행 2번: ① `tests/api/test_stream_messages.py::test_stream_end_log_has_counts_only`, `marker=default`, `repeat=20` ② `tests/ui/test_qa_ac15_activity.py::test_ac15_4_conversation_scope_shows_scope_prefix`, `marker=ui`, `repeat=20` → "통과 20/20" 둘. 실행 링크를 C2 상태 파일에 | 수동 실행(3.1) | CI만 (맥북은 같은 명령을 셸 반복으로 확인 가능) | C2 (C1 뒤) |
| `AC30-2` | 워크플로 글자 검사: `workflow_dispatch` 입력 넷, `manual` 외 작업의 `if`, `run:`에 `inputs.` 없음, `live` 선택지 없음 | `tests/unit/test_ci_dispatch.py`::`test_ac30_2_*` (YAML 파서 없이 `test_allure_ci.py`처럼 글자로) | 로컬·CI | C1 |
| `AC30-2` | C1 브랜치에서 `tests=tests/unit/test_call_rules.py marker=default` 수동 실행 → 로그에 그 파일 테스트만 | 수동 실행, 링크를 C1 상태 파일에 | CI만 | C1 |
| `AC30-3` | 샤드 스크립트: 모든 파일이 정확히 한 샤드, 같은 입력이면 같은 결과, `tests/ui` 밖에 `mark.ui` 없음 | `tests/unit/test_ci_shard.py`::`test_ac30_3_*` | 로컬·CI | C1 |
| `AC30-3` | C1 merge 뒤 첫 main CI에서 작업별 시간(전: test 11분 51초, ui 12분 54초) | 리드가 계획서 기록 표에 전후 시간 | CI만 | C1 |
| `AC30-4` | 상태 파일 틀에 흔들린 테스트 표, C2 상태 파일에 KAN-59 두 줄과 후속 티켓 칸, `flaky` 표시 등록 | 리뷰 대조표 "흔들린 테스트" 행 | 문서 | C2 |

바뀌는 기존 테스트(I-28):

| 테스트 | 바뀜 |
| --- | --- |
| `tests/unit/test_allure_ci.py::test_ac33_7_existing_run_lines_are_unchanged` | 기대 바뀜: `test`·`ui` 집계 작업에는 `run` 줄이 없다. 같은 줄이 `lint`·`test-part`·`perf`·`ui-part`에 나뉘어 있는지로 |
| `test_allure_ci.py`의 `test_ac33_1_test_and_ui_upload…`, `test_ac33_7_perf_report…`, `test_ac33_8_…`, `test_ac33_9_…` | 기대 바뀜: 작업 이름 목록을 새 작업으로 |
| `tests/unit/test_ci_pg.py` | 기대 바뀜(C1에서 확인): SQLite 실행 줄은 `test-part`, `TEST_PG_URL` 1 → 2(수동 실행 `marker=pg`). QA `test_qa_ac26_1_pg_ci.py`도 같은 이유로 바뀜(`pg` `if`는 수동 실행 제외만) |
| 2장의 세 테스트 | 준비만 바뀜 |

`JIRA_KEYS`(`tests/allure_support.py`): `"AC30": "KAN-61"` 한 줄(C1). 없으면 규칙 ②가 KAN-30으로 잇는다. KAN-59 작업은 AC30-1 안이다.

## 5. 운영 환경에서 달라지는 것

| 항목 | 기대 / 확인 |
| --- | --- |
| 배포 | 수동 실행은 배포 안 함. main push CI 성공 → 배포는 그대로. 확인: C1 merge 뒤 첫 deploy |
| 브랜치 보호 | 집계 이름이 같아 그대로일 것. agent는 설정을 못 봄 → 확인 못 함(SQ-C4) |
| 비용 | 설치 단계가 샤드마다 반복돼 러너 분이 는다. 사설 repo면 사람 확인 |
| 비밀값 | `manual`·샤드 작업 모두 비밀값 없음. 기존 `GITHUB_TOKEN` 쓰기는 `allure-report`만 |
| 로그 | 해당 없음(앱 코드 없음) |
| 동시 실행 | 샤드는 각자 VM·임시 DB, `perf`는 따로 |

## 6. PR 분할 계획

| PR | 담는 것 | `app/` 줄 | 마이그레이션 | T-4 (150줄 이하·화면·새 영역 아님 → QA·리뷰 겸임) |
| --- | --- | --- | --- | --- |
| C1 | 3장 전부, `scripts/ci_shard.py`, `tests/unit/test_ci_shard.py`·`test_ci_dispatch.py`, `test_allure_ci.py` 기대, `JIRA_KEYS` AC30, `relative_files` | 0 (CI·스크립트·테스트) | 없음 | 예 |
| C2 | 2장 전부(테스트 세 곳, 도우미, `flaky` 등록, 상태 틀). C1 merge 뒤 수동 실행 20번으로 확인 | 0 (테스트·문서) | 없음 | 예 |

순서: C1 → C2(`AC30-1` 확인에 수동 실행). 둘 다 중간 PR(D-4), 화면 파일 없음.

## 7. AC보다 넓은 동작

W-1 `repeat` 입력과 통과 수 요약(`AC30-1` 확인용). W-2 `manual`은 `live`를 고를 수 없음. W-3 `timeout-minutes: 20`.

## 8. 미결 사항

| SQ | 질문 | 기본값 | 누가 |
| --- | --- | --- | --- |
| SQ-C1 | 샤드 수와 배정 방법 | `test` 2, `ui` 3, 파일 단위 고정 배정(새 의존성 없음). C1에서 잰 시간으로 조정 | 리드 ② |
| SQ-C2 | 클라우드 agent 세션이 수동 실행을 부를 권한(스프린트 6에 잡 다시 돌리기 403) | 맥북 로컬 세션(T-1)이 `gh workflow run`으로 부른다. 클라우드에서 403이면 리드가 사람에게 한 줄로 실행을 부탁 | 리드 ② (기본값은 사람 일 없음. 403일 때만 사람 할 일, G2 검토 수정) |
| SQ-C3 | `flaky` 표시 테스트의 자동 다시 돌리기 플러그인 | 넣지 않음. 표시는 등록만, 다시 돌리기는 수동 실행 1번(I-54) | 리드 ② |
| SQ-C4 | 브랜치 보호 필수 검사 이름 | 집계 `test`·`ui` 이름을 유지해 설정을 바꾸지 않아도 됨 | 리드 ① (설정 확인은 사람 할 일, agent는 못 봄, G2 검토 수정) |

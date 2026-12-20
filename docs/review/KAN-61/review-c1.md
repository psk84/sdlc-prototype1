# KAN-61 PR C1 QA·리뷰 (T-4 겸임)

작성: QA·리뷰 겸임 agent (Dev와 다른 agent) · 2026-12-20 · PR #78 `agent/dev-KAN-61-c1` · 기준: spec 3·4·5·6·7·8장

## 1. QA

spec만 보고 썼다. Dev 테스트는 쓰기 전에 읽지 않았다. `app/` 0줄이라 변이 검사 없음. 대신 `manual`·집계 셸을 bash로 직접 돌렸다(가짜 `uv`).

새 파일: `tests/acceptance/test_qa_ac30_ci.py` (72개, 모두 통과).

### AC 결과

| AC | 확인 내용 | 테스트 | 결과 |
| --- | --- | --- | --- |
| `AC30-2` | 입력 넷(`branch` 필수·기본 main, `tests` 필수·기본 없음, `marker` 선택 4개·기본 default, `repeat` 기본 1) | `test_ac30_2_dispatch_has_four_inputs_as_spec`, `..._marker_choices_exclude_live` | 통과 |
| `AC30-2` | `live` 못 고름. 고를 수 없는 표시(`live`, `ui or live` 등)는 셸에서도 실패 | `..._marker_outside_choices_fails` (4) | 통과 |
| `AC30-2` | `manual` 외 모든 작업 `if`에 `!= 'workflow_dispatch'`, `manual`만 `==` | `..._only_manual_runs_on_dispatch` | 통과 |
| `AC30-2` | 어떤 `run:` 본문에도 `inputs.` 없음. `inputs`는 env·checkout `ref`·단계 `if`에만 | `..._no_inputs_expression_inside_run_scripts` | 통과 |
| `AC30-2` | `ref: inputs.branch`, `postgres:16`, 브라우저 설치는 `marker == 'ui'`일 때만, 비밀값·커버리지·Allure 없음 | `..._manual_checkout_service_and_browser` | 통과 |
| `AC30-2` | 고른 경로만 pytest에, default 식 = `addopts` 식, "통과 1/1" 요약 | `..._manual_runs_only_given_tests_and_writes_summary` | 통과 |
| `AC30-2` W-1 | 반복 3번 중 1번 실패 → "통과 2/3"·작업 실패. 20번 → "통과 20/20" | `..._repeat_counts_...`, `..._repeat_20_all_pass` | 통과 |
| `AC30-2` | `pg`면 `TEST_PG_URL` export | `..._pg_marker_sets_test_pg_url` | 통과 |
| `AC30-2` | 나쁜 `tests` 19가지(`;rm -rf /`, `$(id)`, 백틱, `|`, `&&`, `..`, `app/`, 절대경로, 옵션, `[1]`, 6개, 빈 값, `*`) → pytest 부르기 전 실패, 요약 없음 | `..._bad_tests_input_fails_before_pytest` (19) | 통과 |
| `AC30-2` | 나쁜 `repeat` 12가지(`0`, `21`, `05`, `-1`, `1.5`, `abc`, 빈 값, 앞뒤 공백, `1e1`, `20;id`, 줄바꿈) → 실패 | `..._bad_repeat_fails_before_pytest` (12) | 통과 |
| `AC30-2` | 5개 경로·`::이름` 허용 | `..._five_paths_and_node_ids_are_allowed` | 통과 |
| `AC30-2` (5장) | `deploy.yml`은 `conclusion == success && event == push`만 | `..._deploy_only_follows_push` | 통과 |
| `AC30-2` | 수동 실행 `tests/unit/test_call_rules.py marker=default` → `manual`만, 나머지 skipped, 125 passed, "통과 1/1" | CI run 50624664821 (`gh run view`로 다시 봄) | 통과 |
| `AC30-3` | 집계 `test` needs `[lint, test-part, coverage, perf]`, `ui` needs `[ui-part]`, `always()`. 이름 유지 | `test_ac30_3_gate_jobs_need_parts_and_keep_names` | 통과 |
| `AC30-3` | 집계 셸: 결과가 모두 success일 때만 0. failure·skipped·cancelled 하나면 실패 | `..._gate_fails_unless_all_success` (14) | 통과 |
| `AC30-3` W-3 | 샤드·집계 7개 작업 `timeout-minutes: 20`, matrix 2·3, `fail-fast: false` | `..._timeouts_and_matrix` | 통과 |
| `AC30-3` | 샤드 명령·`COVERAGE_FILE`·숨은 파일 업로드·`combine`·`--fail-under=85`·`relative_files`·perf 그대로 | `..._part_commands_and_coverage_combine` | 통과 |
| `AC30-3` | `allure-results-test-<n>`·`-ui-<n>`이 `allure-results-*`에 합쳐짐 | `..._allure_artifact_names_match_report_pattern` | 통과 |
| `AC30-3` | 쓰기 권한은 `allure-report`만, 비밀값 없음 | `..._write_permission_only_...`, `..._env_has_no_secrets_for_shards` | 통과 |
| `AC30-3` | 모든 파일이 정확히 한 샤드, 같은 입력 같은 결과, 빈 샤드 없음(test 2, ui 3) | `..._every_file_in_exactly_one_shard_and_deterministic` (2) | 통과 |
| `AC30-3` | 무거운 파일부터 가벼운 샤드로(무게 5·3·2·2 → 7/5) | `..._heaviest_first_to_lightest_shard` | 통과 |
| `AC30-3` | 빈 샤드면 빈 목록을 내며 성공하지 않음 | `..._empty_shard_never_prints_empty_list` | 통과 |
| `AC30-3` | `tests/ui` 밖에 `mark.ui` 없음 | `..._no_ui_mark_outside_tests_ui` | 통과 |
| `AC30-3` | 나눈 뒤 모으는 수 = 나누기 전 전체(기본 3775, 화면 652). 테스트 폴더가 샤드 루트·`ui`·`perf` 밖에 없음 | `..._shard_roots_cover_whole_default_run` | 통과 |
| `AC30-3` | 시간: 샤드마다 < 5분, 그룹 벽시계 test 4분 37초(전 11분 51초)·ui 5분 19초(전 12분 54초) | CI run 50624619922 작업 시각 | 통과(판정 < 10분) |

AC 2/2 통과. 코드 결함 0. spec 질문 0. 하네스 요청 0.

### 실패와 재현

실패 없음. 경계 하나(리뷰 R-1): `tests`에 줄바꿈이 들어가면 첫 줄만 검사·실행하고 나머지는 말없이 버린다. 실행은 안 되지만 spec 3.1 "어긋나면 바로 실패"와 다르다.
재현: `TESTS=$'tests/a.py\n$(touch /tmp/x)' MARKER=default REPEAT=1` 로 `manual` 스크립트를 `bash -e`로 돌림 → 종료 0, pytest 인자 `tests/a.py`만, 요약 "통과 1/1 (default: tests/a.py⏎$(touch /tmp/x))". `/tmp/x` 안 생김. 웹 UI 입력칸은 한 줄이라 `gh`·API로만 가능.

### 운영 환경 점검 (spec 5장)

| 항목 | 확인 |
| --- | --- |
| 배포 | `test_ac30_2_deploy_only_follows_push`. 수동 실행 run은 event `workflow_dispatch`. 실제 첫 deploy는 merge 뒤 확인 |
| 브랜치 보호 | 확인 못 함(설정을 못 봄, SQ-C4). 집계 이름 `test`·`ui`는 남음(테스트로 확인) |
| 비용 | 아래 R-3 |
| 비밀값 | `..._env_has_no_secrets_for_shards`, `..._write_permission_only_...` |
| 로그·동시 실행 | 해당 없음 / 샤드마다 VM 따로 |

### 실행 명령과 숫자

- `uv run pytest tests/acceptance/test_qa_ac30_ci.py -q -p no:cacheprovider`: 72 passed
- `uv run ruff check . && uv run ruff format --check .`: 통과
- 전체: `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85 -q -p no:cacheprovider`: `3847 passed, 1092 deselected, 17 warnings in 227.18s`, 커버리지 99.56%

## 2. 리뷰

### 결론

**merge 가능.** 차단 0, 주요 0, 경미 2, 제안 3. Dev 해석으로 spec을 고친 수: 0(spec 4장 I-28 표에 없던 두 파일 기대 바뀜은 상태 파일 ①로 기록, 아래 참고).

### 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 경미 | `.github/workflows/ci.yml:253` | spec 3.1 "어긋나면 바로 실패" | `read -ra PATHS <<< "$TESTS"`는 첫 줄만 읽는다. 줄바꿈 뒤 내용은 검사 없이 버려지고 성공한다. 실행·주입은 안 됨(재현 1장). 요약에 원문이 그대로 찍혀 오해를 부른다. 고침 예: 검사 앞에 `[[ "$TESTS" != *$'\n'* ]] \|\| fail "tests에 줄바꿈"` | 후속(C2에 한 줄로 넣기 권장). 사람 결정 아님 |
| R-2 | 경미 | `CLAUDE.md:99` | spec 3.2 | 기존 문장 "CI `test` 잡은 `-m "not ui and not perf and not pg"`를 써서 live 3개를 모은 뒤 건너뛴다"가 이제 `test-part`다. 바로 위 새 문단과 함께 읽으면 뜻은 통함 | 리드가 merge 뒤 기록 커밋에서 고침 |
| R-3 | 제안 | `ci.yml` 전체 | spec 5장 비용 | 작업 4개(test·ui·pg·allure) → 12개. 실제 작업 시간 합은 약 25분으로 전과 비슷하나, 분 단위 올림으로 청구 분은 약 34분(전 약 29분). repo가 PUBLIC이라 표준 러너는 무료. 사설로 바꾸면 사람 확인 | 기록만 |
| R-4 | 제안 | `ci.yml:1-8` | 없음 | PR에 push가 잦으면 이전 run 12작업이 끝까지 돈다. `concurrency: {group: ci-${{ github.ref }}, cancel-in-progress: ${{ github.event_name == 'pull_request' }}}` 검토 | 기록만 |
| R-5 | 제안 | `ci.yml:268` | 없음 | `marker=default`로 `tests/ui/…`를 고르면 모두 deselect(종료 5) → "통과 0/N". 맞는 실패지만 이유가 안 보임. 요약에 "고른 표시와 경로가 맞는지" 한 줄 | 기록만 |

### 문서 대조

| spec | 결과 |
| --- | --- |
| 3.1 입력 넷, `manual`만, env로만, 셸 검사, `live` 없음, "통과 n/N", 커버리지·Allure 없음 | 맞음(R-1 경계 하나). `manual` `timeout-minutes: 60`은 spec에 없음(W-3은 샤드·집계만). 화면 20번 반복을 덮는 Dev 결정 ②, 받아들임 |
| 3.2 작업 표 | 맞음. `perf`도 `allure-results-perf`를 따로 올림(전엔 test 결과에 섞임): 패턴으로 합쳐져 결과 같음 |
| 3.2 샤드 배정 | 맞음. 정렬·욕심쟁이·결정적. 빈 샤드는 단계 실패(전부 도는 일 막음) |
| 3.2 `relative_files`, `timeout 20`, 작업별 `permissions` 없음 | 맞음 |
| 3.2 판정 < 10분 | 맞음(샤드 최장 5분 4초, 그룹 4분 37초·5분 19초) |
| 4장 I-28 | 맞음. `test_allure_ci.py` 기대 바뀜은 표대로. 표에 "안 바뀜"이던 `test_ci_pg.py`와 QA `test_qa_ac26_1_pg_ci.py`도 바뀜: `TEST_PG_URL` 1→2는 3.1(`pg`면 `TEST_PG_URL`)의 결과, `pg` 잡 `if`는 3.1 "다른 작업 모두 `if`"의 결과, 실행 줄은 3.2 이동. 약하게 만든 곳 없음(`pg` 잡 `if`는 그 한 조건만 허용, 85 기준은 `coverage`에서 계속 검사) |
| 5장 배포 | 맞음. `deploy.yml` 안 바뀜, `event == 'push'`만 |
| 5장 브랜치 보호 | 집계 이름 `test`·`ui` 그대로. PR·push에선 집계가 `always()`로 늘 돌아 skipped가 성공으로 세지는 일 없음. 설정 확인은 사람(SQ-C4) |
| 5장 비밀값·동시 실행 | 맞음 |
| 6장 크기 | 앱 코드 0줄(spec 예상 0). CI·스크립트 약 270줄, 테스트 약 270줄. 400줄 기준(D-9)은 앱 코드 기준이라 해당 없음. 배수: 0/0 → 해당 없음 |
| 7장 W-1~W-3 | 맞음 |
| 8장 SQ-C1 | 기본값(test 2, ui 3) 그대로. 잰 시간이 판정 안이라 조정 필요 없음 |
| `JIRA_KEYS` | `"AC30": "KAN-61"` 한 줄 있음 |

### 그 밖에 본 것

- `needs`와 `if`: PR·push에선 모든 작업이 돌고, 집계는 `always()`라 앞 작업 실패·건너뜀에도 돌아 실패를 낸다. `test-part` 하나가 실패하면 `coverage`는 skipped → `test` 집계가 skipped로 실패. 수동 실행에선 집계·`allure-report`도 조건으로 skipped. matrix 작업의 `needs.<job>.result`는 샤드 하나라도 실패면 failure라 집계가 맞게 받는다.
- 커버리지: 샤드마다 `.coverage.<n>`, `include-hidden-files: true`(v4.4부터 점 파일 제외), `merge-multiple`로 작업 폴더에 받아 `combine`. `relative_files`로 경로가 맞는다. CI 합친 TOTAL 99%.
- 셸: GitHub 기본 셸 `bash -e`에서 `if pytest; then`·`|| fail`이 `-e`에 막히지 않음을 실제로 돌려 봄. 입력은 모두 `"$var"`로 인용, 배열 확장 `"${PATHS[@]}"`, `read -a`는 glob을 안 펼친다.
- 샤드 스크립트: 루트가 겹쳐도 `set`으로 한 번만. 파일 경로에 공백이 생기면 `$(cat shard.txt)`가 깨진다(지금 없음).
- 흔들린 테스트: 이번 CI·로컬에서 없음.

### 남은 위험·사람 확인

- 브랜치 보호 필수 검사 이름이 `test`·`ui`인지 사람이 한 번 본다(SQ-C4).
- merge 뒤 첫 main CI와 deploy가 도는지 리드가 본다(spec 5장, `AC30-3` 전후 시간 기록).

## G4 재확인

QA 결함 0이라 고친 커밋 없음. 이 커밋 head에서 QA 테스트 72개를 다시 돌려 통과. G4 조건(AC 2/2, 열린 결함 0, spec 질문 0, CI 통과) 채움.

## CI·리포트 링크

- PR CI(Dev head 73b1563): https://github.com/psk84/sdlc-prototype1/actions/runs/50624619922 (전부 성공, 합친 커버리지 99%)
- 수동 실행 `AC30-2`: https://github.com/psk84/sdlc-prototype1/actions/runs/50624664821 ("통과 1/1 (default: tests/unit/test_call_rules.py)", 125 passed)
- Allure 리포트: 위 PR CI run의 `allure-report` 아티팩트(14일). 이 QA 커밋의 CI는 push 뒤 PR #78 checks에서 본다

# agent/dev-KAN-61-c1 (KAN-61, PR C1)

| 항목 | 값 |
| --- | --- |
| 단계 | Dev 끝 (2026-12-20, 맥북 로컬 T-1). PR을 올린 뒤 CI 확인, 수동 실행 확인, QA·리뷰 겸임(T-4) |
| 담은 것 | spec 3.1 `workflow_dispatch`(입력 넷, `manual` 작업, 입력은 env로만, 셸 검사, `live` 없음, "통과 n/N" 요약), 3.2 작업 나누기(`lint`, `test-part` 2, `coverage`, `perf`, 집계 `test`, `ui-part` 3, 집계 `ui`, 모두 `timeout-minutes: 20`), `scripts/ci_shard.py`, `relative_files`, `JIRA_KEYS` AC30 |
| 테스트 | `uv run pytest -m "not ui and not perf and not pg" --cov --cov-fail-under=85`: 3775 passed, 1092 deselected, 커버리지 99.56%. 새 파일 `tests/unit/test_ci_shard.py`, `tests/unit/test_ci_dispatch.py` |
| 크기 | `app/` 0줄 (CI·스크립트·테스트) |
| 마이그레이션 | 없음 |
| 남은 일 | CI 결과와 작업별 시간, `AC30-2` 수동 실행(`tests=tests/unit/test_call_rules.py marker=default`) 링크 |

## 기록할 것

| 시각 | 무엇 | 분류 (사람 결정 / 리드 ① 문서·코드 맞추기 ② 기술 결정 ③ 크기 예외) | 근거 |
| --- | --- | --- | --- |
| 2026-12-20 | 샤드 번호는 1부터(`--index 1..n`), 아티팩트 `allure-results-test-1`·`-ui-1`. 배정 목록은 따로 단계(`> shard.txt`)에서 만든다: 빈 샤드면 그 단계가 실패해 "빈 목록으로 pytest가 전부 도는" 일을 막는다 | ② | spec 3.2 |
| 2026-12-20 | `perf` 작업도 Allure 결과를 `allure-results-perf`로 올린다(전에는 `test` 작업 결과에 섞여 있었음). 샤드 커버리지 파일은 `retention-days: 1`, `include-hidden-files: true`(점 파일) | ② | spec 3.2 |
| 2026-12-20 | `manual` 작업은 `timeout-minutes: 60`(화면 테스트 20번 반복을 덮게). 샤드·집계는 spec대로 20 | ② | spec 3.1, W-3 |
| 2026-12-20 | 기존 테스트 기대 바뀜(I-28): spec 4장 표의 `test_allure_ci.py` 외에 `tests/unit/test_ci_pg.py`(SQLite 실행 줄 위치, `TEST_PG_URL` 1 → 2: 수동 실행 `marker=pg`), QA `tests/acceptance/test_qa_ac26_1_pg_ci.py`(`pg` 잡의 `if`는 수동 실행 제외 조건 하나만 허용, 커버리지 줄은 `test-part`·기준 85는 `coverage`) | ① (I-28, spec 4장 표에 두 파일 더함) | spec 3.1·3.2 |
| 2026-12-20 | `allure-report`의 `if`를 `always() && github.event_name != 'workflow_dispatch'`로 | ① | spec 3.1 |

다음 할 일 한 줄: PR CI 초록 확인 → 수동 실행 1번 → QA·리뷰 겸임 보고서 → D-4 merge → C2.
열린 PR·merge 대기: #74(스프린트 6 회고 브리핑, 다른 세션 것, 손대지 않음).

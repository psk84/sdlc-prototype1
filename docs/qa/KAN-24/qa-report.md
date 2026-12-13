작성: QA Agent · 2026-12-13 · 대상: PR #16 (`agent/dev-KAN-24`) · Jira: KAN-24 · 기준: spec `docs/specs/KAN-24/spec.md` 2~4장, 기획서 5장 비기능(p95 200ms)

## 1. 결론

수용 기준 **5개 중 5개 통과**(AC24-1~AC24-5). 새 인수 테스트 4개(AC24-4 3개, AC24-5 1개) 통과. 코드 결함 0건, 문서 문제 0건, 하네스 요청 0건.

QA는 애플리케이션 코드(`app/`)와 Dev 테스트 코드를 읽지 않았다. 이 작업은 측정 도구라서 QA는 (1) spec 4장 매핑대로 Dev 테스트의 실행 결과와 (2) 결과 파일·설정·문서를 spec 3장·5장 문장과 대조했다.

## 2. AC별 결과

| AC | 확인 | 결과 | 비고 |
| --- | --- | --- | --- |
| AC24-1 | `uv run pytest -m perf` 실행 → 1 passed, `reports/perf.json` 생성 | 통과 | 결과 파일 키 `git_sha`, `measured_at`, `python`, `routes` (spec 3장과 같음). `routes`는 P1~P7, 경로마다 `p50`, `p95`, `max`, `n`, `retried`, `n`은 모두 200. QA 시점 로컬 p95 최대 4.1ms(P5), CI 5.3ms. Review R-1(측정 순서) 뒤 다시 잰 값은 `docs/perf/README.md`, 재측정 없음 |
| AC24-2 | Dev 단위 `tests/unit/test_perf_stats.py` (spec 매핑대로 unit) | 통과 | 1~200 → 190, 같은 값 200개 → 그 값 포함 7개 통과 |
| AC24-3 | 같은 파일 `test_parse_log_line_restores_format_line_output` | 통과 | |
| AC24-4 | `tests/acceptance/test_ac24_perf_measurement.py` 3개 | 통과 | CI `test` 작업에 `uv run pytest -m perf` 단계, 커버리지 실행은 `not perf`, 아티팩트 `reports/perf.json`. 기본 실행에서 `perf` 제외, `reports/`가 git 무시. PR #16 CI 실행에서 아티팩트 `perf-report`가 실제로 올라온 것을 내려받아 확인 |
| AC24-5 | 같은 파일 `test_ac24_5_baseline_table_has_all_routes_under_limit` | 통과 | `docs/perf/README.md` 표에 CI·로컬 두 줄(Review R-1 뒤 다시 적음), P1~P7 값 모두 0~200ms |

## 3. 결함과 질문

없음.

## 4. 남은 위험

- 판정 기준 200ms가 실제 값(수 ms)보다 40배 이상 커서, 성능이 몇 배 나빠져도 CI는 통과한다. 회귀를 잡으려면 기준값 대비 비율 경고가 필요하다(spec 범위 밖, 회고 후보).
- 측정은 메모리 SQLite, 순차 요청이다. 운영 PostgreSQL·동시 요청 성능은 다루지 않는다(spec SQ-1).
- CI 결과 파일의 `git_sha`는 PR 실행에서 merge 커밋 sha다(README 표에 표시).

## 5. 실행 명령과 숫자

- `uv run pytest -q` → 251 passed, 1 skipped (QA 테스트 4개 포함)
- `uv run pytest -m perf -q` → 1 passed (5.3s)
- `uv run ruff check . && uv run ruff format --check .` → 통과

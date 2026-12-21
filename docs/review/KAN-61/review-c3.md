# KAN-59 PR C3 QA·리뷰 (T-4 겸임)

작성: QA·리뷰 겸임 agent (Dev와 다른 agent) · 2026-12-21 · PR #80 `agent/dev-KAN-59-c3` (head c004731) · 기준: I-54(`docs/status/README.md`), KAN-61 spec 2.3, review-c2 R-2, KAN-59 Jira 댓글 10196·10197·10200

## 결론

**merge 가능**, 단 CI 수동 실행 한 번(I-54)은 끝까지 확인하지 못함(아래 "수동 실행"). 사람이 merge 전에 그 결과를 본다. 차단 0, 주요 0, 경미 0, 제안 2. Dev 해석으로 spec을 고친 수: 0.

## 1. QA

`app/` 0줄이라 변이 검사 없음. 애플리케이션 코드는 읽지 않았다. 바뀐 파일은 테스트 1개(+3줄)와 상태 파일뿐이다.

| 확인 | 근거 | 결과 |
| --- | --- | --- |
| 두 번 흔들린 테스트에만 `flaky` | `grep flaky`: `pyproject.toml` 등록 1건, `tests/ui/test_qa_ac21_6b2_polling.py:139` 데코레이터 1건뿐. 한 번 흔들린 `test_race_d_…`에는 안 달림 | 맞음 |
| 건너뛰기·삭제·xfail 없음 | diff는 데코레이터와 주석 추가뿐, 테스트 본문 그대로 | 맞음 |
| 후속 티켓 | KAN-69가 상태 파일 표 두 줄에 있음. 원인 고친 뒤 표시를 뗀다고 주석에 적음 | 맞음 (Jira KAN-69 존재는 이 환경에서 확인 안 함, 아래 제안 R-2) |
| CI가 `flaky`를 빼거나 다시 돌리지 않음 | `ci.yml`의 pytest 표현식은 `not ui and not perf and not pg`, `ui`, `perf`, `pg`, 수동 실행 `EXPR`뿐. `pyproject.toml addopts`는 `not ui and not perf and not live and not pg`. `not flaky`, `--reruns`, `rerun` 없음. conftest에 `flaky` 처리 없음 | 맞음 |
| 주석·표의 사실 | KAN-59 댓글 10196(`race_d`, PR #74 `e2ca4f8`, 1개 기대 2개 보임), 10197(`spec_7_4`, #74 `c03f3b1`, "셋째 요청(붙잡음)이 시간 안에 채워지지 않았다"), 10200(#77에서 다시 실패). #74는 HTML 문서만, #77은 문서만 바뀐 PR | 맞음 |
| 상태 파일 "스프린트 6 #74, 두 번째 #77" | 댓글 10200 "스프린트 6 PR #74에서도 같은 실패" | 맞음 |
| 원인 추정 칸 | "추정"이라고 적음. 근거는 댓글 10197의 "기다림 시간 여유와 CI 러너 부하" | 과장 없음 |
| 크기 | 앱 코드 0줄, 테스트 3줄. 400줄 기준 해당 없음 | 맞음 |

### 실행 명령과 숫자

- `uv run pytest -m ui tests/ui/test_qa_ac21_6b2_polling.py -q -p no:cacheprovider`: `12 passed, 1 warning in 26.86s`
- `uv run pytest -m "not ui and not perf and not pg" tests/unit tests/acceptance -q -x -p no:cacheprovider`: `3232 passed, 418 deselected, 9 warnings in 202.04s`
- PR CI(run 50708645968): `lint`, `test`(두 샤드), `ui`(세 샤드), `perf`, `pg`, `coverage`, `allure-report` 모두 통과. `manual`은 PR에선 건너뜀(설계대로).

## 2. 리뷰

### 지적

| ID | 심각도 | 파일:줄 | 근거 | 내용 | 처리 |
| --- | --- | --- | --- | --- | --- |
| R-1 | 제안 | `pyproject.toml:36`, `docs/status/README.md` | I-54 | `flaky`는 표시일 뿐 CI는 그대로 돌리고 실패하면 빨강이다(의도대로). 다음 흔들림 때 사람이 "표시했는데 왜 빨강인가"를 헷갈리지 않게, 상태 틀에 "표시해도 CI는 똑같이 돈다" 한 줄 | 기록만 |
| R-2 | 제안 | `docs/status/agent-dev-KAN-59-c3.md` | I-54 | "한 번 더 흔들리면 `flaky`" 대상(`race_d`)을 KAN-69 본문에 적어 두면 놓치지 않는다. KAN-69의 Jira 본문은 이 환경에서 못 봤다 | 기록만 |

### 대조

- review-c2 R-2("두 번"의 범위): 상태 파일이 "스프린트를 넘어 같은 테스트의 실패를 센다"로 정하고 리드 ①로 기록. 첫 사례(#74 스프린트 6, #77 스프린트 7)가 이 정의에 맞음.
- spec 2.3: 두 번 → `flaky` 표시, 건너뛰지 않음, 후속 티켓 — 모두 충족. "CI 수동 실행 한 번 다시"는 아래.

## G4 재확인

QA 결함 0이라 고친 커밋 없음. 이 브랜치에서 화면 파일(12개)과 기본 실행(unit·acceptance 3232개)을 다시 돌려 통과. PR CI 전부 통과.

## 수동 실행(I-54) 결과

- run 50708644213 (workflow_dispatch, head c004731): 보고서 작성 시점(약 16분 경과)에도 `queued`, 작업(job) 0개로 시작하지 않음. "통과 n/N" 요약을 못 봤다. GitHub 쪽 대기로 보이며, 끝나면 단계 요약의 "통과 n/N"을 상태 파일에 적는다
- 실행 링크: https://github.com/psk84/sdlc-prototype1/actions/runs/50708644213
- (리드 덧붙임 2026-12-21) 같은 입력으로 다시 띄운 run 50710460941: `manual` 성공, "통과 1/1 (ui: tests/ui/test_qa_ac21_6b2_polling.py::test_spec_7_4_next_poll_10s_after_response_and_never_overlaps)". https://github.com/psk84/sdlc-prototype1/actions/runs/50710460941

## CI·리포트 링크

- PR CI: https://github.com/psk84/sdlc-prototype1/actions/runs/50708645968 (성공)
- Allure 리포트: 위 PR CI run의 `allure-report` 아티팩트

## 남은 위험·사람 확인

- 흔들림은 고쳐지지 않았다. 표시만 했고 원인 고치기는 KAN-69다. 그 사이에도 `ui`가 이 테스트로 빨개질 수 있다. 그때는 `ui`를 다시 돌린다.

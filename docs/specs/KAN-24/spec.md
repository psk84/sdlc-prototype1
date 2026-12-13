작성: Spec Agent · 2026-12-13 · 작업: KAN-24 (KAN-13 리뷰 R-3 후속, 에픽 없음) · 입력: docs/planning/01-requirements.md 5장 비기능, docs/specs/KAN-4/spec.md 비기능, docs/specs/KAN-13/spec.md 9장, docs/design/harness.md 7장, `app/adapters/inbound/http/logging.py`

이 문서는 API 응답 시간 p95를 재는 테스트의 spec이다. 기획서 5장 "LLM 시간을 뺀 서버 처리 p95 200ms 이하"는 이미 있는 기준인데, 이를 재는 테스트가 repo에 없다(KAN-13 G5 R-3, spec-writer 체크리스트 I-17). 새 기능이 아니라 측정 도구다. 수용 기준은 이 spec의 `AC24-n`이 정한다. 원본은 repo이고 Confluence·Notion에는 사본을 둔다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 기획서 5장 비기능 "p95 200ms, LLM 제외" | 2장 기준값 |
| Jira KAN-24 "대상 경로" 목록 | 2.2 경로 표 |
| Jira KAN-24 "CI에서 흔들림을 줄이는 기준" | 2.3 반복 횟수·준비 요청·기준 |
| 하네스 설계 7장 "H-11 전후 같은 방법으로 비교" | 3장 기록 파일, 4장 순서(KAN-23 PR 1보다 먼저) |
| 기존 요청 로그 `duration_ms` | 2.1 측정 방법(서버 안에서 잰 시간) |
| Jira KAN-24 "하네스 관측과 연결 검토" | 6장 SQ-2 |

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 측정 위치 | 요청 로그 미들웨어가 이미 재는 `duration_ms`(서버 안 처리 시간) | 클라이언트 오버헤드를 빼고, 운영 로그와 같은 숫자를 본다 |
| 환경 | `TestClient`, `FakeLlm`(대기 0), 메모리 SQLite | 기획서 "가짜 LLM, LLM 시간 제외" |
| 실행 | pytest 마커 `perf`. 기본 실행(`not ui`)에서 빼고 CI에 단계 하나 추가 | 커버리지 측정과 섞이지 않게 |
| 판정 | 경로마다 p95 ≤ 200ms면 통과 | 기획서 기준 그대로 |
| 기록 | 실행마다 JSON 결과 파일, 기준값은 `docs/perf/README.md`에 사람이 옮겨 적음 | CI 숫자는 흔들리므로 기준 문서는 merge 때 고정 |

## 2. 측정

### 2.1 방법

- `tests/perf/conftest.py`가 `app.request` 로거에 핸들러를 붙여 요청마다 `path`, `method`, `status`, `duration_ms`를 모은다(로그 한 줄을 `format_line` 형식대로 파싱).
- 경로마다 준비 요청 20번(버림) 뒤 측정 요청 200번. p95 = 정렬한 200개 중 190번째 값(1부터 셈, 최근접 순위법). p50·최대값도 함께 기록.
- 모든 응답이 기대 상태 코드여야 한다(아니면 측정 실패).

### 2.2 대상 경로와 데이터

| ID | 요청 | 준비 데이터 | 기대 상태 |
| --- | --- | --- | --- |
| P1 | `POST /v1/conversations` | 없음 | 201 |
| P2 | `GET /v1/conversations?limit=20` | 대화 50개 | 200 |
| P3 | `POST /v1/conversations/{id}/messages` (FakeLlm 텍스트 답) | 대화 1개, 이전 메시지 38개 | 201 |
| P4 | `POST .../messages` (FakeLlm 각본 `add_todo` → 텍스트, 왕복 2번) | 위와 같음 | 201 |
| P5 | `GET /v1/todos` | 할 일 100개 | 200 |
| P6 | `PATCH /v1/todos/{id}` (제목 바꾸기) | 할 일 100개 | 200 |
| P7 | `DELETE /v1/todos/{id}` | 측정마다 새 할 일 하나를 미리 만들어 둠(준비 시간은 재지 않음) | 204 |

- P3·P4는 하루 한도(100)에 걸리지 않게 `DAILY_MESSAGE_LIMIT=100000` 설정으로 앱을 만든다.
- KAN-28이 merge되면 `GET /v1/todos/briefing`, `/upcoming`(할 일 100개)을 P8·P9로 더한다(KAN-28 PR 1의 작업).

### 2.3 흔들림 줄이기

- 판정 기준 200ms는 예상값(수 ms)보다 훨씬 크므로, CI 러너의 흔들림으로 실패할 가능성이 낮다. 그래도 한 경로가 기준을 넘으면 그 경로만 한 번 다시 재고 두 번째 값으로 판정한다(재측정은 결과 파일에 `retried: true`).
- 가비지 컬렉션은 측정 구간에서 끄지 않는다(실제와 같게).

## 3. 기록

- 결과 파일: `reports/perf.json`(git 무시, CI는 아티팩트로 올림). 형식: `{"git_sha": "...", "measured_at": "UTC ISO", "python": "3.12.x", "routes": {"P1": {"p50": 1.2, "p95": 2.3, "max": 5.0, "n": 200, "retried": false}, ...}}`.
- 기준 문서: `docs/perf/README.md`. 표 하나(측정 날짜, git sha, 경로별 p95, 실행 환경)를 사람이 읽기 좋게 남긴다. 이 PR에서 첫 줄(H-11 전 기준값, CI 러너 값)을 적는다. KAN-23 PR 1이 같은 방법으로 잰 줄을 더한다(전후 비교).
- `.gitignore`에 `reports/` 추가.

## 4. 수용 기준과 테스트 (`AC24-n`)

실행 위치: `perf`는 로컬·CI.

| AC | 기대 | 위치 |
| --- | --- | --- |
| AC24-1 | `uv run pytest -m perf`가 P1~P7을 재고 모두 p95 ≤ 200ms면 통과, `reports/perf.json` 생성 | perf |
| AC24-2 | p95 계산 함수 단위 테스트: 1~200 값 → 190, 같은 값 200개 → 그 값 | unit |
| AC24-3 | 로그 파싱 단위 테스트: `format_line` 출력 → path·duration_ms 복원 | unit |
| AC24-4 | CI `test` 작업에 `uv run pytest -m perf -p no:cacheprovider` 단계가 있고 결과 파일을 아티팩트로 올림 | CI 설정 확인(리뷰) |
| AC24-5 | `docs/perf/README.md`에 첫 기준값 줄 | 리뷰 |

## 5. 바뀌는 파일과 PR

```
tests/perf/__init__.py, conftest.py, test_p95.py (새)
tests/unit/test_perf_stats.py (새)          # AC24-2, AC24-3
pyproject.toml                              # 마커 perf, addopts = "-m 'not ui and not perf'"
.github/workflows/ci.yml                    # perf 단계, 아티팩트 업로드
.gitignore                                  # reports/
docs/perf/README.md (새)
```

| PR | 먼저 merge되어야 할 것 | 예상 변경(테스트 제외) |
| --- | --- | --- |
| `agent/dev-KAN-24` | 없음. **KAN-23 PR 1보다 먼저** merge(전 기준값) | 약 40줄(설정·문서), 테스트 약 150줄 |

이 작업의 하나뿐인 PR이라 마지막 PR(G5)이다. 같은 날 merge 대기인 다른 마지막 PR과 묶어 보고할 수 있다(D-5).

## 6. 미결 사항과 결정 기록

| ID | 질문 | 기본값 (G2 결정 2026-12-13: 모두 기본값) |
| --- | --- | --- |
| SQ-1 | 동시 요청 부하(여러 사용자 동시)도 재나? | 이번엔 아니오. 순차 요청의 서버 처리 시간만. 동시성 동작은 KAN-23 테스트 H-1~H-3이 확인한다 |
| SQ-2 | 하네스 관측(설계서 H-7 사용량 측정, 실행 추적)과 연결하나? | 이번엔 아니오. H-7 증분 때 같은 결과 파일 형식에 도구 호출 수·왕복 수를 더하는 것을 후보로 남긴다 |
| SQ-3 | 기준을 넘으면 CI를 실패시키나? | 예(재측정 1번 뒤에도 넘으면 실패) |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-13 | 최초 작성 (Spec Agent) |
| 2026-12-13 | G2 승인(사람, "제안대로"): AC보다 넓은 동작·미결 사항의 W·SQ 모두 기본값 |

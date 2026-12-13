작성: Spec Agent · 2026-12-13 · 작업: KAN-33 Allure 테스트 리포트 도입 (에픽 없음) · 입력: Jira KAN-33, 사람 결정(2026-12-13), `pyproject.toml`, `.github/workflows/ci.yml`, `tests/conftest.py`, `tests/ui/conftest.py`, `docs/planning/01-requirements.md` 매핑 표, `docs/specs/*/spec.md`, allurereport.org 문서

이 문서는 테스트 결과를 Allure 리포트(HTML)로 모아 PR마다 보는 작업의 spec이다. 서비스 기능이 아니라 테스트·CI 도구다. 테스트 코드는 하나도 고치지 않고(데코레이터를 붙이지 않음), 폴더와 테스트 이름에서 분류를 자동으로 만든다. 수용 기준은 이 spec의 `AC33-n`이 정한다(기획 변경 없음, 정책 변경 없음). 원본은 repo이고 Confluence·Notion에는 사본을 둔다.

## 0. 이 spec을 만든 방법 (추적)

| 입력 | 이 spec에서 쓴 곳 |
| --- | --- |
| 사람 결정 2026-12-13 "Allure 3(npm `allure`) + `allure-pytest`, 기록·추세 제외" | 1장 결정 요약, 7장 SQ에서 다시 묻지 않음 |
| 사람 결정 "PR마다 CI 아티팩트 + `allure-framework/allure-action@v0` PR 요약 코멘트, GitHub Pages는 미룸(공개 repo)" | 2.4 CI 흐름, 3장 위험 |
| 사람 결정 "분류는 `tests/conftest.py` 한 곳에서 자동" | 2.1 분류 규칙 |
| 사람 결정 "`test`·`ui` 작업 결과를 HTML 리포트 하나로 합침" | 2.4 `allure-report` 작업 |
| 사람 결정 "QA 보고서와 G4·G5 보고에 리포트 링크" | 2.6, `AC33-10` |
| `pyproject.toml` addopts `-m 'not ui and not perf'`, 마커 `ui`·`perf` | 2.5 로컬 실행은 바뀌지 않음 |
| `.github/workflows/ci.yml` 작업 `test`(ruff, 커버리지, perf, `perf-report` 아티팩트)·`ui` | 2.4, `AC33-7` (그대로 둠) |
| 테스트 이름 규칙 `test_acN_M_...`(N=1~9, 24, 25), `test_hN_...`(KAN-23 spec 8장 H-n) | 2.1 이름 → 라벨 |
| 요구사항 기획서 "스토리 매핑" 표(S1~S13 → Jira 키), KAN-24·KAN-25 spec의 `AC24-n`·`AC25-n`, KAN-23 spec 8장 `H-n` | 2.2 Jira 키 매핑 |
| `uv.lock` pytest-playwright 0.10.0, `tests/ui/conftest.py`에 스크린샷 설정 없음 | 2.3 화면 실패 스크린샷 |
| 기존 인수 테스트 `tests/acceptance/test_ac24_perf_measurement.py`(ci.yml의 `- run:` 줄을 읽음) | `AC33-7`, 5장 "기존 테스트" |

참고: 작업 지시에는 ci.yml에 `build` 작업이 있다고 적혀 있었으나, 실제 이미지 빌드는 별도 워크플로 `.github/workflows/image-build.yml`(작업 `build`)이다. 이 작업은 `image-build.yml`, `deploy.yml`을 건드리지 않는다.

## 1. 결정 요약

| 항목 | 결정 | 이유 |
| --- | --- | --- |
| 결과 수집 | Python `allure-pytest`(dev 의존성). 결과는 `--alluredir allure-results`를 줄 때만 쓴다 | 로컬 기본 실행(`uv run pytest`)은 그대로, Node 없이 돈다 |
| 리포트 생성 | Allure 3, npm 패키지 `allure`. CI의 새 작업에서만 Node로 `allure generate` | 사람 결정. Python 쪽에 Node 의존성을 넣지 않는다 |
| 기록·추세 | 쓰지 않음 | 사람 결정. Allure 3는 실행 사이 기록을 옮기지 않는다 |
| 분류 | `tests/conftest.py`의 hook 하나가 폴더·테스트 이름에서 라벨을 붙인다. 규칙(순수 함수와 매핑 표)은 `tests/allure_support.py` | 테스트 수백 개에 데코레이터를 붙이지 않는다. 규칙만 단위 테스트로 고정 (perf의 `tests/perf/stats.py`와 같은 방식) |
| 화면 실패 | `tests/ui/conftest.py` hook이 실패한 화면 테스트의 `page` 스크린샷(PNG)을 Allure에 첨부 | `page` 픽스처는 화면 테스트에만 있다. 분류(모든 테스트)와 달리 `ui` 폴더 일이라 그 conftest에 둔다 |
| CI 적용 방식 | `test`·`ui` 작업에 작업 단위 `env: PYTEST_ADDOPTS`로 `--alluredir` 등을 더한다. 기존 `- run:` 줄은 한 글자도 바꾸지 않는다 | 커버리지·perf 단계가 그대로임을 줄 단위로 확인할 수 있다 |
| 합치기 | 새 작업 `allure-report`(`needs: [test, ui]`, 항상 실행)가 두 결과를 내려받아 리포트 하나로 만든다 | 사람 결정 |
| 공개 | PR마다 아티팩트 `allure-report` + PR 요약 코멘트. GitHub Pages 없음 | 사람 결정(공개 repo) |

## 2. 동작

### 2.1 분류 규칙 (`tests/conftest.py` → `tests/allure_support.py`)

테스트 하나마다 아래 라벨을 붙인다. 함수 `labels_for(rel_path: str, test_name: str) -> list[tuple[str, str]]`(이름은 Dev가 정해도 된다)는 순수 함수이고, hook은 결과를 Allure 마커(또는 `allure.dynamic.*`)로 옮기기만 한다. 방식은 Dev가 고르되 `AC33-4`가 실제 결과 파일로 확인한다.

**폴더 → 층(suite).** `rel_path`는 repo 루트 기준 경로(`tests/<폴더>/...`). `tests/` 바로 아래 폴더 이름으로 정한다.

| 폴더 | `parentSuite` 라벨 값 | `layer` 라벨 값 |
| --- | --- | --- |
| `tests/unit` | `Dev 단위` | `unit` |
| `tests/api` | `Dev API` | `api` |
| `tests/acceptance` | `QA 인수` | `acceptance` |
| `tests/ui` | `화면` | `ui` |
| `tests/perf` | `성능` | `perf` |
| 그 밖 | 붙이지 않음(Allure 기본값) | 붙이지 않음 |

- `suite`·`subSuite`는 Allure 기본값(모듈·클래스)을 그대로 둔다.

**테스트 이름 → 스토리.** 매개변수 표시(`[...]`)를 뗀 함수 이름에 정규식을 맞춘다(대소문자 구분, 앞에서부터).

| 이름 모양 | 정규식 | `feature` | `story` | 예 |
| --- | --- | --- | --- | --- |
| `test_acN_M_...` | `^test_ac(\d+)_(\d+)(_|$)` | `ACN` | `ACN-M` | `test_ac25_3_other_rows...` → feature `AC25`, story `AC25-3` |
| `test_hN_...` | `^test_h(\d+)(_|$)` | `H` | `H-N` | `test_h2_same_user...` → feature `H`, story `H-2` |
| 그 밖 | | 붙이지 않음 | 붙이지 않음 | `test_update_title...` |

- `test_acN_...`처럼 M이 없는 이름은 "그 밖"으로 본다(지금 repo에 없음). 숫자 앞의 0은 그대로 둔다(정규화하지 않음).

### 2.2 Jira 링크 (id → Jira 키)

story가 붙은 테스트에 Allure `issue` 링크 하나를 붙인다(`allure.issue("KAN-25")`처럼 이름만, URL은 CI의 링크 패턴이 만든다, 2.4). 매핑은 `tests/allure_support.py`의 표 하나다.

**규칙.** ① `AC1`~`AC13`의 숫자는 기획서 스토리 번호 S1~S13이고, Jira 키는 요구사항 기획서 "스토리 매핑" 표를 따른다. ② `AC24`부터는 spec이 직접 정한 AC라 숫자가 그 작업의 Jira 키 번호와 같다(KAN-24 spec의 `AC24-n`, KAN-25의 `AC25-n`, 이 spec의 `AC33-n`). ③ `H-n`은 KAN-23 spec 8장의 테스트 id라 KAN-23이다. ④ 표에 없는 id는 story·feature만 붙이고 링크는 붙이지 않는다.

| id | Jira 키 | 근거 |
| --- | --- | --- |
| AC1 | KAN-5 (단, **AC1-5는 KAN-11**) | 기획서 매핑 표 "KAN-5 (AC1-5: KAN-11)" |
| AC2 | KAN-6 | S2 |
| AC3 | KAN-7 | S3 |
| AC4 | KAN-8 | S4 |
| AC5 | KAN-9 | S5 |
| AC6 | KAN-10 | S6 |
| AC7 | KAN-18 | S7 |
| AC8 | KAN-19 | S8 |
| AC9 | KAN-20 | S9 |
| AC10 | KAN-29 | S10 (에픽 KAN-28, 아직 테스트 없음) |
| AC11 | KAN-30 | S11 (에픽 KAN-28) |
| AC12 | KAN-31 | S12 (에픽 KAN-28) |
| AC13 | KAN-32 | S13 (에픽 KAN-28) |
| AC14 이상 | `KAN-{N}` | 규칙 ② (지금은 AC24, AC25, AC33) |
| H | KAN-23 | KAN-23 spec 8장 |

- 규칙 ②의 범위를 "14 이상"으로 둔 까닭: 기획서 스토리는 S13까지이고 KAN-14~KAN-23에는 `ACn` 테스트가 없다. 앞으로 기획서에 S14가 생기면 이 표에 한 줄을 더한다(W-4).
- 기획서에 스토리가 더해지면 표를 고치는 것이 그 작업 Dev의 일이다. 빠뜨리면 링크가 틀린 키를 가리킬 수 있어 7장 SQ-6에 적는다.

### 2.3 화면 실패 스크린샷 (`tests/ui/conftest.py`)

- `pytest_runtest_makereport` hookwrapper. `call` 단계가 실패했고 테스트가 `page` 픽스처를 쓰면 `page.screenshot(full_page=True)`의 PNG를 `allure.attach(..., name="screenshot", attachment_type=allure.attachment_type.PNG)`로 붙인다.
- `setup`·`teardown` 실패, 통과, 건너뜀에는 붙이지 않는다.
- 스크린샷 자체가 실패하면(페이지가 닫힘 등) 예외를 삼키고 첨부 없이 넘어간다. 테스트 결과(실패)는 바뀌지 않는다(W-3).
- 판단 로직은 `tests/allure_support.py`의 함수(예: `attach_failure_screenshot(page, report, attach)`)로 빼서 가짜 `page`로 단위 테스트한다.
- pytest-playwright의 `--screenshot`·`--output` 옵션은 쓰지 않는다(파일만 남고 Allure 첨부가 아님).

### 2.4 CI 흐름 (`.github/workflows/ci.yml`)

```
test (기존 단계 그대로 + env PYTEST_ADDOPTS) ─┐   업로드 allure-results-test
ui   (기존 단계 그대로 + env PYTEST_ADDOPTS) ─┤   업로드 allure-results-ui
                                              └→ allure-report (needs: [test, ui], if: always())
                                                   내려받기(두 결과 합침) → Node → allure generate
                                                   → 아티팩트 allure-report → (PR만) allure-action 코멘트
```

- `test`·`ui` 작업: 작업 단위 `env`에 `PYTEST_ADDOPTS: "--alluredir=allure-results --allure-link-pattern=issue:https://psk84.atlassian.net/browse/{}"`. `test` 작업은 커버리지 단계와 perf 단계가 같은 폴더에 결과를 더한다(`--clean-alluredir` 쓰지 않음). 마지막 단계로 `actions/upload-artifact@v4`, `if: always()`, 이름 `allure-results-test` / `allure-results-ui`, 경로 `allure-results/`, `if-no-files-found: warn`.
- `allure-report` 작업(새로 만듦):
  - `needs: [test, ui]`, `if: ${{ always() }}`(테스트가 실패해도 리포트를 만든다. 실패를 보려고 만드는 리포트다).
  - `permissions: contents: read, actions: read, pull-requests: write, checks: write`. 이 권한은 **이 작업에만** 준다(워크플로 전체에 주지 않음).
  - `actions/download-artifact@v4`, `pattern: allure-results-*`, `merge-multiple: true`, `path: allure-results`.
  - `actions/setup-node@v4`(Node 버전 SQ-2), `npm install -g allure@3`(버전 고정 SQ-1), `allure generate allure-results -o allure-report`.
  - `actions/upload-artifact@v4`, 이름 **`allure-report`**, 경로 `allure-report/`, 보관 기간 SQ-4.
  - PR일 때만(`if: github.event_name == 'pull_request'`): `allure-framework/allure-action@v0`, 입력 `report-directory: allure-report`, `github-token: ${{ secrets.GITHUB_TOKEN }}`. 정확한 입력 이름과 필요한 리포트 설정 파일은 SQ-3.
- `test`·`ui` 작업의 기존 `- run:` 줄, `perf-report` 아티팩트 단계, `permissions` 없음(기본값)은 그대로다.
- 링크 패턴의 Jira 주소는 이미 repo 문서(`docs/analysis/2026-12-13-report.md`의 Confluence 링크)에 나온 사이트다. 비밀값이 아니다. 로컬 실행에는 패턴이 없어 링크가 이름(`KAN-25`)만 남는다.

### 2.5 로컬 실행

- `uv run pytest`, `uv run pytest --cov`, `uv run pytest -m ui`, `uv run pytest -m perf`는 지금과 같다. `--alluredir`를 주지 않으면 결과 파일을 쓰지 않는다. Node가 필요 없다.
- 로컬에서 리포트를 보려면(선택): `uv run pytest --alluredir allure-results` 뒤 Node가 있는 PC에서 `npx allure@3 generate allure-results -o allure-report`. README에 적는다.
- `.gitignore`에 `allure-results/`, `allure-report/`를 더한다.

### 2.6 보고서 링크

- 이 PR부터 QA 보고서(`docs/qa/{키}/qa-report.md`) 5장 "실행 명령과 숫자"와 G4·G5 보고에 그 PR CI 실행의 `allure-report` 아티팩트 링크(또는 PR 요약 코멘트 링크)를 한 줄 적는다.
- `.claude/skills/qa`, `reviewer` 복사본의 보고 양식 변경은 파이프라인 원본(sdlc-ax-pipeline)을 먼저 고쳐야 하므로 이 PR 밖이다(SQ-7).

## 3. 위험

| 위험 | 대응 |
| --- | --- |
| CI 시간 증가 | `allure-report` 작업은 `test`·`ui`가 끝난 뒤 돈다. Node 설치 + `npm install -g allure` + 생성으로 예상 1~2분이 전체 시간에 더해진다. `test`·`ui` 자체는 결과 파일 쓰기만 늘어 거의 같다. QA가 PR CI의 전후 시간을 보고서에 적는다 |
| 공개 repo: 아티팩트·PR 코멘트를 누구나 볼 수 있음 | 리포트에는 테스트 이름, 한국어 문장, 잡힌 로그·stdout, 화면 스크린샷이 들어간다. CI 테스트는 가짜 LLM과 테스트 데이터만 쓰고 `test`·`ui` 작업은 비밀값을 받지 않는다(`AC33-9`). 비밀값을 받는 테스트(`live`)는 CI에서 키가 없어 건너뛴다. 앞으로 CI 테스트 작업에 비밀값을 넣는 변경은 리포트 노출을 함께 검토한다 |
| 쓰기 권한 토큰 | `pull-requests: write`, `checks: write`는 `allure-report` 작업에만. 이 작업은 repo 코드를 실행하지 않는다(체크아웃 없음, 결과 파일과 npm 도구만) |
| 외부 action·npm 패키지 공급망 | `allure-action@v0`(사람 결정), `allure@3`(SQ-1). 둘 다 공식 allure-framework 배포. 커밋 SHA 고정은 SQ-5 |
| 포크 PR | 포크 PR의 토큰은 읽기 전용이라 코멘트가 실패할 수 있다. 코멘트 단계는 같은 repo PR에서만 돈다(W-2) |
| 분류 매핑 표가 낡음 | 기획서 스토리가 늘면 링크가 빠지거나 틀린다. 표에 없으면 링크를 안 붙이는 쪽으로 실패한다(2.2 ④) |

## 4. 수용 기준과 테스트 (`AC33-n`)

실행 위치: "로컬"은 기본 `uv run pytest`에 포함(CI `test` 작업에서도 돎). "CI만"은 PR 실행 결과를 보고 확인.

| AC | 준비 → 실행 → 기대 | 위치 | 실행 위치 |
| --- | --- | --- | --- |
| AC33-1 | PR의 CI 실행이 끝나면 아티팩트 **`allure-report`**가 있고, 그 안에 `index.html`이 있으며, `test`·`ui` 두 작업의 결과가 모두 들어 있다(층 `Dev 단위`와 `화면`이 모두 보임) | QA가 PR CI 실행 확인(`gh run view`, 아티팩트 내려받기) + `tests/unit/test_allure_ci.py`: ci.yml에 작업 `allure-report`가 있고 `needs`에 `test`·`ui`, 업로드 이름 `allure-report` | CI만 + 로컬(설정 검사) |
| AC33-2 | 이름 → 라벨 표: `test_ac25_3_x` → story `AC25-3`, feature `AC25`, issue `KAN-25` / `test_h2_x` → story `H-2`, issue `KAN-23` / `test_ac1_5_x` → issue `KAN-11` / `test_ac1_4_x` → `KAN-5` / `test_ac7_2_x` → `KAN-18` / `test_ac10_1_x` → `KAN-29` / `test_ac33_1_x` → `KAN-33` / `test_ac6_1_x[chromium]` → story `AC6-1` / `test_ac99_1_x` → 규칙 ②로 `KAN-99` / `test_update_title` → story·feature·issue 없음 | `tests/unit/test_allure_labels.py` | 로컬 |
| AC33-3 | 폴더 → 층: `tests/unit/...` → `Dev 단위`, `tests/api/...` → `Dev API`, `tests/acceptance/...` → `QA 인수`, `tests/ui/...` → `화면`, `tests/perf/...` → `성능`, `tests/test_x.py` → parentSuite 없음 | `tests/unit/test_allure_labels.py` | 로컬 |
| AC33-4 | 실제 hook 연결: 하위 프로세스로 `pytest tests/acceptance/test_ac24_perf_measurement.py::test_ac24_5_baseline_table_has_all_routes_under_limit --alluredir <tmp> -p no:cacheprovider`(환경에서 `PYTEST_ADDOPTS` 제거) → `<tmp>/*-result.json` 하나에 `parentSuite=QA 인수`, `story=AC24-5`, `feature=AC24`, 이름 `KAN-24`인 issue 링크 | `tests/unit/test_allure_labels.py` | 로컬 |
| AC33-5 | 화면 실패 스크린샷: 가짜 `page`(PNG 바이트를 돌려줌)와 가짜 attach로 `call` 실패 → 첨부 1개(이름 `screenshot`, PNG) / 통과·`setup` 실패·`page` 없음 → 첨부 0 / `page.screenshot`이 예외 → 첨부 0, 예외가 밖으로 나오지 않음 | `tests/unit/test_allure_screenshot.py` | 로컬 |
| AC33-6 | 로컬 기본 실행은 그대로: `pyproject.toml` addopts가 `-m 'not ui and not perf'` 그대로이고 `--alluredir`가 없음 / 하위 프로세스로 테스트 하나를 `--alluredir` 없이(그리고 `PYTEST_ADDOPTS` 제거) 빈 임시 폴더 `cwd`에서 돌리면 `allure-results`가 생기지 않음 / repo에 `package.json`이 없음(Node 불필요) / `.gitignore`에 `allure-results/`, `allure-report/` | `tests/unit/test_allure_ci.py` | 로컬 |
| AC33-7 | 커버리지·perf 그대로: ci.yml `test` 작업의 `- run:` 줄 5개(`uv sync --locked`, `ruff check`, `ruff format --check`, `pytest -m "not ui and not perf" --cov --cov-fail-under=85`, `pytest -m perf -p no:cacheprovider`)와 `ui` 작업의 `- run:` 줄 3개가 이 PR 전과 글자 그대로 / `perf-report` 업로드 단계 그대로 / 기존 `test_ac24_4_*` 통과 | `tests/unit/test_allure_ci.py` | 로컬 |
| AC33-8 | PR 요약 코멘트: ci.yml `allure-report` 작업에 `allure-framework/allure-action@v0` 단계가 있고 PR 이벤트에서만 돌며, 작업 `permissions`에 `pull-requests: write`, `checks: write`가 있고 워크플로 최상위에는 쓰기 권한이 없다 / 이 PR에 Allure 요약 코멘트가 달린다 | `tests/unit/test_allure_ci.py` + QA가 PR 확인 | 로컬 + CI만 |
| AC33-9 | 비밀값 없음: ci.yml의 `test`·`ui` 작업에 `secrets.`가 없고, `allure-report` 작업은 `secrets.GITHUB_TOKEN`만 쓴다 | `tests/unit/test_allure_ci.py` | 로컬 |
| AC33-10 | 리포트 링크: README "테스트 리포트" 절에 CI에서 리포트를 찾는 방법과 로컬 생성 명령 / KAN-33 QA 보고서 5장과 G5 보고에 이 PR CI의 `allure-report` 링크 | 리뷰 | — |

- 하위 프로세스 테스트(AC33-4, AC33-6)는 CI `test` 작업의 `PYTEST_ADDOPTS`를 물려받지 않도록 환경에서 지운다. 실행 시간은 각각 수 초 안이다.
- ci.yml 검사는 기존 `test_ac24_4_*`처럼 문자열·정규식으로 읽는다(PyYAML 의존성을 더하지 않음, SQ-8).

## 5. 바뀌는 파일과 PR

```
pyproject.toml                       # dev 그룹에 allure-pytest (addopts·마커는 그대로)
uv.lock                              # uv lock 갱신 (CI는 uv sync --locked)
tests/allure_support.py (새)         # 2.1 규칙, 2.2 매핑 표, 2.3 스크린샷 판단 함수
tests/conftest.py                    # 분류 hook 하나 (픽스처는 그대로)
tests/ui/conftest.py                 # 실패 스크린샷 hook (live_server는 그대로)
.github/workflows/ci.yml             # test·ui에 env·결과 업로드, 새 작업 allure-report
.gitignore                           # allure-results/, allure-report/
README.md                            # "테스트 리포트" 절
CLAUDE.md                            # 3. 현재 상태, 6. 실행 방법에 한 줄 (인계 규칙)
tests/unit/test_allure_labels.py (새)      # AC33-2, 3, 4
tests/unit/test_allure_screenshot.py (새)  # AC33-5
tests/unit/test_allure_ci.py (새)          # AC33-1(설정), 6, 7, 8, 9
```

- 기존 테스트: 고치지 않는다. `test_ac24_4_*`는 ci.yml의 `- run:` 줄을 읽으므로 새 작업의 `- run:` 줄(`npm install -g allure@3`, `allure generate ...`)에 `--cov`를 넣지 않는다.
- `tests/unit/test_architecture.py`는 `app/` 의존 방향만 보므로 영향 없음. `tests/allure_support.py`는 `app/`을 import하지 않는다.

| PR | 먼저 merge되어야 할 것 | 예상 변경(테스트 제외) |
| --- | --- | --- |
| `agent/dev-KAN-33` | 없음. 다른 트랙과 겹치는 파일은 `tests/conftest.py`·`tests/ui/conftest.py`(hook 추가만, 픽스처 안 건드림)와 `ci.yml` | 약 180줄(support 80, conftest 25, ci.yml 50, 문서·설정 25), 테스트 약 200줄 |

이 작업의 하나뿐인 PR이라 마지막 PR(G5)이다. 같은 날 merge 대기인 다른 마지막 PR과 묶어 보고할 수 있다(D-5). 같은 시기 KAN-23·KAN-28 PR이 `ci.yml`이나 conftest를 바꾸면 늦게 merge되는 쪽이 rebase한다.

## 6. AC보다 넓은 동작 (G2에서 고름)

| # | 동작 | 기본 제안 |
| --- | --- | --- |
| W-1 | `allure-report` 작업은 main push에서도 돌아 아티팩트를 만든다(코멘트는 PR만) | spec대로 (main 상태도 같은 모양으로 볼 수 있음) |
| W-2 | PR 코멘트 단계는 같은 repo 브랜치의 PR에서만 돈다(`github.event.pull_request.head.repo.full_name == github.repository`). 포크 PR은 아티팩트만 | spec대로 |
| W-3 | 스크린샷 찍기가 실패해도 테스트 결과는 바꾸지 않고 첨부 없이 넘어간다 | spec대로 |
| W-4 | 표에 없는 `ACn`(n ≥ 14)은 `KAN-{n}`으로 링크한다(규칙 ②). n ≤ 13은 표에 없으면 링크 없음 | spec대로 |
| W-5 | perf 테스트(`tests/perf`)도 같은 리포트에 `성능` 층으로 들어간다(`perf-report` 아티팩트는 그대로 따로) | spec대로 |
| W-6 | Allure 기본 첨부(잡힌 로그·stdout·stderr)를 켜 둔다(`--allure-no-capture` 쓰지 않음). 실패 원인을 보기 쉽다. CI에 비밀값이 없어서 노출 위험이 낮다 | spec대로 |
| W-7 | `test` 또는 `ui` 중 하나가 결과를 못 올려도(취소 등) 있는 결과만으로 리포트를 만든다. 두 결과가 모두 없으면 `allure-report` 작업은 실패한다 | spec대로 |
| W-8 | `allure-report` 작업이 실패해도 merge 필수 검사로 두지 않는다(필수 검사는 지금처럼 `test`·`ui`) | spec대로. branch protection 설정은 사람이 함 |

## 7. 미결 사항과 결정 기록

1장의 사람 결정(Allure 3, allure-pytest, 기록 제외, 아티팩트 + allure-action 코멘트, Pages 미룸, conftest 자동 분류, 두 작업 합침, 보고서 링크)은 2026-12-13에 정해졌으므로 다시 묻지 않는다.

| ID | 질문 | 기본값 |
| --- | --- | --- |
| SQ-1 | npm `allure` 버전 고정 수준 | 메이저만 고정 `allure@3`. Dev가 PR 시점 최신 3.x를 확인해 PR 본문에 적는다 |
| SQ-2 | Node 버전 | `actions/setup-node@v4`, `node-version: "22"`(LTS). Allure 3가 요구하는 최소 버전을 Dev가 npm 패키지 `engines`로 확인하고 맞지 않으면 바꾼다 |
| SQ-3 | `allure-action@v0`의 정확한 입력 이름(`report-directory`, `github-token`)과, 요약을 만들려면 리포트 설정 파일(`allurerc.mjs` 등)이나 특정 플러그인이 필요한지 | 위 두 입력으로 시작한다. action 문서(README·`action.yml`)를 Dev가 확인해 다르면 그에 맞추고, 설정 파일이 필요하면 repo 루트에 최소 설정(리포트 이름 "prototype1")만 더한다. 그래도 코멘트가 안 되면 코멘트 단계만 `continue-on-error: true`로 두고 아티팩트는 유지, G5 보고에 적는다 |
| SQ-4 | `allure-report`·`allure-results-*` 아티팩트 보관 기간 | `retention-days: 14` (repo 기본 90일보다 짧게. 공개 노출 기간을 줄임) |
| SQ-5 | 외부 action을 커밋 SHA로 고정하나 | 아니오. 다른 action(`actions/*@v4`, `astral-sh/setup-uv@v5`)과 같이 태그로 둔다 |
| SQ-6 | 기획서에 스토리가 더해질 때 2.2 매핑 표 갱신을 누가 하나 | 그 스토리를 구현하는 Dev PR. spec-writer·developer skill에 넣는 것은 파이프라인 원본 개선 후보로 G5 보고에 적는다 |
| SQ-7 | QA·reviewer skill의 보고 양식에 Allure 링크 줄을 넣나 | 이 repo에서는 고치지 않는다. KAN-33 QA·G5 보고가 먼저 링크를 넣고, 양식 변경은 sdlc-ax-pipeline 원본 개선(Jira SDLC)으로 올린다 |
| SQ-8 | ci.yml 검사에 YAML 파서를 쓰나 | 아니오. 기존 `test_ac24_4_*`처럼 문자열·정규식으로 본다(새 의존성 없음) |
| SQ-9 | `epic` 라벨(KAN-4, KAN-13, KAN-28, KAN-21)도 붙이나 | 이번엔 아니오. story·feature·issue와 층만. 필요하면 같은 매핑 표에 칸 하나로 더할 수 있다 |
| SQ-10 | hook이 붙인 `parentSuite`가 allure-pytest의 기본 suite 라벨(패키지 이름)을 대신하는가 | 대신한다고 보고 쓴다. Dev가 `AC33-4` 결과 파일로 확인하고, 대신하지 못하면 층은 `layer` 라벨과 `tag`(층 이름)로만 보이게 바꾸고 G5 보고에 적는다 |

## 변경 이력

| 날짜 | 내용 |
| --- | --- |
| 2026-12-13 | 최초 작성 (Spec Agent) |
| 2026-12-13 | G2 승인(사람, "계속 진행해줘"): AC보다 넓은 동작 W-1~8, 미결 SQ-1~10 모두 기본값 |

# KAN-53 QA 보고서, PR 6 (설계·초안 문서, PR #53)

기준: spec `docs/specs/KAN-53/spec.md`(main `80c5ea4`) 11장·14장·14.3·15장, 기획서 `docs/planning/01-requirements.md` S23 `AC23-3`~`AC23-6`, G2 검토 `docs/specs/sprint6-g2-review.md`. 대상: `agent/dev-KAN-53-2` Dev 헤드 `c9cec3a`, QA 커밋 `1529b4f`(인수 테스트). PR 5(`AC23-1`·`AC23-2`) 보고서는 따로 둔다(이 파일은 PR 6만).

## 1. 결론

**AC 4/4 통과(문서 구조), 코드 결함 0, spec 질문 0, 하네스 요청 0.** 이 PR은 문서 넷만 더하고 `app/` 변경이 0줄이다(`git diff --stat origin/main...HEAD -- app/` 비어 있음). 자동 인수 테스트는 **구조**(절 제목·순서, 표 열, 행 수, 고정 문장, 표시, 비밀값 모양)만 본다. 내용의 타당성(후보 비교, 원가 계산, 이어받기, 여는 조건)과 대조 표 값의 정책서 일치, 모델 이름 `rg -i`, `app/` diff 없음은 **리뷰 몫**이다(spec 14장, 17장 QA 메모). QA도 아래 3장처럼 `rg -i`를 한 번 돌려 결과를 적었다.

## 2. AC 표

테스트 파일: `tests/acceptance/test_ac23_docs.py` (7개, 모두 키 없이 돎, Allure `feature=AC23`·`issue=KAN-53`).

| AC | 테스트 | 결과 | 비고 |
| --- | --- | --- | --- |
| `AC23-3` 로그인 설계 | `test_ac23_3_login_design_sections` | 통과 | 11.1 절 제목 여덟 개가 이 순서로, 끝에 `## 열린 질문`·`## 변경 이력`(공통 규칙). 맨 위 작성 줄에 `KAN-53`·입력 문서. 3장 비교 표 열에 다섯 기준(사용자 경험·보안·비용·구현 크기·개인정보), 후보 행 5개(≥3), 빈 칸 없음 |
| `AC23-3` | `test_ac23_3_login_design_has_recommendation_and_migration` | 통과 | 4장 추천 문장과 다섯 기준별 이유 행, 1장 `X-User-Id`·`POL-1`, 5장 단계 (가)~(바), 6장 이어받기 방법 셋 이상(3), 7장 `POL-21`. 내용 타당성은 리뷰 |
| `AC23-4` 처리방침·약관 | `test_ac23_4_drafts_marked_and_table_complete` | 통과 | 두 초안 첫 줄이 고정 문장 `> 초안, 게시하지 않음, 사람 검토 필요. 법률 자문이 아니다.`. 처리방침 11.3 절 열 개 + 끝 두 절. 2장 대조 표 열 이름 그대로, 아홉 행이 기획서 순서(사용자 ID … 통화 기록), 행마다 "보관 기간(초안)" = "정책서 값", "같음" 칸이 `같음`으로 시작, 정책서 값이 `정책서에 정하지 않음`이면 `같음(값 없음, 열린 질문)`. 값의 정책서 일치는 리뷰 |
| `AC23-4` | `test_ac23_4_terms_sections` | 통과 | 약관 11.4 절 아홉 개 + 끝 두 절, 작성 줄 |
| `AC23-4` | `test_ac23_4_not_linked_from_app` | 통과 | `app/` 아래 모든 파일(`__pycache__` 제외)에 `privacy-policy-draft`·`terms-draft`·`docs/legal`이 없음(화면·이용 안내 연결 없음) |
| `AC23-5` 사용량 원장 | `test_ac23_5_ledger_design_sections` | 통과 | 11.2 절 일곱 개 + 끝 두 절, 1장 `POL-48`, 3장 `POL-16`, 4장 `kind` 값 `` `call` ``·`` `push` ``, 5장 `[추정]`과 월 원가 식. 계산 타당성은 리뷰 |
| `AC23-6` 비밀값 | `test_ac23_6_no_secret_shapes` | 통과 | 대상: PR 6 문서 넷(필수) + PR 5 스토리 파일(`scripts/check_deploy.py`, `docs/deploy.md`) 중 있는 것. 이 브랜치에는 스크립트가 없고 `docs/deploy.md`는 main 판(KAN-53 절 전)이라, 두 PR이 merge되면 여섯 파일 모두 본다. 14.3 패턴 + `127.0.0.1`·`0.0.0.0` 밖 IPv4. 실패 메시지에는 파일·줄 번호만 |

`AC23-1`·`AC23-2`는 PR 5 몫이라 이 보고서에 없다(spec 17장 PR 표).

## 3. 리뷰 몫 항목을 QA가 한 번 본 결과 (참고, 판정은 리뷰)

대상: 문서 넷 + `docs/status/agent-dev-KAN-53-2.md`.

| 검사 | 결과 |
| --- | --- |
| 모델 이름 `rg -i` (모델 계열·버전 이름, 다른 회사 모델 이름, 한글 표기 포함. 목록은 repo에 두지 않음) | 맞는 줄 없음. 공급자 회사 이름 `Anthropic` 한 번(`privacy-policy-draft.md` 4장 처리 위탁 표). spec 11장 공통 규칙이 처리 위탁 설명에 공급자 회사 이름을 허용하므로 결함 아님 |
| 비밀값·주소 `rg` (14.3 패턴, 12자리 숫자, `http(s)://`, `.com`·`.kr`, `@`, IPv4) | 맞는 줄 없음 |
| `app/` diff | `git diff --stat origin/main...HEAD -- app/` 비어 있음 |
| 대조 표 값 ↔ 정책서 | QA 자동 검사는 표 안의 두 칸이 같은지만 본다. 정책서 원문과의 대조는 리뷰(spec 14장) |

## 4. 변이 확인 (테스트가 잡는지, 문서만 바꿈, 커밋 안 함)

문서·`app/` 파일을 하나씩 바꿔 `tests/acceptance/test_ac23_docs.py`를 돌리고 `git checkout`으로 되돌렸다(작업 트리 깨끗함 확인). **잡은 변이 16 / 16.**

| # | 변이 | 결과 |
| --- | --- | --- |
| 1 | 로그인 6장 제목 바꿈 | 2 실패 |
| 2 | 로그인 3장 표의 `개인정보` 열 이름 바꿈 | 1 실패 |
| 3 | 로그인 후보 행을 둘로 줄임 | 1 실패 |
| 4 | 약관 첫 줄 고정 문장 바꿈 | 2 실패 |
| 5 | 처리방침 `같음(값 없음, 열린 질문)`을 `다름`으로 | 1 실패 |
| 6 | 처리방침 대조 표 `아침 브리핑 설정` 행 지움 | 1 실패 |
| 7 | `활동 기록` 보관 기간(초안)을 180일로(정책서 값과 다름) | 1 실패 |
| 8 | `static/index.html`에 `docs/legal/terms-draft.md` 문자열 | 1 실패 |
| 9 | 원장 4장 `` `push` `` 지움 | 1 실패 |
| 10 | 원장 5장 `[추정]`을 다른 표시로 | 1 실패 |
| 11 | 약관에 `sk-` 모양 값 | 1 실패 |
| 12 | 로그인 문서에 사설 IPv4 | 1 실패 |
| 13 | 원장 문서에 12자리 계정 ARN | 1 실패 |
| 14 | 처리방침에 `DATABASE_URL=` 대입 | 1 실패 |
| 15 | 약관 `## 변경 이력` 제목 바꿈 | 1 실패 |
| 16 | 처리방침 작성 줄의 `KAN-53` 모두 바꿈 | 1 실패 (첫 시도는 한 곳만 바꿔 다른 `KAN-53`이 남은 동등 변이라 다시 넣음) |

## 5. 결함

없음.

## 6. spec 질문·하네스 요청

없음. 참고(막지 않음): `AC23-6`의 대상 중 `scripts/check_deploy.py`와 `docs/deploy.md` "배포 확인 (KAN-53)" 절은 PR 5에 있다. 이 테스트는 있는 파일만 더 보므로 PR 5·6 merge 순서와 상관없이 통과하고, 둘 다 merge되면 여섯 파일을 모두 본다. PR 5 QA가 `test_ac23_6_…`를 따로 두면 merge 때 이름이 겹치지 않는지만 리드가 본다.

## 7. 남은 위험

- 구조 검사는 내용이 맞는지 보지 않는다. 대조 표 아홉 행 값의 정책서 일치, 원가 계산, 로그인 추천의 타당성은 리뷰에 기댄다(spec 14장).
- 처리방침 대조 표 "푸시 등록"·"아침 브리핑 설정"·"통화 기록" 근거 칸은 KAN-54·56 spec 값(구현 예정)이다. 그 spec이나 구현이 바뀌면 문서를 맞추는 후속 커밋이 필요하다(상태 파일 "기록할 것", spec 17장 "순서").
- 원장 5장 단가 예는 `[가정]` 표시된 숫자이고 모델 이름은 없다. 실제 단가는 사람이 `check_llm.py` 사용량 줄로 맞춘다(문서 메모 그대로).

## 8. 운영 환경 점검 (spec 15장)

15장 항목은 모두 PR 5의 배포 확인 스크립트에 관한 것이다. PR 6은 문서만 더하고 이미지에 들어가지 않는다(spec 1장, Dockerfile은 `app/`만 복사).

| 항목 | PR 6 |
| --- | --- |
| 로그 수준 | 해당 없음(문서). PR 5 `test_ac23_1_output_has_no_host_or_secret` |
| 비용이 드는 호출 | 해당 없음(문서, 호출 없음) |
| 백그라운드 작업·DB 연결 | 해당 없음 |
| DB 격리·경합 | 해당 없음 |
| 여러 파드 | 해당 없음 |
| 접근 로그의 질의 문자열 | 해당 없음 |
| 네트워크 앞단 | 해당 없음 |
| TLS | 해당 없음 |

## 9. 실행 명령과 숫자

- `uv run pytest tests/acceptance/test_ac23_docs.py -q` → 7 passed.
- `uv run ruff check .` → All checks passed. `uv run ruff format --check .` → 250 files already formatted.
- `uv run pytest -m "not ui and not perf" --cov --cov-fail-under=85` → **1792 passed, 3 skipped, 408 deselected**, 커버리지 99.43% (Dev 기준 1785 passed + QA 7).
- 애플리케이션 코드는 읽지 않았다. `AC23-4` 연결 검사는 `app/` 파일에서 세 문자열을 찾기만 하고, 변이 8은 `index.html` 끝에 한 줄을 붙였다 뗐다.

## 10. CI 실행·리포트 링크

| 커밋 | 실행 | 결과 |
| --- | --- | --- |
| `1529b4f` (QA 인수 테스트) | https://github.com/psk84/sdlc-prototype1/actions/runs/49548586225 | test 성공(1792 passed, 3 skipped; perf 1 passed), ui 성공(407 passed), allure-report 성공 |

Allure 리포트: 같은 실행의 `allure-report` 산출물.

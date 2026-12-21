# sdlc-prototype1 · AI 비서

agent 기반 SDLC 파이프라인을 검증하는 샘플 프로젝트입니다. 서비스는 대화로 할 일을 관리하는 AI 비서 API입니다.

- 기술: Python + FastAPI, 헥사고날 아키텍처
- 작업 관리: Jira KAN (에픽 KAN-4)
- 작업 흐름과 현재 상태: [CLAUDE.md](CLAUDE.md)
- 로컬 Claude Code로 이어받기: [docs/HANDOFF.md](docs/HANDOFF.md)

## 문서

| 문서 | 경로 |
| --- | --- |
| 정책서 | [docs/planning/01-policy.md](docs/planning/01-policy.md) |
| 요구사항 기획서 | [docs/planning/01-requirements.md](docs/planning/01-requirements.md) |
| spec | [docs/specs/KAN-4/spec.md](docs/specs/KAN-4/spec.md) |
| spec (웹 화면) | [docs/specs/KAN-10/spec.md](docs/specs/KAN-10/spec.md) |
| 분석 리포트 (2026-12-13) | [docs/analysis/2026-12-13-report.md](docs/analysis/2026-12-13-report.md) |
| spec (할 일 수정·삭제) | [docs/specs/KAN-13/spec.md](docs/specs/KAN-13/spec.md) |
| 하네스 설계서 | [docs/design/harness.md](docs/design/harness.md) |
| spec (하네스 1차) | [docs/specs/KAN-23/spec.md](docs/specs/KAN-23/spec.md) |
| spec (p95 측정) | [docs/specs/KAN-24/spec.md](docs/specs/KAN-24/spec.md) |
| spec (화면 다듬기) | [docs/specs/KAN-25/spec.md](docs/specs/KAN-25/spec.md) |
| spec (오늘 브리핑·다가오는 일·반복 할 일) | [docs/specs/KAN-28/spec.md](docs/specs/KAN-28/spec.md) |
| spec (Allure 리포트) | [docs/specs/KAN-33/spec.md](docs/specs/KAN-33/spec.md) |
| 벤치마킹 / 심화 벤치마킹 | [02-benchmark.md](docs/planning/02-benchmark.md), [03-benchmark-deep.md](docs/planning/03-benchmark-deep.md) |
| AI 통화 조사 (스프린트 6) | [04-ai-calling.md](docs/planning/04-ai-calling.md) |
| 토큰 효율화 지침 (파이프라인 repo) | [psk84/sdlc-ax-pipeline `docs/token-efficiency.md`](https://github.com/psk84/sdlc-ax-pipeline/blob/main/docs/token-efficiency.md) |
| 스프린트 3 진행 기록 / 회고 브리핑 | [sprint3-progress.md](docs/sprints/sprint3-progress.md), [sprint3-retro.html](docs/briefs/sprint3-retro.html) |

## 진행 상황

| 사이클 | 상태 |
| --- | --- |
| 1. KAN-4 API (KAN-5~9) | 완료. G1~G5, PR #1 main에 merge (2026-12-13). QA `docs/qa/KAN-4/qa-report.md`, 리뷰 `docs/review/KAN-4/review.md` |
| 1. KAN-10 웹 화면 | 완료. G1~G5, PR #2 main에 merge (2026-12-13). QA `docs/qa/KAN-10/qa-report.md`, 리뷰 `docs/review/KAN-10/review.md` |
| 회고와 파이프라인 0.6.0 | 완료. G3·G4 자동, 요청 시 agent merge |
| 파이프라인 0.6.1 | 완료. 한 사이클 = Jira 스프린트 하나, 문서 채널(wiki에 작업 지침·작업 메모리·개발 가이드). skill 복사본 `.claude/skills/` (0.6.1) |
| 파이프라인 0.6.2 | 완료. 두 번째 사이클 회고 개선 I-10~I-18(문서 칸 대조, 동시 범위 변경, 병렬 트랙, 상태 기록과 main 보호, 화면 실패 경로 등). skill 복사본 `.claude/skills/` (0.6.2) |
| 파이프라인 0.7.0 | 완료. D-4 분할 PR의 중간 PR 자동 merge, D-5 한 스프린트 여러 트랙(Gate 보고 묶음) |
| 파이프라인 0.8.0 | 완료. 스프린트 3 회고 결정 D-6 스프린트별 사전 허락 시 마지막 PR도 agent merge, D-7 작은 범위 추가는 결정+spec 한 번에, D-8 wiki push 못 하면 `docs/wiki/` 사본. skill 복사본 `.claude/skills/` (0.8.0) |
| 파이프라인 0.8.1 | 완료(2026-12-14). 스프린트 3 회고 개선 I-19부터 I-27까지: 세션 교체 절차, 화면 PR의 CI `ui` 필수, 화면 응답 순서 경합, 측정 데이터 확인, spec 화면 규칙의 상태 조건, Gate 보고의 승인 답, 테스트 리포트 매핑, 보고서 CI·리포트 링크, main 워크플로 확인. skill 복사본 `.claude/skills/` (0.8.1) |
| 스프린트 2 (사이클 2) | 완료(2026-12-13 종료). KAN-11 경로 수준 오류 코드, KAN-13 할 일 수정·삭제(API·도구 #9, 화면 #10), KAN-16 벤치마킹(피클·Muse, 하네스 분석). 회고 결정으로 파이프라인 0.7.0 |
| 스프린트 3 (사이클 3) | 작업·회고 완료(2026-12-13), Jira 스프린트 종료(2026-12-14). 기획 KAN-17(에픽 KAN-28, 스토리 KAN-29부터 KAN-32까지)과 하네스 설계 KAN-22, 개발 PR 9개 merge: KAN-23 하네스 1차(도구 레지스트리·위험 등급, 정책 판단, 활동 기록, 루프 구조), KAN-24 p95, KAN-25 화면 다듬기, KAN-28 오늘 브리핑·다가오는 일·반복 할 일, KAN-33 Allure 리포트. 회고 KAN-26(HTML 브리핑 `docs/briefs/sprint3-retro.html`), 회고 결정으로 파이프라인 0.8.0. 종료 전 심화 벤치마킹 `docs/planning/03-benchmark-deep.md` |
| 로컬 인계 (2026-12-14) | 이후 작업은 로컬 맥북 Claude Code에서. 한 일·할 일·사람 할 일과 시작 프롬프트는 [docs/HANDOFF.md](docs/HANDOFF.md) 0장·9장. 다음은 스프린트 4 계획(파이프라인 0.8.1 먼저) |
| 파이프라인 0.8.2 | 완료(2026-12-14). 스프린트 4 회고 결정 D-9 PR 크기(테스트 뺀 `app/` 400줄), D-10 겹치는 화면은 마지막 PR 하나, 개선 I-28~I-37. skill 복사본 `.claude/skills/` (0.8.2) |
| 스프린트 5 (2026-12-14~15, 작업·회고 완료) | 트랙 셋: 실제 모델 연동과 진행 상태 스트리밍(KAN-46·KAN-50), 리마인더와 뮤즈 기능 1개 "해볼 만한 일"(KAN-49·KAN-47, G1 승인), 뮤즈 느낌 화면(KAN-48: 모듈 나누기, 디자인 토큰, 보기 탭, 스트리밍 표시, 할 일 줄 알림, 알림 칸·폴링). 개발 PR 16개(#34~#49) 모두 merge, 마지막 #49는 분석 Agent 판단 뒤 merge(D-6, main `84d78d2`). QA 결함 1(고침), 리뷰 주요 지적 7(모두 merge 전 고침). 계획 [docs/sprints/sprint5-plan.md](docs/sprints/sprint5-plan.md), spec [KAN-46](docs/specs/KAN-46/spec.md)·[KAN-47](docs/specs/KAN-47/spec.md)·[KAN-48](docs/specs/KAN-48/spec.md) (G2 승인, 사람이 위임). 회고 KAN-51 완료([HTML](docs/briefs/sprint5-retro.html), 원본 sdlc-ax-pipeline `docs/retros/2026-12-prototype1-cycle5.md`, Confluence 2523137), 회고 결정 D-12~D-15는 2026-12-15 17:00 모두 채택(파이프라인 0.8.3). Jira 스프린트 종료와 로컬 실제 모델 확인은 사람([docs/HANDOFF.md](docs/HANDOFF.md) 0장) |
| 스프린트 4 (2026-12-14, 작업·회고 완료) | 목표 A 신뢰 장치 마무리(AI 고지, 활동 기록 보기, 승인 대기열·사용자 없는 턴, 하네스 평가 세트, R-5·R-6·R-14). 계획 [docs/sprints/sprint4-plan.md](docs/sprints/sprint4-plan.md), spec [KAN-36](docs/specs/KAN-36/spec.md)·[KAN-42](docs/specs/KAN-42/spec.md) (G2 승인). 개발 PR 6개 모두 merge: KAN-38 #28, KAN-39 #29, KAN-36 PR 1(승인 대기열 백엔드) #30, 활동 기록 조회 API #31, KAN-37 하네스 평가 세트(시나리오 22개) #32, 화면(AI 고지·이용 안내, 활동 기록 보기, 승인 영역·알림 표시) #33(`10560ec`, 사람 G5). QA 결함 0. 회고 KAN-40 완료([HTML](docs/briefs/sprint4-retro.html), 원본 sdlc-ax-pipeline `docs/retros/2026-12-prototype1-cycle4.md`), 회고 결정 D-9·D-10·D-11은 2026-12-14 15:57 모두 채택(D-11 배포 끄기, `GITOPS_REPO` 비우기는 사람), 다음 스프린트 시작 때 0.8.2로. Jira 스프린트 종료는 사람 |
| 파이프라인 0.8.3 | 완료(2026-12-15). 스프린트 5 회고 결정 D-12 G2 위임(스프린트별 선택지), D-13 마지막 PR merge 전 분석 에이전트, D-14 화면 테스트 브라우저, 개선 I-38~I-48(PR별 상태 파일, `CLAUDE.md` 3장 줄이기 등). skill 복사본 `.claude/skills/` (0.8.3) |
| 스프린트 6 (2026-12-15~16, 개발 완료, 기록·회고 중) | KAN-52. 0.8.3 첫 적용, G2 위임(D-12)·D-6 켜짐(D-13). 트랙 넷: 쓸 수 있는 상태(KAN-53: 읽기 전용 배포 확인 스크립트, 로그인 R2·사용량 원장 설계, 처리방침·약관 초안), 먼저 찾아오는 비서(KAN-54: 웹 푸시 등록·보내기와 앱 밖 알림 화면, 정해진 시각 아침 브리핑과 설정 화면), 품질(KAN-55: PostgreSQL CI `pg`, 분석 높음 2건 재현, 리마인더 한도 경쟁·로그·인덱스, 평가 세트 E-23~E-36), AI 통화(KAN-56: 통화 규칙·승인·연습 통화·끊기·내가 받기·기록·30일 지우기·화면, 실제 통화 없음, `CALLING_ENABLED` 기본 꺼짐). 기획·spec 2개와 개발 PR 20개(#51~#72) 모두 merge, 마지막 12b #72는 분석 에이전트 "이상 없음" 뒤 merge(main `3994d33`). QA 코드 결함 3(4a·7a·8a, 모두 고침), 크기 예외 9. Jira KAN-53~56 완료, 후속 KAN-58~62. 계획 [docs/sprints/sprint6-plan.md](docs/sprints/sprint6-plan.md), spec [KAN-53](docs/specs/KAN-53/spec.md)·[KAN-54](docs/specs/KAN-54/spec.md)·[KAN-55](docs/specs/KAN-55/spec.md)·[KAN-56](docs/specs/KAN-56/spec.md), 통화 조사 [docs/planning/04-ai-calling.md](docs/planning/04-ai-calling.md). 회고 KAN-57 진행 중. 사람 할 일(웹 푸시 키, 배포 확인, `CALLING_ENABLED` 유지 등)은 [docs/HANDOFF.md](docs/HANDOFF.md) 0장 |
| 스프린트 7 (2026-12-19~, 개발 중, Jira 종료 12-25) | KAN-63. 안 3: 로그인 R2 1단계(메일 일회용 코드 + 세션 쿠키), 사용량 원장과 남은 메시지, 품질(KAN-59·61, CI 시간), 실제 통화 전 점검(KAN-58·60·62), 실제 통화 어댑터(한국AI통신, 키는 사람 맥북 `.env`). G2 위임·D-6 켜짐, 개발 루프는 맥북 로컬(T-1). 계획 [docs/sprints/sprint7-plan.md](docs/sprints/sprint7-plan.md) 진행: C1 CI 수동 실행·샤드(#78), C2 흔들린 테스트 둘(#79) merge 2026-12-20, C3 `flaky` 표시(#80)·D1 걸기 중 끊기·받기 알림(#81) merge 2026-12-21. 다음 D2. |

기능별 세부 상태(스프린트 5까지)는 [docs/status/features.md](docs/status/features.md), 스프린트 6부터는 PR마다 `docs/status/<브랜치>.md`([규칙](docs/status/README.md))에 있다. 이 표는 리드가 merge 직후에 고친다.

테스트: 숫자는 각 PR의 CI 실행이 기준이다. 2026-12-16 스프린트 6 끝(main `3994d33`, #72 CI 기준): 단위·API·인수·하네스 평가 3756개 통과, 3개 건너뜀(live, `-m live`만), 커버리지 99.56%, PostgreSQL 439개(`-m pg`, CI `pg`), 화면 652개(`-m ui`, CI). PR별 수는 `docs/status/<브랜치>.md`와 QA·리뷰 보고서에 있다.

## 실행

```bash
uv sync
uv run uvicorn app.main:app --reload     # 기본 가짜 LLM, API 문서는 /docs
uv run pytest --cov                      # API 키 없이 전부 돈다(유료 live, ui, perf와 PostgreSQL pg는 기본 실행에서 빠짐)
TEST_PG_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postgres uv run pytest -m pg -rs   # PostgreSQL 16에서 저장소·마이그레이션·동시성 테스트(CI pg 잡과 같음, KAN-55)
LLM_PROVIDER=anthropic ASSISTANT_LLM_MODEL=<모델> ANTHROPIC_API_KEY=<키> uv run uvicorn app.main:app
curl -s localhost:8000/health              # {"status":"ok","llm_mode":"practice"} (실제 모델이면 "real")
uv run pytest -m live -rs                  # 실제 API 호출은 이것으로만. .env나 환경 변수에 키·모델이 있을 때만 돈다(없으면 이유를 적고 건너뜀)
gh workflow run CI -f branch=<브랜치> -f tests="tests/unit/test_call_rules.py" -f marker=default -f repeat=1   # CI 수동 실행: 고른 테스트만 n번(KAN-61). 결과 "통과 n/N"은 실행 요약에
uv run python scripts/check_llm.py         # 로컬 실제 모델 확인: 할 일 추가, 두 번째 요청, 스트림 전송, 사용량, 캐시 적중 (--quiet면 답 글자 빼고)
curl -N -X POST -H 'X-User-Id: alice' -H 'Content-Type: application/json' \
  -d '{"content":"안녕"}' http://127.0.0.1:8000/v1/conversations/<id>/messages/stream   # 스트림 전송(SSE, KAN-50)
```

실제 모델 모드에서 키나 모델이 비어 있으면 앱이 빠진 변수 이름만 알리고 시작하지 않습니다. 선택 변수 `LLM_EFFORT`(생각 깊이), `LLM_REFUSAL_FALLBACK`(서버 쪽 대체, `default`면 거절 때 서버가 대체 모델로 다시 돈다. 비우면 꺼짐). 실제 모델 동작과 캐시 적중은 클라우드에 키가 없어 CI로는 확인되지 않습니다. 로컬 확인 순서는 [docs/HANDOFF.md](docs/HANDOFF.md) 4-1. 기본 마감은 60초, 전송 표시는 90초, 최대 출력 4,096 토큰입니다.

모든 `/v1` 요청에는 `X-User-Id` 헤더가 필요합니다.

```bash
curl -s -X POST localhost:8000/v1/conversations -H 'X-User-Id: me' -H 'Content-Type: application/json' -d '{}'
curl -s -X POST localhost:8000/v1/conversations/<id>/messages -H 'X-User-Id: me' \
  -H 'Content-Type: application/json' -d '{"content": "내일 우유 사기 추가해줘"}'
curl -s localhost:8000/v1/todos -H 'X-User-Id: me'
curl -s -X PATCH localhost:8000/v1/todos/<id> -H 'X-User-Id: me' -H 'Content-Type: application/json' -d '{"title":"새 제목","due_date":null}'
curl -s -X DELETE localhost:8000/v1/todos/<id> -H 'X-User-Id: me'   # 204 (비서가 지울 때는 승인 요청)
curl -s 'localhost:8000/v1/approvals?status=PENDING' -H 'X-User-Id: me'
curl -s -X POST localhost:8000/v1/approvals/<id>/decision -H 'X-User-Id: me' -H 'Content-Type: application/json' -d '{"choice":"ONCE"}'   # ONCE, CONVERSATION, DENY
curl -s 'localhost:8000/v1/activities?limit=20' -H 'X-User-Id: me'   # 활동 기록, 다음 쪽은 cursor=<next_cursor>
curl -s localhost:8000/v1/ideas -H 'X-User-Id: me'   # 해볼 만한 일 3개 (KAN-47, LLM 안 부름)
curl -s 'localhost:8000/v1/reminders?since=2026-12-15T00:00:00Z' -H 'X-User-Id: me'   # 다가오는 알림·새 알림 (KAN-49). since의 +는 %2B로
```

환경 변수는 `.env.example`을 참고하세요.

## 테스트 리포트

테스트 결과는 Allure 리포트(HTML)로 모읍니다(KAN-33). CI에서만 만들고, 로컬 기본 실행(`uv run pytest`)은 결과 파일을 쓰지 않으며 Node가 필요 없습니다.

- **CI에서 보기**: PR(또는 main push)의 CI 실행 화면 → Artifacts → `allure-report`를 내려받아 압축을 풀고 `index.html`을 엽니다. 작업 `allure-report`가 `test`·`ui` 결과를 하나로 합칩니다. 같은 repo 브랜치의 PR에는 요약 코멘트가 달립니다. 아티팩트는 14일 보관합니다.
- **분류**: 층(parentSuite)은 폴더(`Dev 단위`, `Dev API`, `QA 인수`, `화면`, `성능`), feature·story는 테스트 이름(`test_ac25_3_...` → `AC25-3`, `test_h2_...` → `H-2`), Jira 링크는 `tests/allure_support.py`의 매핑 표에서 정해집니다. 기획서에 스토리가 더해지면 그 표에 한 줄을 더합니다.
- **화면 테스트 실패**: 실패한 순간의 화면 스크린샷이 리포트에 첨부됩니다.
- **로컬에서 만들기(선택)**:

```bash
uv run pytest --alluredir allure-results              # 결과 파일 (화면 테스트는 -m ui 추가)
npx allure@3 generate allure-results -o allure-report # Node 22.18 이상 필요
```

## 배포

AWS EKS에 컨테이너로 배포합니다. 흐름과 설정은 [docs/deploy.md](docs/deploy.md).

## 웹 화면

```bash
uv run uvicorn app.main:app              # 브라우저에서 http://127.0.0.1:8000/ 열기
uv run playwright install chromium       # 화면 테스트용 브라우저 (처음 한 번)
uv run pytest -m ui                      # 화면 테스트
```

처음 열면 사용자 ID를 묻고 그 브라우저에만 저장합니다. 로그인이 아니므로 개인 PC나 내부망에서만 쓰고 공개 인터넷에 열지 마세요.

화면 구성(스프린트 4, KAN-42·KAN-36):

- **AI 고지**: 사용자 ID 입력 화면과 상단 바에 "답변은 AI가 만들어요"가 늘 보입니다(끌 수 없음). 비서 답변에는 "AI 답변" 표시가 붙고, 서비스가 만든 알림(승인 결과)은 가운데 회색 띠로 구분됩니다.
- **이용 안내**: 상단 바 "이용 안내"(ID 입력 화면에도 있음). AI가 하는 일·하지 않는 일, 저장하는 데이터(활동 기록 90일), 하루 한도(100개), 승인이 필요한 일(24시간 뒤 만료). 숫자는 `messages.js`의 정적 문구라 설정 기본값을 바꾸면 함께 고칩니다(`tests/unit/test_guide_numbers.py`가 대조).
- **활동 기록**: 상단 바 "활동 기록". 비서가 쓴 도구를 최근 것부터 20개씩("기록 더 보기") "할 일 지우기 · 승인 대기"처럼 보입니다. 열 때마다 처음부터 다시 읽습니다.
- **승인 영역**: 결정 전 승인 요청이 있으면 상단 바 아래에 보입니다. 줄마다 "한 번 허용", "이 대화 동안 허용", "거부". 결정하면 열린 대화가 그 대화일 때 알림이 메시지 끝에 붙고 할 일 영역을 다시 읽습니다.

화면 코드(스프린트 5, KAN-48 5a): 빌드 없이 `app/adapters/inbound/web/static/` 바로 아래 ES 모듈로 나뉘어 있습니다. `app.js`가 시작점(사용자 ID, 시작 순서, 이벤트 연결)이고, `dom.js`(화면 요소), `state.js`(상태·API·오류 처리·보기 사이 연결 `hooks`), `format.js`(시각·글자 형식), 보기별 `view-chat.js`·`view-todos.js`·`view-approvals.js`·`view-activity.js`·`view-guide.js`가 있습니다. 하위 폴더는 만들지 않습니다(`tests/api/test_web_static.py`가 바로 아래 파일만 검사). 모양(KAN-48 5b)은 `tokens.css`의 디자인 토큰(색, 모서리, 간격, 글자)을 `styles.css`가 `var(--…)`로만 씁니다. 대비 계산은 `uv run pytest tests/unit/test_design_tokens.py`. 배치(KAN-48 5c)는 보기 탭 셋(대화, 할 일, 알림과 기록)과 보기 전환 `view-nav.js`, 활동 기록은 "알림과 기록" 보기 안, 720px 이하에서는 아래 탭과 대화 목록 서랍, 상단 바에 `/health`의 `llm_mode`로 "연습 모드" 표시입니다. 보내기(KAN-48 6a)는 스트리밍 경로를 `stream.js`(SSE 읽기, 화면 요소 없음)로 읽고 `view-chat.js`가 초안을 그리며, 아바타 상태는 `avatar.js`입니다. 빈 대화의 해볼 만한 일 칩(KAN-48 6b-1)은 `view-ideas.js`, 할 일 줄 알림 표시는 `view-todos.js`입니다. "알림과 기록" 보기의 알림 칸(다가오는 알림·최근 알림)과 10초 폴링·새 알림 배지(KAN-48 6b-2)는 `view-reminders.js`입니다. 폴링은 브라우저 탭이 숨으면 멈춥니다. JS 로직만 보려면 `uv run pytest tests/unit/test_web_stream.py tests/unit/test_web_format.py`(Node 필요, 없으면 건너뜀).

### 화면 테스트에서 오류 재현

`tests/ui/`의 서버(`live_server`)는 테스트와 같은 프로세스의 스레드에서 돕니다. 예시는 `tests/ui/test_spec_behaviour.py`에 있습니다.

| 오류 | 방법 |
| --- | --- |
| `LLM_UNAVAILABLE`(503) | `live_server.fake_llm.extend([FakeStep(error=TimeoutError())])`. `FakeStep`의 예외는 종류와 상관없이 503이 됩니다(일반 예외를 넣어도 500이 아님) |
| `INTERNAL_ERROR`(500) | 서버 서비스를 바꿔치기합니다: `monkeypatch.setattr(live_server.app.state.container.chat, "send", boom)` (`boom`은 `RuntimeError`를 던지는 함수). 요청 로그 미들웨어가 500 `INTERNAL_ERROR`로 바꿉니다 |
| 네트워크 오류 | `page.route("**/v1/conversations/*/messages", lambda route: route.abort())`. 화면은 `INTERNAL_ERROR` 문구를 보여줍니다 |
| 승인·활동 기록 화면 준비 | `tests/ui/kan42_helpers.py`: `ask_delete`(지우기 각본으로 결정 전 승인 요청), `decide_via_api`, `seed_activities`(활동 기록 직접 넣기), `error_route`, URL 정규식 `APPROVALS_URL`·`DECISION_URL`·`ACTIVITIES_URL` |
| 401, 404 등 서버로 만들기 어려운 응답 | `page.route(...)`에서 `route.fulfill(status=404, content_type="application/json", body='{"error": {"code": "CONVERSATION_NOT_FOUND", "message": "..."}}')` |

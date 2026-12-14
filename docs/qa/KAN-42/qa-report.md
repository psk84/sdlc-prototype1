# KAN-42 spec QA 보고서 (스프린트 4)

기준: spec `docs/specs/KAN-42/spec.md`(G2 승인 11:31). 이 spec의 Dev PR(KAN-39, 활동 기록 API, 화면 PR)을 PR마다 절로 더한다.

## PR 2/6 KAN-39 R-14 (PR #29)

### 1. 결론

**결함 0.** spec 8장은 R-14를 Dev가 쓰는 화면 테스트 `tests/ui/test_kan39_todo_race.py`(CI만)로 매핑한다. QA는 그 테스트가 변경을 실제로 잡는지와 다른 화면 동작이 그대로인지를 CI로 확인했다. 로컬에는 브라우저가 없어 화면 테스트를 돌리지 못했다(qa 0.1.1 CI 판정).

### 2. 확인

| 항목 | 결과 | 근거 |
| --- | --- | --- |
| 테스트가 버그를 재현하나 | 맞음 | 테스트만 넣은 커밋 `55967f8`에서 CI `ui`가 이 테스트 하나만 실패(늦게 온 첫 응답이 목록을 1개로 덮음, 마지막 확인 줄). 84개는 통과 |
| 고친 뒤 통과하나 | 맞음 | 커밋 `6083a54`에서 CI `ui` 85 passed |
| spec 6장 시나리오와 같나 | 맞음 | 같은 탭(OPEN) 요청 두 개를 붙잡고, 그 사이 할 일을 더해 두 응답 내용을 다르게 하고, 두 번째를 먼저·첫 번째를 나중에 놓는다 |
| 사용자 바꾸기에서 순번 올리기 | 코드 확인 | `clearScreen`에서 `todoSeq += 1`. 사용자 바꾸기 경쟁은 기존 `generation` 확인이 먼저 막아 따로 테스트하지 않음 |
| 단위·API·인수 | 통과 | CI `test` 성공 |

### 3. 남은 위험

- 늦은 응답을 버렸는지 확인하려고 `fulfill` 뒤 300ms를 기다린다. CI가 아주 느리면 확인이 너무 이를 수 있으나, 이때 실패가 아니라 통과 쪽으로 흔들린다(버그를 놓칠 수 있음). 테스트만 넣은 커밋에서 실패가 재현돼 지금 대기 시간으로 충분했다.

### 4. CI 실행·리포트 링크

| 무엇 | 위치 |
| --- | --- |
| PR | https://github.com/psk84/sdlc-prototype1/pull/29 |
| CI (고친 커밋 `6083a54`) | https://github.com/psk84/sdlc-prototype1/actions/runs/49203927145 (`test`, `ui`, `allure-report` success) |
| Allure | 위 실행의 artifact `allure-report`, R-14는 story `R-14`·KAN-39 링크(KAN-38 리뷰 R-2 매핑) |

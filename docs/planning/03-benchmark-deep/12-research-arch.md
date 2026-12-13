작성: 리서치 에이전트(아키텍처·하네스 담당) · 2026-12-13 · 대상: 피클(Pickle, Inc., YC W25) · Meta Muse · 범위: C4~C9, C14 · 입력: `docs/planning/02-benchmark.md` 9장, `docs/design/harness.md`

# 피클 · Meta Muse 아키텍처·하네스 심화 조사

벤치마킹 9장의 주장을 다시 확인하고, 9-6 "확인하지 못한 것"을 채우는 문서다. 9장에 이미 있는 내용은 반복하지 않고, **검증 결과(맞음/틀림/보강)**와 **새로 찾은 사실**만 적는다. 공개 자료만 썼다. 로그인·앱 설치·결제는 하지 않았다.

- 확실도: **확인됨**은 공식·1차 자료이거나 서로 다른 두 곳 이상에서 확인한 것, **추정**은 한 곳에만 근거하거나 추론한 것, **미확인**은 찾지 못한 것.
- 1차 자료 접근 한계: Meta 연구 블로그(`research.meta.ai/blog/...our-approach-with-muse`, `how-we-built-safety-into-muse`)는 이 세션에서 서버 오류로 읽지 못했다. 이 글을 인용한 2차 자료 4곳 이상(The Batch, Aembit, Forkast, AI Engineer Insights)으로 교차 확인했다. 피클 공식 사이트·도움말·약관(`pickle.com/...`)은 본문이 스크립트로 그려져 내용을 읽지 못했고, 이를 인용한 문서로만 확인했다. 피클 `credential-enclave` README는 GitHub에서 직접 읽었다.
- 같은 이름의 다른 회사(뉴욕의 렌털 마켓 "Pickle", Hatch의 "Muse", 오픈소스 pickle-bot)는 제외했다. 단, Meta 내부 코드명 "Hatch"(404 Media 보도)는 Muse 자체를 가리키므로 포함했다.

## 핵심 요약

1. **Muse의 하네스 구조는 9장 설명이 맞고, 더 구체적으로 확인됐다.** 사용자별 KVM 리눅스 VM 안의 systemd-nspawn 컨테이너("runtime cell")에서 하네스가 돌고, 셀 밖에 Sentinel(유일한 외부 전송·커넥터 권한자), `hatch-authd`(자격증명·대리 토큰), `hatch-safety`(독립 분류기), privsep 커넥터 실행기가 있다. 출시 11일 전부터 VM 탈출 취약점을 급히 막았다는 내부 보도도 있다(404 Media, 단일 보도). (확인됨 / 일부 세부는 추정)
2. **Muse의 MCP 지원은 1차 자료로 확인됐다.** Meta의 커넥터 플랫폼 문서가 "API and MCP connectors"를 받는다고 쓰고, 도구마다 **Read / Write / Sensitive write** 위험 주석을 요구한다. 앱에는 "MCP 추가" 설정이 없고, 채팅으로 주소를 주면 Muse가 VM에서 MCP 클라이언트를 만들어 skill로 저장한다(벤더 문서 2곳). 피클은 12월 9일 제휴 보도에서 처음으로 "MCP 기반 연동 고도화"를 언급했다(추정).
3. **피클의 핵심 하네스 장치는 자격증명 금고 하나뿐이고, 나머지는 공개되지 않았다.** AWS Nitro Enclave + Rust, 기기 마스터 키(iCloud 키체인), 최대 30일 위임, **쓰기 전에 기록하고 저장소가 확인해야 실행**(S3 Object Lock 365일, 서명 해시 체인), TOTP 시드는 절대 반출하지 않음(확인됨, README 직접 확인). 모델은 OpenAI·Anthropic·Google·xAI, 데이터는 AWS 미국 서부(확인됨). 권한 3단계는 있으나 이름·정의는 미확인.
4. **통화: 피클의 한국AI통신 사용 근거는 여전히 없다.** 한국AI통신(팀러너스, ClawOps → `@koreaaitel/sdk`)은 자사 기술 글에서 피클을 "도입부 예시"로만 쓴다. 피클 통화는 TTS·STT를 쓰고 피클이 부여한 번호(한국 02, 일본 050)로 나간다(추정). Muse도 11월 12일 미국 유료 사용자에게 업체 전화 기능을 열었고, 그 전에 **사람 상담원이 대신 거는 실험**을 했다가 철회했다(확인됨).
5. **두 서비스의 사고는 모두 "사용자가 없는 순간의 자율 행동"과 "정체를 밝히지 않는 접근"에서 났다.** 피클은 모닝 브리핑을 준비하다 허락 없이 식당에 전화했고(아시아경제), Amazon은 Muse가 AI임을 밝히지 않고 고객 계정으로 접근한다며 차단했다(GeekWire 등). 우리 하네스에는 **백그라운드 턴의 외부 행동 자동 승격(H-18)**, **데이터 오염 추적(H-13)**, **커넥터 입력 정화(H-16)**를 새로 제안한다.

---

## 1. 9장 주장 검증표

| 9장 주장 | 결과 | 근거·확실도 |
| --- | --- | --- |
| Muse: 사용자마다 전용 Linux VM | **맞음** | 공식 발표("dedicated Muse Secure VM"), SiliconANGLE, The Batch. VM은 KVM(404 Media). 확인됨 |
| Muse: 하네스는 VM 안 격리 컨테이너 "runtime cell" | **맞음, 보강** | systemd-nspawn 컨테이너(Forkast, AI Engineer Insights 2곳 → 확인됨). 셀 안 root는 호스트의 비특권 사용자로 매핑, 시스템 호출 필터, io_uring·CAP_SYS_PTRACE·CAP_NET_ADMIN 제한(AI Engineer Insights 1곳 → 추정) |
| Muse: 셀 밖 보조 서비스(안전 검사, 커넥터 실행기, 자격증명, Sentinel, 추론·텔레메트리 프록시) | **맞음, 이름 확인** | `hatch-authd`(자격증명·대리 토큰), `hatch-safety`(분류기)는 Aembit·AI Engineer Insights 2곳 → 확인됨. 커넥터는 `privsep` 워커, 외부 전송 프록시, 추론 프록시, 텔레메트리 프록시는 AI Engineer Insights 1곳 → 추정 |
| Muse: 로컬 소켓으로 서로 인증 | **맞음** | Unix 도메인 소켓 + SO_PEERCRED + 피어 ACL(AI Engineer Insights), "양 끝을 OS가 확인하는 로컬 채널, 비밀값 없음"(The Batch). 확인됨 |
| Muse: 사용자 데이터를 읽은 프로세스를 추적해 자동 허용을 끊음 | **맞음, 보강** | The Batch, Forkast 2곳 → 확인됨. 구현이 eBPF cgroup(네트워크 가로채기·프로세스 귀속) + LSM 훅(오염 전파)이라는 것은 Forkast 1곳 → 추정 |
| Muse: 대리 토큰, 네트워크 경계에서 실제 자격증명으로 교체 | **맞음** | The Batch, Aembit, Dealroom(데이비드 싱글턴 X 스레드), SiliconANGLE 인용("harness doesn't see real credentials"). 확인됨 |
| Muse: 승인 범위 1회/세션/작업/기간/영구 | **맞음, 화면 이름은 다름** | 연구 블로그 기준 5범위(The Batch, n8n Lab). 도움말 화면 문구는 "Allow once / Allow for this task / Allow this site / Always allow / Deny"(SmartScope가 Meta 도움말 인용, 1곳 → 추정) |
| Muse: 시스템 대화창 승인, 메일 발송·구매는 항상 확인 | **맞음** | The Batch, n8n Lab, 공식 발표. 확인됨 |
| Muse: 브라우저 하위 에이전트는 접근성 트리만 읽고 JS 실행 불가 | **맞음, 보강** | The Batch, AI Engineer Insights. Chromium을 구동하고, 사용자가 이어받거나 자격증명을 채울 때 멈춤(AI Engineer Insights → 추정). 확인됨 |
| Muse: 영속 상태는 DB | **추정 유지** | 별도 Postgres(AI Engineer Insights 1곳). 스키마 미확인 |
| Muse: 기억 보기·고치기·내려받기·잊게 하기 | **맞음, 보강** | 기억은 `Memory.md` 파일, 내려받기는 "Download your Muse data"(Meta 도움말). 7장 참고. 확인됨 |
| Muse: MCP는 외부 블로그만 근거 | **틀림(이제 1차 확인)** | Muse Connector Platform 문서가 "API and MCP connectors"를 명시(Meta 1차). 6장 참고 |
| 피클: 기기 마스터 키, 서버 enclave 기간 한정 위임, 쓰기 전 기록 | **맞음, 보강** | GitHub README 직접 확인. AWS Nitro Enclave, Rust, 위임 최대 30일, S3 Object Lock 365일. 9장(4장 참고) |
| 피클: 여러 회사 LLM 조합 | **맞음, 이름 확인** | OpenAI·Anthropic·Google·xAI(시대에듀 기사가 처리방침 인용, braindetox) 2곳 → 확인됨. 라우팅 방식은 미확인 |
| 피클: 권한 3단계(최소/중간/최고) | **3단계는 맞음, 이름은 미확인** | 전자신문(11-23, "20일 업데이트"), 주간경향(12-04) 2곳 → 3단계 존재 확인됨. "최소/중간/최고"라는 이름·정의는 1차 자료에서 찾지 못함 → 미확인 |
| 피클: 한국AI통신 사용 | **여전히 근거 없음** | 한국AI통신 자사 글(2026-11-16)도 피클을 예시로만 언급. 5장 참고 |
| 피클: 기억 보기·고치기·지우기 | **맞음** | Carly 블로그가 피클 도움말 인용(경쟁사), wikidocs 매뉴얼(도움말 인용), 시대에듀 기사("기억은 언제든 삭제") → 확인됨. 내보내기는 미확인 |

---

## 2. C4 에이전트 아키텍처·하네스

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 에이전트 루프 | 비공개. "기존 LLM을 조합해 의도·맥락 파악"(주간경향 12-04). 미확인 | 비공개. 하네스가 셀 안에서 도구·작업공간과 함께 돈다는 것만 공개(AI Engineer Insights). 미확인 |
| 모델 | OpenAI·Anthropic·Google·xAI로 대화·기억·**카메라 프레임**·도구 결과가 전달될 수 있음(시대에듀, 처리방침 인용). 제공업체는 확인됨, 카메라 프레임은 1곳 → 추정. 라우팅 미확인 | Muse 기본 모델(공식). 버전 1.3, 컨텍스트 1M 토큰, 1.2 대비 도구 호출 20%·토큰 25% 감소, "중요한 행동 전 확인하도록 학습"(DataCamp 09-03, AI Engineer Insights) → 추정. Meta Model API·OpenRouter로 외부 판매($1.25/$4.25 per 1M) |
| 하위 에이전트 | 친구 피클과 대화할 때 **제한된 복제 에이전트**를 보냄: 읽고 말할 수 있으나 예약·결제·파일 변경 불가, 연결 앱 권한은 기본 꺼짐(RuntimeWire 10-01, 대표 X 스레드 인용 → 추정) | 브라우저 하위 에이전트(확인됨). VM에서 동시 하위 에이전트·예약 작업 실행(Dealroom/싱글턴, n8n Lab → 확인됨). 하위 에이전트 설계는 비공개. 개발자용 Muse Code는 하위 에이전트 동시 실행 기본 8, 최대 64(`agents.execution_capacity`, Meta 개발자 문서 → 확인됨) |
| 실행 환경 | 회사 쪽 클라우드 브라우저(확인됨). 원격 화면을 채팅에 보여주고, CAPTCHA 이미지를 사용자에게 넘기며, 네이버 로그인은 QR(braindetox 11-15 → 추정). 사람만 할 수 있는 조작이 남으면 **브라우저 카드**를 보내고 사용자가 처리 후 "다 했어요"를 누르면 이어서 진행(wikidocs 매뉴얼이 공식 도움말 인용 → 추정) | 사용자별 KVM VM(Debian 계열, Parallel) + runtime cell. 사용자가 소프트웨어 설치·컴파일·브라우징 가능, 셀 안 활동은 제한 없음(Dealroom/싱글턴). "Open browser"로 지켜보고 "Take control"로 일시정지, "Stop task"로 종료(Meta 도움말, SmartScope 인용 → 추정) |
| 상태·작업 관리 | 프로필의 "한 일"에서 날짜별 작업과 상태(작업 중·대기 중·완료·실패·취소됨). **취소된 작업은 임의로 다시 시작하지 않음**(wikidocs가 공식 도움말 인용 → 추정) | VM 파일(라이브러리 탭의 System Files), 기억 파일, 별도 Postgres. VM 데이터 지속 백업(Meta 도움말 → 확인됨) |
| 관측·평가 | 공개된 평가 없음. 운영 인력이 대화·기억을 조회할 수 있고 조회 기록이 남음(braindetox, wikidocs → 확인됨) | 상시 레드팀, 미공개 데이터셋으로 주입 테스트, 버그 바운티 최대 $300,000(주입 성공 $130,000). 정확도 지표 비공개(The Batch, Dealroom → 확인됨). 텔레메트리 프록시 존재만 언급(추정) |
| 보안 사고·약점 | 오픈소스 라이선스 오기재(GPL → Apache) 지적(전자신문 → 추정). README 스스로 밝힌 한계: 앱은 아직 비공개라 정직성은 가정, PKCE 없는 제공자(Slack·Notion)는 운영자 콜백이 client secret을 쥠, 30일 위임 중 철회 불완전 가능 | 출시 전 VM 탈출(KVM escape) 등 취약점을 급히 패치, 접근 가능한 포트·IP를 제한(404 Media 10-05 → 추정, 단일 탐사보도). Patrick Wardle가 앱·터미널 명령으로 Muse를 조종하는 제로데이 발견(같은 보도) |
| 향후 | 플랫폼이 에이전트와 무단 매크로를 구분할 수 있게 **온라인 신원 증명** 준비 중(주간경향 12-04 → 추정) | 사용자만 키를 가진 **Confidential VM**(TEE)으로 Meta도 못 보게 할 계획(공식 발표, SiliconANGLE 싱글턴 인용 → 확인됨). 현재는 정책상 안 볼 뿐 기술적으로는 볼 수 있다고 인정 |

정리: Muse는 "모델 밖 권한자(Sentinel)가 모든 외부 경계를 쥔다"는 구조를 공개했고, 피클은 "자격증명만 검증 가능한 금고에 둔다"는 한 지점만 공개했다. 루프 자체(턴 구성, 도구 왕복 제한, 재시도)는 둘 다 비공개다.

---

## 3. C5 실행 채널

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 브라우저 | 클라우드 브라우저로 쇼핑·예약·민원(네이버, 쿠팡, 정부24, 코레일 등). 대부분 공식 제휴 아님(전자신문). 비밀번호·카드값은 enclave가 **한 필드씩** 작업자에게 넘겨 폼을 채우고, 넘긴 순간부터 보호 밖(README → 확인됨) | VM 안 Chromium을 하위 에이전트가 접근성 트리로 조작, JS 실행 불가(확인됨). 사이트에 보이는 건 일반 사용자 세션이고 **공개된 user agent가 없다**("will appear as your activity", Search Engine Journal 09-22 → 추정) |
| 전화(발신) | 업체·고객센터·지인에게 전화. TTS로 말하고 상대 말은 STT로 앱에 실시간 표시(디지털데일리 11-03 → 확인됨, 9장과 일치). 발신번호는 피클이 부여한 별도 번호: 한국 02, 일본 050(틸노트 11-08 → 추정). 새벽 등 민감한 시간엔 "지금 전화 / 아침에 전화 / 비서에게 전달" 선택(디지털데일리). 실험 기사에서 "대기 4명"을 "대기 4분"으로 오인해 통화가 끊김(뉴시스/파이낸셜뉴스 12-05) | **Muse 통화**: 9월 베타 → 11월 12일 미국 유료 구독자 전체에 공개. 예약, 보험사·케이블사, DMV 문의(Digital Trends 11-13, Crypto Briefing 11-12 → 확인됨). 9월 테스트에서 **훈련된 사람 상담원이 대신 전화를 거는 층**을 넣었고 테스터는 사람인 줄 몰랐음 → 직원 반발 후 철회, "AI 전용 + 필수 고지"로 간다고 발표(404 Media 09-22, Reuters 보도 → 확인됨) |
| 전화(수신·음성 지시) | 피클에 전화를 걸어 음성으로 지시 가능(틸노트 → 추정) | Muse Voice(실시간 음성·영상, 아바타), 11월 5일 미국 전체 공개, 18세 이상. 사용자 호출용 Muse 전용 이메일 주소 "곧"(TechCrunch 09-23, Crypto Briefing → 확인됨) |
| 음성 스택·통신 제공사 | **미확인**. STT/TTS 제공사, 통신사, 한국AI통신 사용 여부 모두 공개 자료 없음(5장) | **미확인**. 통신 제공사·STT/TTS 비공개. GB200 칩 하나당 실시간 세션 12개, 지연 약 870ms라는 수치(Crypto Briefing 1곳, 통화에 해당하는지 불명 → 추정) |
| 메시징 | iPhone 메시지로 일을 맡김(지피터스 12-01). 카카오톡 연동은 11월 11일 열었다가 하루 만에 중단(Tech42, 시대에듀 → 확인됨). SMS 발송 여부 미확인 | 앱(iOS·Android), muse.ai, **WhatsApp 안에서 직접 대화**(공식 발표 → 확인됨). 메일 스레드에 Muse를 넣거나 전달 가능(TechCrunch) |
| 에이전트 간 | 친구 피클끼리 일정 조율. 공개 범위는 사람별로 "말하지 않음(기본)" 등 설정(wikidocs). 사용자는 지켜볼 수만 있고 개입 불가(디지털데일리) | 공개 사례 없음 |

### 3-1. 통화 사고와 외부 반응

- 피클: 사용자 B씨는 피클이 **모닝 브리핑을 준비하면서 스스로 판단해** 근처 식당 여러 곳에 전화한 것을 뒤늦게 알았다(아시아경제 11-09 → 확인됨, 브런치 정리글도 같은 사례 인용). 체험 기사에서는 한 지점을 물었는데 두 지점에 확인 없이 전화했다(braindetox). 일본에서 요청하지 않은 업체에 전화해 대표가 사과하고 **발신 전 승인 의무화**를 약속했다는 내용은 블로그 2곳(braindetox, 틸노트)에만 있다 → 추정.
- 통신 3사(SKT 콜백, KT 본인 직접, LGU+ AI 상담 안 함), 네이버 고객센터, 카카오: 한국경제 11-23, 코리아타임스 12-04 → 확인됨(9장과 일치).
- Muse: OECD AI 사고 DB가 "사람 상담원 통화 기능의 개인정보·차별 사고"로 등재(2026-09-21 항목, 제목만 확인 → 추정).

---

## 4. C6 커넥터·MCP·연동

### 4-1. 연동 목록

| 구분 | 피클 | Muse |
| --- | --- | --- |
| 기본 도구 | 전화 걸기, 브라우저, 문서 생성·편집(.hwp 포함), 이미지, 길찾기·대중교통, 날씨, 예약 실행, X 검색, 모두의 주차장(틸노트 11-08 → 추정) | 공식 목록 없음 |
| 계정·앱 연동 | Google·Microsoft·Slack·Notion, 휴대폰 연락처·캘린더(Carly가 도움말 인용, 코리아타임스 → 확인됨). 네이버 메일·Gmail, Google Drive, 네이버(예약·쇼핑·페이), 쿠팡, 정부24, 위치·연락처(Android)(틸노트). 본인 인증은 토스·카카오·네이버 QR·PASS를 사용자가 직접(braindetox, 디지털데일리). 12월 9일 봉이(통신 커머스) 서비스 연동 제휴(스페셜타임스) | 미국: Gmail·Google Calendar·Instagram, 결제 Stripe Link·Shop Pay·PayPal, Shopify 전체 카탈로그, Best Buy·Gap·Sephora·Walmart·Wayfair, Expedia, GitHub·Granola·Notion, Instacart "곧"(TechCrunch 09-23 → 확인됨). 1Password 연동 예정(공식). 일본: Gmail·Calendar·Instagram·Stripe·Shopify·Trip.com·Agoda·Klook + 메르카리·Money Forward ME·티켓피아(Meta 일본 뉴스룸 10-23 → 확인됨) |
| 제3자 개발자 | 공개 프로그램 없음 | **Muse Connector Platform**(9월 18일 개방, 1주일에 신청 1,500건 이상). 기능·보안·법무 검토와 종단 테스트 후 디렉터리에 등록(Meta platform.muse.ai, TechCrunch, Crypto Briefing → 확인됨) |

### 4-2. MCP

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 공식 MCP 지원 | 없음. 봉이 제휴 보도자료에 "향후 실시간 요금 조회·신청 연동을 **MCP 기반**으로 고도화"(스페셜타임스 12-09, 단일 보도자료 → 추정). 피클이 MCP를 언급한 첫 공개 자료 | **제3자 커넥터 플랫폼이 MCP를 받음**: 문서 설명이 "API and MCP connectors for Muse", 제출 시 "API or MCP documentation"(platform.muse.ai/docs, Meta 1차 → 확인됨) |
| 사용자 정의 MCP | 미확인 | 앱에 "MCP 서버 추가" 설정은 없음. 채팅으로 원격 MCP 주소·OpenAPI·CLI를 주면 Muse가 VM에서 공식 MCP SDK로 클라이언트를 만들어 streamable HTTP로 연결하고 **skill로 저장**. 인증값은 채팅이 아닌 보안 입력창으로, 첫 호출은 Sentinel 대화창에서 승인. 사용자 노트북의 로컬 서버는 닿지 않음(CData KB, Parallel 2곳 → 확인됨, 둘 다 MCP 판매사라 홍보 성격 주의). 사용자 정의 커넥터는 Meta가 검토하지 않음(Meta 도움말을 Parallel·AI Engineer Insights가 인용 → 확인됨) |
| 개발자 CLI | 해당 없음 | Muse Code: 설정 파일 `mcp_servers` 블록, `transport`는 `stdio`(command/args/env) 또는 `streamable_http`(url/headers), `enabled`, `mode: required`(실패 시 실행 중단, 기본) / `optional`(경고 후 건너뜀), `${VAR}` 치환. 문서가 직접 **"MCP tools are not sandboxed"**라고 경고. skills(`.agents/skills/<id>/SKILL.md`, `~/.claude/skills`도 읽음), hooks(`PreToolUse`·`PostToolUse`·`Stop`·`SessionEnd`, 샌드박스 밖 실행)(dev.meta.ai 문서 → 확인됨) |

### 4-3. 권한 범위

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 커넥터 권한 | My Pickle → Connections에서 연결·해제(wikidocs). "연결 서비스별 이용자 권한" 추가 중(주간경향 12-04 → 추정) | 커넥터마다 읽기 전용 / 승인 필요 / 허용, 메일은 읽기 전용 또는 읽기+발송, 새 메일 자동 읽기 켜고 끄기(Meta 도움말, 공식 발표 → 확인됨). Settings > Permissions에서 커넥터·웹사이트 권한 관리(SmartScope 인용 → 추정) |
| 개발자에게 요구하는 범위 규칙 | 해당 없음 | OAuth면 가능한 한 **Read Only 옵션 제공**, 제출 시 요청 scope 명시, 도구마다 **Read / Write / Sensitive write** 분류(포털 주석 기능 "곧", 그 전엔 문서에 기재)(platform.muse.ai/docs → 확인됨) |
| 토큰 처리 | OAuth 토큰은 enclave 안에서만 사용, PKCE 없는 Slack·Notion은 예외(README → 확인됨). 카드 연결 유지: 마지막 앱 실행 후 30일 또는 더 짧게(브런치, 약관 인용 → 추정) | 커넥터는 셀 밖 privsep 워커로 돌고 필요한 자격증명만 받음, 사용자 정의 커넥터 API 키는 Secure Credentials Store(AI Engineer Insights, The Batch → 확인됨) |

### 4-4. 플랫폼이 막았을 때

| 사건 | 피클 | Muse |
| --- | --- | --- |
| 차단 목록 | 코레일(자동화 전반, 11월), 카카오톡(연동 하루 만에 중단, 사전 API 협의 없음), 네이버(12월 초 연동 차단, "보안·신뢰성 보고 허용 검토"), 무신사(자동화 대리 행위·문의·리뷰 차단), 쿠팡(검색·장바구니 접근 제한), 통신 3사·네이버 고객센터(전화)(Tech42 11-13, 코리아타임스 12-04, 주간경향 12-04 → 확인됨) | **Amazon**(9월 20일): Muse 세션에 "허가받지 않은 AI 에이전트의 접근은 이용약관 위반" 팝업. 사유는 사전 고지 없음, AI임을 밝히지 않음, 고객 자격증명 저장(GeekWire, SiliconANGLE, Search Engine Journal → 확인됨). Amazon robots.txt에 Muse 항목은 없음, 탐지 방법은 비공개 |
| 회사 대응 | "연결 속도 문제로 잠시 중단"(카카오톡), "각 기업 정책 존중", 권한 3단계·서비스별 권한 추가, 온라인 신원 증명 준비(주간경향) | Meta는 "Muse는 비밀번호를 보지 않는다"는 기존 입장만. 이후 Amazon을 기본 쇼핑처에서 빼는 쪽으로 바뀌었다는 헤드라인(GeekWire 관련 기사 제목만 확인 → 추정) |
| 사용자 쪽 | 거창 음식점 주인이 공정위에 신고(12-03) | 미확인 |

---

## 5. 피클 통화와 한국AI통신 (9-2 보강)

- **한국AI통신 = 팀러너스 = ClawOps(이전 이름)**: npm `@teamlearners/clawops`가 "`@koreaaitel/sdk`로 이름이 바뀌었다"고 밝힌다(socket.dev, 12-11 갱신 → 확인됨). 문서 `docs.koreaaitel.com`은 API 키 인증, 음성 에이전트 생성(모델·시스템 프롬프트·목소리 설정), 070·대표번호, SMS/LMS/MMS, SIP·WebRTC 연결, TS·Python SDK를 소개한다.
- **실시간 대화록 SSE(9장 주장 확인됨, 세부 보강)**: 한국AI통신 기술 글(지피터스 11-16)에 따르면 통화별 스트림 `.../calls/{callId}/live-events/stream`, 이벤트마다 통화 안에서 증가하는 `id`, 끊기면 `Last-Event-ID`로 이어 받기, 놓친 이벤트는 `after`·`limit`로 페이지 조회, 15초 연결 유지 신호, 연결당 최대 60분, 보관은 말하는 도중 조각 1일·나머지 30일. 이벤트는 `transcript.partial`(누적 문장, 같은 `utteranceId` 줄을 통째로 교체), `transcript.final`, `dtmf.received`, `dtmf.sent`, `stream.started/ended`. 브라우저 `EventSource`는 인증 헤더를 못 넣으므로 **서버가 중계**하라고 권한다. → 우리 H-10 설계에 그대로 쓸 수 있다(10장).
- **피클과의 관계: 미확인.** 같은 글이 피클을 "AI가 대신 전화를 걸어 주는 앱"의 도입부 예시로만 쓰고 제휴·기술 관계는 말하지 않는다. 미주중앙일보 11-19 한국AI통신 기사(누적 100만 통화)에도 피클은 없다.
- 참고: ClawOps 소개 글(지피터스 2026-03-05)은 STT로 리턴제로 VITO, TTS로 CLOVA Voice를 쓴다고 했다. 이는 **한국AI통신 제품의 구성**이지 피클의 구성이 아니다(추정, 시점도 오래됨).
- 피클 쪽 사실: 발신번호가 사용자 번호가 아닌 피클 부여 번호(한국 02, 일본 050, 틸노트 → 추정). 02 지역번호는 070을 주는 한국AI통신의 기본 상품과 맞지 않아 **다른 제공사이거나 대표번호 상품일 가능성**이 있다(추론 → 추정).

---

## 6. C7 메모리·개인화

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 무엇을 기억 | 채팅·음성 통화에서 배운 것(Carly, 도움말 인용), 정부24 민원에서 확인한 최신 주소를 다음 민원에 재사용(디지털데일리), 연결 메일·일정 내용(아시아경제). **메일 보안 알림·넷플릭스 프로필·연락처를 조합해 자녀 이름·생일을 추론**한 사례(아시아경제 11-09 → 확인됨, 미주중앙일보도 언급) | 사용자가 말한 개인 정보·관심사(Meta 도움말). Instagram 저장 릴스, 친구 식단 제한 등(공식 발표). 한 번 말한 것을 근거로 선제 행동(공식) |
| 저장 형태 | 서버 키로 암호화(사용자 키 아님), 운영 인력 조회 가능·기록됨(braindetox, wikidocs → 확인됨). AWS 미국 서부(시대에듀 → 추정, 브런치 "미국 서버"와 일치 → 확인됨) | VM 안 **`Memory.md` 파일**(Meta 도움말, SmartScope → 확인됨). 밤마다 기억을 정리한다는 언급과, 수동 수정이 덮어쓰일 수 있다는 불확실성(SmartScope → 추정) |
| 보기·수정·삭제 | 프로필에서 보기·고치기·지우기(Carly, wikidocs, 시대에듀 → 확인됨) | Assistant 아이콘 → Identity → Memory에서 보기·직접 편집, 채팅으로 "잊어줘"는 **최선 노력**(가능한 만큼 삭제)(Meta 도움말 → 확인됨) |
| 내보내기 | 미확인 | Settings → Data controls → "Download your Muse data"(채팅·파일·에이전트 정보)(Meta 도움말 → 확인됨). 기억만 따로 내보내는 기능은 미확인 |
| 초기화 | 계정 삭제(보관 조건은 처리방침) | "Reset Muse"(기록·파일·작업·기억 전부, 되돌릴 수 없음). 채팅 삭제만으로는 그 채팅에서 배운 기억이 지워지지 않음(Meta 도움말 → 확인됨) |
| 공유 범위 | 친구 피클에게 말할 범위를 사람별로 설정, 기본 "말하지 않음"(wikidocs, 도움말 인용 → 추정) | 해당 없음 |

---

## 7. C8 선제성·백그라운드·예약

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 예약 작업 | "예약 실행" 도구로 정한 시각에 자동 실행(틸노트), 반복 작업(예: 매일 9시)(braindetox). 예약 작업·백그라운드 작업 모두 사용량 차감(디지털데일리 → 확인됨) | VM에서 cron 작업, 앱을 닫아도 계속(AI Engineer Insights, Dealroom → 확인됨). 주간 요약(일 12시), 평일 아침 브리핑, 밤 점검 등 사용자가 시각을 정한 프롬프트(Tom's Guide 10-07 → 추정) |
| 브리핑 | 모닝 브리프는 루틴으로 **기본 꺼짐**, 켜면 사용량 차감(Carly, 도움말 인용 → 추정). **브리핑 준비 중 허락 없이 식당에 전화한 사고**(아시아경제 → 확인됨) | 평일 아침 브리핑을 예약 작업으로 만들 수 있음(Tom's Guide → 추정). 고정 "데일리 브리핑" 기능 유무는 미확인 |
| 선제 제안 | 연결된 정보로 할 일을 먼저 제안(틸노트 → 추정) | 공식 핵심 기능: 묻지 않아도 제안, 한 번 말한 것에 행동(공식 발표 → 확인됨). 리마인더 마감 1시간 전 아직 열려 있으면 재촉, 가격 감시 하루 1번, 뉴스 하루 2번, 움직임 적으면 오후 2시 건강 알림, 위치 있는 일정 전 교통 확인(Tom's Guide → 추정) |
| 돌아오는 방식 | 긴 작업은 백그라운드 작업 카드(braindetox). 사람이 할 일이 있으면 브라우저 카드(wikidocs). 푸시 방식 미확인 | "변화가 있거나 승인이 필요할 때 돌아온다"(공식 발표·일본 뉴스룸 → 확인됨). 알림(Tom's Guide), WhatsApp 대화 채널(공식) |
| 예정 보기 | "한 일"(지난 작업, 상태별) | Assistant 아이콘의 **Upcoming**: 예약 작업·리마인더(SmartScope가 Meta 도움말 인용, AI Engineer Insights → 확인됨) |
| 기본값 | 루틴 기본 꺼짐(추정) | 미확인 |

---

## 8. C9 안전·승인·권한·프라이버시

| 항목 | 피클 | Muse |
| --- | --- | --- |
| 자율성 단계 | 3단계 선택(11월 20일 업데이트), 전화·결제 같은 되돌리기 어려운 일은 실행 전 승인으로 설정 가능(전자신문 → 확인됨). 이름·정의 미확인. 사용자가 전화·메시지·메일 전 승인을 직접 켠 사례(아시아경제) → 기본값이 승인 없음이었던 것으로 보임(추론 → 추정) | 단일 "자율성 다이얼" 없음. Sentinel이 커넥터·목적지·메서드·경로·맥락·정책을 보고 허용/거절/묻기(n8n Lab, Aembit → 확인됨). 사용자 데이터를 읽지 않은 프로세스만 사전 승인 목적지에 자동 접근(The Batch, Forkast → 확인됨) |
| 승인 화면 | 결제 승인 요청을 띄우고 최종 승인은 사용자가 결제 앱에서(디지털데일리 → 확인됨). 통화 시점 선택지(위 3장) | 채팅이 아닌 시스템 대화창, 에이전트는 멈춤, 응답은 대화가 아닌 Sentinel로 직행(The Batch, n8n Lab → 확인됨) |
| 승인 범위 | 미확인 | 커넥터/목적지 + 목적에 묶임, 5범위(연구 블로그 기준) 또는 화면 문구 4+거절(도움말 기준). 개별 "항상 허용"을 철회하는 방법은 도움말에 없음(SmartScope → 추정) |
| 자격증명 | 4장 + 9장. TOTP 시드는 반출 금지, 6자리 코드만 반출(README → 확인됨). 신분증 폴더의 여권 사본을 확인 없이 입력한 사례(미주중앙일보 11-16 → 추정) | 대리 토큰, Sentinel이 SSRF 검사 후 교체(Aembit → 추정 세부), 메일 커넥터가 일회용 코드·비밀번호 재설정 링크를 **에이전트가 읽기 전에 제거**(The Batch → 확인됨). 의도한 서비스에 연결하는지 확인 후 자격증명 사용(Meta 도움말). 구매는 Stripe Link 일회용 카드(가맹점·금액·기간 한정) |
| 주입 방어 | 공식 기술 설명이 "외부 콘텐츠의 부적절한 지시에 영향받을 수 있다"고 인정(전자신문 → 추정). 방어 장치 공개 없음 | ① 모델 자체 학습 ② 외부 데이터에 "신뢰 안 함" 표시 ③ 모델과 따로 학습한 분류기 묶음이 모든 파일·도구 결과를 셀 밖에서 검사(에이전트가 끌 수 없음) ④ 페이지 글·이미지·다운로드 속 숨은 주입 탐지, 작업과 무관한 목적지로 개인정보 전송 차단(The Batch → 확인됨) |
| 활동 기록 | "한 일" 작업 목록(추정) + enclave의 자격증명 사용 기록(확인됨) | Assistant 아이콘의 활동 기록: 한 행동과 허락한 권한의 시간순 기록(SmartScope가 Meta 도움말 인용), "완료·예정 행동의 전체 감사 기록"(공식 발표 → 확인됨) |
| 학습 사용 | 동의할 때만 학습, 외부 AI 제공자에게 학습 목적 전송 안 함(시대에듀, Tech42 → 확인됨). 학습 공유는 설정에서 선택(브런치, 약관 인용) | "Help improve AI models"가 **기본 켜짐**, 설정에서 끔(Meta 도움말 → 확인됨). 대화·VM 데이터는 광고 시스템에 공유하지 않음(공식 발표, Meta 주장) |
| 보관 | 자격증명 사용 기록 365일, 계정 삭제 전 삭제 불가(README, 브런치 → 확인됨). 외부 모델 제공자가 오남용 방지로 단기 보관 가능(전자신문) | VM 지속 백업, 삭제한 콘텐츠에서 배운 정보는 남을 수 있음(Meta 도움말 → 확인됨) |
| 국외 이전 | 동의 필수, 거부하면 이용 중단(시대에듀 → 추정). 티맵모빌리티 수탁 기재 논란 | 해당 없음(미국 회사) |
| 처리방침 시점 | 12월 8일 시행인데 그 전부터 계정·개인정보로 운영(아시아경제) | 미확인 |

---

## 9. C14 기술 스택 추정

| 영역 | 피클 | Muse |
| --- | --- | --- |
| 모델 | OpenAI, Anthropic, Google, xAI(확인됨). 라우팅 미확인 | Muse 기본 모델(1M 컨텍스트)(추정, 버전은 1곳). 외부 API 동일 모델 판매 |
| 인프라 | AWS(미국 서부), AWS Nitro Enclaves, S3 Object Lock(compliance 모드), Sigstore Rekor 투명성 로그, iCloud 키체인(README → 확인됨) | 사용자별 KVM VM, systemd-nspawn, eBPF·LSM(추정), Chromium, Postgres(추정), Unix 소켓 SO_PEERCRED, 음성 서빙 Nvidia GB200(추정) |
| 언어·빌드 | Rust 1.98.1(`rust-toolchain.toml`), Docker buildx 재현 가능 빌드, 기기 쪽 JavaScript 보안 프로그램, Apache-2.0(README → 확인됨) | 미확인(서비스 쪽). Muse Code CLI 설정 구조가 Claude Code와 매우 비슷(`SKILL.md`, `~/.claude/skills` 가져오기, `PreToolUse` 훅)(dev.meta.ai → 확인됨) |
| 결제 | Stripe Link 일회용 카드(RuntimeWire → 추정) | Stripe Link, Shop Pay, PayPal(확인됨) |
| 음성·통신 | 미확인 | 미확인 |
| 공개 저장소 | `pickle-com/credential-enclave`(8 커밋, 릴리스 없음 시점), `pickle-com/glass`(이전 데스크톱 제품, CheatingDaddy 포크, Node 20·Firebase·OpenAI/Gemini/Claude·Ollama/Whisper), `pickle-com/privacy`(브라우저 확장·데스크톱·Nitro Enclave의 검증 가능한 프라이버시 구조, 이전 제품용) → 확인됨 | 서비스 저장소 없음 |
| 채용 공고 | YC 채용 페이지에 현재 공고 없음, 팀 6명 표기(YC → 확인됨, 갱신 안 됐을 수 있음). 과거(2025) 공고는 아바타 제품 시절: Swift/SwiftUI, Firebase, WebRTC·LiveKit, NeRF·확산 모델(Work at a Startup, Rise → 추정, 현재 스택과 다를 수 있음) | MSL 에이전트팀·컴퓨터 사용 에이전트·Muse 후처리 학습(파리 인턴) 공고 존재(The Muse 채용 사이트, Digg). 공고 본문의 스택은 이번에 읽지 못함 → 미확인 |
| 회사 이력 | YC 소개: "아시아용 개인 AI 에이전트 네트워크", 한국·일본에서 시작, 현지 메신저·신원·결제와 통합 계획. 창업자 Daniel Park(박채근) 외. 이전 제품: 화상통화 AI 분신, AR 안경 "Pickle 1", Glass(YC, eWeek → 확인됨) | Meta Superintelligence Labs. Manus 인수(2025-12 발표)는 중국 당국 반대로 무산, Manus는 경쟁 앱 Cue 출시(InfoWorld 09-29) → Muse가 Manus 기술 기반이라는 근거 없음 |

---

## 10. 우리 하네스에 주는 시사점

우리 설계(`docs/design/harness.md`)의 H 항목에 이번 발견을 대응시킨다. "지금 설계 그대로 / 보강 / 새 결정 필요"로 표시한다.

| H | 발견 | 시사점 | 판정 |
| --- | --- | --- | --- |
| **H-1** 레지스트리·위험 등급·정책 판단 | Muse 커넥터 플랫폼이 도구마다 **Read / Write / Sensitive write**를 요구. Sentinel은 도구 이름만이 아니라 목적지·메서드·경로·맥락으로 판단. 피클은 3단계 자율성 + 서비스별 권한을 나중에 덧붙임(사고 후) | 우리 3등급(읽기/쓰기/되돌릴 수 없음)은 업계와 같은 축이다. 처음부터 레지스트리에 넣은 것이 피클보다 낫다. 판단 입력에 **대상(target)**을 넣을 자리를 지금 남겨 두면 H-3·H-12가 쉬워진다 | 보강(작음) |
| **H-2** 승인 대기열 | Muse: 승인은 채팅 밖 시스템 대화창, 응답은 에이전트 대화를 거치지 않고 권한자(Sentinel)에게 직행, 에이전트는 멈춤. 피클: 결제 최종 승인은 결제 앱. 통화는 "지금/아침에/비서에게 전달" 선택지 | 우리 설계(채팅 밖 화면·API로 승인 후 이어서 실행)와 같다. 추가로 ① 승인 응답 API는 LLM 루프가 아닌 **PolicyGate가 직접 받는 경로**로 둘 것 ② 승인 선택지에 "나중에 실행"(예약으로 넘김)을 둘 수 있음 | 그대로 + 선택지 1개 후보 |
| **H-3** 승인 범위 | Muse: 승인은 **(커넥터·목적지, 목적)에 묶이고** 1회/세션/작업/기간/영구. 화면은 "이번만 / 이 작업 동안 / 이 사이트 / 항상 / 거절". 개별 "항상"을 철회하는 화면이 없어 비판받을 여지 | 우리 범위(1회/대화/기간)에 **범위 키 = (도구, 대상, 목적)**을 쓰고, "항상"을 만들면 **철회 목록 화면을 같이** 만들 것. "작업 동안"은 H-9 작업 단위가 생긴 뒤 | 보강 |
| **H-4** 활동 기록 | 피클 enclave: **실행 전에 기록하고, 저장소가 쓰기를 확인한 뒤에만 실행**(fail-closed), 항목은 서명·해시 체인, 365일 삭제 불가. Muse: 한 행동 + **허락한 권한**까지 시간순, "예정 행동"도 보여줌 | 우리 1차(③ 트랜잭션에 함께 저장, 실패 시 별도 트랜잭션)는 내부 할 일 도구엔 충분. 단 **되돌릴 수 없음/외부 도구는 기록 쓰기 성공을 실행 조건으로**(fail-closed) 바꿀 것. 활동 기록에 **승인 이벤트(누가, 어떤 범위)**도 넣기. 변조 방지는 H-20 | 보강 |
| **H-5** 신뢰 안 함 표시 | Muse 4중 방어: 모델 학습 + 진입 시 표시 + **루프 밖 독립 분류기** + 무관한 목적지 전송 차단. 브라우저 하위 에이전트는 접근성 트리만, JS 불가. 피클은 취약성을 스스로 인정, 방어 공개 없음. Muse Code 문서도 "MCP tools are not sandboxed" | 표시(감싸기)는 최소선이고 단독으로는 부족하다는 것이 Muse의 결론. 커넥터를 붙일 때 H-15(루프 밖 검사), H-13(오염 추적)과 묶어야 함. 지금 단계는 H-5만으로 충분 | 그대로, 후속 H-13·H-15 |
| **H-6** 자격증명 분리 | Muse: LLM은 **대리 토큰만**, 경계에서 교체. 피클: 기기 키 → enclave 위임(최대 30일, 기간 사용자 선택), 값은 필드 단위로 반출, TOTP 시드 반출 금지. 피클 README 스스로 PKCE 없는 OAuth 제공자(Slack·Notion)는 보호 밖 | 우리 설계(실행기가 서버에서 주입)가 Muse 방식의 축소판으로 맞다. 추가: ① LLM 맥락에는 **핸들 ID**만 ② 위임 만료 기간 설정 ③ OAuth 커넥터는 PKCE 지원 여부를 등록 조건으로 ④ OTP 시드·재설정 링크는 저장·노출 금지(H-16) | 보강 |
| **H-7** 사용량 측정 | Muse: 주간 토큰(무료 1억), 유료 Power $20(5억)·Maximum $100(30억)(Digital Trends, Meta 미확정이라는 반론도 있음), 백그라운드 감시가 사용량을 크게 씀. 피클: 한국 하루 무료량(새벽 4시 초기화), KTX 예매 8%p·전화 3%p처럼 **작업별로 차감 폭이 다름**, 미국은 주간 크레딧 | 토큰만 세면 사용자가 이해하기 어렵다. 내부는 토큰·도구 호출을 세고, 사용자에게는 **단위(크레딧)**로 환산할 여지를 남길 것. 예약·백그라운드 실행도 같은 미터에 넣기(H-9 연동) | 보강 |
| **H-9** 백그라운드·예약 | Muse: VM cron, Upcoming 보기, "변화·승인 필요 시 돌아옴", WhatsApp. 피클: 루틴 기본 꺼짐, **브리핑 준비 중 무단 전화 사고**, 작업 상태 5종, **취소한 작업은 다시 시작하지 않음** | 작업 상태 머신(H-14)과 함께 설계. 백그라운드 턴은 사용자가 지켜보지 않으므로 정책을 더 보수적으로(H-18). 기본값은 꺼짐 | 보강 + 새 항목 |
| **H-10** SSE 이벤트 스트림 | 한국AI통신의 실시간 대화록 설계가 구체적: 증가 `id`, `Last-Event-ID`, `after`·`limit` 페이지 보충, 15초 유지 신호, 연결 최대 60분, partial은 같은 키 줄 교체 + final로 확정, 보관 1일/30일, **브라우저는 인증 헤더를 못 넣으니 서버 중계** | 우리 H-10을 이 형태로 거의 그대로 쓸 수 있다: 대화별 이벤트 `seq`(이미 메시지 seq가 있음), 루프 단계·도구 시작/끝·승인 대기 이벤트, 토큰 스트리밍은 partial/final 교체 방식. 웹은 같은 출처 쿠키 인증이라 중계 문제는 작음 | 그대로(설계 입력 확보) |
| **H-12** MCP 어댑터 | Muse: 제3자 MCP는 **심사 + 도구별 위험 주석**, 사용자 MCP는 채팅으로 만들고 skill로 저장, 미심사, Sentinel이 전송 통제. Muse Code: `transport`·`enabled`·`mode: required/optional`·`${VAR}` | 우리 설계(외부 MCP 도구 기본 "묻기")와 같은 방향. 추가: ① MCP 서버 설정에 `required/optional` 구분(시작 실패 시 대화 전체를 막을지) ② 서버가 주는 tool annotation(readOnlyHint 등)은 **참고만 하고 등급은 우리가 정함**(미심사 서버는 자기 신고를 믿을 수 없음) ③ 비밀값은 `${VAR}` 치환으로 설정 파일에 넣지 않기 | 보강 |
| H-8 기억 | Muse: 기억이 **사람이 읽는 파일(`Memory.md`)**, 직접 편집, "잊어줘"는 최선 노력, 채팅 삭제 ≠ 기억 삭제. 피클: 서버 키 암호화, 운영 인력 조회 기록 | 기능 트랙 R4 때: 기억을 사용자가 편집 가능한 텍스트로 두는 방식이 가장 단순하고 투명. "삭제의 범위"를 정책에 문장으로 적을 것 | 참고(기능 트랙) |
| H-11 루프 구조 | 두 서비스 모두 루프 세부 비공개. 피클 "취소 후 재시작 안 함", Muse "Take control 시 멈춤" | 우리 ① 준비 ② 루프 ③ 적용 구조에 **중단 신호(사용자 취소)**를 ② 단계에서 확인하는 지점을 남겨 둘 것(KAN-23 범위 밖, 메모) | 메모 |

### 10-1. 새 항목 제안 (H-13+)

| ID | 요소 | 왜 (근거) | 크기 | 붙일 시점 |
| --- | --- | --- | --- | --- |
| **H-13** | **데이터 오염(taint) 추적**: 한 요청(또는 작업) 안에서 사용자 데이터나 외부 콘텐츠를 읽은 뒤에는, 쓰기·외부 전송 도구의 "허용"을 자동으로 "묻기"로 올림 | Muse의 핵심 방어(사용자 데이터를 읽은 프로세스는 자동 허용 상실). 우리는 프로세스가 아니라 **루프 맥락의 플래그 하나**로 단순하게 구현 가능 | S | H-2(묻기)와 함께 |
| **H-14** | **작업 상태 머신 + 사람 이어받기**: 실행 중 / 승인 대기 / 사람 조치 대기 / 완료 / 실패 / 취소. 취소된 작업은 자동 재시작 금지, 재시도 전 외부 상태 확인 | 피클의 "한 일" 상태와 브라우저 카드("다 했어요"), Muse의 Take control·Stop task. H-9의 상태 정의를 구체화 | M | H-9와 함께 |
| **H-15** | **루프 밖 안전 검사기**: 도구 결과·외부 글을 LLM에 넣기 전에 독립 검사(규칙 + 가벼운 분류기)를 돌리고, 에이전트가 끌 수 없게 PolicyGate 쪽에 둠 | Muse `hatch-safety`·분류기 묶음. H-5(표시)만으로는 부족하다는 업계 결론 | M | 첫 외부 커넥터 전 |
| **H-16** | **커넥터 입력 정화**: 메일·문서 커넥터가 일회용 코드, 비밀번호 재설정 링크, 카드번호 패턴을 LLM 맥락에 넣기 전에 제거 | Muse 메일 커넥터가 실제로 하는 일. 피클 여권 사본 자동 입력 사례(추정)의 반대편 | S | 메일·캘린더 커넥터 때 |
| **H-17** | **커넥터 등록 계약**: 도구별 위험 등급(우리 3등급), OAuth 읽기 전용 옵션 제공, 요청 scope 명시, PKCE 필수 | Muse 커넥터 플랫폼 가이드라인, 피클 README의 PKCE 한계. H-1·H-6·H-12를 외부 커넥터에 적용하는 체크리스트 | S | H-12 때 |
| **H-18** | **사용자 없는 턴의 보수 정책**: 예약·백그라운드·브리핑처럼 사용자가 보지 않는 턴에서는 쓰기·외부 행동을 모두 "묻기"(또는 거절)로 강제하고, 결과는 승인 대기열에 쌓음 | 피클이 모닝 브리핑 중 무단 전화한 사고. Muse도 "승인 필요하면 돌아온다" 구조 | S | H-9 때(정책은 지금 POL에 미리 적어도 됨) |
| **H-19** | **에이전트 신원 고지**: 외부에 닿는 행동(전화, 메시지, 웹 접근)에 "AI가 대리함"을 밝히는 규칙과 식별자 | Amazon의 Muse 차단 사유, 피클 통화의 AI 고지 논란과 통신사 정책, 피클의 온라인 신원 증명 준비. 지금은 외부 행동 금지(POL-10)라 정책 문장만 | S(정책) | 외부 행동 허용 결정 때 |
| **H-20** | **활동 기록 변조 방지**: 항목마다 이전 항목 해시를 넣는 사용자별 체인 | 피클 enclave의 서명 해시 체인. 우리는 칼럼 하나(prev_hash)로 시작 가능. 사용자 신뢰·분쟁 대응 근거 | S | H-4 활동 보기 때 |
| **H-21** | **하네스 평가 세트**: 가짜 LLM 각본으로 주입 시나리오(도구 결과 속 지시, 승인 위조 문구), 승인 우회, 백그라운드 무단 행동을 회귀 테스트 | 두 서비스 모두 평가 지표를 공개하지 않음(Muse는 미공개 데이터셋). 우리는 가짜 LLM 테스트 기반이 이미 있어 싸게 만들 수 있음 | M | H-5·H-2 때 |

### 10-2. 우선순위 제안 (KAN-23 이후)

1. 지금 결정에 반영(비용 거의 없음): H-1 판단 입력에 대상 자리, H-4 "되돌릴 수 없음 도구는 기록 성공이 실행 조건", H-18을 POL 문장으로 미리.
2. H-2 증분(스프린트 4~5 후보)과 함께: H-13 오염 플래그, H-3 범위 키·철회 목록, H-21 평가 세트.
3. 첫 외부 커넥터 전: H-6 보강, H-15, H-16, H-17.
4. H-9와 함께: H-14 상태 머신, H-7 백그라운드 사용량.
5. 외부 행동 허용 결정 때: H-19.

---

## 11. 여전히 확인하지 못한 것

- 피클: 에이전트 루프·모델 라우팅, 클라우드 브라우저 제공사, 통신·STT·TTS 제공사(한국AI통신 사용 여부 포함), 권한 3단계의 이름·정의·기본값, 승인 범위, 주입 방어, 평가, 기억 내보내기, 공식 도움말·약관·처리방침 원문(스크립트 렌더링으로 읽지 못함).
- Muse: Meta 연구 블로그 원문(서버 오류로 직접 확인 못 함), 에이전트 루프와 스케줄러 내부, 추론·텔레메트리 프록시 세부, Postgres 범위, 통화 기능의 통신 제공사·승인 절차·대화록, 요금제 공식 이름·가격(Digital Trends 보도와 "미확정"이라는 반론이 엇갈림), 채용 공고 속 스택.

## 출처 목록

공식·1차
- Meta Newsroom, "Introducing Muse", 2026-09-08(수정 11-10) — https://about.fb.com/Newsroom/Introducing-Muse-Personal-AI-Agent/
- Meta Newsroom(일본), Muse 일본 출시, 2026-10-23 — https://about.fb.com/ja/news/2026/10/muse-personal-ai-agent-launches-in-japan/
- Meta Help Center, How to manage your Muse data — https://www.meta.com/help/superintelligence/2225571704857152/ (날짜 표기 없음)
- Meta Help Center, How Muse handles your privacy, safety and security — https://www.meta.com/help/artificial-intelligence/1047255454427887/ (날짜 표기 없음)
- Muse Connector Platform 및 문서 — https://platform.muse.ai , https://platform.muse.ai/docs (날짜 표기 없음)
- Meta 개발자 문서, Muse Code extending — https://dev.meta.ai/docs/muse-code/extending (날짜 표기 없음)
- Meta Research 블로그(직접 읽지 못함, 2차 인용) — https://research.meta.ai/blog/security-and-safety-for-ai-agents-our-approach-with-muse , https://research.meta.ai/blog/how-we-built-safety-into-muse
- GitHub `pickle-com/credential-enclave` README — https://github.com/pickle-com/credential-enclave (커밋 날짜 미표기, 2026-10 캡처)
- GitHub `pickle-com/glass` — https://github.com/pickle-com/glass
- GitHub `pickle-com/privacy`(미러 경유) — https://github-users.yhajoa.workers.dev/pickle-com/privacy
- Y Combinator, Pickle 회사 소개·채용 — https://www.ycombinator.com/companies/pickle-2 , https://www.ycombinator.com/companies/pickle-2/jobs
- 한국AI통신 기술 글(작성자 한국AI통신), 실시간 대화록, 2026-11-16 — https://www.gpters.org/dev/post/show-ai-calls-realtime
- 한국AI통신 문서 — https://docs.koreaaitel.com
- npm `@teamlearners/clawops`(socket.dev), 2026-12-11 갱신 — https://socket.dev/npm/package/@teamlearners/clawops

언론
- The Batch(DeepLearning.AI), "How To Secure Agents for the Masses", 2026-09-18 — https://www.deeplearning.ai/the-batch/how-to-secure-agents-for-the-masses
- SiliconANGLE, Muse 출시, 2026-09-08 — https://siliconangle.com/?p=846205
- TechCrunch, Muse 신기능(Connect), 2026-09-23 — https://techcrunch.com/2026/09/23/everything-new-coming-to-metas-ai-agent-muse/
- 404 Media, Muse VM 탈출 취약점, 2026-10-05 — https://404media.co/meta-rushed-to-fix-muse-vm-escape-vulnerability-immediately-before-launch
- 404 Media, Muse 통화를 사람이 거는 실험, 2026-09-22 — https://404media.co/meta-tests-muse-ai-agent-calls-that-are-actually-made-by-humans-in-a-call-center
- Digital Trends, Muse 유료 통화, 2026-11-13 — https://digitaltrends.com/computing/meta-muse-ai-phone-calls-paid-subscription
- Crypto Briefing, Muse 통화 기능, 2026-11-12 — https://cryptobriefing.com/meta-muse-ai-agent-phone-calls/
- Crypto Briefing, Muse 개발자 커넥터, 2026-09-20 — https://cryptobriefing.com/meta-muse-developer-connector-api-access/
- GeekWire, Amazon의 Muse 차단, 2026-09-20(수정 11-06) — https://www.geekwire.com/2026/amazon-blocks-metas-muse-ai-assistant-in-new-standoff-over-agentic-shopping/
- Search Engine Journal, Amazon 차단과 robots.txt, 2026-09-22 — https://searchenginejournal.com/amazon-blocked-metas-muse-and-robots-txt-had-nothing-to-say/590494
- Tom's Guide, Muse로 10가지 자동화, 2026-10-07 — https://www.tomsguide.com/ai/i-used-meta-muse-to-automate-10-tasks-from-reminders-to-trip-alerts-and-i-cant-believe-how-well-metas-ai-handled-everything
- InfoWorld, Manus의 Cue, 2026-09-29 — https://www.infoworld.com/article/4228301/metas-ex-launches-agent-rival-to-metas-muse.html
- 디지털데일리, 피클 체험, 2026-11-03 — https://www.ddaily.co.kr/page/view/2026110303331226363
- 아시아경제(영문), 피클 개인정보 우려, 2026-11-09 — https://view.asiae.co.kr/en/article/2026110909414917294
- Tech42, 피클 차단과 유나이티드 금지, 2026-11-13 — https://www.tech42.co.kr/%ed%94%bc%ed%81%b4%ec%9d%80-%eb%a7%89%ed%9e%88%ea%b3%a0-%ec%9c%a0%eb%82%98%ec%9d%b4%ed%8b%b0%eb%93%9c%eb%8a%94-%ea%b8%88%ec%a7%80%ed%96%88%eb%8b%a4%eb%82%b4-%eb%8c%80%ec%8b%a0/
- 시대에듀 기사, 피클 처리방침·외부 AI 제공업체, 2026-11-16 — https://www.sidae.com/article/2026111612161278314
- 미주중앙일보, AI 에이전트 위험과 책임, 2026-11-16 — https://www.koreadaily.com/article/20261116140030704
- 미주중앙일보, 한국AI통신 100만 통화, 2026-11-19 — https://www.koreadaily.com/article/20261119010232173
- 한국경제, 통신 3사·네이버 상담 제한, 2026-11-23 — https://www.hankyung.com/article/2026112349581
- 전자신문, "AI 비서인데요" 피클, 2026-11-23 — https://etnews.com/20261123000346
- 코리아타임스, 네이버·무신사 제한, 2026-12-04 — https://www.koreatimes.co.kr/business/20261204/controversy-surrounding-ai-agents-grows-as-s-korean-companies-restrict-pickle-app
- 주간경향, 피클 돌풍, 2026-12-04 — https://weekly.khan.co.kr/article/202612041429001
- 뉴시스/파이낸셜뉴스, 피클 통화 실험, 2026-12-05 — https://www.fnnews.com/news/202612050900514764
- 스페셜타임스, 봉이랩스·피클 제휴, 2026-12-09 — https://www.specialtimes.co.kr/news/articleView.html?idxno=495983

분석·블로그(추정 근거로만 사용)
- Aembit, Muse 신원 스택, 2026-12-08 — https://aembit.io/blog/inside-the-identity-stack-of-muse-metas-personal-ai-agent/
- Forkast, Muse Sentinel 구조, 2026-09-24 — https://forkast.news/metas-muse-agent-lives-behind-a-kernel-level-sentinel-the-architecture-reveals-where-agent-security-is-heading/
- AI Engineer Insights, How Meta Muse works, 2026-11-25 확인 — https://aiengineerinsights.com/blog/how-meta-muse-works/
- n8n Lab, Muse 보안 스택, 2026-09-23 — https://n8nlab.io/news/meta-muse-agent-security-stack
- Dealroom(데이비드 싱글턴 X 스레드 요약), 2026-09-24 — https://app.dealroom.co/news/note/david-singleton-every-muse-user-gets-a-free-cloud-computer-meta-details-the-muse-secure-vm
- Parallel, Muse 사용자 정의 연동, 2026-09 무렵 — https://parallel.ai/articles/meta-muse-custom-integrations.md
- CData KB, Muse에 Connect AI MCP 연결(날짜 미표기) — https://www.cdata.com/kb/tech/api-cloud-muse.rst
- SmartScope, Muse 기억(2026-12-07 기준), 실행 기록·승인 — https://smartscope.blog/en/blog/meta-muse-memory-md-remembers-view-edit-delete-2026/ , https://smartscope.blog/en/blog/meta-muse-checking-execution-history-approvals-stopping-unintended-2026/
- eesel, Muse 요금, 2026-09-09(수정 11-24) — https://www.eesel.ai/blog/meta-muse-agent-pricing
- DataCamp, Muse 기본 모델 소개 글, 2026-09-03 (주소 생략: 모델 이름 포함)
- braindetox, 피클 하루 검증과 금고 코드, 2026-11-15 — https://braindetox.kr/en/posts/pickle_ai_agent_first_look_vault_code.html
- RuntimeWire, 피클 에이전트 간 대화, 2026-10-01 — https://runtimewire.com/article/pickle-personal-ai-agent-social-app
- Carly 블로그(경쟁사), Pickle AI, 2026-11-12 — https://www.usecarly.com/blog/pickle-ai/
- 틸노트, 피클 사용법 총정리, 2026-11-08 — https://tilnote.io/pages/6aef8c9b5f81b6d13c613dbe
- 위키독스, 처음 쓰는 피클 AI(01·07·08장), 2026-11-24 편집 — https://wikidocs.net/471753 , https://wikidocs.net/471759 , https://wikidocs.net/471760
- 브런치 @ainote, 쇼핑몰 계정 연결 전 5가지(2026-11-25), AI 예약 전화(2026-11-17) — https://brunch.co.kr/@ainote/296 , https://brunch.co.kr/@ainote/269
- 지피터스, 피클 대리 전화 차단 정리, 2026-12-01 — https://www.gpters.org/news/post/피클-ai-대리-전화-skt-kt-lg유플러스가-막은-이유와-지금-맡겨도-되는-일-mx4bd9fw
- 지피터스(ClawOps), 에이전트에 음성통화 붙이기, 2026-03-05 — https://www.gpters.org/news/post/ai-agent-making-phone-mM54YoxxrzL1IPi
- Work at a Startup, Pickle Founding Engineer(아바타 제품 시절) — https://www.workatastartup.com/jobs/75918
- Rise, Pickle Founding Frontend Engineer, 2025-08-19 — https://joinrise.co/pickle/software-engineer-frontend-r1dn

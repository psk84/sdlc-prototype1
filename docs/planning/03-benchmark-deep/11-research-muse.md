# Meta Muse 심화 조사 (C1·C2·C3·C10·C11·C12·C13·C15)

작성: 조사 Agent · 2026-12-13 · 범위: Meta의 개인 AI 에이전트 **Muse**만. 같은 이름의 다른 제품(Hatch Muse, Muse 헤드밴드, 영국 밴드 Muse, 옛 muse.ai 동영상 플랫폼 등)은 뺐다.
방법: 웹 검색·공개 페이지만 읽음(로그인·설치·결제 없음). 확실도 표시는 **확인됨**(Meta 공식 자료, 또는 서로 다른 출처 2곳 이상) / **추정**(출처 1곳이나 약한 출처, 또는 조사자의 추론) / **미확인**(찾지 못함).
1차 문서: `docs/planning/02-benchmark.md` (2·3·9장). 내용이 다른 곳은 각 항목의 "1차 문서와 다른 점"과 맨 끝 표에 모았다.

> 도메인 확인: **muse.ai는 지금 Meta의 Muse 웹 주소다.** Meta 공식 발표가 "the web at muse.ai"라고 쓰고, 기술 글 주소도 security.muse.ai다(확인됨: about.fb.com 2026-09-08, TechCrunch 2026-09-08). 같은 도메인을 쓰던 동영상 플랫폼은 2026-03-03에 이름을 Skiv로 바꾸고 도메인을 비웠다는 글이 하나 있다(추정: getaiperks.com, 1차 출처 없음). Meta의 Muse 이메일 주소도 @muse.ai를 쓴다(확인됨: Meta 도움말).

---

## 핵심 요약

1. **한국에 이미 나왔다.** Muse는 미국(2026-09-08) → 캐나다(09-18) → 일본(10-23) → 싱가포르(10-27) → 호주(11-17) → 영국(11-24) → EU 27개국(12-07) → **한국·홍콩·대만·뉴질랜드, 걸프 6개국(12-10)** 순으로 넓혔다. 한국 출시는 Meta 한국 뉴스룸이 공식 발표했고, 11번가·마이리얼트립·무신사/29CM·쏘카·요기요·지니뮤직·CJ온스타일·CJ올리브영·G마켓과 연동해 시작했다(확인됨). 1차 문서의 "미국, 18세 이상"은 이제 틀린 내용이다.
2. **돈 버는 방식은 "무료 + 토큰 구독 + 거래 수수료"다.** 무료(주간 한도, 크기는 비공개), **Power $20/월**, **Maximum $100/월**(확인됨), 그리고 사라지지 않는 추가 토큰 구매(확인됨: Meta 도움말). 저커버그는 2026-10-21 실적 발표에서 "대부분 무료, 수익은 기업이 내는 거래 수수료, 고급 모델·추가 토큰은 구독"이라고 밝혔다(확인됨). 유료 요금제는 상위 모델 Muse 상위 모델를 쓴다(확인됨).
3. **유통력이 성장을 만들었다.** 출시 약 10~12일 만에 미국 앱스토어 1위, 35일 만에 미·캐나다 1,000만 다운로드(Sensor Tower), 6주 만에 1,000만 명이 에이전트를 만듦(저커버그). Facebook·WhatsApp 자사 광고 노출의 최대 50%를 Muse에 썼다(Sensor Tower 인용 9to5Mac). EU 출시 3일 만에 27개국 모두 무료 앱 1위(9to5Mac). 앱스토어 평점 4.8(약 99.5만 건, 2026-12-13 기준)(확인됨: 앱스토어).
4. **기능은 출시 뒤 석 달 동안 크게 늘었다.** Mac 앱(09-19), 소상공인 기능(9월 말), iPad·비즈니스 커넥터(10-07), 추가 토큰(10-17), 음성 모드·아바타(11-06), Apple Watch(11-09), 전화 대행(미국 업체만), 전용 이메일 주소(@muse.ai), 기밀 VM, AI 안경 베타, 전용 기기 Muse Charm($299, 12-03), CarPlay(12월)(대부분 확인됨).
5. **논란도 바로 따라왔다.** Amazon이 Muse의 쇼핑 접근을 막음(09-20), Mac 받아쓰기 제로데이(09-21 공개, 하루 만에 수정), 출시 전 인증 결함에 버그바운티 $30만 지급(11-02 공개), 몬태나 주 법무장관 주도 다주(多州) 조사(11-24), 아일랜드 DPC의 "에이전트가 읽은 사적 메시지로 학습 금지" 입장(12-04). 학습 사용은 **기본으로 켜져 있고** 설정에서 끌 수 있다(확인됨: Meta 도움말).

---

## C1. 포지션·타깃·회사

| 항목 | 내용 | 확실도 · 출처 |
| --- | --- | --- |
| 한 줄 정의 | "모두를 위해 만든 세계 최초의 개인 AI 에이전트". 질문에 답하는 챗봇이 아니라 메일 발송·여행 예약·양식 작성·흥정을 대신하고, 큰 목표를 계획으로 나눠 실행하며, 앱을 닫아도 계속 일함 | 확인됨 · Meta 발표(2026-09-08) |
| 만든 곳 | Meta Superintelligence Labs(MSL, 2025-06-30 설립, 최고AI책임자 Alexandr Wang). 모델은 MSL의 Muse 모델군: 무료는 **Muse 기본 모델**, 유료는 **Muse 상위 모델** | 확인됨 · Meta 실적 발표(2026-10-21), Wikipedia, RTTNews(2026-10-12) |
| Meta 안의 위치 | 저커버그가 Muse를 회사 비전의 "중심(centerpiece)"이라 부르고 "개인 초지능"으로 키우겠다고 함. TechCrunch는 "Meta의 가장 큰 소비자 AI 베팅"이라고 씀 | 확인됨 · TechCrunch(2026-09-23, 2026-09-08) |
| Meta AI 앱과의 관계 | 별개 앱이다. Muse 기본 모델는 Meta AI 어시스턴트도 구동한다. AI 안경에서는 Meta AI 앱으로 기기를 설정하고 Muse 앱으로 대화하며, 안경에서는 Muse와 Meta AI 중 하나만 켤 수 있다. 두 앱의 연동 권한도 따로 관리 | 확인됨 · Meta 도움말(안경 베타), Wikipedia |
| 사업 확장 | 소상공인용 기능(9월 말, 별도 앱 아님): Instagram·Facebook 페이지·Meta 광고 계정·Shopify·QuickBooks·Canva 연동, 광고 성과 분석·캠페인 초안·고객 응대 초안. 기업용 Muse와 영업·상담용 비즈니스 에이전트 예고. 에이전트끼리 거래하는 개방형 표준 **Personal Agent Protocol**을 Sierra·Walmart·Stripe·Shopify와 함께 예고 | 확인됨 · Meta 실적 발표(2026-10-21) |
| 관련 인수 | Meta가 범용 에이전트 회사 Manus를 인수(2025-12-29 발표, 금액 비공개). Muse와의 관계는 공식 언급 없음 | 확인됨(인수) / 미확인(Muse 관계) · Neowin(2025-12-30) |
| 타깃 사용자 | 일반 소비자 18세 이상("Built for Everyone"). 많이 쓰는 영역은 쇼핑·개인 생산성·창작이고, 쇼핑은 주간 활성 사용자의 25% 이상이 씀. 여행도 상위 용도. 크리에이터(Instagram DM 정리, 협업 제안 알림)와 소상공인을 두 번째 타깃으로 둠 | 확인됨 · 실적 발표(2026-10-21), Meta 한국 뉴스룸(2026-12-10) |
| 경쟁 구도 | OpenAI **ChatGPT Dots**(2026-09-29 DevDay, Pro·Business 요금제 포함), Google **Gemini Spark**(I/O 2026-05-19, AI Pro $19.99), Anthropic Claude Cowork, 오픈소스 OpenClaw·Hermes 등. 비교 글은 Muse를 "심부름·쇼핑·일정에 가장 좋은 무료 출발점"으로, 약점은 "데이터가 Meta 클라우드에 있음"으로 평가. Amazon Alexa+와의 직접 비교 자료는 못 찾음 | 확인됨(경쟁 제품 존재: TechCrunch, MarkTechPost) / 추정(평가는 MarkTechPost 한 곳, 2026-11-22) |
| 한국 경쟁 구도 | 국내 기사는 피클과 OpenAI 닷츠를 선행 사례로 들고, 네이버·쿠팡이 외부 AI 에이전트 접근을 막고 있다고 씀. 정부 주도 "모두의 AI"(SKT·카카오·KT 컨소시엄, 12-15 출시)와 네이버 에이전트 출시 예고도 언급 | 확인됨 · AI타임스, 디지털투데이(2026-12-10~11) |

**의미(조사자 해석, 추정):** Muse는 Meta AI(질문·답변) 위에 "실행"을 얹은 별도 브랜드다. 수십억 명이 쓰는 Facebook·Instagram·WhatsApp 계정과 콘텐츠(저장한 릴스, DM)를 연동의 출발점으로 쓰는 것이 경쟁사가 따라 하기 어려운 점이다.

---

## C2. 핵심 기능 (출시 → 2026-12 변화)

### C2-1. 출시 때(2026-09-08) 기능

| 기능 | 예시 | 확실도 · 출처 |
| --- | --- | --- |
| 작업 대행 | 메일 보내기, 여행 예약, 브라우저로 양식 작성, 흥정·환불 요구, 청구서 낮추기, 차를 더 비싸게 팔기 | 확인됨 · Meta 발표, TechCrunch |
| 큰 목표 → 계획 | 목표에 맞춘 계획을 만들고 시간·자원을 맞춰 실행(훈련 계획 조정 등) | 확인됨 · Meta 발표 |
| 백그라운드 | 앱을 닫아도 계속 일하고 변화가 있거나 승인이 필요할 때 돌아옴 | 확인됨 · Meta 발표 |
| 선제 제안·기억 | 한 번 말한 것을 기억해 먼저 제안(친구의 식이 제한을 기억해 파티 메뉴 제안) | 확인됨 · Meta 발표 |
| 리마인더·예약 작업 | 한 번 / 반복(매일·매주·사용자 지정, 취소할 때까지 반복) / 위치 기반. 보기는 대화로 묻거나 **어시스턴트 아이콘 → Upcoming 탭**. 수정·삭제는 대화로. 알림은 Muse 대화창 메시지로 옴. 시간대 자동, 지난 시각이면 대안 제안 | 확인됨 · Meta 도움말(1484325780075655) |
| 연동(커넥터) | 메일, 캘린더, 결제, 건강·피트니스, 스마트홈, 외식, 쇼핑, 음악, 이벤트. 내장 커넥터가 없으면 사용자가 준 자격증명으로 공개 API를 쓰고, API도 없으면 브라우저로 접근 | 확인됨 · TechCrunch(2026-09-08) |
| 결제 | Link by Stripe(구매마다 일회용 카드 번호, Stripe 구매 보호). 사이트에 저장된 카드로 로그인 결제도 가능 | 확인됨 · Meta 발표, Meta 도움말(결제) |
| 꾸미기 | 이름·아바타·말투·성격을 사용자가 정함 | 확인됨 · TechCrunch, Meta 도움말 |
| 스킬 | Meta가 만든 내장 능력(팟캐스트 만들기, 이미지 생성, 리서치, 문서·PDF, 대시보드, 웹 탐색). Muse가 요청에 맞는 스킬을 고름. **Ideas 탭**에서 할 일 제안 | 확인됨 · Meta 도움말(스킬) |
| Spaces(공간) | 말로 만드는 맞춤 보드: 연말 저축 추적기, 가족 주간 계획표, 여행 공간(항공·숙소·일자별 일정). 메인 탭에 고정 | 확인됨 · Meta EU 발표(12-07), Meta 한국 뉴스룸, 디자인 나침반 |

### C2-2. 출시 뒤 추가·변경 (날짜순)

| 날짜 | 변화 | 확실도 · 출처 |
| --- | --- | --- |
| 2026-09-19 | Mac 앱(데스크톱 앱 조작). 도움말 "Mac의 파일·앱과 함께 쓰기" | 추정(날짜: MarkTechPost) / 확인됨(Mac 기능: TechCrunch 09-23, Meta 도움말 목록) |
| 2026-09-23 (Connect) | 발표: AI 안경 지원(호출어), 장시간 음성 모드, Muse 전용 이메일 주소, **Muse Realtime Avatar**(아바타와 실시간 영상 대화), 쇼핑 커넥터(Walmart·Best Buy·Gap·Sephora·Ulta·Wayfair 등), Shop Pay·PayPal, Instacart, Expedia(예정), 업무 커넥터(Notion·Granola·GitHub·Box), Shopify 전체 카탈로그 검색, **커넥터 개발자 플랫폼**(일주일 안에 1,500건 넘게 신청), Muse Charm 예고 | 확인됨 · about.fb.com(09-24), TechCrunch(09-23) |
| 2026-09 말 | 소상공인용 Muse(미국·캐나다) | 확인됨 · 실적 발표, iPhone in Canada(09-29) |
| 2026-10-07 | iPad 지원, 비즈니스 도구 커넥터, Meta 광고 계정 연결(iOS 10.0) | 확인됨 · 앱스토어 버전 기록 |
| 2026-10-12 | **Muse 상위 모델** 모델 공개: 막히면 먼저 다른 방법을 시도(예: 식당 예약). 유료 요금제($20·$100)에서 사용 | 확인됨 · RTTNews, 실적 발표 |
| 2026-10-17 | 추가 토큰 구매(iOS 12.0) | 확인됨 · 앱스토어, Meta 도움말 |
| 2026-11-06~07 | 음성 모드, 표정 있는 아바타, 사이드바·메인 탭 사용자 지정(iOS 14.3/14.4) | 확인됨 · 앱스토어 버전 기록 |
| 2026-11-09 / 11-15 | Apple Watch 앱 / Watch 음성 통화, Apple Music 커넥터 | 확인됨 · 앱스토어 |
| 2026-11 (날짜 미확인) | **전화 대행**: 미국 업체에만, 개인 번호·해외 불가. 걸기 전에 업체명·번호·목적·공유할 정보를 보여주고 승인. 처음에 "사용자를 대신해 건다"고 밝히고 녹취록을 남김. 통화 뒤 요약은 채팅, 전체 녹취는 활동 기록. 업체는 수신 거부 신청 가능. 한도는 C12 참고 | 확인됨 · Meta 도움말(전화) |
| 2026-11 (날짜 미확인) | **Muse 전용 이메일(@muse.ai)**: 메일을 전달해 일을 맡기고, Muse가 식당·환불 문의 등을 보냄. 본인 소유 외부 주소를 인증하면 그 주소의 지시를 본인 지시로 봄. 이메일로 온 금융·건강·자격증명 요청은 처리 안 함. 발송 한도 있음 | 확인됨 · Meta 도움말(이메일 주소) |
| 2026-11 이후 | **기밀 VM(Confidential VM)**: 전용 하드웨어에서 돌아 Meta도 대화·기억·파일을 못 봄(학습에도 못 씀). 아직 안 되는 기능: 음성 모드, 이미지·영상 생성, 전화, 안경, 공간 공유, Muse Mail. 유료가 끊기면 30일 뒤 삭제 | 확인됨 · Meta 도움말(기밀 VM) |
| 2026-11 이후 | AI 안경 **베타**: "Hey Muse"·사용자 지정 이름 호출, 카메라로 앞의 물건 질문, 위치 기반 요청. 음악·통화·메시지·내비게이션 일부 미지원 | 확인됨 · Meta 도움말(안경 베타) |
| 2026-12-03 | **Muse Charm**: Muse 전용 휴대 기기 $299(미국, 18세 이상, 한정 수량). 2인치 OLED, 지문, 전후면 카메라, Verizon 5G 12개월 포함. 다마고치처럼 반응하는 캐릭터 | 확인됨 · about.fb.com(12-03), Digital Trends 등 |
| 2026-12 (최근) | Apple CarPlay 지원(iOS 19.1/19.2) | 확인됨 · 앱스토어 |
| 2026-12-10 (홍콩 등) | macOS 앱·Chrome 확장 언급 | 추정 · TokenPost 한 곳 |

### C2-3. 1차 문서가 "미확인"으로 둔 것

- **데일리 브리핑**: 공식 기능명은 못 찾음(미확인). 다만 리뷰어가 몇 시간마다 도는 개인 뉴스 피드, 하루 두 번 eBay 매물 스캔, Gmail에서 놓친 제안 알림을 설정해 썼다(추정: Android Authority 2026-10-06, Irish Times 2026-12-07의 "매일 뉴스 알림"). → 브리핑은 반복 작업으로 사용자가 만드는 형태로 보인다(추정).
- **독립된 할 일 목록 화면**: 미확인. Upcoming 탭(예약 리마인더·작업)과 Spaces 보드가 그 역할을 나눠 맡는 것으로 보인다(추정).

---

## C3. UX·온보딩·인터페이스

| 단계 | 내용 | 확실도 · 출처 |
| --- | --- | --- |
| 가입 | Meta 계정으로 로그인. 없으면 기존 Facebook·Instagram 계정이나 이메일·전화번호로 만듦. 18세 이상 | 확인됨 · Meta 도움말(시작하기), 앱스토어 18+ |
| 카드 등록 | 출시 때는 "시작하려면 결제 카드 필요"(TechCrunch 09-08). 지금 도움말은 "무료, 사용량 한도 있음, 유료는 선택"이라고만 하고 카드 요건을 말하지 않음 → **바뀐 것으로 보임** | 추정(변경) · TechCrunch vs Meta 도움말 |
| 가입 혜택 | 가입 48시간 안에 웹 설정에서 코드를 넣으면 보너스 10억 토큰(캐나다 출시 때) | 추정 · iPhone in Canada(09-18) |
| 첫 화면 | Chat 탭에서 시작. 답을 기다리지 않고 이어서 물어도 됨. 빈 화면 대신 마스코트가 기능을 안내하는 투어(한국 공식 마스코트 이름 "졸리") | 확인됨(Chat 탭: Meta 도움말) / 추정(마스코트 투어: Android Authority, 졸리: 디자인 나침반) |
| 꾸미기 | 이름·성격을 말로 바꿈, 아바타 선택(리뷰어는 오렌지 고양이 "Lotus"로 바꿈) | 확인됨 · Meta 도움말, Android Authority |
| 연동 유도 | 대화로 "내 Gmail 연결해줘" 또는 설정 → Connectors. **Facebook·Instagram·Threads는 같은 계정 센터에 있으면 자동 연결.** 메일은 받은편지함 전체를 내려받지 않으며, 새 메일 읽기 여부를 설정에서 정함. Google 연동은 Google 사용자 데이터 정책(제한적 사용)을 따름 | 확인됨 · Meta 도움말(커넥터) |
| 권한 설정 | 설정 → Permissions. 커넥터: "일부 행동만 묻기"(모든 쓰기와 중요한 읽기 전에 물음) / "항상 묻기". 웹: "일부 행동만 묻기"(정보가 공유되거나 낯선 사이트일 때) / "항상 묻기". 많은 커넥터는 "가져오기만"으로 설정 가능 | 확인됨 · Meta 도움말(승인) |
| 승인 대화창 | 선택지: **한 번 허용 / 이 작업 동안 허용 / 이 사이트에서 허용 / 항상 허용(이 커넥터) / 거부**. "작업 자세히 보기"로 내용을 먼저 확인. 결제는 매번 승인. 전화는 업체·번호·목적·공유 정보를 보여주고 매번 승인 | 확인됨 · Meta 도움말(승인, 결제, 전화), Meta 발표(11-23 "구매는 매번 승인") |
| 진행 상태 | 화면 위 아바타가 "일하는 중" 같은 실시간 상태를 보여줌. 웹 작업은 지켜보다가 언제든 넘겨받을 수 있음 | 확인됨 · Meta 도움말(승인), Meta 발표(11-23) |
| Upcoming 보기 | 어시스턴트 아이콘을 누르면 예약된 작업·리마인더(Upcoming)와 **활동 기록**(시간순 행동·부여한 권한), 더 깊이 보려면 **System Files** | 확인됨 · Meta 도움말(승인, 리마인더) |
| 기억 보기 | Muse에게 무엇을 기억하는지 묻거나 MEMORY.md 같은 파일을 직접 봄. 주제·사람·대화 단위로 잊게 하기, 전체 초기화 | 확인됨 · Meta 도움말(개인정보) |
| 체크인 빈도 | Muse가 얼마나 자주 확인을 구할지, 권한이 얼마나 오래 갈지를 사용자가 정함 | 확인됨 · Meta 발표(2026-11-23) |
| WhatsApp 흐름 | WhatsApp DM으로 같은 Muse와 대화("사람에게 메시지하듯"). WhatsApp 도움말에 "WhatsApp으로 Muse 만들고 관리하기", "WhatsApp 계정 연결·해제" 문서가 있음(본문은 사이트가 읽기를 막아 못 읽음). 한국 출시 공식 글은 iOS·Android·웹만 적고 WhatsApp은 말하지 않음 | 확인됨(존재: Meta 발표, WhatsApp FAQ 제목) / 미확인(구체 단계, 한국 WhatsApp 지원) |
| 기타 화면 | Side Chats(곁가지 대화), Ideas 탭, 사이드바·메인 탭 사용자 지정, Spaces 고정 | 확인됨 · Meta 도움말(개인정보), 앱스토어 |
| 리뷰어 평가 | "몇 분이면 설정"(Irish Times), "처음부터 편하게 해준다"(Android Authority). 반대로 "설정이 복잡해 '쓰기 쉽다'는 주장과 안 맞는다"(LA Times 칼럼) | 확인됨(각 매체 의견) |

---

## C10. 사고·논란·규제

| 날짜 | 사건 | 내용 · 대응 | 확실도 · 출처 |
| --- | --- | --- | --- |
| 2026-07 (출시 전) | Instagram "Muse Image" 철회 | 공개 Instagram 사진을 AI로 고칠 수 있게 한 이미지 기능을 동의 논란으로 사흘 만에 내림. **에이전트 Muse와는 다른 기능**이지만 같은 Muse 브랜드라 신뢰에 영향. 시민단체 약 40곳이 8월에 개인정보 보호 서한 | 확인됨 · Al Jazeera·MacRumors 등(2026-07), Public Citizen(2026-08-04) |
| 2026-09-08 | 신뢰 문제 제기 | TechCrunch가 FTC 합의(2011)·50억 달러 벌금(2019)·비밀번호 평문 저장(2019)·케임브리지 애널리티카와 2026-08의 29개 주 180억 달러 합의를 들어 "소비자가 믿을까" 질문. 보안 주장은 전문가 검증이 필요하다고 씀 | 확인됨 · TechCrunch |
| 2026-09 | @Muse 계정 | 영국 밴드 Muse가 쓰던 Instagram·X의 @Muse 핸들을 Meta 에이전트가 쓰게 됨(밴드는 @museband로 이동). 경영진 게시물이 밴드를 잘못 태그 | 확인됨 · Engadget(09-09), TechRadar |
| 2026-09-20 | **Amazon 차단** | Amazon이 Muse의 쇼핑 접근을 막음. 이유: 구매할 때 AI라고 밝히지 않음(HTTP 요청에 표시 필요), 고객 계정 페이지·구매 내역을 돌아다님. Meta는 보호 장치를 넓히는 중이라고만 함 | 확인됨 · SiliconANGLE(09-21), GeekWire, TechRepublic |
| 2026-09-21~22 | **Mac 받아쓰기 제로데이** | 보안 연구자 Patrick Wardle이 공개: 권한 없는 로컬 프로세스가 숨은 설정을 바꿔 받아쓰기 트래픽을 공격자 서버로 돌릴 수 있음(음성·프롬프트 탈취, 주입, 인증 정보 탈취). 하루 안에 긴급 수정 | 확인됨 · Unite.AI, CybersecurityNews 등 |
| 2026-10-02 | 비판 칼럼 | LA Times(Hiltzik): 초기 사용자가 구매자에게 집 주소가 노출됐다거나 사적 메시지를 읽었다고 보고했고 Meta는 사용자 설정 탓이라고 함, "무료" 표현이 오해 소지 | 추정(사용자 보고는 칼럼 한 곳) · LA Times |
| 2026-11-02 | **출시 전 인증 결함 공개** | 로컬 프록시가 붙인 헤더를 믿는 인증 검사가 이전 작업 뒤 외부 요청에도 통함 → 직원 테스트용 VM의 대화·토큰 노출. 출시 약 4개월 전에 발견, 버그바운티 사상 최고 $30만. 영향 범위는 밝히지 않음. 바운티 최대 $30만, 단일 사용자 프롬프트 주입 성공은 최대 $13만 | 확인됨 · eWeek(11-05), Unite.AI |
| 2026-11-24 | **미국 다주 조사** | 몬태나 주 법무장관 Knudsen이 다주 조사를 이끌며 민사조사요구(CID). Muse의 데이터 사용, 미성년자 정보, 연령 확인, 비사용자 프로필 구축 여부를 묻고 30일 안 답변 요구 | 확인됨 · NBC Montana(11-24) |
| 2026-12-04 | 아일랜드 DPC | 여러 회사가 "에이전트가 읽은 사적 메시지로 AI 학습하지 않겠다"고 약속했다고 발표, 그런 학습은 GDPR 위반이라고 봄(회사 이름은 안 밝힘). Meta EU 발표는 메일·Instagram DM이 든 대화는 학습에 쓰지 않는다고 명시 | 확인됨(DPC 입장: PPC Land 인용) / 확인됨(Meta 문구: Meta EU 발표) |
| 2026-12-07 | EU 출시 | 미국보다 석 달 늦게 EU 27개국 출시. EU 글은 학습 거부를 "할 수 있게 될 것"이라는 미래형으로 씀(영국 글은 현재형). EU 집행위가 Meta와 준수 문제를 협의 중이라는 보도 | 확인됨(출시: Meta EU 발표) / 추정(집행위 협의: Anadolu 제목만 확인, 본문 못 읽음) |
| 배경 | EU 집행위가 2026-06-09에 경쟁 AI 비서의 WhatsApp Business API 접근 복원을 명령(사건 AT.41034). Meta는 2025-07 범용 AI 행동강령 서명 거부, 집행위 과징금 권한은 2026-08-02부터 | 추정 · PPC Land 한 곳 |
| 데이터 정책 쟁점 | **학습 사용은 처음 쓸 때 켜져 있음**(설정 → 데이터 제어에서 끄면 과거 대화에도 적용). 켜 두면 이름·메일·전화·SSN 등 식별자 제거 뒤 계정과 분리. 광고 시스템과는 공유 안 함. 보존 기간은 공개 안 함. 삭제해도 이미 배운 것은 남을 수 있음 | 확인됨 · Meta 도움말(개인정보) |
| 비사용자 | "Muse를 쓰지 않는 사람을 위한 정보" 도움말을 따로 둠(전화 상대·메일 수신자 정보 처리). 전화 녹취의 상대방 정보는 Meta 계정과 연결 안 함 | 확인됨 · Meta 도움말 목록, 전화 도움말 |
| 한국 | 한국 출시 관련 규제·논란 기사는 못 찾음. 국내 기사들은 보안 설계만 소개 | 미확인 |

**대응 방식 요약(추정):** Meta는 사건마다 "기능 축소"보다 "격리·감시를 더 강하게"(기밀 VM, Sentinel, 바운티)로 답했다. 플랫폼 차단(Amazon)에는 공식 반박 없이 커넥터 파트너를 늘리는 쪽(Walmart, Best Buy 등)으로 대응했다.

---

## C11. 플랫폼·지역·언어

### C11-1. 출시 국가 (2026-12-13 기준)

| 날짜 | 국가 | 비고 | 확실도 · 출처 |
| --- | --- | --- | --- |
| 2026-09-08 | 미국 | 웹·iOS·Android·WhatsApp, 18세 이상 | 확인됨 · Meta 발표 |
| 2026-09-18 | 캐나다 | Meta X 계정 발표 | 확인됨 · iPhone in Canada, PYMNTS("미국·캐나다") |
| 2026-10-23 | 일본 | 북미 밖 첫 시장. 메르카리·머니포워드·티켓피아 연동 | 확인됨 · Meta 일본 뉴스룸 |
| 2026-10-27 | 싱가포르 | | 확인됨 · Meta EU 발표의 관련 글, ToolColumn |
| 2026-11-17 | 호주 | 현지 파트너 9곳 | 확인됨 · Meta 뉴스룸 관련 글, Mediaweek |
| 2026-11-24 | 영국 | 현지 파트너 15곳(M&S, Currys, Ocado, Trainline 등), 영국 억양 음성 | 확인됨 · Meta 영국 발표, PPC Land |
| 2026-12-07 | EU 27개국 | 현지 파트너 이름 없음 | 확인됨 · Meta EU 발표 |
| 2026-12-10 | **한국**, 홍콩, 대만, 뉴질랜드 | 한국 파트너 9~10곳, 홍콩 광둥어 지원 | 확인됨(한국: Meta 한국 뉴스룸) / 추정(홍콩·대만·뉴질랜드: TokenPost 등) |
| 2026-12-10 | UAE, 사우디, 카타르, 쿠웨이트, 오만, 바레인 | 아랍어 포함 40개 넘는 언어 | 확인됨 · The National, Communicate Online |
| — | 멕시코, 스위스, 브라질 등 | 일부 글에 등장 | 추정 · AI타임스(멕시코), 비공식 집계 사이트 |

- 저커버그는 10월에 "전 세계 출시를 못 하는 이유는 계산 비용, 시장별 최적화, 커넥터 작업"이라고 설명(확인됨: 실적 발표).
- Meta는 전체 국가 목록을 공개하지 않는다(추정: ToolColumn).

### C11-2. 플랫폼

웹(muse.ai), iOS(iPhone·iPad, watchOS), Android, WhatsApp, Mac 앱, AI 안경(베타), Muse Charm 기기(미국), Apple CarPlay(확인됨: Meta 발표·도움말·앱스토어). Chrome 확장은 한 곳에서만 봄(추정).

### C11-3. 언어

- 앱스토어 등록 언어: **영어 외 45개, 한국어 포함**(확인됨: 앱스토어 2026-12-13).
- 걸프 출시 기사: "아랍어 포함 40개 넘는 언어"(확인됨: The National, Communicate Online).
- 한국어 대화 품질이나 한국어 지원을 명시한 Meta 한국 공식 문구는 못 찾음(미확인). Alexandr Wang이 "안녕하세요, 한국"으로 출시를 알림(확인됨: AI타임스, 한경).

### C11-4. 한국 출시 상세

| 항목 | 내용 | 확실도 · 출처 |
| --- | --- | --- |
| 날짜·채널 | 2026-12-10, iOS·Android 앱과 muse.ai | 확인됨 · Meta 한국 뉴스룸 |
| 국내 파트너 | 11번가, 마이리얼트립, 무신사/29CM, 쏘카, 요기요, 지니뮤직, CJ온스타일, CJ올리브영, G마켓. 글로벌: Agoda, AliExpress, Spotify | 확인됨 · Meta 한국 뉴스룸, 서울경제 |
| 파트너 방식 | 무신사: 약 2만 브랜드 상품 정보를 순차 연동, 검색·탐색은 대화로 하되 **구매는 무신사·29CM에서** | 추정 · 한경(한 곳) |
| 한국 예시 | Instagram에 저장한 맛집·카페로 주말 계획, 밀린 Instagram DM 확인·답장 초안, 크리에이터 협업 제안 우선 알림, 여행 Spaces, 가격 비교, 해외 직구, 모임 배달 음식·플레이리스트 | 확인됨 · Meta 한국 뉴스룸 |
| 예정 | Instagram 채팅창에서 Muse와 직접 대화, 릴스를 Muse에 바로 공유 | 확인됨 · Meta 한국 뉴스룸, 서울경제 |
| 요금 | "기본 무료 + 유료 구독 플랜 마련"(Meta). 서울경제는 "유료 구독은 추후 도입 예정"으로 다르게 씀. 원화 가격 미공개 | 확인됨(무료) / 미확인(원화 가격, 유료 적용 시점) |
| 메타코리아 | 김진아 대표: 개인 초지능의 "첫걸음", 편리함보다 신뢰가 중요 | 확인됨 · 서울경제 |
| 국내 환경 | 네이버·쿠팡이 외부 AI 에이전트 접근을 제한 중 | 추정 · AI타임스(한 곳) |

---

## C12. 가격·수익 모델

### C12-1. 요금제

| 요금제 | 가격 | 주간 사용량 | 그 밖 | 확실도 · 출처 |
| --- | --- | --- | --- | --- |
| Free | $0 | 비공개(주간 한도). 일본 사용자 보고로 약 1억 토큰/주 | 기본 모델 Muse 기본 모델. 전화는 조기 이용 신청자만 하루 5통 | 확인됨(무료+한도: Meta 도움말) / 추정(1억: folk) / 확인됨(전화: Meta 도움말) |
| **Power** | **$20/월** (일본 ¥2,799) | 5억 Muse 토큰/주 | Muse 상위 모델, 전화 하루 10통·시간당 5통·같은 업체 하루 5통 | 확인됨(가격: TechCrunch, Android Authority) / 확인됨(토큰: Android Authority·ToolColumn·folk) / 확인됨(전화: Meta 도움말) / 추정(엔화: folk) |
| **Maximum** | **$100/월** (일본 ¥13,990) | 30억 Muse 토큰/주(Power의 6배를 5배 가격에) | Muse 상위 모델, 전화 하루 20통 | 같음 |
| 추가 토큰 | 금액 선택형(가격표 비공개) | — | 구독 없이도 구매 가능. **만료 없음**, 해지해도 남음. 구독의 주간 한도는 이월 안 됨. 환불 불가(법이 정한 경우 제외) | 확인됨 · Meta 도움말(추가 토큰) |
| 기밀 VM | 유료 구독 필요로 보임 | — | 유료가 끊기면 30일 뒤 데이터 삭제 | 추정 · Meta 도움말 문구에서 추론 |
| (별도) Muse Code | 개발자용 코딩 에이전트. API 종량제 Muse 기본 모델 입력 $1.25/출력 $4.25(백만 토큰당), 기여자 요금 $0.10/$0.20. 월 구독 $5~$200 단계도 있다는 정리 | 확인됨(종량제: Engadget 08-05) / 추정(월 구독 단계: ToolColumn) |
| (별도) Muse Charm | 기기 $299, 통신 12개월 포함. 사용량은 계정 요금제 한도를 같이 씀 | 확인됨(가격) / 추정(한도 공유: ToolColumn) |

- **사용량 미터:** 앱 안에서 남은 사용량을 보여주고, 무료분이 떨어지면 알리며 구독을 권함(확인됨: TechCrunch 09-08). 결제·관리는 앱 설정의 사용량 정보 → Upgrade / Manage subscription(확인됨: Meta 도움말).
- **체감 소모(리뷰):** 무료로 하루 주간 한도의 약 6% 사용(Android Authority). 10초 영상 1개가 무료 주간분의 약 2.5%, 이미지 12장이 약 1%(folk, 추정). → 텍스트는 싸고 영상·이미지·브라우저 작업이 비싸다(추정).
- **결제 경로:** iOS·Android 스토어 결제 또는 웹(Meta). 앱을 지워도 해지 안 됨(추정: folk).
- **광고:** Muse 대화와 VM 데이터는 Meta 광고 시스템과 공유하지 않음(확인됨: Meta 도움말·발표). 앱 안 광고는 못 찾음(미확인). 다만 저커버그는 "Muse를 Meta의 콘텐츠·광고 시스템과 연결해 개인화를 높이는 것"을 잠재 수익 경로로 언급(확인됨: 실적 발표) → 향후 정책과 충돌할 수 있는 지점(추정).
- **거래 수수료:** "대부분 무료로 쓰고, Meta는 도와준 거래에서 기업이 내는 수수료를 받는다"(확인됨: 실적 발표, TechCrunch 09-23). 수수료율은 미공개(미확인). 여행은 소매와 다르게 다룰 수 있다고 함(확인됨: 실적 발표).
- **기업·소상공인:** 소상공인 성장 기능 구독, 직원용 Muse 구독, API 사용료, 메시징까지 반복 매출로 보는 계획(확인됨: 실적 발표). 하드웨어는 이익보다 구독을 키우는 가격으로 책정(확인됨: 실적 발표).
- **외부 전망:** Citi가 2030년까지 Muse 매출 270억 달러 이상 가능, "인터넷의 정문"이라고 분석(추정: PYMNTS가 Reuters 보도를 인용, 2026-10-20).

### C12-2. 단위 경제 (전부 추정)

| 항목 | 추정 | 근거 |
| --- | --- | --- |
| "Muse 토큰"은 API 토큰과 다른 단위일 가능성 | Power의 주간 5억 토큰(월 약 21.7억)을 API 입력 가격($1.25/백만)으로 치면 월 약 $2,700. 월 $20과 차이가 너무 커서, Muse 토큰은 내부 환산 단위이거나 캐시를 크게 할인한 값으로 보인다. Meta 도움말도 "달러 표기는 단순 참고, 작업마다 토큰 사용이 다르다"고 함 | 추정 · Engadget(API 가격), Meta 도움말(추가 토큰) |
| 원가 구조 | 사용자마다 클라우드 VM + 브라우저 + 감시 에이전트 → 대화형 챗봇보다 사용자당 원가가 큼. 저커버그: "가까운 시기엔 계산 비용이 매우 크고, 1년 안에 효율 10배 이상 개선 목표", "효율이 성장의 제한 요인". 사용자당 원가 수치는 공개 안 함(Susan Li) | 확인됨(발언) / 추정(구조 해석) |
| 매출 규모(시나리오) | 활성 사용자 1,500만 명 중 유료 2~5%, 유료 1인 평균 월 $25~35로 가정하면 월 약 $0.75억~2.6억(연 약 $9억~31억). 거래 수수료·광고 개인화 효과는 제외 | 추정 · 가정값, 조사자 계산 |
| 핵심 지렛대 | (1) 무료 사용자를 커머스 수수료로 수익화(쇼핑이 주간 활성 사용자의 25% 이상), (2) 상위 모델(상위 모델)을 유료 전용으로 둬 업셀, (3) 토큰 추가 구매로 한도 직전의 사용자 수익화, (4) Family of Apps 매출 상승 효과(저커버그: 기존 Muse 사용자 1인당 Family of Apps 매출이 연 수백 달러 수준이라는 맥락) | 확인됨(사실) / 추정(지렛대 해석) |

---

## C13. 성장·마케팅·유통

| 항목 | 내용 | 확실도 · 출처 |
| --- | --- | --- |
| 출시 방식 | 대기자 명단 없이 미국에 바로 공개 → 약 2주 간격으로 국가 확대. 국가마다 현지 커넥터 파트너(일본 메르카리, 영국 M&S, UAE Careem, 한국 무신사 등)를 함께 발표하고 현지 임원이 발표 | 확인됨 · 각국 Meta 발표 |
| 자사 앱 광고 | 2026-09-16부터 광고 지출을 늘림(다운로드 전일 대비 73% 증가). 09-14~27에 Facebook·WhatsApp **자사 광고 노출의 최대 50%**를 Muse에 씀. 09-21~27 주간 미국 광고 노출 상위 15개 브랜드 | 확인됨 · 9to5Mac(Sensor Tower 인용, 09-30) |
| 분석가 시각 | "1위는 품질보다 유통 덕분": Facebook·Instagram·Messenger·WhatsApp 일일 이용자 36억 명(DAP)에 노출. WhatsApp이 Meta AI의 주 채널 | 추정(해석) · 24/7 Wall St.(Yahoo Finance, 09-28) |
| 계정 연동 유통 | Facebook·Instagram·Threads는 같은 계정 센터면 자동 연결 → 가입 직후부터 저장한 릴스·DM을 쓸 수 있음. 한국에서는 "인스타그램 품은 AI 비서"가 기사 제목이 됨 | 확인됨 · Meta 도움말(커넥터), 서울경제 |
| 크리에이터·소상공인 | Instagram 크리에이터 블로그에 Muse 소개 글. 소상공인 기능을 Facebook 페이지·광고 계정과 묶음(소상공인 5억 곳 이상이 Meta 앱 사용) | 확인됨 · creators.instagram.com, 실적 발표 |
| 하드웨어 | Ray-Ban 등 AI 안경 베타(안경에서 Muse 선택), Muse Charm($299, Muse 앱과 Meta Lab 매장 판매, Verizon), Apple Watch·CarPlay | 확인됨 · Meta 도움말·발표·앱스토어 |
| 개발자 생태계 | 커넥터 개발자 플랫폼(일주일에 신청 1,500건 넘음), Personal Agent Protocol | 확인됨 · TechCrunch(09-23), 실적 발표 |
| 판촉 | 가입 48시간 안 코드 입력 시 10억 보너스 토큰, 안경 베타 참가자 추가 사용량 | 추정(토큰 코드: iPhone in Canada) / 확인됨(안경: Meta 도움말) |
| 순위 | 미국 iOS 2위(09-10, 첫 이틀 다운로드 8.3만) → 약 10~12일 만에 1위, 이후 거의 매일 1위(저커버그) → EU 출시 3일 만에 27개국 무료 1위 | 확인됨 · TechCrunch(09-10), PYMNTS, 실적 발표, 9to5Mac(12-10) |
| 브랜드 | @Muse SNS 핸들 확보(밴드 논란 동반). 한국 마스코트 "졸리" | 확인됨(핸들) / 추정(졸리) |

---

## C15. 리뷰·평판·지표

### C15-1. 지표

| 지표 | 값 | 기준일 | 확실도 · 출처 |
| --- | --- | --- | --- |
| 미국 앱스토어 평점 | **4.8 / 5, 약 99.5만 건**, 생산성 무료 1위 | 2026-12-13 조회 | 확인됨 · 앱스토어(id6760173601) |
| 다운로드 | 5일 73만(Sensor Tower) / 12일 iOS 180만(Apptopia) / 340만+(09-25경) / 500만(09-30) / **35일 만에 1,000만(미·캐나다)** | 2026-09~10 | 확인됨(Sensor Tower 수치: 9to5Mac·PYMNTS) / 추정(Apptopia: 24/7 Wall St. 한 곳) |
| 에이전트 생성 수 | 약 6주 만에 1,000만 명 이상(미·캐나다) | 2026-10-21 | 확인됨 · Meta 실적 발표(저커버그) |
| 일일 사용 비율 | 에이전트를 만든 사람의 약 25%가 하루에 씀(Threads·다른 AI 앱 초기의 2배 이상) | 2026-10-21 | 확인됨 · 실적 발표 |
| 활성 사용자 | 미국 약 200만 명 활성(ChatGPT 5,500만과 비교) | 2026-10-19 | 추정 · Sensor Tower(PYMNTS 인용 한 곳) |
| 14일 유지율 | 미국 23%(Claude 출시 때 17%) | 2026-10-19 | 추정 · Sensor Tower(PYMNTS 한 곳) |
| 쇼핑 사용 | 주간 활성 사용자의 25% 이상 | 2026-10-21 | 확인됨 · 실적 발표(Susan Li) |
| 독자 설문 | Android Authority 독자 170명: "쓰고 좋아함" 27%, "쓰지만 별로" 5%, "안 쓰지만 관심" 28%, "안 쓸 것" 41% | 2026-10-06 | 확인됨(설문 자체) · Android Authority |
| MAU | 공식 MAU는 공개 안 함 | — | 미확인 |

### C15-2. 언론 평가

| 매체 | 날짜 | 판정 | 확실도 |
| --- | --- | --- | --- |
| Android Authority(1주 사용기) | 2026-10-06 | 긍정적, 단서 있음: "생각보다 꽤 좋다", 일반 사용자용으로 전환점. 처음 eBay 결과는 엉성했고 지시를 다듬자 쓸 만해짐. AI 구매는 여전히 불안 | 확인됨 |
| Irish Times | 2026-12-07 | 조심스러움: 뉴스 알림·구독·주문 추적·난방유 가격 감시·릴스 정리는 유용, 배송 중인 택배를 계속 "멈췄다"고 잘못 알림. "신뢰는 쌓는 것, 아직 멀었다" | 확인됨 |
| LA Times(Hiltzik 칼럼) | 2026-10-02 | 비판적: 권한 범위, Meta의 전력, 감독 없는 백그라운드 실행, 복잡한 설정, "무료" 표현 | 확인됨 |
| TechCrunch | 2026-09-08 | 의문 제기: "소비자가 믿을까" | 확인됨 |
| MarkTechPost(비교) | 2026-11-22 | "심부름·쇼핑·일정의 가장 좋은 무료 출발점", 격리 설계가 관리형 에이전트 중 가장 자세히 공개됨. 약점은 데이터가 Meta 클라우드에 있다는 점 | 추정(한 곳) |
| Digital Journal(전문가) | 2026-12-10 | 우려: 넓은 계정 접근, 제3자 정보 처리, 과잉 수집, **승인 피로**로 사용자가 허용을 넓힐 위험, 프롬프트 주입 | 확인됨 |

### C15-3. 대표 불만 (자주 나온 것 순, 추정)

1. **신뢰·개인정보:** Meta에 메일·결제·DM을 맡기는 것 자체에 대한 거부감(TechCrunch, LA Times, Irish Times, 앱스토어 리뷰, Android Authority 설문 41% "안 쓸 것").
2. **정확도:** 잘못된 알림·검색 결과(Irish Times 택배, Android Authority eBay).
3. **플랫폼 차단:** Amazon에서 쇼핑 불가(09-20~).
4. **연동 부작용:** Facebook 페이지 연결 때 계정 인증 문제로 페이지가 잠겼다는 리뷰(앱스토어, 한 건).
5. **음성 동작 제어:** 말할 때까지 조용히 듣는 모드 요청(앱스토어, 한 건).
6. **무료 한도 불투명:** 무료 주간 한도 크기를 공개하지 않음(folk, LA Times).

---

## 1차 문서(02-benchmark.md)와 다른 점

| 1차 문서 내용 | 이번 조사 | 확실도 |
| --- | --- | --- |
| 2장 플랫폼 "미국, 18세 이상" | 미국 → 캐나다·일본·싱가포르·호주·영국·EU·**한국(2026-12-10)**·홍콩·대만·뉴질랜드·걸프 6개국. 18세 이상은 그대로 | 확인됨 |
| 6장 "Muse의 미국 밖 출시 여부" 미확인 | 해결: 20개 넘는 시장, 한국 포함 | 확인됨 |
| 9-4 승인 범위 "1회 / 세션 / 작업 / 기간 / 영구" | Meta 도움말의 선택지는 "한 번 / 이 작업 동안 / 이 사이트에서 / 항상(이 커넥터) / 거부". "세션"·"기간" 항목은 도움말에 없음(보안 글 기준과 다를 수 있음). 별도로 "권한이 얼마나 오래 갈지"를 설정한다는 Meta 발표 문구는 있음 | 확인됨(도움말) / 추정(차이 원인) |
| 2장 요금 "무료 + 월 구독 2단계" | 맞음. 이름은 **Power $20 / Maximum $100**, 주간 토큰 한도, **추가 토큰 구매(만료 없음)**, 유료는 Muse 상위 모델 사용, 전화 한도 차등이 더해짐 | 확인됨 |
| 9-1 모델 "자사 모델(Muse 기본 모델)" | 무료는 Muse 기본 모델, 유료는 **Muse 상위 모델**(2026-10-12 공개) | 확인됨 |
| 9-6 "요금제별 한도" 미확인 | Power 주 5억, Maximum 주 30억 Muse 토큰(공식 도움말에서 숫자는 직접 확인 못 함, 언론·정리 사이트 3곳 일치). 무료 한도는 비공개 | 확인됨(언론 2곳 이상) |
| 9-3 "MCP: 사용자가 원격 MCP 주소를 주면 skill로 저장"(추정) | Meta 도움말은 MCP를 언급하지 않음. 사용자 정의 커넥터는 "API 정보를 받아 Secure Credentials Store에 저장", Meta는 검토하지 않음. 스킬은 Meta가 만든 내장 능력으로 설명 | 확인됨(도움말에 MCP 없음) / MCP 지원은 여전히 미확인 |
| 3장 #10 Muse "브라우저 작업, 결제 연동" | 여기에 **미국 업체 대상 전화 대행**(승인·AI 고지·녹취·한도)이 더해짐. 피클의 통화 기능과 직접 겹침 | 확인됨 |
| 3장 #9 연동 "메일, 메신저 등" | 쇼핑(Walmart·Best Buy 등), 업무(Notion·GitHub·Box·Granola), Instacart, 각국 현지 파트너, **FB·IG·Threads 자동 연결**, Apple Health·Android SMS | 확인됨 |
| 3장 #8 기억 "보기" | MEMORY.md 같은 파일을 직접 볼 수 있음. 삭제해도 이미 배운 것은 남을 수 있다고 명시 | 확인됨 |
| 6장 "데일리 브리핑 유무" 미확인 | 공식 기능명은 여전히 없음. 리뷰어들은 반복 작업으로 뉴스 피드·스캔을 만들어 씀 | 추정 |
| 1장 출처 "muse.ai 보안 블로그" | muse.ai는 Meta 소유가 맞음(공식 발표가 웹 주소로 명시, 기술 글 security.muse.ai). 기술 글은 research.meta.ai 블로그에도 있음 | 확인됨 |
| TechCrunch "시작할 때 카드 필요"(출시 때) | 지금 도움말은 카드 요건 언급 없이 "무료, 한도 있음" | 추정(정책 변경) |

## 확인하지 못한 것

- 한국 원화 요금과 한국에서 유료 구독이 바로 되는지(Meta 한국 글과 서울경제가 다름), 한국에서 WhatsApp 채널 지원 여부, 한국어 대화 품질.
- 무료 주간 한도의 공식 크기, 추가 토큰 가격표, 거래 수수료율.
- 공식 MAU, 유료 전환율, 한국 다운로드·순위.
- WhatsApp에서 Muse를 만들고 쓰는 구체 단계(WhatsApp 도움말 본문을 사이트가 막아 못 읽음).
- Meta 도움말 일부 본문(구독 안내, 브라우저, 아티팩트, 개인화)은 화면을 스크립트로 그려 읽지 못함.
- EU 집행위 협의 보도의 본문(Anadolu, 접속 실패).

---

## 출처 목록

**Meta 공식**
- Meta, "Introducing Muse: The World's First Personal AI Agent Built for Everyone", 2026-09-08(수정 11-10). https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/
- Meta, "The Biggest News From Connect 2026", 2026-09-24. https://about.fb.com/news/2026/09/the-biggest-news-from-connect-2026/
- Meta 일본, Muse 일본 출시, 2026-10-23. https://about.fb.com/ja/news/2026/10/muse-personal-ai-agent-launches-in-japan/
- Meta, "Muse Is Rolling Out to More People Around the World…", 2026-11-23(수정 12-07). https://about.fb.com/news/2026/11/muse-is-rolling-out-to-more-people-around-the-world-muse-does-the-work-you-stay-in-control/
- Meta, "Introducing Muse in the UK", 2026-11-24. https://about.fb.com/news/2026/11/introducing-muse-in-the-uk-a-personal-ai-agent-you-control/
- Meta, "Meet Muse Charm…", 2026-12-03. https://about.fb.com/news/2026/12/meet-muse-charm-the-on-the-go-device-made-just-for-your-muse/
- Meta, "Meet Muse: Your Personal AI Agent, Now in the EU", 2026-12-07. https://about.fb.com/news/2026/12/meet-muse-your-personal-ai-agent-now-in-the-eu/
- Meta 한국, "Meta의 개인 AI 에이전트 'Muse' 한국 출시", 2026-12-10. https://about.fb.com/ko/news/2026/12/meta-muse-launch-in-korea/
- Meta Q3 2026 실적 발표 녹취, 2026-10-21. https://s21.q4cdn.com/399680738/files/content_files/META-Q3-2026-Earnings-Call-Transcript.pdf
- Meta 도움말: 시작하기 https://www.meta.com/help/superintelligence/1331373868832401/ · 리마인더·예약 작업 https://www.meta.com/en-gb/help/superintelligence/1484325780075655/ · 승인 https://www.meta.com/help/1385290430137537/ · 커넥터 https://www.meta.com/help/1687253048996149/ · 결제 https://www.meta.com/help/1436362127544482/ · 개인정보·보안 https://www.meta.com/help/1047255454427887/ · 전화 https://www.meta.com/help/superintelligence/1355022073359111/ · 이메일 주소 https://www.meta.com/help/superintelligence/1149305437517250/ · 기밀 VM https://www.meta.com/help/superintelligence/947796291517569/ · 스킬 https://www.meta.com/help/superintelligence/2797651547267109/ · 추가 토큰 https://www.meta.com/help/subscriptions/28153473374286914/ · 안경 베타 https://www.meta.com/help/ai-glasses/1391796469223757/ · 도움말 목록 https://www.meta.com/help/superintelligence/2188553592054114/ (조회 2026-12-13, 문서별 게시일 표시 없음)
- 앱스토어 "Muse from Meta", 조회 2026-12-13. https://apps.apple.com/app/6760173601

**언론·분석**
- TechCrunch, "Meta debuts its Muse AI agent. Will consumers trust it?", 2026-09-08. https://techcrunch.com/2026/09/08/meta-debuts-its-muse-ai-agent-will-consumers-trust-it/
- TechCrunch, "Meta's AI agent Muse is now the No. 2 app in the US", 2026-09-10. https://techcrunch.com/2026/09/10/metas-ai-agent-muse-is-now-the-no-2-app-in-the-us/
- TechCrunch, "Everything new coming to Meta's AI agent Muse", 2026-09-23. https://techcrunch.com/2026/09/23/everything-new-coming-to-metas-ai-agent-muse/
- Engadget, Muse 밴드 핸들, 2026-09-09. https://www.engadget.com/2254419/muse-the-band-lost-its-social-media-handles-to-muse-metas-new-ai-agent
- Engadget, Muse Code, 2026-08-05. https://www.engadget.com/2231285/meta-introduces-muse-code-its-take-on-a-coding-agent
- iPhone in Canada, 캐나다 출시, 2026-09-18. https://www.iphoneincanada.ca/2026/09/18/metas-muse-ai-agent-is-now-available-in-canada/
- SiliconANGLE, Amazon 차단, 2026-09-21. https://siliconangle.com/2026/09/21/amazon-blocks-metas-muse-agent-from-shopping-on-users-behalf/
- Unite.AI, Mac 제로데이, 2026-09-22. https://www.unite.ai/meta-hot-fixes-muse-zero-day-that-let-attackers-hijack-the-ai-agent/
- 24/7 Wall St.(Yahoo Finance), 유통 분석, 2026-09-28. https://finance.yahoo.com/technology/ai/articles/1-reason-why-meta-muse-151831317.html
- 9to5Mac, 500만 다운로드·광고, 2026-09-30. https://9to5mac.com/2026/09/30/report-metas-muse-crosses-5-million-downloads-amid-massive-advertising-push/
- LA Times(Hiltzik, Yahoo Tech 재게재), 2026-10-02. https://tech.yahoo.com/ai/meta-ai/articles/hiltzik-sure-metas-muse-bot-100000843.html
- Android Authority, 1주 사용기, 2026-10-06. https://www.androidauthority.com/meta-muse-one-week-later-hands-on-3718233/
- RTTNews, Muse 상위 모델 공개 기사, 2026-10-12 (주소 생략: 모델 이름 포함)
- PYMNTS, 1,000만 다운로드, 2026-10-20. https://www.pymnts.com/news/artificial-intelligence/2026/metas-muse-reaches-10-million-downloads-faster-than-chatgpt/
- eWeek, $30만 버그바운티, 2026-11-05. https://www.eweek.com/news/meta-muse-300000-bug-bounty-security-flaw/
- MarkTechPost, 개인 에이전트 비교, 2026-11-22. https://www.marktechpost.com/2026/11/22/best-personal-ai-agents-2026/
- NBC Montana, 다주 조사, 2026-11-24. https://nbcmontana.com/news/local/knudsen-leads-multi-state-probe-into-metas-muse-ai-over-data-privacy-concerns
- PPC Land, EU 출시 분석, 2026-12-07~08. https://ppc.land/metas-muse-reaches-the-eu-with-no-named-partners-after-15-in-the-uk/
- Irish Times, EU 출시 사용기, 2026-12-07. https://irishtimes.com/technology/consumer-tech/2026/12/07/would-you-let-metas-new-ai-agent-book-your-summer-holiday
- 9to5Mac, EU 27개국 1위, 2026-12-10. https://9to5mac.com/2026/12/10/metas-muse-is-now-the-top-free-app-store-app-in-all-27-eu-countries/
- Digital Journal, 개인정보 우려, 2026-12-10. https://www.digitaljournal.com/article/metas-ai-agent-muse-raises-new-privacy-fears-as-experts-warn-of-changing-cybercrime-threats/
- The National, UAE 출시, 2026-12-10. https://www.thenationalnews.com/future/technology/2026/12/10/meta-launches-muse-personal-ai-agent-in-the-uae/
- Communicate Online, 걸프 6개국, 2026-12-11. https://communicateonline.me/news/meta-expands-muse-ai-agent-to-six-gulf-countries-adds-arabic-support/
- TokenPost, 홍콩·대만·한국·뉴질랜드, 2026-12-10. https://www.tokenpost.com/news/technology/72045
- AI타임스, 한국 출시, 2026-12-10. https://www.aitimes.com/news/articleView.html?idxno=218278
- 한경매거진, 한국 출시, 2026-12-10. https://magazine.hankyung.com/business/article/202612102486b
- 디지털투데이, 한국 출시, 2026-12-10. https://www.digitaltoday.co.kr/news/articleView.html?idxno=721833
- 서울경제, 한국 출시, 2026-12-10. https://m.sedaily.com/article/20124984
- 디자인 나침반, 한국 출시, 2026-12-11. https://designcompass.org/2026/12/11/meta-muse-korea-launch/
- Wikipedia, Meta Superintelligence Labs, 조회 2026-12-13. https://en.wikipedia.org/wiki/Meta_Superintelligence_Labs
- Neowin, Manus 인수, 2025-12-30. https://www.neowin.net/amp/meta-acquires-manus-ai-plans-to-integrate-agents-while-keeping-service-independent/
- Public Citizen, 시민단체 서한, 2026-08-04. https://www.citizen.org/news/nearly-40-organizations-call-on-meta-to-protect-user-privacy/
- MacRumors, Instagram Muse Image 철회, 2026-07-13. https://macrumors.com/2026/07/13/meta-pulls-ai-image-feature-from-instagram

**약한 출처(추정 근거로만 씀)**
- ToolColumn, 요금제별 한도, 2026-10-13(갱신 12-05). https://www.toolcolumn.com/learn/meta-muse-usage-limits-by-plan
- folk(경쟁 제품 블로그), 무료 한도·엔화 가격, 2026-11-14(갱신 12-05). https://www.folk.com/blog/is-meta-muse-free
- getaiperks, muse.ai 도메인 이력, 날짜 미상. https://www.getaiperks.com/en/ai/meta-muse-vs-muse-ai-skiv
- Anadolu Agency, EU 집행위 협의(제목만 확인), 2026-12. https://www.aa.com.tr/en/science-technology/eu-in-talks-with-meta-over-compliance-implications-of-muse-ai-launch/4142840

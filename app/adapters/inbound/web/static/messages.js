// 에러 코드별 화면 문구 (정책서 8장 "화면 문구", POL-23). 문구는 이 파일 한 곳에만 둔다.
// 서버의 message 대신 코드로 문구를 고른다. 서버 문구가 바뀌어도 화면은 정책서를 따른다.

export const ERROR_MESSAGES = Object.freeze({
  UNAUTHORIZED: "사용자 ID를 확인해 주세요. 영문, 숫자, -, _ 로 64자까지 쓸 수 있어요.",
  INVALID_REQUEST: "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요.",
  CONVERSATION_NOT_FOUND: "대화를 찾을 수 없어요. 목록을 새로 고쳤어요.",
  TODO_NOT_FOUND: "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요.",
  DAILY_LIMIT_EXCEEDED: "오늘 보낼 수 있는 메시지 100개를 다 썼어요. 한국 시간 자정에 다시 쓸 수 있어요.",
  SEND_IN_PROGRESS: "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요.",
  LLM_UNAVAILABLE: "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요.",
  INTERNAL_ERROR: "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.",
  APPROVAL_NOT_FOUND: "승인 요청을 찾을 수 없어요. 목록을 새로 고쳤어요.",
  APPROVAL_ALREADY_DECIDED: "이미 처리했거나 시간이 지난 승인 요청이에요. 목록을 새로 고쳤어요.",
  CALL_NOT_FOUND: "통화 기록을 찾을 수 없어요.",
  CALL_ALREADY_ENDED: "이미 끝난 통화예요.",
  CALL_CONTROL_FAILED: "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요.",
});

// 알 수 없는 코드와 네트워크 오류는 INTERNAL_ERROR 문구로 보여준다 (KAN-10 spec 3.3).
export function messageFor(code) {
  return Object.hasOwn(ERROR_MESSAGES, code) ? ERROR_MESSAGES[code] : ERROR_MESSAGES.INTERNAL_ERROR;
}

// 보기 탭 이름 (KAN-48 spec 3.6, 11장). view-nav.js가 data-view 값으로 찾아 탭 글자로 넣는다.
export const VIEW_LABELS = Object.freeze({ chat: "대화", todos: "할 일", records: "알림과 기록" });

// 아바타 상태 글자 (KAN-48 spec 3.7, 11장). 다섯 개는 POL-49 진행 상태 이름 그대로, idle·checking은 SQ-8.
export const AVATAR_LABELS = Object.freeze({
  idle: "준비됐어요",
  thinking: "생각하는 중",
  reading: "할 일 보는 중",
  writing: "할 일 바꾸는 중",
  approval: "승인 요청 만드는 중",
  answering: "답 쓰는 중",
  checking: "답을 확인하는 중",
});

// 연습 모드 표시 (KAN-48 spec 8장, 11장). 모델 이름은 화면 어디에도 쓰지 않는다 (POL-20).
export const PRACTICE_LABEL = "연습 모드";
export const PRACTICE_TITLE = "실제 모델이 아닌 정해진 답으로 돌아요";

// 해볼 만한 일 (KAN-48 spec 6장, 11장). 칩 글자는 서버 title 그대로다.
export const IDEAS_GREETING = "무엇을 도와드릴까요?";
export const IDEAS_GROUP_LABEL = "해볼 만한 일";

// 리마인더 표시 (KAN-48 spec 7.2, 7.3, 11장). row는 할 일 줄, recent는 최근 알림의 상태 글자.
export const REMINDER_STATE_LABELS = Object.freeze({
  row: Object.freeze({ SCHEDULED: "알림", SENT: "알림 보냄", MISSED: "알림 놓침" }),
  recent: Object.freeze({ SENT: "보냄", LATE: "늦은 알림", MISSED: "놓침" }),
});
export const REMINDER_TEXTS = Object.freeze({
  clear: "끄기",
  clearLabel: (title) => `${title} 알림 끄기`,
  upcoming: "다가오는 알림",
  recent: "최근 알림",
  upcomingEmpty: "다가오는 알림이 없어요",
  recentEmpty: "지난 하루 동안 보낸 알림이 없어요",
  newLabel: "새 알림",
  newCount: (n) => `새 알림 ${n}개`,
});

// 알림 받기 칸 (KAN-54 spec 8.1~8.3, 8.7). 8.2 상태 글자는 #push-state[data-state] 값마다 하나.
// 아침 브리핑 글자는 8.6. tests/api/test_web_static.py가 spec 문장과 대조한다.
export const NOTIFY_TEXTS = Object.freeze({
  title: "알림 받기",
  pushTitle: "앱 밖 알림",
  turnOn: "켜기",
  turnOff: "끄기",
  pushStates: Object.freeze({
    loading: "",
    unavailable: "이 서버에서는 앱 밖 알림을 쓸 수 없어요. 알림은 대화 안에서만 와요.",
    unsupported:
      "이 브라우저에서는 앱 밖 알림을 쓸 수 없어요. 아이폰·아이패드는 홈 화면에 추가한 앱에서만 될 수 있어요.",
    on: "켜짐: 이 브라우저로 리마인더와 아침 브리핑을 보내요.",
    off: "꺼짐",
  }),
  pushBlocked: "브라우저에서 이 사이트의 알림이 막혀 있어요. 브라우저 설정에서 허용한 뒤 다시 켜 주세요.",
  pushNotAllowed: "알림 권한을 허용하지 않아 켜지 않았어요. 브라우저 설정에서 허용한 뒤 다시 눌러 주세요.",
  pushFailed: "이 브라우저에서 앱 밖 알림을 켜지 못했어요. 잠시 뒤 다시 시도해 주세요.",
  briefTitle: "아침 브리핑",
  briefEnabled: "아침 브리핑 받기",
  briefTime: "시각",
  save: "저장",
  briefOn: (time) => `매일 ${time}에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요.`,
  briefOff: "꺼져 있어요.",
  briefPushHint: "앱 밖 알림을 켜면 브라우저 알림으로도 받아요.",
});

// 도구의 사람용 이름 (KAN-42 spec 5.4, KAN-36 SQ-3). 서버 app/application/notices.py의 TOOL_LABELS와
// 같은 표다. tests/unit/test_tool_labels.py가 두 표를 대조한다. 표에 없는 이름은 그대로 보인다 (W-6).
export const TOOL_LABELS = Object.freeze({
  add_todo: "할 일 추가",
  list_todos: "할 일 목록 보기",
  update_todo: "할 일 고치기",
  complete_todo: "할 일 완료",
  delete_todo: "할 일 지우기",
  get_briefing: "오늘 브리핑 보기",
  list_upcoming: "다가오는 일 보기",
  request_call: "전화 걸기",
});

export function toolLabel(name) {
  return Object.hasOwn(TOOL_LABELS, name) ? TOOL_LABELS[name] : name;
}

// 활동 기록 결과 말 (KAN-42 spec 3.3). 서버가 계산한 outcome 한 칸을 그대로 옮긴다.
export const OUTCOME_LABELS = Object.freeze({
  APPROVAL_PENDING: "승인 대기",
  APPROVAL_EXPIRED: "승인 만료",
  APPROVAL_ALLOWED: "승인 허용",
  APPROVAL_DENIED: "승인 거부",
  CANCELLED: "취소됨",
  REFUSED: "거절됨",
  TARGET_MISSING: "대상 없음",
  DONE: "실행됨",
  FAILED: "실행 안 됨",
});

// 판단이 승인으로 허용된 실행이면 결과 말 앞에 붙인다 (KAN-42 spec 3.3, 5.4, POL-43).
export const DECISION_PREFIXES = Object.freeze({
  APPROVED: "승인으로 허용",
  GRANTED: "승인 범위로 허용",
});

// 위험 등급 말 (KAN-42 spec 5.4).
export const RISK_LABELS = Object.freeze({
  READ: "읽기",
  WRITE: "쓰기",
  IRREVERSIBLE: "되돌릴 수 없음",
});

// 승인 선택지 (POL-43, KAN-36 spec 5.2). 버튼의 data-choice 값과 글자.
export const APPROVAL_CHOICES = Object.freeze([
  ["ONCE", "한 번 허용"],
  ["CONVERSATION", "이 대화 동안 허용"],
  ["DENY", "거부"],
]);

// 통화 승인 카드 (KAN-56 spec 9.1, 9.8). 용건 이름은 서버 notices.CALL_PURPOSE_NAMES와 같은 표다.
export const CALL_PURPOSES = Object.freeze({
  INQUIRY: "문의",
  RESERVATION: "예약",
  CONFIRMATION: "확인",
});
export const CALL_CARD_TEXTS = Object.freeze({
  practice: "연습 통화",
  fields: Object.freeze([
    ["phone", "상대 번호"],
    ["callee", "상대 이름"],
    ["purpose", "용건"],
    ["share", "말해도 되는 정보"],
    ["caller", "상대에게 말할 내 이름"],
    ["opening", "첫 문장"],
    ["estimate", "예상 시간·비용"],
  ]),
  shareNone: "없음",
  callerNone: "비워 둠 (고객님으로 불러요)",
  estimate: (minutes, won) => `약 ${minutes}분 · ${won.toLocaleString("ko-KR")}원`,
});

// 통화 창 (KAN-56 spec 9.2, 9.4, 9.8). 끝난 까닭은 서버 notices.CALL_END_RESULTS와 같은 표다.
export const CALL_END_REASONS = Object.freeze({
  COMPLETED: "통화를 마쳤어요.",
  CALLEE_DECLINED_AI: "상대가 AI와 통화하지 않기를 원해 끊었어요.",
  TIME_LIMIT: "5분이 되어 끊었어요.",
  HUNG_UP: "사용자가 끊었어요.",
  PLACE_FAILED: "연습 통화를 걸지 못했어요.",
  DIAL_TIMEOUT: "연결되지 않아 끊었어요.",
  POLICY_STOP: "안전 규칙에 맞지 않아 끊었어요.",
  DISABLED: "통화 기능이 꺼져 끊었어요.",
  ADAPTER_ERROR: "통화 연결에 문제가 생겨 끊었어요.",
});
export const CALL_STATUSES = Object.freeze({
  DIALING: "거는 중…",
  IN_PROGRESS: "통화 중 (AI 비서가 말하고 있어요)",
  TAKEN_OVER: "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)",
});
export const CALL_SPEAKERS = Object.freeze({
  AI: "AI 비서",
  CALLEE: "상대",
  SYSTEM: "안내",
});
export const CALL_TEXTS = Object.freeze({
  title: (callee) => `${callee}에게 거는 통화`,
  practice: "연습 통화 · 실제로 전화가 걸리지 않아요",
  ended: (reason) => `끝남 · ${reason}`,
  hangup: "끊기",
  takeover: "내가 받기",
  close: "닫기",
});

// 통화 기록 (KAN-56 spec 9.3). 줄의 상태 문구는 통화 창(CALL_STATUSES, CALL_TEXTS.ended)과 같다.
export const CALL_RECORD_TEXTS = Object.freeze({
  title: "통화 기록",
  help: "연습 통화 기록이에요. 받아쓰기와 요약은 통화가 끝나고 30일 뒤 지워져요. 녹음은 하지 않아요.",
  empty: "아직 건 통화가 없어요.",
  more: "더 보기",
  row: (callee, purpose, status) => `${callee} · ${purpose} · ${status}`,
  dialogTitle: (callee) => `${callee} 통화`,
  deleted: "받아쓰기와 요약은 30일이 지나 지웠어요.",
  close: "닫기",
  closeLabel: "통화 기록 닫기",
});

// 이용 안내 (KAN-42 spec 5.2, POL-40). 정적 문구다.
// 숫자 100(하루 메시지), 90(활동 기록 보관 일수), 24(승인 만료 시간)는 서버 설정 기본값
// (app/config.py daily_message_limit, activity_retention_days, approval_ttl_hours)과 같다.
// 5(앱 밖 알림 브라우저 수)는 app/domain/models.py PUSH_MAX_PER_USER와 같다 (KAN-54 spec 8.8).
// 전화 걸기 줄의 5(하루 통화·한 통 분), 9·8(통화 가능 시각), 30(승인 분·지우기 일)은 app/application/call_rules.py
// 상수와 같다 (KAN-56 spec 9.9).
// 설정 기본값을 바꾸면 이 문구도 바꿔야 한다. tests/unit/test_guide_numbers.py가 대조한다 (SQ-1).
export const GUIDE_SECTIONS = Object.freeze([
  {
    title: "AI가 하는 일",
    items: [
      "대화로 할 일을 추가하고, 조회하고, 고치고, 완료하고, 지워요.",
      "오늘 브리핑과 다가오는 일을 보여 줘요.",
      "할 일에 알림 시각을 정하면 그 시각에 대화로 알려 줘요.",
      "아침 브리핑을 켜면 정한 시각에 오늘 할 일을 대화로 알려 줘요. 할 일 정리는 AI가 아니라 정해진 규칙으로 해요.",
      "전화 걸기(연습): 문의·예약·확인 전화를 부탁하면 승인 카드가 떠요. 한 번 허용해야 걸어요. 하루 5통, 한 통 5분, 오전 9시부터 오후 8시 전까지예요. 승인 요청은 30분 뒤 사라져요. 받아쓰기와 요약은 30일 뒤 지워지고 녹음은 하지 않아요. 지금은 연습 통화라 실제로 전화가 걸리지 않아요.",
    ],
  },
  {
    title: "AI가 하지 않는 일",
    items: [
      "할 일 밖의 계정, 결제, 외부 전송은 하지 않아요.",
      "승인 없이 대화에서 할 일을 지우지 않아요.",
    ],
  },
  {
    title: "저장하는 데이터",
    items: [
      "대화와 메시지, 할 일, 활동 기록을 저장해요.",
      "활동 기록은 90일이 지나면 지워요.",
      "앱 밖 알림을 켜면 그 브라우저의 알림 주소를 저장하고, 끄면 지워요. 브라우저는 5개까지예요.",
    ],
  },
  {
    title: "하루 한도",
    items: [
      "메시지는 하루 100개까지 보낼 수 있어요. 한국 시간 자정에 새로 세요.",
      "활동 기록 보기와 승인 결정은 세지 않아요.",
    ],
  },
  {
    title: "승인이 필요한 일",
    items: [
      "대화에서 할 일을 지우려면 승인이 필요해요.",
      "화면의 승인 영역에서 한 번 허용, 이 대화 동안 허용, 거부 중에서 골라요.",
      "승인 요청은 24시간이 지나면 만료돼요.",
    ],
  },
]);

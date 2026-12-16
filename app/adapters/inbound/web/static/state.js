// 화면 상태, 상수, API 인스턴스, 오류 처리 (KAN-48 spec 2.1). app.js에서 옮김.
import { ApiError, createApi } from "./api.js";
import { showNotice } from "./dom.js";
import { messageFor } from "./messages.js";

export const PAGE_SIZE = 20;
export const MAX_MESSAGE_CHARS = 4000;
export const MAX_TODO_TITLE_CHARS = 200;

export const state = {
  userId: null,
  generation: 0, // ID가 바뀌면 늘린다. 이전 ID로 보낸 요청의 응답은 버린다.
  conversations: [],
  conversationsLoaded: false, // 대화 목록 첫 응답을 받았으면 true (KAN-48 spec 6.1)
  conversationSeq: 0, // 대화 목록 새로 읽기 순번. 늦게 온 이전 응답은 버린다 (spec 10.2 가)
  conversationMoreSeq: 0, // 대화 목록 읽기(새로 읽기·더 보기) 순번. 더 보기 응답만 이것으로 버린다 (R-3)
  nextOffset: null,
  selectedId: null,
  messages: [],
  messagesLoadedFor: null, // 메시지 목록 응답을 받은(또는 새로 만든) 대화 id (spec 6.1)
  ideaSeq: 0, // 해볼 만한 일 요청 순번 (spec 6.2)
  sending: false,
  view: "chat", // 지금 보기: "chat", "todos", "records" (KAN-48 spec 3.6)
  todoStatus: "OPEN", // "OPEN", "UPCOMING"(다가오는 일), "DONE", "" (전체)
  todos: [],
  // "오늘" 요약 (KAN-28 spec 6.1). 브리핑 응답의 개수. 아직 못 받았으면 0.
  summary: { overdue: 0, due_today: 0, rest: 0 },
  // 브리핑 응답의 today(YYYY-MM-DD, 한국 날짜). 줄의 기한 지남 판단에 쓴다 (spec 6.4). 못 받았으면 null.
  today: null,
  summarySeq: 0, // 요약 요청 순번. 늦게 온 이전 응답은 버린다.
  todoSeq: 0, // 목록 요청 순번. 같은 탭이라도 늦게 온 이전 응답은 버린다 (KAN-42 spec 6장, R-14).
  // 고치기·지우기 확인 중인 줄 (KAN-13 spec 6.1). 한 번에 한 줄. { id, mode: "edit" | "confirm" }
  todoEdit: null,
  // 고치기·지우기 요청이 진행 중이면 true. 그동안 할 일 버튼과 탭을 막는다 (KAN-25 R-9).
  todoBusy: false,
  // 새 알림이 할 일 영역 다시 읽기를 불렀는데 고치는 중이라 미뤘으면 true (KAN-48 spec 10.2 다).
  todoStale: false,
  // 결정 전 승인 요청 (KAN-36 spec 5.1). 승인 영역에 보인다.
  approvals: [],
  approvalSeq: 0, // 승인 목록 요청 순번. 늦게 온 이전 응답은 버린다.
  approvalBusy: false, // 결정 요청이 진행 중이면 true. 그동안 승인 버튼을 막는다.
  // 활동 기록 (KAN-42 spec 5.4). "알림과 기록" 보기에 들어갈 때마다 처음부터 읽는다 (KAN-48 W-3).
  activityItems: [],
  activityCursor: null,
  activityLoaded: false, // 첫 쪽을 받았으면 true. 빈 목록 안내는 받은 뒤에만 보인다.
  activityLoading: false,
  activitySeq: 0, // 활동 기록 요청 순번. 보기를 떠나거나 사용자를 바꾸면 늘려 늦은 응답을 버린다 (I-21).
};

export const api = createApi(() => state.userId);

// 보기 사이 연결 (KAN-48 spec 2.3). 보기 파일끼리는 서로 가져오지 않고 여기를 부른다.
// 실제 함수는 app.js가 시작할 때 넣는다.
export const hooks = {
  resetUser: null,
  render: null,
  afterSend: null,
  refreshTodoArea: null,
  refreshTodoAreaWhenFree: null,
  appendNoticeMessage: null,
  viewChanged: null,
  loadIdeas: null,
  loadReminders: null,
  remindersFired: null,
  openCall: null,
  findActiveCall: null,
  callEnded: null,
};

// ---- 에러 처리 ----
// show: 문구를 보일 곳. 대화 오류는 #notice, 할 일 오류는 #todo-notice (KAN-25 R-7).
export function handleError(error, show = showNotice) {
  const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
  if (code === "UNAUTHORIZED") {
    hooks.resetUser(messageFor("UNAUTHORIZED"));
    return;
  }
  show(messageFor(code));
}

// 비동기 작업을 감싼다. 그 사이 ID가 바뀌었으면 결과를 버린다.
export async function guarded(work, show = showNotice) {
  const generation = state.generation;
  try {
    await work(() => generation === state.generation);
  } catch (error) {
    if (generation === state.generation) handleError(error, show);
  }
}

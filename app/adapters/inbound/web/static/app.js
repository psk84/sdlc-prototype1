// AI 비서 웹 화면 진입점 (KAN-10 spec 3장). 상태, 이벤트, 렌더링.
// 사용자·비서 문자열은 모두 textContent로 넣는다 (POL-22).
import { ApiError, createApi } from "./api.js";
import {
  APPROVAL_CHOICES,
  DECISION_PREFIXES,
  GUIDE_SECTIONS,
  OUTCOME_LABELS,
  RISK_LABELS,
  messageFor,
  toolLabel,
} from "./messages.js";

const USER_ID_KEY = "aibo.userId";
const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const PAGE_SIZE = 20;
const MAX_MESSAGE_CHARS = 4000;
const MAX_TODO_TITLE_CHARS = 200;

const $ = (id) => document.getElementById(id);
const el = {
  userLabel: $("user-id-label"),
  changeUser: $("change-user"),
  newConversation: $("new-conversation"),
  conversationList: $("conversation-list"),
  moreConversations: $("more-conversations"),
  chatTitle: $("chat-title"),
  messageList: $("message-list"),
  notice: $("notice"),
  typing: $("typing"),
  composer: $("composer"),
  messageInput: $("message-input"),
  charCount: $("char-count"),
  sendButton: $("send-button"),
  todoSummary: $("todo-summary"),
  todoTabs: document.querySelectorAll(".tabs [role=tab]"),
  todoList: $("todo-list"),
  todoEmpty: $("todo-empty"),
  todoNotice: $("todo-notice"),
  userDialog: $("user-dialog"),
  userForm: $("user-form"),
  userInput: $("user-id-input"),
  userError: $("user-id-error"),
  // KAN-42 spec 5장: 이용 안내, 활동 기록. KAN-36: 승인 영역.
  openGuide: $("open-guide"),
  openGuideFromIntro: $("open-guide-from-intro"),
  guideDialog: $("guide-dialog"),
  guideContent: $("guide-content"),
  closeGuide: $("close-guide"),
  openActivity: $("open-activity"),
  activityDialog: $("activity-dialog"),
  closeActivity: $("close-activity"),
  activityNotice: $("activity-notice"),
  activityList: $("activity-list"),
  activityEmpty: $("activity-empty"),
  activityMore: $("activity-more"),
  approvalArea: $("approval-area"),
  approvalNotice: $("approval-notice"),
  approvalList: $("approval-list"),
};

const state = {
  userId: null,
  generation: 0, // ID가 바뀌면 늘린다. 이전 ID로 보낸 요청의 응답은 버린다.
  conversations: [],
  nextOffset: null,
  selectedId: null,
  messages: [],
  sending: false,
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
  // 결정 전 승인 요청 (KAN-36 spec 5.1). 승인 영역에 보인다.
  approvals: [],
  approvalSeq: 0, // 승인 목록 요청 순번. 늦게 온 이전 응답은 버린다.
  approvalBusy: false, // 결정 요청이 진행 중이면 true. 그동안 승인 버튼을 막는다.
  // 활동 기록 보기 (KAN-42 spec 5.4). 대화 상자를 열 때마다 처음부터 읽는다 (W-3).
  activityItems: [],
  activityCursor: null,
  activityLoaded: false, // 첫 쪽을 받았으면 true. 빈 목록 안내는 받은 뒤에만 보인다.
  activityLoading: false,
  activitySeq: 0, // 활동 기록 요청 순번. 닫거나 사용자를 바꾸면 늘려 늦은 응답을 버린다 (I-21).
};

const api = createApi(() => state.userId);

// ---- 시각 표시: API의 UTC → 한국 시간 MM-DD HH:mm ----
const kstFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function formatKst(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(kstFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

// 활동 기록·승인 영역의 시각: 한국 시간 YYYY-MM-DD HH:mm (KAN-42 spec 5.4).
const kstDateTimeFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function formatKstDateTime(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(kstDateTimeFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

function textElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

// ---- 알림 줄 ----
function showNotice(text) {
  el.notice.textContent = text;
  el.notice.hidden = false;
}

function clearNotice() {
  el.notice.textContent = "";
  el.notice.hidden = true;
}

// 할 일 오류는 #todo-notice에만 보인다 (KAN-13 spec 6.2).
function showTodoNotice(text) {
  el.todoNotice.textContent = text;
  el.todoNotice.hidden = false;
}

function clearTodoNotice() {
  el.todoNotice.textContent = "";
  el.todoNotice.hidden = true;
}

// 승인 오류는 승인 영역 안 #approval-notice에 보인다. 문구가 있으면 영역도 보인다.
function showApprovalNotice(text) {
  el.approvalNotice.textContent = text;
  el.approvalNotice.hidden = false;
  renderApprovals();
}

function clearApprovalNotice() {
  el.approvalNotice.textContent = "";
  el.approvalNotice.hidden = true;
}

// 활동 기록 조회 실패 문구는 대화 상자 안 #activity-notice (KAN-42 spec 5.4).
function showActivityNotice(text) {
  el.activityNotice.textContent = text;
  el.activityNotice.hidden = false;
  renderActivity();
}

function clearActivityNotice() {
  el.activityNotice.textContent = "";
  el.activityNotice.hidden = true;
}

// ---- 렌더링 ----
function renderConversations() {
  const items = state.conversations.map((c) => {
    const li = document.createElement("li");
    li.className = "conversation";
    li.dataset.id = c.id;
    li.tabIndex = 0;
    li.setAttribute("aria-current", String(c.id === state.selectedId));
    li.append(textElement("span", "title", c.title), textElement("span", "time", formatKst(c.last_message_at)));
    return li;
  });
  el.conversationList.replaceChildren(...items);
  el.moreConversations.hidden = state.nextOffset === null;
}

function renderMessages() {
  const selected = state.conversations.find((c) => c.id === state.selectedId);
  el.chatTitle.textContent = selected ? selected.title : "대화를 고르거나 새로 시작하세요";
  el.messageList.replaceChildren(...state.messages.map(messageItem));
  el.messageList.scrollTop = el.messageList.scrollHeight;
}

// 메시지 한 줄 (KAN-42 spec 5.3, AC14-3). 비서 답변(ai_generated)에는 "AI 답변" 표시,
// 서비스 알림(role notice)은 다른 모양과 "알림" 글자. 본문은 textContent (POL-22).
function messageItem(m) {
  const kind = m.role === "user" ? "user" : m.role === "notice" ? "notice" : "assistant";
  const li = document.createElement("li");
  li.className = `message ${kind}`;
  li.dataset.role = m.role;
  if (m.ai_generated === true) {
    const badge = textElement("span", "ai-badge", "AI 답변");
    badge.dataset.testid = "ai-badge";
    li.append(badge);
  }
  if (kind === "notice") li.append(textElement("span", "notice-label", "알림"));
  li.append(textElement("span", "message-text", m.content));
  return li;
}

// ---- 승인 영역 (KAN-36 AC16-10, spec 5.1·5.2) ----
// 대화 밖에 결정 전 승인 요청을 보인다: 무엇을(도구 이름), 어떤 할 일에(제목), 언제(요청·만료 시각).
// 요청이 없고 문구도 없으면 영역을 숨긴다.
function renderApprovals() {
  const rows = state.approvals.map((a) => {
    const li = document.createElement("li");
    li.className = "approval-row";
    li.dataset.id = a.id;
    li.append(
      textElement("span", "approval-what", `${toolLabel(a.tool_name)} · ${a.target_title ?? "대상 없음"}`),
      textElement(
        "span",
        "approval-time",
        `요청 ${formatKstDateTime(a.created_at)} · ${formatKstDateTime(a.expires_at)}까지`,
      ),
    );
    const actions = document.createElement("div");
    actions.className = "approval-actions";
    for (const [choice, label] of APPROVAL_CHOICES) {
      const button = textElement("button", "approval-choice", label);
      button.type = "button";
      button.dataset.choice = choice;
      actions.append(button);
    }
    li.append(actions);
    return li;
  });
  el.approvalList.replaceChildren(...rows);
  el.approvalArea.hidden = state.userId === null || (rows.length === 0 && el.approvalNotice.hidden);
  applyApprovalBusy();
}

function applyApprovalBusy() {
  for (const button of el.approvalList.querySelectorAll("button[data-choice]")) button.disabled = state.approvalBusy;
}

function setApprovalBusy(busy) {
  state.approvalBusy = busy;
  applyApprovalBusy();
}

// ---- 활동 기록 보기 (KAN-42 spec 5.4, AC15-4) ----
function activityResult(item) {
  const outcome = OUTCOME_LABELS[item.outcome] ?? item.outcome;
  const prefix = DECISION_PREFIXES[item.decision];
  return prefix ? `${prefix} · ${outcome}` : outcome;
}

function activityRow(item) {
  const li = document.createElement("li");
  li.className = "activity-row";
  li.dataset.id = item.id;
  const details = [item.target_title ?? "대상 없음"];
  if (item.risk) details.push(RISK_LABELS[item.risk] ?? item.risk);
  details.push(formatKstDateTime(item.attempted_at));
  li.append(
    textElement("span", "activity-what", `${toolLabel(item.tool_name)} · ${activityResult(item)}`),
    textElement("span", "activity-detail", details.join(" · ")),
  );
  return li;
}

function renderActivity() {
  el.activityList.replaceChildren(...state.activityItems.map(activityRow));
  el.activityEmpty.hidden = !(state.activityLoaded && state.activityItems.length === 0);
  el.activityMore.hidden = state.activityCursor === null;
  el.activityMore.disabled = state.activityLoading;
}

// 이용 안내 내용은 정적 문구라 한 번만 만든다 (KAN-42 spec 5.2).
function renderGuide() {
  const sections = GUIDE_SECTIONS.map((section) => {
    const node = document.createElement("section");
    const list = document.createElement("ul");
    list.append(...section.items.map((text) => textElement("li", "", text)));
    node.append(textElement("h3", "", section.title), list);
    return node;
  });
  el.guideContent.replaceChildren(...sections);
}

// 반복 규칙 표시 문자열 (KAN-28 spec 3.2 label(), 6.3). "매일", "매주 월·목".
const WEEKDAY_LABELS = Object.freeze({ MON: "월", TUE: "화", WED: "수", THU: "목", FRI: "금", SAT: "토", SUN: "일" });
const WEEKDAY_ORDER = Object.keys(WEEKDAY_LABELS);

function repeatLabel(repeat) {
  if (repeat.kind === "DAILY") return "매일";
  const days = [...repeat.weekdays].sort((a, b) => WEEKDAY_ORDER.indexOf(a) - WEEKDAY_ORDER.indexOf(b));
  return `매주 ${days.map((d) => WEEKDAY_LABELS[d] ?? d).join("·")}`;
}

// 기한 지남: OPEN이고 기한이 브리핑 today보다 이르다 (spec 6.2, 6.4). 날짜 문자열 비교(YYYY-MM-DD).
function isOverdue(todo) {
  return todo.status === "OPEN" && Boolean(todo.due_date) && state.today !== null && todo.due_date < state.today;
}

const EMPTY_TEXT = Object.freeze({ UPCOMING: "7일 안에 마감인 할 일이 없어요.", default: "할 일이 없어요." });

function renderSummary() {
  el.todoSummary.hidden = state.userId === null;
  for (const group of ["overdue", "due_today", "rest"]) {
    const cell = el.todoSummary.querySelector(`[data-group="${group}"]`);
    cell.querySelector("strong").textContent = String(state.summary[group]);
    if (group === "overdue") cell.classList.toggle("alert", state.summary.overdue >= 1);
  }
}

function renderTodos() {
  for (const tab of el.todoTabs) {
    tab.setAttribute("aria-selected", String(tab.dataset.status === state.todoStatus));
  }
  const items = state.todos.map((t) => {
    const li = document.createElement("li");
    li.className = t.status === "DONE" ? "todo done" : "todo";
    if (isOverdue(t)) li.classList.add("overdue");
    li.dataset.status = t.status;
    li.dataset.id = t.id;
    const mode = state.todoEdit && state.todoEdit.id === t.id ? state.todoEdit.mode : "view";
    if (mode === "edit") {
      li.append(todoEditForm(t));
    } else {
      li.append(textElement("span", "title", t.title));
      if (t.due_date) li.append(textElement("span", "due", `기한 ${t.due_date}`));
      if (t.repeat) li.append(textElement("span", "repeat", `반복 · ${repeatLabel(t.repeat)}`));
      if (mode === "confirm") {
        li.append(
          textElement("span", "confirm-text", "이 할 일을 지울까요?"),
          actionButton("confirm-delete", "지우기 확인"),
          actionButton("cancel-delete", "취소"),
        );
      } else {
        li.append(actionButton("edit", "고치기"), actionButton("delete", "지우기"));
      }
    }
    return li;
  });
  el.todoList.replaceChildren(...items);
  el.todoEmpty.textContent = EMPTY_TEXT[state.todoStatus] ?? EMPTY_TEXT.default;
  el.todoEmpty.hidden = items.length > 0 || state.userId === null;
  applyTodoBusy();
}

// 지금 그려진 줄의 기한 지남 표시를 state.today에 맞춘다. 줄을 새로 만들지 않는다 (Review R-9).
function applyOverdueMarks() {
  for (const li of el.todoList.querySelectorAll("li.todo")) {
    const todo = state.todos.find((t) => t.id === li.dataset.id);
    li.classList.toggle("overdue", Boolean(todo) && isOverdue(todo));
  }
}

// 요청 중에는 할 일 영역의 버튼과 탭을 막는다. 입력칸은 막지 않는다 (KAN-25 R-9, W-1).
function applyTodoBusy() {
  for (const tab of el.todoTabs) tab.disabled = state.todoBusy;
  for (const button of el.todoList.querySelectorAll("button[data-action]")) button.disabled = state.todoBusy;
}

function actionButton(action, label) {
  const button = textElement("button", "todo-action", label);
  button.type = "button";
  button.dataset.action = action;
  return button;
}

// 고치기 폼. 값은 value로 넣는다 (AC9-6, POL-22).
function todoEditForm(todo) {
  const form = document.createElement("div");
  form.className = "todo-edit";
  const title = document.createElement("input");
  title.name = "title";
  title.value = todo.title;
  title.setAttribute("aria-label", "할 일 제목");
  const due = document.createElement("input");
  due.name = "due_date";
  due.type = "date";
  due.value = todo.due_date || "";
  due.setAttribute("aria-label", "기한");
  form.append(title, due, actionButton("save", "저장"), actionButton("cancel", "취소"));
  return form;
}

// 서버와 같은 기준: 앞뒤 공백을 뺀 글자 수(코드 포인트) 1~4,000자.
function contentLength(text) {
  return [...text.trim()].length;
}

function renderComposer() {
  const length = contentLength(el.messageInput.value);
  el.charCount.textContent = `${length.toLocaleString("en-US")} / 4,000`;
  el.charCount.classList.toggle("over", length > MAX_MESSAGE_CHARS);
  el.sendButton.disabled = state.sending || state.userId === null || length === 0 || length > MAX_MESSAGE_CHARS;
  el.messageInput.readOnly = state.sending;
  el.typing.hidden = !state.sending;
}

function render() {
  el.userLabel.textContent = state.userId || "";
  renderApprovals();
  renderConversations();
  renderMessages();
  renderSummary();
  renderTodos();
  renderComposer();
}

// ---- 에러 처리 ----
// show: 문구를 보일 곳. 대화 오류는 #notice, 할 일 오류는 #todo-notice (KAN-25 R-7).
function handleError(error, show = showNotice) {
  const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
  if (code === "UNAUTHORIZED") {
    resetUser(messageFor("UNAUTHORIZED"));
    return;
  }
  show(messageFor(code));
}

// 비동기 작업을 감싼다. 그 사이 ID가 바뀌었으면 결과를 버린다.
async function guarded(work, show = showNotice) {
  const generation = state.generation;
  try {
    await work(() => generation === state.generation);
  } catch (error) {
    if (generation === state.generation) handleError(error, show);
  }
}

// ---- 대화 ----
async function loadConversations({ reset }) {
  await guarded(async (current) => {
    const offset = reset ? 0 : (state.nextOffset ?? 0);
    const page = await api.listConversations(offset, PAGE_SIZE);
    if (!current()) return;
    state.conversations = reset ? page.items : [...state.conversations, ...page.items];
    state.nextOffset = page.next_offset;
    renderConversations();
  });
}

function isConversationGone(error) {
  return error instanceof ApiError && error.code === "CONVERSATION_NOT_FOUND";
}

// 대화를 찾을 수 없으면(404) 선택을 풀고 대화 목록을 다시 조회한다 (spec 3.3). 문구는 handleError가 보인다.
async function forgetConversation(id) {
  if (state.selectedId === id) {
    state.selectedId = null;
    state.messages = [];
    renderMessages();
  }
  await loadConversations({ reset: true });
}

async function selectConversation(id) {
  state.selectedId = id;
  state.messages = [];
  render();
  await guarded(async (current) => {
    let data;
    try {
      data = await api.listMessages(id);
    } catch (error) {
      if (!isConversationGone(error) || !current()) throw error;
      handleError(error);
      await forgetConversation(id);
      return;
    }
    if (!current() || state.selectedId !== id) return;
    // 읽는 동안 화면에서 붙인 메시지(승인 결정 알림, 보낸 메시지)는 이 응답에 없을 수 있으니
    // 뒤에 남긴다. 같은 id는 한 번만 (KAN-42 spec 5.3, 리뷰 R-7).
    const loaded = new Set(data.items.map((m) => m.id));
    state.messages = [...data.items, ...state.messages.filter((m) => !loaded.has(m.id))];
    renderMessages();
  });
}

// ---- 할 일 ----
// 목록을 다시 그리면 고치기·확인 중인 줄은 보기로 돌아간다 (KAN-13 spec 6.1, AC9-5).
// 조회 실패 문구는 #todo-notice에 보인다 (KAN-25 R-7).
async function loadTodos() {
  const seq = ++state.todoSeq;
  await guarded(async (current) => {
    const status = state.todoStatus;
    // 다가오는 일은 서버가 정한 순서 그대로 보인다 (spec 6.2, AC13-2).
    const data = status === "UPCOMING" ? await api.listUpcoming() : await api.listTodos(status);
    if (!current() || state.todoStatus !== status || seq !== state.todoSeq) return;
    state.todos = data.items;
    state.todoEdit = null;
    renderTodos();
  }, showTodoNotice);
}

// "오늘" 요약 다시 읽기 (spec 6.1). 실패 문구는 #todo-notice (spec 6.4).
async function loadSummary() {
  const seq = ++state.summarySeq;
  await guarded(async (current) => {
    const data = await api.getBriefing();
    if (!current() || seq !== state.summarySeq) return;
    state.summary = { overdue: data.overdue.count, due_today: data.due_today.count, rest: data.rest.count };
    state.today = data.today;
    renderSummary();
    // 기한 지남 표시만 제자리에서 고친다. 목록을 다시 그리면 고치기 중인 입력값과 초점이 사라진다 (Review R-9).
    applyOverdueMarks();
  }, showTodoNotice);
}

// 요약과 지금 보기의 목록을 함께 다시 읽는다 (spec 6.4, AC13-4).
async function refreshTodoArea() {
  await Promise.all([loadSummary(), loadTodos()]);
}

// ---- 승인 요청 (KAN-36) ----
// 결정 전 승인 요청 목록을 다시 읽는다. 늦게 온 이전 응답은 순번으로 버린다.
async function loadApprovals() {
  const seq = ++state.approvalSeq;
  await guarded(async (current) => {
    const data = await api.listApprovals();
    if (!current() || seq !== state.approvalSeq) return;
    state.approvals = data.items;
    renderApprovals();
  }, (text) => {
    if (seq === state.approvalSeq) showApprovalNotice(text);
  });
}

// 승인 결정 응답의 알림을 지금 열린 대화가 그 대화일 때만 목록 끝에 붙인다 (KAN-36 SQ-4, KAN-42 spec 5.3).
// 대화 목록은 다시 읽지 않는다.
function appendNoticeMessage(result) {
  const message = result.notice_message;
  if (!message || result.approval.conversation_id !== state.selectedId) return;
  if (state.messages.some((m) => m.id === message.id)) return;
  state.messages = [...state.messages, message];
  renderMessages();
}

// 승인 결정 (KAN-36 spec 5.2). 성공하면 알림을 붙이고 승인 목록과 할 일 영역을 다시 읽는다.
// 404·409(이미 결정)는 문구를 보이고 승인 목록을 다시 읽는다. 그 밖의 실패(답하는 중 409, 503 등)는
// 문구만 보이고 요청을 그대로 둔다 (W-4: 서버에서도 결정 전으로 남는다).
async function decideApproval(approvalId, choice) {
  if (state.approvalBusy || state.userId === null) return;
  const generation = state.generation;
  clearApprovalNotice();
  setApprovalBusy(true);
  let decided = false;
  let reload = false;
  try {
    const result = await api.decideApproval(approvalId, choice);
    if (generation !== state.generation) return;
    decided = true;
    reload = true;
    state.approvals = state.approvals.filter((a) => a.id !== approvalId);
    renderApprovals();
    appendNoticeMessage(result);
  } catch (error) {
    if (generation !== state.generation) return;
    const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
    if (code === "UNAUTHORIZED") {
      resetUser(messageFor("UNAUTHORIZED"));
      return;
    }
    showApprovalNotice(messageFor(code));
    reload = code === "APPROVAL_NOT_FOUND" || code === "APPROVAL_ALREADY_DECIDED";
  } finally {
    if (generation === state.generation) setApprovalBusy(false);
  }
  const work = [];
  if (reload) work.push(loadApprovals());
  if (decided) work.push(refreshTodoArea());
  await Promise.all(work);
}

function setTodoMode(id, mode) {
  clearTodoNotice();
  state.todoEdit = mode === "view" ? null : { id, mode };
  renderTodos();
}

// 할 일 줄 안의 요소. 줄이 없으면 null.
function todoRowControl(id, selector) {
  return el.todoList.querySelector(`li.todo[data-id="${CSS.escape(id)}"] ${selector}`);
}

// 저장·지우기 성공 뒤 초점 (KAN-25 R-10). 같은 줄의 고치기 버튼, 그 줄이 없으면 다음 줄,
// 없으면 이전 줄(fallbackIds 순서), 모두 없으면 할 일 목록 (W-3).
function focusAfterTodoAction(todoId, fallbackIds) {
  for (const id of [todoId, ...fallbackIds]) {
    const button = todoRowControl(id, 'button[data-action="edit"]');
    if (button) {
      button.focus();
      return;
    }
  }
  el.todoList.focus();
}

// 실패로 고치기·확인 상태가 남으면 그 줄의 제목 칸 또는 지우기 확인 버튼으로 초점 (KAN-25 R-10).
function focusFailedTodoRow(todoId) {
  const mode = state.todoEdit && state.todoEdit.id === todoId ? state.todoEdit.mode : null;
  if (mode === "edit") todoRowControl(todoId, 'input[name="title"]')?.focus();
  if (mode === "confirm") todoRowControl(todoId, 'button[data-action="confirm-delete"]')?.focus();
}

// 고치기·지우기 취소: 보기 상태, 초점은 그 줄 고치기 버튼 (KAN-25 R-10).
function cancelTodoMode(id) {
  setTodoMode(id, "view");
  todoRowControl(id, 'button[data-action="edit"]')?.focus();
}

function setTodoBusy(busy) {
  state.todoBusy = busy;
  applyTodoBusy();
}

// 성공·TODO_NOT_FOUND 뒤 목록 다시 조회. 다시 조회가 실패해도 줄이 버튼이 막힌 채 남지 않도록
// 보기 상태로 다시 그린다(Review R-5). gone이면 그 할 일을 지금 목록에서 뺀다.
async function refreshTodosAfterAction(generation, goneId) {
  state.todoEdit = null;
  if (goneId) state.todos = state.todos.filter((t) => t.id !== goneId);
  await refreshTodoArea();
  if (generation === state.generation) renderTodos();
}

// 고치기·지우기 요청 결과 처리 (KAN-13 spec 6.1). 시작부터 다시 조회까지 todoBusy (KAN-25 R-9).
async function runTodoAction(row, work, { deletes = false } = {}) {
  const generation = state.generation;
  const todoId = row.dataset.id;
  const order = state.todos.map((t) => t.id);
  const index = order.indexOf(todoId);
  const fallbackIds = [...order.slice(index + 1), ...order.slice(0, index).reverse()]; // 다음 줄, 이전 줄
  let rowGone = false; // 목록을 다시 조회했으면 true (성공, TODO_NOT_FOUND)
  setTodoBusy(true);
  try {
    await work();
    if (generation !== state.generation) return;
    clearTodoNotice();
    rowGone = true;
    await refreshTodosAfterAction(generation, deletes ? todoId : null);
  } catch (error) {
    if (generation !== state.generation) return;
    const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
    if (code === "UNAUTHORIZED") {
      resetUser(messageFor("UNAUTHORIZED"));
      return;
    }
    showTodoNotice(messageFor(code));
    if (code === "TODO_NOT_FOUND") {
      rowGone = true;
      await refreshTodosAfterAction(generation, todoId);
    }
    // 그 밖의 실패는 고치기·확인 상태와 입력값을 그대로 둔다 (AC9-3).
  } finally {
    // 다시 그리지 않고 버튼만 푼다. 실패로 남은 고치기 줄의 입력값을 지키기 위해서다.
    if (generation === state.generation) {
      setTodoBusy(false);
      if (rowGone) focusAfterTodoAction(todoId, fallbackIds);
      else focusFailedTodoRow(todoId);
    }
  }
}

function saveTodo(row, todo) {
  const title = row.querySelector('input[name="title"]').value.trim();
  const dueInput = row.querySelector('input[name="due_date"]');
  const due = dueInput.value || null;
  const length = [...title].length;
  // 날짜를 덜 입력하면 value가 ""라 "기한 없음"으로 오인한다. badInput이면 막는다 (Review R-8).
  if (length === 0 || length > MAX_TODO_TITLE_CHARS || dueInput.validity.badInput) {
    showTodoNotice(messageFor("INVALID_REQUEST")); // 요청 없이, 입력값 유지 (AC9-3)
    return;
  }
  // 반복 할 일은 기한을 비울 수 없다. 요청 없이 같은 문구 (KAN-28 spec 6.3, W-6).
  if (todo.repeat && due === null) {
    showTodoNotice(messageFor("INVALID_REQUEST"));
    return;
  }
  const changes = {};
  if (title !== todo.title) changes.title = title;
  if (due !== (todo.due_date || null)) changes.due_date = due;
  if (Object.keys(changes).length === 0) {
    cancelTodoMode(todo.id); // 바뀐 것이 없으면 요청 없이 보기로 (W-5)
    return;
  }
  clearTodoNotice();
  runTodoAction(row, () => api.updateTodo(todo.id, changes));
}

function onTodoAction(button) {
  const row = button.closest("li.todo");
  const todo = row && state.todos.find((t) => t.id === row.dataset.id);
  if (!todo) return;
  switch (button.dataset.action) {
    case "edit":
      setTodoMode(todo.id, "edit");
      todoRowControl(todo.id, 'input[name="title"]')?.focus();
      break;
    case "delete":
      setTodoMode(todo.id, "confirm");
      todoRowControl(todo.id, 'button[data-action="confirm-delete"]')?.focus();
      break;
    case "cancel":
    case "cancel-delete":
      cancelTodoMode(todo.id);
      break;
    case "save":
      saveTodo(row, todo);
      break;
    case "confirm-delete":
      clearTodoNotice();
      runTodoAction(row, () => api.deleteTodo(todo.id), { deletes: true });
      break;
  }
}

async function createConversation() {
  const generation = state.generation;
  const conversation = await api.createConversation();
  if (generation !== state.generation) return null;
  state.conversations = [conversation, ...state.conversations.filter((c) => c.id !== conversation.id)];
  state.selectedId = conversation.id;
  state.messages = [];
  render();
  return conversation;
}

// ---- 메시지 보내기 (AC6-2~AC6-5) ----
function setSending(sending) {
  state.sending = sending;
  renderComposer();
}

async function sendMessage() {
  if (state.sending || state.userId === null) return;
  const content = el.messageInput.value;
  const length = contentLength(content);
  if (length === 0) return;
  if (length > MAX_MESSAGE_CHARS) {
    showNotice(messageFor("INVALID_REQUEST"));
    return;
  }
  const generation = state.generation;
  let conversationId = state.selectedId;
  clearNotice();
  setSending(true);
  try {
    // 대화가 없으면 먼저 만든다.
    conversationId ??= (await createConversation())?.id ?? null;
    if (!conversationId || generation !== state.generation) return;
    const result = await api.sendMessage(conversationId, content);
    if (generation !== state.generation) return;
    if (state.selectedId === conversationId) {
      state.messages = [...state.messages, result.user_message, result.assistant_message];
      renderMessages();
    }
    el.messageInput.value = "";
    setSending(false);
    // 대화가 목록 맨 위로 오고, 비서가 바꾼 할 일과 새 승인 요청이 보이도록 다시 조회한다.
    await Promise.all([loadConversations({ reset: true }), refreshTodoArea(), loadApprovals()]);
  } catch (error) {
    if (generation !== state.generation) return;
    // 실패한 요청은 저장되지 않으므로 이력에 붙이지 않고, 입력한 문장은 그대로 둔다 (POL-23).
    handleError(error);
    if (isConversationGone(error)) await forgetConversation(conversationId);
  } finally {
    if (generation === state.generation) {
      setSending(false);
      el.messageInput.focus();
    }
  }
}

// ---- 사용자 ID (POL-21) ----
function openUserDialog(errorText) {
  el.userInput.value = "";
  el.userError.textContent = errorText || "";
  el.userError.hidden = !errorText;
  if (!el.userDialog.open) el.userDialog.showModal();
  el.userInput.focus();
}

function clearScreen() {
  state.generation += 1;
  state.conversations = [];
  state.nextOffset = null;
  state.selectedId = null;
  state.messages = [];
  state.sending = false;
  state.todoStatus = "OPEN";
  state.todos = [];
  state.todoEdit = null;
  state.todoBusy = false;
  state.summary = { overdue: 0, due_today: 0, rest: 0 };
  state.today = null;
  state.summarySeq += 1;
  state.todoSeq += 1;
  state.approvals = [];
  state.approvalSeq += 1;
  state.approvalBusy = false;
  el.messageInput.value = "";
  clearNotice();
  clearTodoNotice();
  clearApprovalNotice();
  // 사용자를 바꾸면 열린 활동 기록·이용 안내 대화 상자를 닫는다 (KAN-42 W-5). 늦은 응답은 activitySeq로 버린다.
  closeActivity();
  closeGuide();
  render();
}

// ---- 이용 안내·활동 기록 대화 상자 (KAN-42 spec 5.1, 5.2, 5.4) ----
// 상단 바 고지를 가리지 않도록 show()로 연다(W-4). 사용자 ID 대화 상자(모달) 위에서 열 때만
// showModal()을 쓴다. 모달 뒤의 요소는 누를 수 없기 때문이다. 둘은 한 번에 하나만 연다.
function openGuide() {
  closeActivity();
  if (!el.guideDialog.open) {
    if (el.userDialog.open) el.guideDialog.showModal();
    else el.guideDialog.show();
  }
  el.closeGuide.focus();
}

function closeGuide() {
  if (el.guideDialog.open) el.guideDialog.close();
}

function openActivity() {
  if (state.userId === null) return;
  closeGuide();
  state.activityItems = [];
  state.activityCursor = null;
  state.activityLoaded = false;
  clearActivityNotice();
  renderActivity();
  if (!el.activityDialog.open) el.activityDialog.show();
  el.closeActivity.focus();
  loadActivities(null);
}

function closeActivity() {
  state.activitySeq += 1;
  state.activityLoading = false;
  if (el.activityDialog.open) el.activityDialog.close();
}

// 활동 기록 한 쪽 읽기. cursor가 null이면 처음부터 (W-3). 닫았거나 사용자를 바꿨거나
// 더 새 요청이 있으면 응답을 버린다 (KAN-42 spec 5.4, I-21).
async function loadActivities(cursor) {
  const seq = ++state.activitySeq;
  const generation = state.generation;
  const current = () => generation === state.generation && seq === state.activitySeq && el.activityDialog.open;
  state.activityLoading = true;
  renderActivity();
  try {
    const page = await api.listActivities(cursor, PAGE_SIZE);
    if (!current()) return;
    clearActivityNotice();
    state.activityItems = cursor ? [...state.activityItems, ...page.items] : page.items;
    state.activityCursor = page.next_cursor;
    state.activityLoaded = true;
  } catch (error) {
    if (!current()) return;
    handleError(error, showActivityNotice);
  } finally {
    if (seq === state.activitySeq) {
      state.activityLoading = false;
      renderActivity();
    }
  }
}

function resetUser(errorText) {
  localStorage.removeItem(USER_ID_KEY);
  state.userId = null;
  clearScreen();
  openUserDialog(errorText);
}

async function start() {
  render();
  await Promise.all([loadConversations({ reset: true }), refreshTodoArea(), loadApprovals()]);
  if (state.selectedId === null && state.conversations.length > 0) {
    await selectConversation(state.conversations[0].id);
  }
}

function useUserId(userId) {
  localStorage.setItem(USER_ID_KEY, userId);
  state.userId = userId;
  clearScreen();
  start();
}

// ---- 이벤트 ----
el.userForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const value = el.userInput.value.trim();
  if (!USER_ID_PATTERN.test(value)) {
    el.userError.textContent = messageFor("UNAUTHORIZED");
    el.userError.hidden = false;
    return;
  }
  el.userDialog.close();
  useUserId(value);
});

// ID 없이 대화상자를 닫지 못하게 한다 (Esc). 브라우저가 그래도 닫으면 다시 연다.
el.userDialog.addEventListener("cancel", (event) => event.preventDefault());
el.userDialog.addEventListener("close", () => {
  if (state.userId === null) openUserDialog();
});

el.changeUser.addEventListener("click", () => resetUser());

el.openGuide.addEventListener("click", openGuide);
el.openGuideFromIntro.addEventListener("click", openGuide);
el.closeGuide.addEventListener("click", closeGuide);
el.openActivity.addEventListener("click", openActivity);
el.closeActivity.addEventListener("click", closeActivity);
el.activityMore.addEventListener("click", () => {
  if (!state.activityLoading && state.activityCursor !== null) loadActivities(state.activityCursor);
});
// show()로 연 대화 상자는 브라우저가 Esc로 닫지 않으므로 직접 닫는다 (KAN-42 spec 5.2).
for (const [dialog, close] of [
  [el.guideDialog, closeGuide],
  [el.activityDialog, closeActivity],
]) {
  dialog.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    close();
  });
  // 어떤 방법으로 닫혀도 늦은 활동 기록 응답은 버린다.
  dialog.addEventListener("close", () => {
    if (dialog === el.activityDialog) state.activitySeq += 1;
  });
}

el.approvalList.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-choice]");
  const row = button && button.closest("li.approval-row");
  if (row && !button.disabled && !state.approvalBusy) decideApproval(row.dataset.id, button.dataset.choice);
});

el.composer.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage();
});

el.messageInput.addEventListener("input", renderComposer);

// 한글 조합 중 누른 키인지. 조합 중 Enter는 보내기·저장으로 쓰지 않는다.
function isComposing(event) {
  return event.isComposing || event.keyCode === 229;
}

// Enter 보내기, Shift+Enter 줄바꿈. 한글 조합 중 Enter는 보내지 않는다.
el.messageInput.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || isComposing(event)) return;
  event.preventDefault();
  sendMessage();
});

for (const tab of el.todoTabs) {
  tab.addEventListener("click", () => {
    if (state.todoBusy || tab.dataset.status === state.todoStatus) return;
    state.todoStatus = tab.dataset.status;
    state.todos = [];
    state.todoEdit = null;
    clearTodoNotice();
    renderTodos();
    loadTodos();
  });
}

el.todoList.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (button && !button.disabled && !state.todoBusy) onTodoAction(button);
});

// 고치기 폼: 제목·기한 칸에서 Enter 저장, Esc 취소. 지우기 확인 상태: Esc 취소 (KAN-25 R-10).
el.todoList.addEventListener("keydown", (event) => {
  if (state.todoBusy || !state.todoEdit) return;
  const row = event.target.closest("li.todo");
  const todo = row && state.todos.find((t) => t.id === row.dataset.id);
  if (!todo || state.todoEdit.id !== todo.id) return;
  if (event.key === "Escape") {
    event.preventDefault();
    cancelTodoMode(todo.id);
  } else if (event.key === "Enter" && state.todoEdit.mode === "edit" && event.target.matches("input")) {
    if (isComposing(event)) return;
    event.preventDefault();
    saveTodo(row, todo);
  }
});

el.newConversation.addEventListener("click", () => {
  clearNotice();
  guarded(() => createConversation());
});

el.moreConversations.addEventListener("click", () => loadConversations({ reset: false }));

el.conversationList.addEventListener("click", (event) => {
  const item = event.target.closest(".conversation");
  if (item && item.dataset.id !== state.selectedId) selectConversation(item.dataset.id);
});

el.conversationList.addEventListener("keydown", (event) => {
  const item = event.target.closest(".conversation");
  if (item && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    if (item.dataset.id !== state.selectedId) selectConversation(item.dataset.id);
  }
});

renderGuide();

// ---- 시작: 저장된 ID가 없으면 어떤 /v1 요청도 보내지 않는다 (AC6-1) ----
const savedUserId = localStorage.getItem(USER_ID_KEY);
if (savedUserId && USER_ID_PATTERN.test(savedUserId)) {
  state.userId = savedUserId;
  start();
} else {
  if (savedUserId) localStorage.removeItem(USER_ID_KEY);
  openUserDialog();
}

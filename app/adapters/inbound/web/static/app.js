// AI 비서 웹 화면 진입점 (KAN-10 spec 3장). 상태, 이벤트, 렌더링.
// 사용자·비서 문자열은 모두 textContent로 넣는다 (POL-22).
import { ApiError, createApi } from "./api.js";
import { messageFor } from "./messages.js";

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
  const items = state.messages.map((m) => {
    const li = textElement("li", `message ${m.role === "user" ? "user" : "assistant"}`, m.content);
    li.dataset.role = m.role;
    return li;
  });
  el.messageList.replaceChildren(...items);
  el.messageList.scrollTop = el.messageList.scrollHeight;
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
    state.messages = data.items;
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
    // 대화가 목록 맨 위로 오고, 비서가 바꾼 할 일이 보이도록 다시 조회한다.
    await Promise.all([loadConversations({ reset: true }), refreshTodoArea()]);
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
  el.messageInput.value = "";
  clearNotice();
  clearTodoNotice();
  render();
}

function resetUser(errorText) {
  localStorage.removeItem(USER_ID_KEY);
  state.userId = null;
  clearScreen();
  openUserDialog(errorText);
}

async function start() {
  render();
  await Promise.all([loadConversations({ reset: true }), refreshTodoArea()]);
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

// ---- 시작: 저장된 ID가 없으면 어떤 /v1 요청도 보내지 않는다 (AC6-1) ----
const savedUserId = localStorage.getItem(USER_ID_KEY);
if (savedUserId && USER_ID_PATTERN.test(savedUserId)) {
  state.userId = savedUserId;
  start();
} else {
  if (savedUserId) localStorage.removeItem(USER_ID_KEY);
  openUserDialog();
}

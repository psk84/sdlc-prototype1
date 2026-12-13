// AI 비서 웹 화면 진입점 (KAN-10 spec 3장). 상태, 이벤트, 렌더링.
// 사용자·비서 문자열은 모두 textContent로 넣는다 (POL-22).
import { ApiError, createApi } from "./api.js";
import { messageFor } from "./messages.js";

const USER_ID_KEY = "aibo.userId";
const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const PAGE_SIZE = 20;
const MAX_MESSAGE_CHARS = 4000;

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
  todoTabs: document.querySelectorAll(".tabs [role=tab]"),
  todoList: $("todo-list"),
  todoEmpty: $("todo-empty"),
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
  todoStatus: "OPEN", // "OPEN", "DONE", "" (전체)
  todos: [],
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

function renderTodos() {
  for (const tab of el.todoTabs) {
    tab.setAttribute("aria-selected", String(tab.dataset.status === state.todoStatus));
  }
  const items = state.todos.map((t) => {
    const li = document.createElement("li");
    li.className = t.status === "DONE" ? "todo done" : "todo";
    li.dataset.status = t.status;
    li.append(textElement("span", "title", t.title));
    if (t.due_date) li.append(textElement("span", "due", `기한 ${t.due_date}`));
    return li;
  });
  el.todoList.replaceChildren(...items);
  el.todoEmpty.hidden = items.length > 0 || state.userId === null;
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
  renderTodos();
  renderComposer();
}

// ---- 에러 처리 ----
function handleError(error) {
  const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
  if (code === "UNAUTHORIZED") {
    resetUser(messageFor("UNAUTHORIZED"));
    return;
  }
  showNotice(messageFor(code));
}

// 비동기 작업을 감싼다. 그 사이 ID가 바뀌었으면 결과를 버린다.
async function guarded(work) {
  const generation = state.generation;
  try {
    await work(() => generation === state.generation);
  } catch (error) {
    if (generation === state.generation) handleError(error);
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

// ---- 할 일 (보기 전용) ----
async function loadTodos() {
  await guarded(async (current) => {
    const status = state.todoStatus;
    const data = await api.listTodos(status);
    if (!current() || state.todoStatus !== status) return;
    state.todos = data.items;
    renderTodos();
  });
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
    await Promise.all([loadConversations({ reset: true }), loadTodos()]);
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
  el.messageInput.value = "";
  clearNotice();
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
  await Promise.all([loadConversations({ reset: true }), loadTodos()]);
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

// Enter 보내기, Shift+Enter 줄바꿈. 한글 조합 중 Enter는 보내지 않는다.
el.messageInput.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  sendMessage();
});

for (const tab of el.todoTabs) {
  tab.addEventListener("click", () => {
    if (tab.dataset.status === state.todoStatus) return;
    state.todoStatus = tab.dataset.status;
    state.todos = [];
    renderTodos();
    loadTodos();
  });
}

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

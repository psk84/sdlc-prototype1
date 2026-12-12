// AI 비서 웹 화면 진입점 (KAN-10 spec 3장). 상태, 이벤트, 렌더링.
// 사용자·비서 문자열은 모두 textContent로 넣는다 (POL-22).
import { ApiError, createApi } from "./api.js";
import { messageFor } from "./messages.js";

const USER_ID_KEY = "aibo.userId";
const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
const PAGE_SIZE = 20;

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

function render() {
  el.userLabel.textContent = state.userId || "";
  renderConversations();
  renderMessages();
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

async function selectConversation(id) {
  state.selectedId = id;
  state.messages = [];
  render();
  await guarded(async (current) => {
    const data = await api.listMessages(id);
    if (!current() || state.selectedId !== id) return;
    state.messages = data.items;
    renderMessages();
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
  await loadConversations({ reset: true });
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

// ID 없이 대화상자를 닫지 못하게 한다 (Esc).
el.userDialog.addEventListener("cancel", (event) => event.preventDefault());

el.changeUser.addEventListener("click", () => resetUser());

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

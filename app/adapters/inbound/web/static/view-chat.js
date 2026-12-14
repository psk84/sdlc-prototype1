// 대화 보기: 대화 목록, 메시지 목록, 보내기 (KAN-48 spec 2.1). app.js에서 옮김.
import { ApiError } from "./api.js";
import { clearNotice, el, showNotice, textElement } from "./dom.js";
import { contentLength, formatKst } from "./format.js";
import { messageFor } from "./messages.js";
import { MAX_MESSAGE_CHARS, PAGE_SIZE, api, guarded, handleError, hooks, state } from "./state.js";

// ---- 렌더링 ----
export function renderConversations() {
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

export function renderMessages() {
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

export function renderComposer() {
  const length = contentLength(el.messageInput.value);
  el.charCount.textContent = `${length.toLocaleString("en-US")} / 4,000`;
  el.charCount.classList.toggle("over", length > MAX_MESSAGE_CHARS);
  el.sendButton.disabled = state.sending || state.userId === null || length === 0 || length > MAX_MESSAGE_CHARS;
  el.messageInput.readOnly = state.sending;
  el.typing.hidden = !state.sending;
}

// 좁은 화면 대화 목록 서랍 (KAN-48 spec 4.1, W-19). 넓은 화면에서는 CSS가 목록을 늘 보이고 버튼을 숨긴다.
export function setRailOpen(open) {
  el.conversationRail.classList.toggle("open", open);
  el.toggleConversations.setAttribute("aria-expanded", String(open));
}

// ---- 대화 ----
export async function loadConversations({ reset }) {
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

export async function selectConversation(id) {
  state.selectedId = id;
  state.messages = [];
  hooks.render();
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

// 승인 결정 응답의 알림을 지금 열린 대화가 그 대화일 때만 목록 끝에 붙인다 (KAN-36 SQ-4, KAN-42 spec 5.3).
// 대화 목록은 다시 읽지 않는다.
export function appendNoticeMessage(result) {
  const message = result.notice_message;
  if (!message || result.approval.conversation_id !== state.selectedId) return;
  if (state.messages.some((m) => m.id === message.id)) return;
  state.messages = [...state.messages, message];
  renderMessages();
}

export async function createConversation() {
  const generation = state.generation;
  const conversation = await api.createConversation();
  if (generation !== state.generation) return null;
  state.conversations = [conversation, ...state.conversations.filter((c) => c.id !== conversation.id)];
  state.selectedId = conversation.id;
  state.messages = [];
  hooks.render();
  return conversation;
}

// ---- 메시지 보내기 (AC6-2~AC6-5) ----
function setSending(sending) {
  state.sending = sending;
  renderComposer();
}

export async function sendMessage() {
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
    await hooks.afterSend();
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

// 대화 보기: 대화 목록, 메시지 목록, 보내기 (KAN-48 spec 2.1). app.js에서 옮김.
import { ApiError } from "./api.js";
import { setAvatarState } from "./avatar.js";
import { clearNotice, el, showNotice, textElement } from "./dom.js";
import { contentLength, formatKst } from "./format.js";
import { messageFor } from "./messages.js";
import { MAX_MESSAGE_CHARS, PAGE_SIZE, api, guarded, handleError, hooks, state } from "./state.js";
import { hasSavedReply, readEvents, waitForSavedReply } from "./stream.js";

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
  renderChatEmpty();
}

export function renderMessages() {
  const selected = state.conversations.find((c) => c.id === state.selectedId);
  el.chatTitle.textContent = selected ? selected.title : "대화를 고르거나 새로 시작하세요";
  el.messageList.replaceChildren(...state.messages.map(messageItem));
  el.messageList.scrollTop = el.messageList.scrollHeight;
  renderDrafts();
  renderChatEmpty();
}

// 빈 대화 화면 (KAN-48 spec 6.1): 사용자 ID가 있고, 보내는 중(스트림, 끊김 확인)이 아니고, 대화가 하나도
// 없거나(목록 첫 응답 뒤) 열린 대화의 메시지 목록 응답이 0개일 때. 보이게 될 때마다, 그리고 보이는 채로
// 다른 대화가 열릴 때(대화 없는 첫 화면에서 새 대화 만들기, spec 10.1, D-6b1-1) 해볼 만한 일을 읽는다(W-11).
let emptyFor;
function renderChatEmpty() {
  const empty =
    state.userId !== null &&
    !state.sending &&
    (state.selectedId === null
      ? state.conversationsLoaded && state.conversations.length === 0
      : state.messagesLoadedFor === state.selectedId && state.messages.length === 0);
  const load = empty && (el.chatEmpty.hidden || emptyFor !== state.selectedId);
  el.chatEmpty.hidden = !empty;
  emptyFor = state.selectedId;
  if (load) hooks.loadIdeas();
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
  renderChatEmpty();
}

// 좁은 화면 대화 목록 서랍 (KAN-48 spec 4.1, W-19). 넓은 화면에서는 CSS가 목록을 늘 보이고 버튼을 숨긴다.
export function setRailOpen(open) {
  el.conversationRail.classList.toggle("open", open);
  el.toggleConversations.setAttribute("aria-expanded", String(open));
}

// ---- 대화 ----
// 새로 읽기(reset)는 늘 이긴다(spec 10.2 가, 6b-1 Review R-3): 더 보기는 conversationMoreSeq만 늘려
// 새로 읽기 응답을 버리게 하지 않고, 보낸 뒤 새로 읽기가 시작됐으면 더 보기 응답을 버린다.
export async function loadConversations({ reset }) {
  const seq = reset ? ++state.conversationSeq : state.conversationSeq;
  const moreSeq = ++state.conversationMoreSeq;
  await guarded(async (current) => {
    const offset = reset ? 0 : (state.nextOffset ?? 0);
    const page = await api.listConversations(offset, PAGE_SIZE);
    if (!current() || seq !== state.conversationSeq) return;
    if (!reset && moreSeq !== state.conversationMoreSeq) return;
    state.conversationsLoaded = true;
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
  state.messagesLoadedFor = null;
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
    state.messagesLoadedFor = id;
    mergeLoaded(data.items);
  });
}

// 읽는 동안 화면에서 붙인 메시지(승인 결정 알림, 보낸 메시지)는 서버 목록에 없을 수 있으니
// 뒤에 남긴다. 같은 id는 한 번만 (KAN-42 spec 5.3, 리뷰 R-7).
function mergeLoaded(items) {
  const loaded = new Set(items.map((m) => m.id));
  state.messages = [...items, ...state.messages.filter((m) => !loaded.has(m.id))];
  renderMessages();
}

// 새 알림이 열린 대화에 메시지를 남겼으면 그 목록을 다시 읽는다(KAN-48 spec 7.4-4). 보내는 중이면 미뤘다가
// 보내기가 끝난 뒤 한 번 읽는다(경합 나·라). 붙인 메시지는 mergeLoaded가 남긴다. 실패는 조용히(401만 처리).
let reloadAfterSend = null;

export async function reloadOpenConversation(conversationIds) {
  const id = state.selectedId;
  if (id === null || !conversationIds.includes(id)) return;
  if (state.sending) {
    reloadAfterSend = conversationIds;
    return;
  }
  await guarded(
    async (current) => {
      const data = await api.listMessages(id);
      if (current() && state.selectedId === id) mergeLoaded(data.items);
    },
    () => {},
  );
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
  state.messagesLoadedFor = conversation.id; // 새 대화는 비어 있다 (spec 10.1)
  hooks.render();
  return conversation;
}

// ---- 메시지 보내기: 스트리밍 (AC6-2~AC6-5, KAN-48 spec 5장) ----
// 보내는 중인 스트림: { conversationId, controller, assistant(li), text(Text) }.
// 초안은 보낸 대화에 묶여 그 대화가 열려 있을 때만 보인다(W-22). .message가 아니라 기존 개수 세기와 무관.
let stream = null;

function setSending(sending) {
  state.sending = sending;
  renderComposer();
}

function renderDrafts() {
  el.streamList.hidden = !stream || stream.conversationId !== state.selectedId || !el.streamList.firstChild;
}

// 사용자를 바꿀 때(app.js clearScreen) 읽던 스트림을 끊고 아무것도 그리지 않는다(5.3-10).
export function stopStream() {
  const current = stream;
  stream = null;
  current?.controller.abort();
  reloadAfterSend = null;
  el.streamList.replaceChildren();
  el.streamList.hidden = true;
  setAvatarState("idle");
}

// 초안이 자랄 때 초안 목록이 아래 끝에 있을 때만 따라간다(5.2).
function followDrafts(grow) {
  const list = el.streamList;
  const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 8;
  grow();
  renderDrafts();
  if (atEnd) list.scrollTop = list.scrollHeight;
}

// status: 아바타를 바꾸고 비서 초안 글자를 지운다(KAN-46 6.5 규칙 4, W-6). 끊은 스트림(mine)은 무시한다.
function onStatus(mine, phase) {
  if (stream !== mine) return;
  setAvatarState(phase);
  mine.assistant?.remove();
  mine.assistant = mine.text = null;
  renderDrafts();
}

// text: 비서 초안이 없으면 만들고 텍스트 노드에 이어 붙인다.
function onText(mine, delta) {
  if (stream !== mine) return;
  followDrafts(() => {
    if (!mine.assistant) {
      mine.text = document.createTextNode("");
      mine.assistant = document.createElement("li");
      mine.assistant.className = "draft draft-assistant";
      mine.assistant.append(mine.text);
      el.streamList.append(mine.assistant);
    }
    mine.text.appendData(delta);
  });
}

// 보내는 상태를 풀고 아바타 idle. 초점은 아직 입력창·보내기 버튼·body에 있을 때만 입력창으로 돌린다
// (5.1-7, 5c Review R-5: 사용자가 옮긴 초점을 끌어오지 않는다).
function endSend() {
  stream = null;
  el.streamList.replaceChildren();
  renderDrafts();
  setSending(false);
  setAvatarState("idle");
  const active = document.activeElement;
  if (!active || active === document.body || active === el.messageInput || active === el.sendButton) {
    el.messageInput.focus();
  }
  const deferred = reloadAfterSend;
  reloadAfterSend = null;
  if (deferred) reloadOpenConversation(deferred);
}

// 저장된 답이 기준이다(6.5 규칙 5). 보낸 대화가 열려 있을 때만 붙이고, 다시 읽기는 늘 한다(W-7).
// done은 두 메시지를 붙이고(saved), 끊긴 뒤 확인은 서버 목록으로 그린다(loaded, R-7 병합, 5.6-4).
async function finishSaved(conversationId, { saved, loaded }) {
  if (state.selectedId === conversationId && loaded) {
    mergeLoaded(loaded);
  } else if (state.selectedId === conversationId) {
    const have = new Set(state.messages.map((m) => m.id));
    state.messages = [...state.messages, ...saved.filter((m) => !have.has(m.id))];
    renderMessages();
  }
  el.messageInput.value = "";
  endSend();
  await hooks.afterSend();
}

// 끊김(5.6): 초안을 지우고 아바타 checking. 입력창과 #typing은 잠긴 채로 두고 서버 목록을 다시 읽는다.
// 읽기가 401이면 사용자 ID 입력으로 가고(generation이 바뀌어 확인이 끝남), 그 밖의 실패는 다음 회차에.
function checkSaved(mine, content, knownIds, current) {
  mine.assistant = mine.text = null;
  el.streamList.replaceChildren();
  renderDrafts();
  setAvatarState("checking");
  const load = async () => {
    try {
      return (await api.listMessages(mine.conversationId)).items;
    } catch (error) {
      if (current() && error instanceof ApiError && error.code === "UNAUTHORIZED") handleError(error);
      return null;
    }
  };
  return waitForSavedReply(load, (items) => hasSavedReply(items, knownIds, content), current);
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
  const current = () => generation === state.generation;
  let conversationId = state.selectedId;
  const knownIds = new Set(conversationId ? state.messages.map((m) => m.id) : []);
  // 고른 직후 목록 응답 전이면 기준 목록을 한 번 읽는다(KAN-55 spec 6.1 R-7, AC26-7). 새 대화는 비어 있다.
  const needsBaseline = conversationId !== null && state.messagesLoadedFor !== conversationId;
  clearNotice();
  setSending(true);
  setAvatarState("thinking");
  try {
    // 대화가 없으면 먼저 만든다.
    conversationId ??= (await createConversation())?.id ?? null;
    if (!conversationId || !current()) return;
    if (needsBaseline) {
      // 실패는 스트림 전 오류와 같다(아래 catch). 화면 목록(state.messages)은 바꾸지 않는다.
      const baseline = await api.listMessages(conversationId);
      if (!current() || state.selectedId !== conversationId) return; // 6.4 (가): 다른 대화를 고름
      for (const m of baseline.items) knownIds.add(m.id);
    }
    const mine = { conversationId, controller: new AbortController(), assistant: null, text: null };
    stream = mine;
    el.streamList.append(textElement("li", "draft draft-user", content));
    renderDrafts();
    const response = await api.streamMessage(conversationId, content, mine.controller.signal);
    if (!current()) return;
    const outcome = await readEvents(response, {
      onStatus: (phase) => onStatus(mine, phase),
      onText: (delta) => onText(mine, delta),
    });
    if (!current()) return;
    if (outcome.type === "done") {
      await finishSaved(conversationId, { saved: [outcome.data.user_message, outcome.data.assistant_message] });
      return;
    }
    const loaded = outcome.type === "disconnect" ? await checkSaved(mine, content, knownIds, current) : null;
    if (!current()) return;
    if (loaded) {
      await finishSaved(conversationId, { loaded });
      return;
    }
    // error 이벤트, 끊긴 뒤 65초까지 저장 안 됨: 저장된 것이 없으니 문장을 그대로 두고 아무것도 다시 읽지
    // 않는다(5.2, 5.6-5, AC22-4).
    endSend();
    showNotice(messageFor(outcome.type === "error" ? outcome.error.code : "LLM_UNAVAILABLE"));
  } catch (error) {
    if (!current()) return;
    // 스트림 전 오류(5.5): 저장되지 않았으므로 이력에 붙이지 않고 입력한 문장은 그대로 둔다 (POL-23).
    // 초안은 finally의 endSend가 지운다.
    handleError(error);
    if (isConversationGone(error)) await forgetConversation(conversationId);
  } finally {
    if (current() && state.sending) endSend();
  }
}

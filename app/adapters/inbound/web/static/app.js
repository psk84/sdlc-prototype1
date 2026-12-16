// AI 비서 웹 화면 진입점 (KAN-10 spec 3장). 사용자 ID, 화면 비우기, 시작 순서, 이벤트 연결.
// 보기마다 따로 둔 모듈을 이어 붙인다 (KAN-48 spec 2장). 문자열은 모두 textContent로 넣는다 (POL-22).
import { clearNotice, clearTodoNotice, el } from "./dom.js";
import { isComposing } from "./format.js";
import { PRACTICE_LABEL, PRACTICE_TITLE, messageFor } from "./messages.js";
import { guarded, hooks, state } from "./state.js";
import { closeActivity, loadActivities, openActivity } from "./view-activity.js";
import { clearApprovalNotice, decideApproval, loadApprovals, renderApprovals } from "./view-approvals.js";
import {
  appendNoticeMessage,
  createConversation,
  loadConversations,
  renderComposer,
  renderConversations,
  reloadOpenConversation,
  renderMessages,
  selectConversation,
  sendMessage,
  setRailOpen,
  stopStream,
} from "./view-chat.js";
import { bindCall, findActiveCall, openCall, resetCall } from "./view-call.js";
import {
  bindCallRecords,
  closeCallRecords,
  loadCallRecords,
  openCallRecords,
  resetCallRecords,
} from "./view-call-records.js";
import { closeGuide, openGuide, renderGuide } from "./view-guide.js";
import { loadIdeas, renderIdeaTexts } from "./view-ideas.js";
import { bindViewNav, renderViewTabs, showView } from "./view-nav.js";
import { bindNotify, loadBrief, loadPush, resetBrief, resetPush } from "./view-notify.js";
import {
  bindReminders,
  loadReminders,
  remindersViewChanged,
  resetReminders,
  startReminderPolling,
} from "./view-reminders.js";
import {
  cancelTodoMode,
  loadTodos,
  onTodoAction,
  refreshTodoArea,
  refreshTodoAreaWhenFree,
  renderSummary,
  renderTodos,
  saveTodo,
} from "./view-todos.js";

const USER_ID_KEY = "aibo.userId";
const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;

// 알림을 눌러 연 주소의 대화 (KAN-54 spec 8.5, AC24-7, W-22). 읽은 뒤 질의는 바로 지운다.
let pendingConversationId = new URLSearchParams(location.search).get("conversation");
if (location.search) history.replaceState(null, "", location.pathname);

function render() {
  el.userLabel.textContent = state.userId || "";
  renderApprovals();
  renderConversations();
  renderMessages();
  renderSummary();
  renderTodos();
  renderComposer();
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
  stopStream(); // 읽던 스트림을 끊고 아바타는 idle (KAN-48 spec 5.3-10)
  state.conversations = [];
  state.conversationsLoaded = false;
  state.conversationSeq += 1;
  state.nextOffset = null;
  state.selectedId = null;
  state.messages = [];
  state.messagesLoadedFor = null;
  state.ideaSeq += 1;
  state.sending = false;
  state.todoStatus = "OPEN";
  state.todos = [];
  state.todoEdit = null;
  state.todoBusy = false;
  state.todoStale = false;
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
  // 사용자를 바꾸면 대화 보기로 돌아가고(KAN-48 W-4) 이용 안내를 닫는다(KAN-42 W-5).
  // 늦은 활동 기록 응답은 activitySeq로 버린다.
  showView("chat");
  setRailOpen(false);
  closeActivity();
  closeGuide();
  resetReminders(); // 폴링을 멈추고 알림 칸·배지를 비운다. start()가 새 사용자로 다시 시작한다 (7.4)
  resetPush(); // 알림 받기 칸을 "loading"으로. start()가 GET v1/push를 다시 읽는다 (KAN-54 spec 8.9)
  resetBrief(); // 아침 브리핑 칸도 비운다. start()가 GET v1/morning-brief를 다시 읽는다 (8.9)
  resetCall(); // 통화 창을 닫고 폴링을 멈춘다. start()가 새 사용자로 진행 중 통화를 찾는다 (KAN-56 spec 9.5)
  resetCallRecords(); // 통화 기록 목록을 비우고 한 건 창을 닫는다 (KAN-56 spec 9.3)
  render();
}

function resetUser(errorText) {
  localStorage.removeItem(USER_ID_KEY);
  state.userId = null;
  clearScreen();
  openUserDialog(errorText);
}

async function start() {
  // 알림 주소의 대화는 이 사용자의 첫 시작에서만 연다. 읽는 동안 사용자가 바뀌면 열지 않는다 (11a 리뷰 R-3).
  const generation = state.generation;
  const wanted = pendingConversationId;
  pendingConversationId = null;
  render();
  startReminderPolling();
  loadPush();
  loadBrief();
  findActiveCall(); // 진행 중 통화가 있으면 통화 창 (KAN-56 spec 9.2)
  await Promise.all([loadConversations({ reset: true }), refreshTodoArea(), loadApprovals()]);
  if (generation !== state.generation) return;
  // 목록 첫 쪽에 없어도 연다. 없거나 다른 사용자의 것이면(404) 기존 처리 뒤 첫 대화로 간다.
  if (wanted) await selectConversation(wanted);
  if (generation === state.generation && state.selectedId === null && state.conversations.length > 0) {
    await selectConversation(state.conversations[0].id);
  }
}

function useUserId(userId) {
  localStorage.setItem(USER_ID_KEY, userId);
  state.userId = userId;
  clearScreen();
  start();
}

// 보기 사이 연결 (KAN-48 spec 2.3). 무엇이 무엇을 다시 읽는지는 여기 한곳에 모은다.
Object.assign(hooks, {
  resetUser,
  render,
  // view-chat.js의 sendMessage가 보낸 뒤 부른다. 다가오는 알림도 늘 다시 읽는다 (KAN-48 spec 10.1, W-7).
  afterSend: () =>
    Promise.all([loadConversations({ reset: true }), refreshTodoArea(), loadApprovals(), loadReminders()]),
  refreshTodoArea,
  refreshTodoAreaWhenFree,
  appendNoticeMessage,
  // view-chat.js가 빈 대화 화면을 보이게 될 때 부른다 (KAN-48 spec 6.2, W-11).
  loadIdeas,
  // 할 일 동작·승인 결정 뒤 다가오는 알림 (spec 10.1).
  loadReminders,
  // 통화 승인 결정 응답이 걸린 통화면 통화 창을 연다 (KAN-56 spec 9.1).
  openCall,
  findActiveCall,
  // 통화가 끝나면 그 대화가 열려 있을 때 메시지(요약 알림)를, 기록 보기가 열려 있으면 통화 기록을
  // 다시 읽는다 (KAN-56 spec 9.5).
  callEnded: (conversationId) =>
    Promise.all([
      reloadOpenConversation([conversationId]),
      state.view === "records" ? loadCallRecords(null) : null,
    ]),
  // 폴링 응답에 새 알림: 대화 목록, 열린 대화가 그 알림의 대화면 메시지 목록, 할 일 영역 (spec 7.4).
  remindersFired: (conversationIds) =>
    Promise.all([
      loadConversations({ reset: true }),
      reloadOpenConversation(conversationIds),
      refreshTodoAreaWhenFree(),
    ]),
  // view-nav.js가 보기를 바꾼 뒤 부른다. "알림과 기록"에 들어가면 활동 기록을 처음부터 읽는다 (W-3).
  viewChanged: (previous, next) => {
    if (previous === "records") {
      closeActivity();
      closeCallRecords();
    }
    if (next === "records") {
      openActivity();
      openCallRecords();
    }
    remindersViewChanged(previous, next);
  },
});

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
bindViewNav();
el.activityMore.addEventListener("click", () => {
  if (!state.activityLoading && state.activityCursor !== null) loadActivities(state.activityCursor);
});
// show()로 연 대화 상자는 브라우저가 Esc로 닫지 않으므로 직접 닫는다 (KAN-42 spec 5.2).
el.guideDialog.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  event.preventDefault();
  event.stopPropagation();
  closeGuide();
});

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

// 대화를 고르면 좁은 화면 서랍은 닫힌다 (KAN-48 spec 4.1).
function chooseConversation(item) {
  setRailOpen(false);
  if (item.dataset.id !== state.selectedId) selectConversation(item.dataset.id);
}

el.conversationList.addEventListener("click", (event) => {
  const item = event.target.closest(".conversation");
  if (item) chooseConversation(item);
});

el.conversationList.addEventListener("keydown", (event) => {
  const item = event.target.closest(".conversation");
  if (item && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    chooseConversation(item);
  }
});

el.toggleConversations.addEventListener("click", () => {
  setRailOpen(el.toggleConversations.getAttribute("aria-expanded") !== "true");
});

// Escape는 서랍을 닫고 초점을 서랍 버튼으로 (KAN-48 spec 3.8).
for (const node of [el.conversationRail, el.toggleConversations]) {
  node.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !el.conversationRail.classList.contains("open")) return;
    event.preventDefault();
    setRailOpen(false);
    el.toggleConversations.focus();
  });
}

// 입력창으로 건너뛰기 (KAN-48 spec 3.8, W-20). 다른 보기에 있으면 대화 보기로 바꾼 뒤 입력창으로.
el.skipToInput.addEventListener("click", (event) => {
  event.preventDefault();
  showView("chat");
  el.messageInput.focus();
});

// 서비스 워커가 알림 누름을 알리면 그 대화를 연다 (KAN-54 spec 8.5, 8.9). 사용자 ID 대화 상자 중이면 무시한다.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.addEventListener("message", (event) => {
    const data = event.data;
    if (data?.type !== "aibo-open-conversation" || typeof data.conversation_id !== "string") return;
    if (state.userId === null) return;
    showView("chat");
    loadConversations({ reset: true });
    selectConversation(data.conversation_id);
  });
  navigator.serviceWorker.startMessages(); // 워커가 화면을 다루지 않아도 메시지를 받는다
}

renderViewTabs();
renderGuide();
renderIdeaTexts();
bindReminders();
bindNotify();
bindCall();
bindCallRecords();

// 연습 모드 표시 (KAN-48 spec 8장, W-18). 사용자 ID와 상관없이 페이지를 열 때 한 번 읽는다.
// /v1이 아니고 X-User-Id도 붙이지 않는다(AC6-1). practice가 아니거나 실패하면 숨긴 채로 둔다.
async function loadPracticeMode() {
  try {
    const response = await fetch("health");
    const data = response.ok ? await response.json() : null;
    if (data?.llm_mode !== "practice") return;
  } catch {
    return;
  }
  el.practiceBadge.textContent = PRACTICE_LABEL;
  el.practiceBadge.title = PRACTICE_TITLE;
  el.practiceBadge.hidden = false;
}
loadPracticeMode();

// ---- 시작: 저장된 ID가 없으면 어떤 /v1 요청도 보내지 않는다 (AC6-1) ----
const savedUserId = localStorage.getItem(USER_ID_KEY);
if (savedUserId && USER_ID_PATTERN.test(savedUserId)) {
  state.userId = savedUserId;
  start();
} else {
  if (savedUserId) localStorage.removeItem(USER_ID_KEY);
  openUserDialog();
}

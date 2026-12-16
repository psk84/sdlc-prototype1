// 화면 요소 표와 알림 줄 (KAN-48 spec 2.1). app.js에서 옮김. 여러 보기가 같이 쓰는 조각도 여기 둔다.
import { CALL_CARD_TEXTS, CALL_PURPOSES, CALL_SPEAKERS } from "./messages.js";

const $ = (id) => document.getElementById(id);
export const el = {
  topbar: document.querySelector("header.topbar"),
  skipToInput: $("skip-to-input"),
  practiceBadge: $("practice-badge"),
  avatar: $("avatar"),
  avatarStatus: $("avatar-status"),
  userLabel: $("user-id-label"),
  changeUser: $("change-user"),
  conversationRail: $("conversation-rail"),
  toggleConversations: $("toggle-conversations"),
  newConversation: $("new-conversation"),
  conversationList: $("conversation-list"),
  moreConversations: $("more-conversations"),
  chatTitle: $("chat-title"),
  // KAN-48 spec 6.1: 빈 대화 화면과 해볼 만한 일.
  chatEmpty: $("chat-empty"),
  chatEmptyTitle: $("chat-empty-title"),
  ideaChips: $("idea-chips"),
  messageList: $("message-list"),
  streamList: $("stream-list"),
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
  // KAN-48 spec 3.6: 보기 탭과 보기.
  viewNav: $("view-nav"),
  viewTabs: document.querySelectorAll("#view-nav [role=tab]"),
  recordsBadge: $("records-badge"),
  recordsBadgeLabel: $("records-badge-label"),
  // KAN-48 spec 7.3: 알림과 기록 보기의 알림 칸.
  reminderNotice: $("reminder-notice"),
  upcomingTitle: $("upcoming-title"),
  upcomingReminders: $("upcoming-reminders"),
  remindersEmpty: $("reminders-empty"),
  recentTitle: $("recent-title"),
  recentReminders: $("recent-reminders"),
  recentRemindersEmpty: $("recent-reminders-empty"),
  // KAN-54 spec 8.1: 알림 받기 칸(앱 밖 알림).
  notifyTitle: $("notify-title"),
  pushTitle: $("push-title"),
  pushState: $("push-state"),
  pushToggle: $("push-toggle"),
  pushNotice: $("push-notice"),
  // KAN-54 spec 8.1·8.6: 알림 받기 칸(아침 브리핑).
  briefTitle: $("brief-title"),
  briefEnabled: $("brief-enabled"),
  briefEnabledText: $("brief-enabled-text"),
  briefTimeLabel: $("brief-time-label"),
  briefTime: $("brief-time"),
  briefSave: $("brief-save"),
  briefState: $("brief-state"),
  briefNotice: $("brief-notice"),
  // KAN-42 spec 5장: 이용 안내, 활동 기록(KAN-48 5c부터 "알림과 기록" 보기 안). KAN-36: 승인 영역.
  openGuide: $("open-guide"),
  openGuideFromIntro: $("open-guide-from-intro"),
  guideDialog: $("guide-dialog"),
  guideContent: $("guide-content"),
  closeGuide: $("close-guide"),
  activityNotice: $("activity-notice"),
  activityList: $("activity-list"),
  activityEmpty: $("activity-empty"),
  activityMore: $("activity-more"),
  approvalArea: $("approval-area"),
  approvalNotice: $("approval-notice"),
  approvalList: $("approval-list"),
  // KAN-56 spec 9.2: 통화 창.
  callPanel: $("call-panel"),
  callTitle: $("call-title"),
  callPractice: $("call-practice"),
  callStatus: $("call-status"),
  callLines: $("call-lines"),
  callSummary: $("call-summary"),
  callNotice: $("call-notice"),
  callHangup: $("call-hangup"),
  callTakeover: $("call-takeover"),
  callClose: $("call-close"),
  // KAN-56 spec 9.3: 통화 기록 칸과 한 건 창.
  callRecordsTitle: $("call-records-title"),
  callRecordsHelp: $("call-records-help"),
  callRecordsNotice: $("call-records-notice"),
  callList: $("call-list"),
  callEmpty: $("call-empty"),
  callMore: $("call-more"),
  callDialog: $("call-dialog"),
  callDialogTitle: $("call-dialog-title"),
  closeCallDialog: $("close-call-dialog"),
  callDialogCard: $("call-dialog-card"),
  callContentDeleted: $("call-content-deleted"),
  callDialogLines: $("call-dialog-lines"),
  callDialogSummary: $("call-dialog-summary"),
};

export function textElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

// ---- 알림 줄 ----
export function showNotice(text) {
  el.notice.textContent = text;
  el.notice.hidden = false;
}

export function clearNotice() {
  el.notice.textContent = "";
  el.notice.hidden = true;
}

// 할 일 오류는 #todo-notice에만 보인다 (KAN-13 spec 6.2).
export function showTodoNotice(text) {
  el.todoNotice.textContent = text;
  el.todoNotice.hidden = false;
}

export function clearTodoNotice() {
  el.todoNotice.textContent = "";
  el.todoNotice.hidden = true;
}

// ---- 대화 상자 위치 (KAN-48 spec 3.5, W-24) ----
// show()로 여는 창(이용 안내, 통화 기록)은 상단 바 아래 끝 + 8px에 연다. 상단 바 높이는 폭마다 달라 열 때마다
// 잰다. CSP가 style 속성을 막으므로 CSSOM으로 넣는다(2.2-4). --dialog-top은 CSS의 max-height가 쓴다.
export function placeBelowTopbar(dialog) {
  const top = `${Math.max(0, Math.round(el.topbar.getBoundingClientRect().bottom)) + 8}px`;
  dialog.style.top = top;
  dialog.style.setProperty("--dialog-top", top);
}

// ---- 통화 조각 (KAN-56 spec 9.1·9.2·9.3): 승인 카드, 통화 창, 통화 기록 창이 같이 쓴다 ----
// 카드 칸은 응답에 있는 것만 그린다. 통화 한 건 응답(5.4)에는 첫 문장·비용이 없다. 값은 textContent로 (POL-22).
export function callCard(call) {
  const purpose = CALL_PURPOSES[call.purpose] ?? call.purpose;
  const values = {
    phone: call.phone_number,
    callee: call.callee_name,
    purpose: `${purpose} · ${call.task}`,
    share: call.share.length ? call.share.map((s) => `${s.label}: ${s.value}`).join("\n") : CALL_CARD_TEXTS.shareNone,
    caller: call.caller_name ?? CALL_CARD_TEXTS.callerNone,
    opening: call.opening,
    estimate:
      call.estimated_cost_won === undefined
        ? undefined
        : CALL_CARD_TEXTS.estimate(call.expected_minutes, call.estimated_cost_won),
  };
  const card = document.createElement("dl");
  card.className = "call-card";
  for (const [field, name] of CALL_CARD_TEXTS.fields) {
    if (values[field] === undefined) continue;
    const dd = textElement("dd", null, values[field]);
    dd.dataset.field = field;
    card.append(textElement("dt", null, name), dd);
  }
  return card;
}

export function callLineItem(line) {
  const li = document.createElement("li");
  li.className = "call-line";
  li.dataset.seq = String(line.seq);
  li.dataset.speaker = line.speaker;
  li.append(
    textElement("span", "call-speaker", CALL_SPEAKERS[line.speaker] ?? line.speaker),
    textElement("span", "call-text", line.text),
  );
  return li;
}

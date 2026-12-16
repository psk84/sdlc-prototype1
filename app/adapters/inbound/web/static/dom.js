// 화면 요소 표와 알림 줄 (KAN-48 spec 2.1). app.js에서 옮김.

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

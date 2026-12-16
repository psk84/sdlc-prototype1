// 알림과 기록 보기의 알림 칸 (KAN-48 spec 7.3, 7.4): 다가오는 알림, 최근 알림, 10초 폴링, 새 알림 배지.
import { ApiError } from "./api.js";
import { el, textElement } from "./dom.js";
import { formatReminderTime, pruneSeen } from "./format.js";
import { REMINDER_STATE_LABELS, REMINDER_TEXTS } from "./messages.js";
import { api, handleError, hooks, state } from "./state.js";

export const REMINDER_POLL_MS = 10000; // SQ-3. 확인 작업 15초 + 10초 + 그리기 여유 = 30초 안
const SINCE_BACK_MS = 60000; // since = 앞서 받아들인 응답의 now − 60초 (커밋 전 경합 여유)
const SEEN_KEEP_MS = SINCE_BACK_MS + 60000; // 본 알림은 now − 120초까지 둔다 (KAN-55 spec 6.2, W-8)
const RECENT_MAX = 20;

// seq: 요청 순번(경합 가). since가 null이면 첫 읽기라 그때 온 fired는 새 알림으로 치지 않는다.
// seen: 이미 본 알림(todo_id와 fired_at → fired_at 밀리초). unseen: 배지 수. 모두 메모리에만 둔다 (W-16).
const rem = { seq: 0, since: null, loaded: false, upcoming: [], fired: [], seen: new Map(), unseen: 0 };
const poll = { run: 0, timer: null };
let clearing = null; // 끄기 요청 중인 할 일 id
let readFailed = false; // #reminder-notice가 읽기 실패 문구인지

const seenKey = (r) => `${r.todo_id} ${r.fired_at}`;

export function bindReminders() {
  el.upcomingTitle.textContent = REMINDER_TEXTS.upcoming;
  el.recentTitle.textContent = REMINDER_TEXTS.recent;
  el.remindersEmpty.textContent = REMINDER_TEXTS.upcomingEmpty;
  el.recentRemindersEmpty.textContent = REMINDER_TEXTS.recentEmpty;
  // 브라우저 탭이 숨으면 멈추고 다시 보이면 바로 한 번 읽고 이어 간다 (W-15).
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") stopReminderPolling();
    else startReminderPolling({ quiet: true });
  });
}

function showReminderNotice(text, fromRead) {
  el.reminderNotice.textContent = text;
  el.reminderNotice.hidden = false;
  readFailed = fromRead;
}

function clearReminderNotice() {
  el.reminderNotice.textContent = "";
  el.reminderNotice.hidden = true;
  readFailed = false;
}

// 응답을 받은 뒤 다음 회차를 건다(요청이 겹치지 않음, setInterval 아님). 폴링 실패는 조용히 넘긴다.
export function startReminderPolling({ quiet = false } = {}) {
  stopReminderPolling();
  if (state.userId === null || document.visibilityState === "hidden") return;
  const run = poll.run;
  const tick = async (quietRead) => {
    await loadReminders({ quiet: quietRead });
    if (run === poll.run) poll.timer = setTimeout(() => tick(true), REMINDER_POLL_MS);
  };
  tick(quiet);
}

export function stopReminderPolling() {
  poll.run += 1;
  clearTimeout(poll.timer);
  poll.timer = null;
}

// 사용자를 바꾸면 모두 비운다(늦은 응답은 seq와 generation으로 버림).
export function resetReminders() {
  stopReminderPolling();
  Object.assign(rem, { seq: rem.seq + 1, since: null, loaded: false, upcoming: [], fired: [], unseen: 0 });
  rem.seen = new Map();
  clearing = null;
  clearReminderNotice();
  renderReminders();
}

// GET v1/reminders 한 번. 폴링 회차와 다시 읽기(끄기·보내기·할 일 동작 뒤)가 같이 쓴다.
export async function loadReminders({ quiet = false } = {}) {
  const seq = ++rem.seq;
  const generation = state.generation;
  const first = rem.since === null;
  try {
    const data = await api.listReminders(rem.since);
    if (generation !== state.generation || seq !== rem.seq) return; // 버린 응답의 now는 쓰지 않는다
    rem.since = new Date(Date.parse(data.now) - SINCE_BACK_MS).toISOString();
    rem.loaded = true;
    rem.upcoming = data.upcoming;
    if (readFailed) clearReminderNotice();
    const fresh = first ? [] : data.fired.filter((r) => !rem.seen.has(seenKey(r)));
    for (const r of data.fired) rem.seen.set(seenKey(r), Date.parse(r.fired_at));
    mergeFired(data.fired, first ? null : fresh);
    if (fresh.length > 0 && state.view !== "records") rem.unseen += fresh.length;
    pruneSeen(rem.seen, data.now, SEEN_KEEP_MS); // 다시 오지 않을 것만 지운다. 개수는 다시 세지 않는다
    renderReminders();
    if (fresh.length > 0) await hooks.remindersFired(fresh.map((r) => r.conversation_id));
  } catch (error) {
    if (generation !== state.generation || seq !== rem.seq) return;
    if (quiet && !(error instanceof ApiError && error.code === "UNAUTHORIZED")) return;
    handleError(error, (text) => showReminderNotice(text, true));
  }
}

// 최근 알림은 화면이 모아 둔 목록이다(7.3, W-17). 첫 읽기는 서버 목록 그대로, 그 뒤로는 새 알림만 위에 붙이고
// 20개까지 둔다. 시간이 지났다고 빼지 않는다(서버의 24시간 창은 서버가 보내는 것에만 적용된다).
function mergeFired(items, fresh) {
  rem.fired = (fresh ? [...fresh.map((r) => ({ ...r, isNew: true })), ...rem.fired] : items).slice(0, RECENT_MAX);
}

// 배지는 "알림과 기록"에 들어가면 0, .is-new는 그 보기를 떠날 때 지운다 (W-16).
export function remindersViewChanged(previous, next) {
  if (next === "records") rem.unseen = 0;
  if (previous === "records") rem.fired = rem.fired.map((r) => ({ ...r, isNew: false }));
  renderReminders();
}

function reminderRow(r, at) {
  const li = document.createElement("li");
  li.className = "reminder-row";
  li.dataset.todoId = r.todo_id;
  li.append(
    textElement("span", "reminder-title", r.title),
    textElement("span", "reminder-time", formatReminderTime(at)),
  );
  return li;
}

function upcomingRow(r) {
  const li = reminderRow(r, r.remind_at);
  const button = textElement("button", "reminder-clear", REMINDER_TEXTS.clear);
  button.type = "button";
  button.setAttribute("aria-label", REMINDER_TEXTS.clearLabel(r.title));
  button.disabled = clearing !== null;
  button.addEventListener("click", () => clearUpcoming(r.todo_id));
  li.append(button);
  return li;
}

function firedRow(r) {
  const li = reminderRow(r, r.fired_at ?? r.remind_at);
  li.classList.add("fired");
  const label = REMINDER_STATE_LABELS.recent[r.state === "SENT" && r.late ? "LATE" : r.state] ?? r.state;
  li.append(textElement("span", "reminder-state", label));
  if (r.isNew) {
    li.classList.add("is-new");
    li.append(textElement("span", "reminder-new", REMINDER_TEXTS.newLabel));
  }
  return li;
}

// 10초마다 다시 그려도 다가오는 알림의 "끄기"에 있던 초점은 같은 줄로 돌린다.
function renderReminders() {
  const focused = document.activeElement?.closest?.("#upcoming-reminders li")?.dataset.todoId;
  el.upcomingReminders.replaceChildren(...rem.upcoming.map(upcomingRow));
  if (focused) focusUpcoming(focused);
  el.remindersEmpty.hidden = !rem.loaded || rem.upcoming.length > 0;
  el.recentReminders.replaceChildren(...rem.fired.map(firedRow));
  el.recentRemindersEmpty.hidden = !rem.loaded || rem.fired.length > 0;
  el.recordsBadge.textContent = rem.unseen > 0 ? String(rem.unseen) : "";
  el.recordsBadge.hidden = rem.unseen === 0;
  el.recordsBadgeLabel.textContent = rem.unseen > 0 ? ` ${REMINDER_TEXTS.newCount(rem.unseen)}` : "";
}

function focusUpcoming(todoId) {
  const button = el.upcomingReminders.querySelector(`li[data-todo-id="${CSS.escape(todoId)}"] button`);
  button?.focus();
  return Boolean(button);
}

// 다가오는 알림 "끄기" (7.3): 7.2와 같은 요청. 성공·404면 다가오는 알림, 할 일 목록, 오늘 요약을 다시
// 읽고 초점은 다음 줄의 "끄기", 없으면 앞 줄, 없으면 "다가오는 알림" 제목. 그 밖의 실패는 #reminder-notice에 문구만.
async function clearUpcoming(todoId) {
  if (clearing !== null) return;
  const generation = state.generation;
  const order = rem.upcoming.map((r) => r.todo_id);
  const index = order.indexOf(todoId);
  const after = [...order.slice(index + 1), ...order.slice(0, index).reverse()]; // 다음 줄, 앞 줄 (3.8)
  clearing = todoId;
  clearReminderNotice();
  renderReminders();
  let reload = true;
  try {
    await api.clearReminder(todoId);
  } catch (error) {
    if (generation !== state.generation) return;
    handleError(error, (text) => showReminderNotice(text, false));
    reload = error instanceof ApiError && error.code === "TODO_NOT_FOUND";
  } finally {
    if (generation === state.generation) clearing = null;
  }
  if (generation !== state.generation) return;
  if (!reload) {
    renderReminders();
    focusUpcoming(todoId);
    return;
  }
  await Promise.all([loadReminders(), hooks.refreshTodoAreaWhenFree()]); // 고치는 중인 입력값은 지킨다 (10.2 다)
  if (generation !== state.generation) return;
  renderReminders();
  if (!after.some(focusUpcoming)) el.upcomingTitle.focus();
}

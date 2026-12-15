// 할 일 보기: 오늘 요약, 할 일 탭·목록·고치기·지우기 (KAN-48 spec 2.1). app.js에서 옮김.
import { ApiError } from "./api.js";
import { clearTodoNotice, el, showTodoNotice, textElement } from "./dom.js";
import { formatReminderTime, repeatLabel } from "./format.js";
import { REMINDER_STATE_LABELS, REMINDER_TEXTS, messageFor } from "./messages.js";
import { MAX_TODO_TITLE_CHARS, api, guarded, hooks, state } from "./state.js";

// 기한 지남: OPEN이고 기한이 브리핑 today보다 이르다 (spec 6.2, 6.4). 날짜 문자열 비교(YYYY-MM-DD).
function isOverdue(todo) {
  return todo.status === "OPEN" && Boolean(todo.due_date) && state.today !== null && todo.due_date < state.today;
}

const EMPTY_TEXT = Object.freeze({ UPCOMING: "7일 안에 마감인 할 일이 없어요.", default: "할 일이 없어요." });

export function renderSummary() {
  el.todoSummary.hidden = state.userId === null;
  for (const group of ["overdue", "due_today", "rest"]) {
    const cell = el.todoSummary.querySelector(`[data-group="${group}"]`);
    cell.querySelector("strong").textContent = String(state.summary[group]);
    if (group === "overdue") cell.classList.toggle("alert", state.summary.overdue >= 1);
  }
}

export function renderTodos() {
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
      // 알림 표시는 탭·할 일 상태와 상관없이 reminder_state로 정한다. 고치는 중인 줄에는 없다 (KAN-48 spec 7.2).
      const reminder = REMINDER_STATE_LABELS.row[t.reminder_state];
      if (reminder) li.append(textElement("span", "reminder", `${reminder} ${formatReminderTime(t.remind_at)}`));
      if (mode === "confirm") {
        li.append(
          textElement("span", "confirm-text", "이 할 일을 지울까요?"),
          actionButton("confirm-delete", "지우기 확인"),
          actionButton("cancel-delete", "취소"),
        );
      } else {
        li.append(actionButton("edit", "고치기"), actionButton("delete", "지우기"));
      }
      if (t.reminder_state === "SCHEDULED") {
        const clear = actionButton("clear-reminder", REMINDER_TEXTS.clear);
        clear.setAttribute("aria-label", REMINDER_TEXTS.clearLabel(t.title));
        li.append(clear);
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

// ---- 할 일 ----
// 목록을 다시 그리면 고치기·확인 중인 줄은 보기로 돌아간다 (KAN-13 spec 6.1, AC9-5).
// 조회 실패 문구는 #todo-notice에 보인다 (KAN-25 R-7).
export async function loadTodos() {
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
export async function refreshTodoArea() {
  state.todoStale = false;
  await Promise.all([loadSummary(), loadTodos()]);
}

// 새 알림이 부르는 다시 읽기 (KAN-48 spec 7.4-5, 10.2 다). 줄을 고치는 중이거나 할 일 동작이 진행 중이면
// 다시 그리지 않고 표시만 해 두었다가 고치기를 끝내면(setTodoMode "view") 읽는다. 입력값을 지킨다 (POL-28).
export async function refreshTodoAreaWhenFree() {
  if (state.todoEdit || state.todoBusy) state.todoStale = true;
  else await refreshTodoArea();
}

function setTodoMode(id, mode) {
  clearTodoNotice();
  state.todoEdit = mode === "view" ? null : { id, mode };
  renderTodos();
  if (mode !== "view" || !state.todoStale) return;
  // 미뤄 둔 다시 읽기. 다시 그려 잃은 초점은 그 줄 고치기 버튼으로 돌린다 (KAN-25 R-10).
  refreshTodoArea().then(() => {
    if (document.activeElement === document.body) todoRowControl(id, 'button[data-action="edit"]')?.focus();
  });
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
// 알림 끄기 실패는 줄과 "끄기"가 남으므로 그 "끄기"로 돌린다(요청 중 잠겨 빠진 초점, KAN-48 Review R-1).
function focusFailedTodoRow(todoId, retry) {
  const mode = state.todoEdit && state.todoEdit.id === todoId ? state.todoEdit.mode : null;
  if (retry) todoRowControl(todoId, retry)?.focus();
  else if (mode === "edit") todoRowControl(todoId, 'input[name="title"]')?.focus();
  else if (mode === "confirm") todoRowControl(todoId, 'button[data-action="confirm-delete"]')?.focus();
}

// 고치기·지우기 취소: 보기 상태, 초점은 그 줄 고치기 버튼 (KAN-25 R-10).
export function cancelTodoMode(id) {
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
  await Promise.all([refreshTodoArea(), hooks.loadReminders()]); // + 다가오는 알림 (KAN-48 spec 10.1)
  if (generation === state.generation) renderTodos();
}

// 고치기·지우기 요청 결과 처리 (KAN-13 spec 6.1). 시작부터 다시 조회까지 todoBusy (KAN-25 R-9).
async function runTodoAction(row, work, { deletes = false, retry = null } = {}) {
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
      hooks.resetUser(messageFor("UNAUTHORIZED"));
      return;
    }
    showTodoNotice(messageFor(code));
    if (code === "TODO_NOT_FOUND") {
      rowGone = true;
      await refreshTodosAfterAction(generation, todoId);
    }
    // 그 밖의 실패는 고치기·확인 상태와 입력값을 그대로 둔다 (AC9-3).
  } finally {
    // 새 알림으로 미뤄 둔 다시 읽기는 동작이 끝날 때 고치는 줄이 없으면 바로 한다 (spec 7.4-5, Review R-1).
    if (generation === state.generation && state.todoStale && !state.todoEdit) await refreshTodoArea();
    // 다시 그리지 않고 버튼만 푼다. 실패로 남은 고치기 줄의 입력값을 지키기 위해서다.
    if (generation === state.generation) {
      setTodoBusy(false);
      // 다시 읽어 그 "끄기"가 없어졌으면 같은 줄 고치기, 줄도 없으면 지운 뒤 규칙 (spec 3.8, R-1).
      if (rowGone || (retry && !todoRowControl(todoId, retry))) focusAfterTodoAction(todoId, fallbackIds);
      else focusFailedTodoRow(todoId, retry);
    }
  }
}

export function saveTodo(row, todo) {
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

export function onTodoAction(button) {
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
    // 알림 끄기: 확인 없이 바로 (KAN-48 spec 7.2, W-14). 끝나면 고치기·지우기와 같이 다시 읽는다.
    case "clear-reminder":
      clearTodoNotice();
      runTodoAction(row, () => api.clearReminder(todo.id), { retry: 'button[data-action="clear-reminder"]' });
      break;
    case "confirm-delete":
      clearTodoNotice();
      runTodoAction(row, () => api.deleteTodo(todo.id), { deletes: true });
      break;
  }
}

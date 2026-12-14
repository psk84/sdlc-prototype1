// 활동 기록 (KAN-48 spec 2.1). app.js에서 옮김.
import { el, textElement } from "./dom.js";
import { formatKstDateTime } from "./format.js";
import { DECISION_PREFIXES, OUTCOME_LABELS, RISK_LABELS, toolLabel } from "./messages.js";
import { PAGE_SIZE, api, handleError, hooks, state } from "./state.js";

// 활동 기록 조회 실패 문구는 대화 상자 안 #activity-notice (KAN-42 spec 5.4).
function showActivityNotice(text) {
  el.activityNotice.textContent = text;
  el.activityNotice.hidden = false;
  renderActivity();
}

function clearActivityNotice() {
  el.activityNotice.textContent = "";
  el.activityNotice.hidden = true;
}

// ---- 활동 기록 보기 (KAN-42 spec 5.4, AC15-4) ----
function activityResult(item) {
  const outcome = OUTCOME_LABELS[item.outcome] ?? item.outcome;
  const prefix = DECISION_PREFIXES[item.decision];
  return prefix ? `${prefix} · ${outcome}` : outcome;
}

function activityRow(item) {
  const li = document.createElement("li");
  li.className = "activity-row";
  li.dataset.id = item.id;
  const details = [item.target_title ?? "대상 없음"];
  if (item.risk) details.push(RISK_LABELS[item.risk] ?? item.risk);
  details.push(formatKstDateTime(item.attempted_at));
  li.append(
    textElement("span", "activity-what", `${toolLabel(item.tool_name)} · ${activityResult(item)}`),
    textElement("span", "activity-detail", details.join(" · ")),
  );
  return li;
}

function renderActivity() {
  el.activityList.replaceChildren(...state.activityItems.map(activityRow));
  el.activityEmpty.hidden = !(state.activityLoaded && state.activityItems.length === 0);
  el.activityMore.hidden = state.activityCursor === null;
  el.activityMore.disabled = state.activityLoading;
}

export function openActivity() {
  if (state.userId === null) return;
  hooks.closeGuide();
  state.activityItems = [];
  state.activityCursor = null;
  state.activityLoaded = false;
  clearActivityNotice();
  renderActivity();
  if (!el.activityDialog.open) el.activityDialog.show();
  el.closeActivity.focus();
  loadActivities(null);
}

export function closeActivity() {
  state.activitySeq += 1;
  state.activityLoading = false;
  if (el.activityDialog.open) el.activityDialog.close();
}

// 활동 기록 한 쪽 읽기. cursor가 null이면 처음부터 (W-3). 닫았거나 사용자를 바꿨거나
// 더 새 요청이 있으면 응답을 버린다 (KAN-42 spec 5.4, I-21).
export async function loadActivities(cursor) {
  const seq = ++state.activitySeq;
  const generation = state.generation;
  const current = () => generation === state.generation && seq === state.activitySeq && el.activityDialog.open;
  state.activityLoading = true;
  renderActivity();
  try {
    const page = await api.listActivities(cursor, PAGE_SIZE);
    if (!current()) return;
    clearActivityNotice();
    state.activityItems = cursor ? [...state.activityItems, ...page.items] : page.items;
    state.activityCursor = page.next_cursor;
    state.activityLoaded = true;
  } catch (error) {
    if (!current()) return;
    handleError(error, showActivityNotice);
  } finally {
    if (seq === state.activitySeq) {
      state.activityLoading = false;
      renderActivity();
    }
  }
}

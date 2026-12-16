// 통화 창 (KAN-56 spec 9.2, 9.4~9.6): 진행 중이거나 방금 끝난 통화 하나. 대화 화면 승인 영역 바로 아래.
import { ApiError } from "./api.js";
import { el, textElement } from "./dom.js";
import { CALL_END_REASONS, CALL_SPEAKERS, CALL_STATUSES, CALL_TEXTS, messageFor } from "./messages.js";
import { api, hooks, state } from "./state.js";

const ACTIVE = new Set(["DIALING", "IN_PROGRESS", "TAKEN_OVER"]);
const RANK = { DIALING: 0, IN_PROGRESS: 1, TAKEN_OVER: 2, ENDED: 3 }; // 9.6 (나): 내려가는 응답은 상태를 바꾸지 않는다

// current: 창의 통화 { id, callee, status, endReason, conversationId, lines(seq → 줄), lastSeq, summary }
// busy: 끊기·내가 받기 요청 중(callBusy). 그동안 두 버튼을 막는다 (9.2, 9.6 다).
const call = { current: null, busy: false };

export function bindCall() {
  el.callPractice.textContent = CALL_TEXTS.practice;
  el.callHangup.textContent = CALL_TEXTS.hangup;
  el.callTakeover.textContent = CALL_TEXTS.takeover;
  el.callClose.textContent = CALL_TEXTS.close;
  el.callHangup.addEventListener("click", () => control("hangup"));
  el.callTakeover.addEventListener("click", () => control("takeover"));
  el.callClose.addEventListener("click", closeCall);
}

// 승인 결정 응답이나 기록 한 줄로 창을 연다. 같은 통화가 이미 열려 있으면 그대로 둔다.
export function openCall(item) {
  if (call.current?.id === item.id) return;
  call.current = {
    id: item.id,
    callee: item.callee_name,
    status: item.status,
    endReason: item.end_reason ?? null,
    conversationId: item.conversation_id,
    lines: new Map(),
    lastSeq: 0,
    summary: null,
  };
  call.busy = false;
  clearCallNotice();
  renderCall();
}

export function closeCall() {
  call.current = null;
  call.busy = false;
  clearCallNotice();
  renderCall();
}

// 사용자를 바꾸면 창을 닫는다(9.5). 늦은 응답은 state.generation으로 버린다 (9.6 라).
export const resetCall = closeCall;

// 서버 응답(목록 한 줄 모양 또는 한 건)을 창에 합친다. 상태 순위가 내려가면 상태는 그대로 둔다 (9.6 나).
function applyCall(data) {
  const c = call.current;
  if (RANK[data.status] >= RANK[c.status]) {
    c.status = data.status;
    c.endReason = data.end_reason ?? null;
  }
  for (const line of data.lines ?? []) c.lines.set(line.seq, line);
  if (data.last_seq !== undefined) c.lastSeq = Math.max(c.lastSeq, data.last_seq);
  if (data.summary) c.summary = data.summary;
}

// 끊기·내가 받기 (spec 5.5·5.6, 9.5): 응답으로 창 상태를 바꾼다. 409 이미 끝남은 그 문구를 보인다 (9.6 다).
async function control(kind) {
  const c = call.current;
  if (!c || call.busy || state.userId === null) return;
  const generation = state.generation;
  call.busy = true;
  clearCallNotice();
  renderCall();
  try {
    const data = kind === "hangup" ? await api.hangUpCall(c.id) : await api.takeOverCall(c.id);
    if (generation !== state.generation || call.current !== c) return;
    applyCall(data);
  } catch (error) {
    if (generation !== state.generation || call.current !== c) return;
    const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
    if (code === "UNAUTHORIZED") {
      hooks.resetUser(messageFor(code));
      return;
    }
    showCallNotice(messageFor(code));
  } finally {
    if (generation === state.generation && call.current === c) {
      call.busy = false;
      renderCall();
    }
  }
}

function showCallNotice(text) {
  el.callNotice.textContent = text;
  el.callNotice.hidden = false;
}

function clearCallNotice() {
  el.callNotice.textContent = "";
  el.callNotice.hidden = true;
}

function lineItem(line) {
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

// 9.4 표: 상태 문구, 버튼 보임·막힘, 요약.
function renderCall() {
  const c = call.current;
  el.callPanel.hidden = c === null;
  if (c === null) {
    el.callLines.replaceChildren();
    return;
  }
  const ended = c.status === "ENDED";
  el.callTitle.textContent = CALL_TEXTS.title(c.callee);
  el.callStatus.textContent = ended
    ? CALL_TEXTS.ended(CALL_END_REASONS[c.endReason] ?? c.endReason ?? "")
    : (CALL_STATUSES[c.status] ?? c.status);
  el.callHangup.hidden = !ACTIVE.has(c.status);
  el.callTakeover.hidden = c.status !== "DIALING" && c.status !== "IN_PROGRESS";
  el.callClose.hidden = !ended;
  el.callHangup.disabled = call.busy;
  el.callTakeover.disabled = call.busy;
  const before = el.callLines.childElementCount;
  el.callLines.replaceChildren(...[...c.lines.values()].sort((a, b) => a.seq - b.seq).map(lineItem));
  if (el.callLines.childElementCount > before) el.callLines.scrollTop = el.callLines.scrollHeight;
  el.callSummary.textContent = c.summary ?? "";
  el.callSummary.hidden = !c.summary;
}

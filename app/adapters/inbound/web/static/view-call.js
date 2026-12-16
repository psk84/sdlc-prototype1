// 통화 창 (KAN-56 spec 9.2, 9.4~9.6): 진행 중이거나 방금 끝난 통화 하나. 대화 화면 승인 영역 바로 아래.
import { ApiError } from "./api.js";
import { callLineItem, el } from "./dom.js";
import { CALL_END_REASONS, CALL_STATUSES, CALL_TEXTS, messageFor } from "./messages.js";
import { api, hooks, state } from "./state.js";

export const CALL_POLL_MS = 2000; // spec 8장 (SQ-1)
const ACTIVE = new Set(["DIALING", "IN_PROGRESS", "TAKEN_OVER"]);
const RANK = { DIALING: 0, IN_PROGRESS: 1, TAKEN_OVER: 2, ENDED: 3 }; // 9.6 (나): 내려가는 응답은 상태를 바꾸지 않는다

// current: 창의 통화 { id, callee, status, endReason, conversationId, lines(seq → 줄), lastSeq, summary, endRead }
// endRead: 끝난 상태를 통화 한 건 응답(GET)으로 한 번 읽었는지. 끊기 응답에는 요약이 없어 그 읽기가 필요하다.
// busy: 끊기·내가 받기 요청 중(callBusy). 그동안 두 버튼을 막는다 (9.2, 9.6 다).
const call = { current: null, busy: false };
// 폴링 (spec 8장): run은 회차 묶음 번호, seq는 요청 순번(9.6 가: 마지막 요청의 응답만 쓴다).
const poll = { run: 0, seq: 0, timer: null };

export function bindCall() {
  el.callPractice.textContent = CALL_TEXTS.practice;
  el.callHangup.textContent = CALL_TEXTS.hangup;
  el.callTakeover.textContent = CALL_TEXTS.takeover;
  el.callClose.textContent = CALL_TEXTS.close;
  el.callHangup.addEventListener("click", () => control("hangup"));
  el.callTakeover.addEventListener("click", () => control("takeover"));
  el.callClose.addEventListener("click", closeCall);
  // 브라우저 탭이 숨으면 멈추고 다시 보이면 바로 한 번 읽고 이어 간다 (spec 8장).
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") stopCallPolling();
    else if (needsPoll(call.current)) startCallPolling();
  });
}

// 화면을 열 때와 사용자를 바꿀 때 진행 중 통화를 찾는다 (9.2). 첫 항목이 진행 중이면 창을 연다.
export async function findActiveCall() {
  const generation = state.generation;
  try {
    const item = (await api.listCalls(1)).items[0];
    if (generation !== state.generation || !ACTIVE.has(item?.status)) return;
    if (!ACTIVE.has(call.current?.status)) openCall(item);
  } catch (error) {
    if (generation === state.generation) quietError(error);
  }
}

// 폴링·찾기 실패는 조용히 넘기고 다음 회차에 다시 읽는다(리마인더 폴링과 같음). ID 오류만 처리한다.
function quietError(error) {
  if (error instanceof ApiError && error.code === "UNAUTHORIZED") hooks.resetUser(messageFor(error.code));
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
    endRead: false,
  };
  call.busy = false;
  clearCallNotice();
  renderCall();
  startCallPolling();
}

export function closeCall() {
  stopCallPolling();
  call.current = null;
  call.busy = false;
  clearCallNotice();
  renderCall();
}

// 사용자를 바꾸면 창을 닫는다(9.5). 늦은 응답은 state.generation으로 버린다 (9.6 라).
export const resetCall = closeCall;

// 진행 중이거나, 끝났지만 끝난 뒤의 한 건 응답을 아직 받지 못했으면(그 폴링이 실패했거나 탭이 숨어 멈춤) 폴링한다.
// 그래서 끝난 뒤의 읽기가 실패해도 다음 회차·다시 보일 때 요약을 받는다 (리뷰 12a S-1).
function needsPoll(c) {
  return c != null && (ACTIVE.has(c.status) || (c.status === "ENDED" && !c.endRead));
}

// 응답을 받은 뒤 다음 회차를 건다(요청이 겹치지 않음). 끝난 통화는 한 번 읽고 멈춘다.
function startCallPolling() {
  stopCallPolling();
  if (call.current === null || document.visibilityState === "hidden") return;
  const run = poll.run;
  const tick = async () => {
    await pollCall();
    if (run === poll.run && needsPoll(call.current)) poll.timer = setTimeout(tick, CALL_POLL_MS);
  };
  tick();
}

function stopCallPolling() {
  poll.run += 1;
  clearTimeout(poll.timer);
  poll.timer = null;
}

// GET v1/calls/{id}?after_seq= 한 번 (spec 5.4). 새 줄만 받아 seq로 합친다.
async function pollCall() {
  const c = call.current;
  if (c === null) return;
  const seq = ++poll.seq;
  const generation = state.generation;
  try {
    const data = await api.getCall(c.id, c.lastSeq);
    if (generation !== state.generation || call.current !== c || seq !== poll.seq) return;
    applyCall(c, data);
    if (c.status === "ENDED" && data.status === "ENDED") c.endRead = true;
  } catch (error) {
    if (generation === state.generation && call.current === c) quietError(error);
  }
}

// 서버 응답(목록 한 줄 모양 또는 한 건)을 창에 합친다. 상태 순위가 내려가면 상태는 그대로 둔다 (9.6 나).
// 진행 중에서 끝남으로 바뀌면 대화 메시지(요약 알림)를 다시 읽는다 (9.5).
function applyCall(c, data) {
  const wasActive = ACTIVE.has(c.status);
  if (RANK[data.status] >= RANK[c.status]) {
    c.status = data.status;
    c.endReason = data.end_reason ?? null;
  }
  for (const line of data.lines ?? []) c.lines.set(line.seq, line);
  if (data.last_seq !== undefined) c.lastSeq = Math.max(c.lastSeq, data.last_seq);
  if (data.summary) c.summary = data.summary;
  renderCall();
  if (wasActive && c.status === "ENDED") hooks.callEnded(c.conversationId);
}

// 끊기·내가 받기 (spec 5.5·5.6, 9.5): 응답으로 창 상태를 바꾸고 바로 한 번 폴링한다.
// 409 이미 끝남은 그 문구를 보이고 한 번 폴링한다 (9.6 다). 그 밖의 실패는 문구만, 상태 그대로.
async function control(kind) {
  const c = call.current;
  if (!c || call.busy || state.userId === null) return;
  const generation = state.generation;
  const mine = () => generation === state.generation && call.current === c;
  let again = false;
  call.busy = true;
  clearCallNotice();
  renderCall();
  try {
    const data = kind === "hangup" ? await api.hangUpCall(c.id) : await api.takeOverCall(c.id);
    if (!mine()) return;
    applyCall(c, data);
    again = true;
  } catch (error) {
    if (!mine()) return;
    const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
    if (code === "UNAUTHORIZED") {
      hooks.resetUser(messageFor(code));
      return;
    }
    showCallNotice(messageFor(code));
    again = code === "CALL_ALREADY_ENDED";
  } finally {
    if (mine()) {
      call.busy = false;
      renderCall();
    }
  }
  if (again) startCallPolling();
}

function showCallNotice(text) {
  el.callNotice.textContent = text;
  el.callNotice.hidden = false;
}

function clearCallNotice() {
  el.callNotice.textContent = "";
  el.callNotice.hidden = true;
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
  el.callLines.replaceChildren(...[...c.lines.values()].sort((a, b) => a.seq - b.seq).map(callLineItem));
  if (el.callLines.childElementCount > before) el.callLines.scrollTop = el.callLines.scrollHeight;
  el.callSummary.textContent = c.summary ?? "";
  el.callSummary.hidden = !c.summary;
}

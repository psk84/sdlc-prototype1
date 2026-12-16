// 통화 기록 (KAN-56 spec 9.3): "알림과 기록" 보기의 통화 목록과 한 건 창. 목록에는 번호가 없고(5.3),
// 번호·받아쓰기·요약은 줄을 눌러 연 창에서만 GET v1/calls/{id} 한 번으로 본다(5.4, 열람 기록 한 줄).
import { callCard, callLineItem, el, placeBelowTopbar, textElement } from "./dom.js";
import { formatCallTime } from "./format.js";
import {
  CALL_CARD_TEXTS,
  CALL_END_REASONS,
  CALL_PURPOSES,
  CALL_RECORD_TEXTS,
  CALL_STATUSES,
  CALL_TEXTS,
} from "./messages.js";
import { PAGE_SIZE, api, handleError, state } from "./state.js";

// seq: 목록 요청 순번(처음부터 읽기와 더 보기가 함께 씀, 늦은 응답은 버림). dialogSeq: 한 건 창 요청 순번.
const rec = { items: [], cursor: null, loaded: false, loading: false, seq: 0, dialogSeq: 0, opener: null };

export function bindCallRecords() {
  el.callRecordsTitle.textContent = CALL_RECORD_TEXTS.title;
  el.callRecordsHelp.textContent = CALL_RECORD_TEXTS.help;
  el.callEmpty.textContent = CALL_RECORD_TEXTS.empty;
  el.callMore.textContent = CALL_RECORD_TEXTS.more;
  el.callContentDeleted.textContent = CALL_RECORD_TEXTS.deleted;
  el.closeCallDialog.textContent = CALL_RECORD_TEXTS.close;
  el.closeCallDialog.setAttribute("aria-label", CALL_RECORD_TEXTS.closeLabel);
  el.callMore.addEventListener("click", () => {
    if (!rec.loading && rec.cursor !== null) loadCallRecords(rec.cursor);
  });
  el.callList.addEventListener("click", (event) => {
    const button = event.target.closest("button.call-open");
    if (button) openCallRecord(button.closest("li.call-row").dataset.callId, button);
  });
  el.closeCallDialog.addEventListener("click", closeCallDialog);
  // show()로 연 창은 브라우저가 Esc로 닫지 않으므로 직접 닫는다 (이용 안내와 같음).
  el.callDialog.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    closeCallDialog();
  });
}

function showRecordsNotice(text) {
  el.callRecordsNotice.textContent = text;
  el.callRecordsNotice.hidden = false;
}

function clearRecordsNotice() {
  el.callRecordsNotice.textContent = "";
  el.callRecordsNotice.hidden = true;
}

// 상태 문구는 통화 창(9.4)과 같다. 끝난 통화는 "끝남 · {끝난 까닭}".
function statusText(item) {
  if (item.status === "ENDED") return CALL_TEXTS.ended(CALL_END_REASONS[item.end_reason] ?? item.end_reason ?? "");
  return CALL_STATUSES[item.status] ?? item.status;
}

function callRow(item) {
  const li = document.createElement("li");
  li.className = "call-row";
  li.dataset.callId = item.id;
  if (item.practice) li.append(textElement("span", "call-practice-badge", CALL_CARD_TEXTS.practice));
  const button = document.createElement("button");
  button.type = "button";
  button.className = "call-open";
  const purpose = CALL_PURPOSES[item.purpose] ?? item.purpose;
  button.append(
    textElement("span", "call-what", CALL_RECORD_TEXTS.row(item.callee_name, purpose, statusText(item))),
    textElement("span", "call-time", formatCallTime(item.placed_at)),
  );
  li.append(button);
  return li;
}

function renderCallRecords() {
  el.callList.replaceChildren(...rec.items.map(callRow));
  el.callEmpty.hidden = !(rec.loaded && rec.items.length === 0);
  el.callMore.hidden = rec.cursor === null;
  el.callMore.disabled = rec.loading;
}

// 기록 보기를 열 때, 그리고 통화가 끝났을 때 처음부터 다시 읽는다 (9.3, 9.5).
export function openCallRecords() {
  if (state.userId === null) return;
  clearRecordsNotice();
  loadCallRecords(null);
}

// 보기를 떠나거나 사용자를 바꾸면 늦은 응답을 버리고 창을 닫는다.
export function closeCallRecords() {
  rec.seq += 1;
  rec.loading = false;
  closeCallDialog();
}

// 사용자를 바꾸면 닫은 창에 남은 앞 사용자의 번호·받아쓰기·요약도 지운다(통화 창이 줄을 지우는 것과 같음).
export function resetCallRecords() {
  closeCallRecords();
  el.callDialogTitle.textContent = "";
  el.callDialogCard.replaceChildren();
  el.callDialogLines.replaceChildren();
  el.callDialogSummary.textContent = "";
  Object.assign(rec, { items: [], cursor: null, loaded: false });
  clearRecordsNotice();
  renderCallRecords();
}

// GET v1/calls 한 쪽. cursor가 null이면 처음부터. 보기를 떠났거나 사용자를 바꿨거나 더 새 요청이 있으면
// 응답을 버린다(9.6 가·라와 같은 꼴). 처음부터 읽은 응답이 앞서 붙인 더 보기 줄을 덮는다.
export async function loadCallRecords(cursor) {
  const seq = ++rec.seq;
  const generation = state.generation;
  const current = () => generation === state.generation && seq === rec.seq && state.view === "records";
  rec.loading = true;
  renderCallRecords();
  try {
    const page = await api.listCalls(PAGE_SIZE, cursor);
    if (!current()) return;
    clearRecordsNotice();
    rec.items = cursor ? [...rec.items, ...page.items] : page.items;
    rec.cursor = page.next_cursor;
    rec.loaded = true;
  } catch (error) {
    if (!current()) return;
    handleError(error, showRecordsNotice);
  } finally {
    if (seq === rec.seq) {
      rec.loading = false;
      renderCallRecords();
    }
  }
}

// 줄을 누르면 GET v1/calls/{id}를 한 번 부르고 응답으로 창을 채워 연다. 나중에 누른 줄의 응답만 쓴다.
async function openCallRecord(callId, opener) {
  const seq = ++rec.dialogSeq;
  const generation = state.generation;
  clearRecordsNotice();
  try {
    const call = await api.getCall(callId, 0);
    if (generation !== state.generation || seq !== rec.dialogSeq || state.view !== "records") return;
    fillCallDialog(call);
    rec.opener = opener;
    if (!el.callDialog.open) {
      placeBelowTopbar(el.callDialog);
      el.callDialog.show();
    }
    el.closeCallDialog.focus();
  } catch (error) {
    if (generation === state.generation && seq === rec.dialogSeq) handleError(error, showRecordsNotice);
  }
}

// 9.3: 제목, 승인 카드와 같은 칸(응답에 있는 칸만, 번호 포함), 받아쓰기, 요약. 지운 통화는 안내 한 줄.
function fillCallDialog(call) {
  el.callDialogTitle.textContent = CALL_RECORD_TEXTS.dialogTitle(call.callee_name);
  el.callDialogCard.replaceChildren(callCard(call));
  el.callContentDeleted.hidden = !call.content_deleted;
  el.callDialogLines.replaceChildren(...[...call.lines].sort((a, b) => a.seq - b.seq).map(callLineItem));
  el.callDialogLines.hidden = call.lines.length === 0;
  el.callDialogSummary.textContent = call.summary ?? "";
  el.callDialogSummary.hidden = !call.summary;
}

export function closeCallDialog() {
  rec.dialogSeq += 1;
  if (!el.callDialog.open) return;
  el.callDialog.close();
  if (rec.opener?.isConnected) rec.opener.focus();
  rec.opener = null;
}

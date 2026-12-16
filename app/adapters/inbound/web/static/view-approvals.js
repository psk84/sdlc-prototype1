// 승인 영역 (KAN-48 spec 2.1). app.js에서 옮김.
import { ApiError } from "./api.js";
import { el, textElement } from "./dom.js";
import { formatKstDateTime } from "./format.js";
import { APPROVAL_CHOICES, CALL_CARD_TEXTS, CALL_PURPOSES, messageFor, toolLabel } from "./messages.js";
import { api, guarded, hooks, state } from "./state.js";

// 승인 오류는 승인 영역 안 #approval-notice에 보인다. 문구가 있으면 영역도 보인다.
function showApprovalNotice(text) {
  el.approvalNotice.textContent = text;
  el.approvalNotice.hidden = false;
  renderApprovals();
}

export function clearApprovalNotice() {
  el.approvalNotice.textContent = "";
  el.approvalNotice.hidden = true;
}

// ---- 승인 영역 (KAN-36 AC16-10, spec 5.1·5.2) ----
// 대화 밖에 결정 전 승인 요청을 보인다: 무엇을(도구 이름), 어떤 할 일에(제목), 언제(요청·만료 시각).
// 요청이 없고 문구도 없으면 영역을 숨긴다.
export function renderApprovals() {
  const rows = state.approvals.map((a) => {
    const li = document.createElement("li");
    li.className = "approval-row";
    li.dataset.id = a.id;
    li.append(
      textElement("span", "approval-what", `${toolLabel(a.tool_name)} · ${a.target_title ?? "대상 없음"}`),
      textElement(
        "span",
        "approval-time",
        `요청 ${formatKstDateTime(a.created_at)} · ${formatKstDateTime(a.expires_at)}까지`,
      ),
    );
    if (a.kind === "CALL" && a.call) {
      li.dataset.kind = "CALL";
      if (a.call.practice) li.prepend(textElement("span", "call-practice-badge", CALL_CARD_TEXTS.practice));
      li.append(callCard(a.call));
    }
    const actions = document.createElement("div");
    actions.className = "approval-actions";
    // 버튼은 응답의 choices에서 만든다(통화는 "한 번 허용"·"거부" 둘, KAN-56 spec 9.1). 글자는 기존 표.
    const choices = a.choices ?? APPROVAL_CHOICES.map(([choice]) => choice);
    for (const [choice, label] of APPROVAL_CHOICES.filter(([c]) => choices.includes(c))) {
      const button = textElement("button", "approval-choice", label);
      button.type = "button";
      button.dataset.choice = choice;
      actions.append(button);
    }
    li.append(actions);
    return li;
  });
  el.approvalList.replaceChildren(...rows);
  el.approvalArea.hidden = state.userId === null || (rows.length === 0 && el.approvalNotice.hidden);
  applyApprovalBusy();
}

// 통화 승인 카드의 칸 (KAN-56 spec 9.1). 값은 모두 textContent로 넣는다 (POL-22).
function callCard(call) {
  const purpose = CALL_PURPOSES[call.purpose] ?? call.purpose;
  const values = {
    phone: call.phone_number,
    callee: call.callee_name,
    purpose: `${purpose} · ${call.task}`,
    share: call.share.length ? call.share.map((s) => `${s.label}: ${s.value}`).join("\n") : CALL_CARD_TEXTS.shareNone,
    caller: call.caller_name ?? CALL_CARD_TEXTS.callerNone,
    opening: call.opening,
    estimate: CALL_CARD_TEXTS.estimate(call.expected_minutes, call.estimated_cost_won),
  };
  const card = document.createElement("dl");
  card.className = "call-card";
  for (const [field, name] of CALL_CARD_TEXTS.fields) {
    const dd = textElement("dd", null, values[field]);
    dd.dataset.field = field;
    card.append(textElement("dt", null, name), dd);
  }
  return card;
}

function applyApprovalBusy() {
  for (const button of el.approvalList.querySelectorAll("button[data-choice]")) button.disabled = state.approvalBusy;
}

function setApprovalBusy(busy) {
  state.approvalBusy = busy;
  applyApprovalBusy();
}

// ---- 승인 요청 (KAN-36) ----
// 결정 전 승인 요청 목록을 다시 읽는다. 늦게 온 이전 응답은 순번으로 버린다.
export async function loadApprovals() {
  const seq = ++state.approvalSeq;
  await guarded(async (current) => {
    const data = await api.listApprovals();
    if (!current() || seq !== state.approvalSeq) return;
    state.approvals = data.items;
    renderApprovals();
  }, (text) => {
    if (seq === state.approvalSeq) showApprovalNotice(text);
  });
}

// 승인 결정 (KAN-36 spec 5.2). 성공하면 알림을 붙이고 승인 목록과 할 일 영역을 다시 읽는다.
// 404·409(이미 결정)는 문구를 보이고 승인 목록을 다시 읽는다. 그 밖의 실패(답하는 중 409, 503 등)는
// 문구만 보이고 요청을 그대로 둔다 (W-4: 서버에서도 결정 전으로 남는다).
export async function decideApproval(approvalId, choice) {
  if (state.approvalBusy || state.userId === null) return;
  const generation = state.generation;
  clearApprovalNotice();
  setApprovalBusy(true);
  let decided = false;
  const kind = state.approvals.find((a) => a.id === approvalId)?.kind;
  let reload = false;
  try {
    const result = await api.decideApproval(approvalId, choice);
    if (generation !== state.generation) return;
    decided = true;
    reload = true;
    state.approvals = state.approvals.filter((a) => a.id !== approvalId);
    renderApprovals();
    hooks.appendNoticeMessage(result);
    // 통화 승인 (KAN-56 spec 9.1): 걸었으면 통화 창을 열고, 막혔으면 응답 알림(6.7)을 승인 영역에 보인다.
    const call = result.approval.call;
    if (call?.status === "DIALING" || call?.status === "IN_PROGRESS") {
      hooks.openCall({ ...call, conversation_id: result.approval.conversation_id });
    } else if (call?.status === "BLOCKED") showApprovalNotice(result.notice_message.content);
  } catch (error) {
    if (generation !== state.generation) return;
    const code = error instanceof ApiError ? error.code : "INTERNAL_ERROR";
    if (code === "UNAUTHORIZED") {
      hooks.resetUser(messageFor("UNAUTHORIZED"));
      return;
    }
    showApprovalNotice(messageFor(code));
    reload = code === "APPROVAL_NOT_FOUND" || code === "APPROVAL_ALREADY_DECIDED";
  } finally {
    if (generation === state.generation) setApprovalBusy(false);
  }
  const work = [];
  if (reload) work.push(loadApprovals());
  if (decided) work.push(hooks.refreshTodoArea(), hooks.loadReminders()); // + 다가오는 알림 (KAN-48 spec 10.1)
  if (decided && kind === "CALL") work.push(hooks.findActiveCall()); // 통화 창 (KAN-56 spec 9.5)
  await Promise.all(work);
}

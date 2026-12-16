// /v1 API 호출 래퍼 (KAN-10 spec 3.2, 3.3, KAN-13 spec 6장). 모든 요청에 X-User-Id 헤더를 붙인다 (POL-21).
// 경로는 페이지 기준 상대 경로(v1/...)라 /<서비스>/ 접두사 아래에서도 동작한다.
import { messageFor } from "./messages.js";

export const NETWORK_ERROR = "NETWORK_ERROR";

export class ApiError extends Error {
  constructor(code, status) {
    super(messageFor(code));
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

export function createApi(getUserId) {
  // stream: 스트리밍 보내기(KAN-48 spec 5.3-1). 200이면 몸통을 읽지 않고 응답을 그대로 돌려주고,
  // 아니면 다른 요청과 같이 JSON 오류를 ApiError로 던진다. stream.signal로 끊는다(5.3-10).
  async function request(method, path, body, stream) {
    const headers = { "X-User-Id": getUserId() };
    const init = { method, headers, signal: stream?.signal };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch {
      throw new ApiError(NETWORK_ERROR, 0);
    }
    if (stream && response.status === 200) return response;
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) {
      const code = data && data.error && typeof data.error.code === "string" ? data.error.code : "INTERNAL_ERROR";
      throw new ApiError(code, response.status);
    }
    return data;
  }

  return {
    listConversations(offset = 0, limit = 20) {
      return request("GET", `v1/conversations?limit=${limit}&offset=${offset}`);
    },
    createConversation() {
      return request("POST", "v1/conversations", {});
    },
    listMessages(conversationId) {
      return request("GET", `v1/conversations/${encodeURIComponent(conversationId)}/messages`);
    },
    streamMessage(conversationId, content, signal) {
      const path = `v1/conversations/${encodeURIComponent(conversationId)}/messages/stream`;
      return request("POST", path, { content }, { signal });
    },
    listTodos(status) {
      const query = status ? `?status=${encodeURIComponent(status)}` : "";
      return request("GET", `v1/todos${query}`);
    },
    // KAN-13 spec 5장. changes에는 바꾼 필드만 넣는다 (due_date: null = 기한 지우기).
    updateTodo(todoId, changes) {
      return request("PATCH", `v1/todos/${encodeURIComponent(todoId)}`, changes);
    },
    // 알림 끄기 (KAN-48 spec 7.2, Q-29). 화면은 시각을 정하지 않고 끄기만 한다.
    clearReminder(todoId) {
      return request("PATCH", `v1/todos/${encodeURIComponent(todoId)}`, { remind_at: null });
    },
    // 성공은 204, 본문 없음 → null을 돌려준다.
    deleteTodo(todoId) {
      return request("DELETE", `v1/todos/${encodeURIComponent(todoId)}`);
    },
    // KAN-28 spec 5장, 6.1. { today, overdue: {count, items, more}, due_today: {...}, rest: {count} }
    getBriefing() {
      return request("GET", "v1/todos/briefing");
    },
    // KAN-28 spec 5장, 6.2. { today, until, items } (items는 서버 순서 그대로)
    listUpcoming() {
      return request("GET", "v1/todos/upcoming");
    },
    // KAN-47 spec 5.4. { items: [{ id, title, prompt }] } (늘 3개)
    listIdeas() {
      return request("GET", "v1/ideas");
    },
    // KAN-47 spec 5.3. { now, upcoming, fired }. since의 "+"는 질의에서 공백이 되므로 늘 인코딩한다.
    listReminders(since) {
      return request("GET", since ? `v1/reminders?since=${encodeURIComponent(since)}` : "v1/reminders");
    },
    // KAN-42 spec 4장. { items, next_cursor } (최근 것부터). cursor는 앞 응답의 next_cursor.
    listActivities(cursor, limit = 20) {
      const query = cursor ? `&cursor=${encodeURIComponent(cursor)}` : "";
      return request("GET", `v1/activities?limit=${limit}${query}`);
    },
    // KAN-36 spec 5.1. { items } (결정 전 승인 요청, 최근 것부터, 최대 20개)
    listApprovals() {
      return request("GET", "v1/approvals?status=PENDING");
    },
    // KAN-54 spec 4.1. { available, public_key, subscriptions: [{ id, created_at }] }
    getPush() {
      return request("GET", "v1/push");
    },
    // KAN-54 spec 4.2. 몸통은 브라우저 PushSubscription.toJSON() 그대로. { id, created_at }
    subscribePush(subscription) {
      return request("POST", "v1/push/subscriptions", subscription);
    },
    // KAN-54 spec 4.3. 성공은 204 → null. 없거나 다른 사용자의 것이면 404.
    deletePushSubscription(subscriptionId) {
      return request("DELETE", `v1/push/subscriptions/${encodeURIComponent(subscriptionId)}`);
    },
    // KAN-54 spec 4.4. { enabled, time("HH:MM") }
    getMorningBrief() {
      return request("GET", "v1/morning-brief");
    },
    saveMorningBrief(enabled, time) {
      return request("PUT", "v1/morning-brief", { enabled, time });
    },
    // KAN-56 spec 5.3. { items, next_cursor } (걸기 시작한 통화, 최근 것부터). cursor는 앞 응답의 next_cursor.
    listCalls(limit, cursor) {
      const query = cursor ? `&cursor=${encodeURIComponent(cursor)}` : "";
      return request("GET", `v1/calls?limit=${limit}${query}`);
    },
    // KAN-56 spec 5.4. after_seq보다 뒤 줄만 { ..., lines, last_seq, summary }. 볼 때마다 열람 기록이 남는다.
    getCall(callId, afterSeq) {
      return request("GET", `v1/calls/${encodeURIComponent(callId)}?after_seq=${afterSeq}`);
    },
    // KAN-56 spec 5.5·5.6. 통화 기록 목록 한 줄 모양 { id, status, end_reason, ... }
    hangUpCall(callId) {
      return request("POST", `v1/calls/${encodeURIComponent(callId)}/hangup`);
    },
    takeOverCall(callId) {
      return request("POST", `v1/calls/${encodeURIComponent(callId)}/takeover`);
    },
    // KAN-36 spec 5.2. { approval, notice_message }
    decideApproval(approvalId, choice) {
      return request("POST", `v1/approvals/${encodeURIComponent(approvalId)}/decision`, { choice });
    },
  };
}

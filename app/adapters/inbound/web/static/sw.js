// 서비스 워커 (KAN-54 spec 8.4). ES 모듈이 아닌 보통 스크립트라 모든 브라우저의 서비스 워커가 받는다.
// 범위는 static/이다. 화면 API를 부르지 않고(X-User-Id 없음) 받은 푸시를 알림으로 보이기만 한다.
// install에서 skipWaiting, activate에서 clients.claim은 하지 않는다(범위 밖 화면을 다루지 않음).
"use strict";

const AIBO_DEFAULT_TITLE = "AI 비서 알림";

// 푸시 페이로드(서버 PushMessage.payload)를 알림 제목과 선택 사항으로. 칸이 모자라면 기본 알림.
function aiboNotification(data) {
  const fields = ["title", "body", "tag", "conversation_id"];
  if (data === null || typeof data !== "object" || !fields.every((f) => typeof data[f] === "string")) {
    return { title: AIBO_DEFAULT_TITLE, options: { body: "", data: {} } };
  }
  return {
    title: data.title,
    options: { body: data.body, tag: data.tag, data: { conversation_id: data.conversation_id } },
  };
}

// 화면 주소: 범위(…/static/)의 한 단계 위. 경로 접두사 아래에서도 맞다. 대화 id가 있으면 질의로 싣는다.
function aiboOpenUrl(scope, conversationId) {
  const base = new URL("../", scope).href;
  return conversationId ? `${base}?conversation=${encodeURIComponent(conversationId)}` : base;
}

function aiboReadPayload(event) {
  try {
    return event.data ? event.data.json() : null;
  } catch {
    return null;
  }
}

// 페이로드가 없거나 틀려도 알림은 하나 보인다(userVisibleOnly).
self.addEventListener("push", (event) => {
  const { title, options } = aiboNotification(aiboReadPayload(event));
  event.waitUntil(self.registration.showNotification(title, options));
});

// 알림을 누르면(AC24-7, W-21) 열린 화면이 있으면 그 창에 대화를 열라고 알리고, 없으면 새 창으로 연다.
async function aiboOpenConversation(conversationId) {
  const scope = self.registration.scope;
  const base = new URL("../", scope).href;
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const client = windows.find((c) => c.url.startsWith(base));
  if (!client) {
    await self.clients.openWindow(aiboOpenUrl(scope, conversationId));
    return;
  }
  client.postMessage({ type: "aibo-open-conversation", conversation_id: conversationId });
  try {
    await client.focus();
  } catch {
    // 창을 앞으로 가져오지 못해도 대화는 이미 열라고 알렸다.
  }
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const data = event.notification.data;
  const conversationId = data && typeof data.conversation_id === "string" ? data.conversation_id : null;
  event.waitUntil(aiboOpenConversation(conversationId));
});

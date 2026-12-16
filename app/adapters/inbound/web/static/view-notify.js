// 알림 받기 칸 (KAN-54 spec 8.1~8.3, 8.9, 8.10): 앱 밖 알림 켜기·끄기. 서비스 워커는 sw.js.
// 권한은 "켜기"를 누른 때만 묻는다(AC24-1). 서버 등록 id는 이 브라우저의 localStorage에 사용자와 함께 둔다.
import { ApiError } from "./api.js";
import { el } from "./dom.js";
import { NOTIFY_TEXTS } from "./messages.js";
import { api, handleError, state } from "./state.js";

const PUSH_KEY = "aibo.push"; // {"userId", "id"} (8.2)
const WORKER_URL = "static/sw.js";
const WORKER_SCOPE = "static/";
const ACTIVATE_MS = 10000; // 8.3-4

// seq: GET v1/push 요청 순번(경합 가). data: 받아들인 마지막 응답. busy: 켜기·끄기 요청 중.
const push = { seq: 0, data: null, view: "loading", busy: false };

export function bindNotify() {
  el.notifyTitle.textContent = NOTIFY_TEXTS.title;
  el.pushTitle.textContent = NOTIFY_TEXTS.pushTitle;
  el.pushToggle.addEventListener("click", () => {
    if (push.busy) return;
    if (push.view === "on") turnOff();
    else if (push.view === "off") turnOn();
  });
  renderPush("loading");
}

function pushSupported() {
  const apis = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  return apis && window.isSecureContext;
}

function readRecord() {
  try {
    const record = JSON.parse(localStorage.getItem(PUSH_KEY));
    return record && typeof record.userId === "string" && typeof record.id === "string" ? record : null;
  } catch {
    return null;
  }
}

// 이 브라우저의 구독. 워커를 등록하지 않았으면 없다(화면을 열 때는 등록하지 않는다).
async function browserSubscription() {
  try {
    const reg = await navigator.serviceWorker.getRegistration(WORKER_SCOPE);
    return reg ? await reg.pushManager.getSubscription() : null;
  } catch {
    return null;
  }
}

// 8.2 표: 위에서부터 처음 맞는 줄.
function viewFor(data, subscription) {
  if (!data.available) return "unavailable";
  if (!pushSupported()) return "unsupported";
  const record = readRecord();
  const on =
    Notification.permission === "granted" &&
    subscription !== null &&
    record !== null &&
    record.userId === state.userId &&
    data.subscriptions.some((s) => s.id === record.id);
  return on ? "on" : "off";
}

function renderPush(view) {
  push.view = view;
  el.pushState.dataset.state = view;
  el.pushState.textContent = NOTIFY_TEXTS.pushStates[view];
  el.pushToggle.hidden = view !== "on" && view !== "off";
  el.pushToggle.textContent = view === "on" ? NOTIFY_TEXTS.turnOff : NOTIFY_TEXTS.turnOn;
  el.pushToggle.disabled = push.busy;
}

function setBusy(busy) {
  push.busy = busy;
  el.pushToggle.disabled = busy;
}

function showPushNotice(text) {
  el.pushNotice.textContent = text;
  el.pushNotice.hidden = false;
}

function clearPushNotice() {
  el.pushNotice.textContent = "";
  el.pushNotice.hidden = true;
}

// 사용자를 바꾸면 비운다. 늦은 응답은 seq와 generation으로 버린다(8.10 가·라). start()가 다시 읽는다.
export function resetPush() {
  push.seq += 1;
  push.data = null;
  setBusy(false);
  clearPushNotice();
  renderPush("loading");
}

// GET v1/push 한 번(8.9). 마지막에 보낸 요청의 응답만 그린다.
export async function loadPush() {
  const seq = ++push.seq;
  const generation = state.generation;
  const current = () => seq === push.seq && generation === state.generation;
  try {
    const data = await api.getPush();
    const subscription = data.available && pushSupported() ? await browserSubscription() : null;
    if (!current()) return;
    push.data = data;
    const view = viewFor(data, subscription);
    renderPush(view);
    if (view === "off" && Notification.permission === "denied") showPushNotice(NOTIFY_TEXTS.pushBlocked);
  } catch (error) {
    if (current()) handleError(error, showPushNotice);
  }
}

function base64UrlBytes(text) {
  const b64 = text.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(b64.padEnd(Math.ceil(b64.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
}

function sameBytes(buffer, bytes) {
  if (!buffer) return false;
  const a = ArrayBuffer.isView(buffer)
    ? new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength)
    : new Uint8Array(buffer);
  return a.length === bytes.length && a.every((v, i) => v === bytes[i]);
}

// 8.3-4: 컨테이너의 ready 약속은 쓰지 않는다(범위가 static/이라 화면 주소를 다루지 않아 끝나지 않음).
function untilActivated(worker) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("worker activation timeout")), ACTIVATE_MS);
    const check = () => {
      if (worker.state === "activated" || worker.state === "redundant") {
        clearTimeout(timer);
        worker.removeEventListener("statechange", check);
        if (worker.state === "activated") resolve();
        else reject(new Error("worker redundant"));
      }
    };
    worker.addEventListener("statechange", check);
    check();
  });
}

async function activeRegistration() {
  const reg = await navigator.serviceWorker.register(WORKER_URL);
  if (!reg.active) {
    const worker = reg.installing ?? reg.waiting;
    if (!worker) throw new Error("no worker");
    await untilActivated(worker);
  }
  return reg;
}

// 8.3-5: 서버 키가 바뀐 구독은 풀고 새로 만든다.
async function subscribe(reg, publicKey) {
  const key = base64UrlBytes(publicKey);
  let subscription = await reg.pushManager.getSubscription();
  if (subscription && !sameBytes(subscription.options?.applicationServerKey, key)) {
    await subscription.unsubscribe();
    subscription = null;
  }
  return subscription ?? reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
}

// 켜기 (8.3). 각 await 뒤 사용자가 바뀌었으면 그만둔다(8.10 라).
async function turnOn() {
  const generation = state.generation;
  const current = () => generation === state.generation;
  setBusy(true);
  clearPushNotice();
  try {
    const permission = await Notification.requestPermission();
    if (!current()) return;
    if (permission !== "granted") {
      renderPush("off");
      showPushNotice(NOTIFY_TEXTS.pushNotAllowed);
      return;
    }
    let subscription;
    try {
      const reg = await activeRegistration();
      if (!current()) return;
      subscription = await subscribe(reg, push.data.public_key);
    } catch {
      if (current()) showPushNotice(NOTIFY_TEXTS.pushFailed);
      return;
    }
    if (!current()) return;
    let saved;
    try {
      saved = await api.subscribePush(subscription.toJSON());
    } catch (error) {
      if (!current()) return;
      if (error instanceof ApiError && error.code === "PUSH_UNAVAILABLE") await loadPush();
      else handleError(error, showPushNotice); // 브라우저 구독은 남겨 둔다(다음 켜기에서 다시 씀)
      return;
    }
    if (!current()) return;
    localStorage.setItem(PUSH_KEY, JSON.stringify({ userId: state.userId, id: saved.id }));
    await loadPush();
  } finally {
    if (current()) setBusy(false);
  }
}

// 끄기 (8.3). 서버 등록 204·404는 성공으로 본다. 그 밖의 실패면 켜짐 그대로.
async function turnOff() {
  const generation = state.generation;
  const current = () => generation === state.generation;
  setBusy(true);
  clearPushNotice();
  try {
    const record = readRecord();
    if (record !== null) {
      try {
        await api.deletePushSubscription(record.id);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) throw error;
      }
    }
    if (!current()) return;
    try {
      const subscription = await browserSubscription();
      if (subscription) await subscription.unsubscribe();
    } catch {
      // 브라우저 구독을 풀지 못해도 서버 등록은 지웠다.
    }
    localStorage.removeItem(PUSH_KEY);
    if (current()) await loadPush();
  } catch (error) {
    if (current()) handleError(error, showPushNotice);
  } finally {
    if (current()) setBusy(false);
  }
}

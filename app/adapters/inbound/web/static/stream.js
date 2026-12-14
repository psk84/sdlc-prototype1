// 스트리밍 보내기 읽기 (KAN-48 spec 5.3, 5.6, KAN-46 spec 6장). 화면 요소는 만지지 않는다(spec 2.3).
// 이벤트는 콜백으로 넘기고, 그리기는 view-chat.js가 한다.

export const IDLE_LIMIT_MS = 45000; // 바이트가 이만큼 오지 않으면 끊김 (W-9, 서버 keepalive는 15초)
export const CHECK_FIRST_MS = 2000; // 끊긴 뒤 다시 읽기: 2초 뒤부터 5초마다, 65초까지 (W-8)
export const CHECK_EVERY_MS = 5000;
export const CHECK_LIMIT_MS = 65000; // KAN-46 LLM_TIMEOUT_SECONDS 기본 60초 + 저장 여유 5초 (20.2)

const END_EVENTS = new Set(["done", "error"]);

// SSE 조각을 받아 이벤트로 나눈다(5.3-3부터 6까지). 주석 줄(keepalive)과 JSON이 아닌 data는 버리고,
// seq가 지금까지 받은 가장 큰 값 이하면 버린다. done·error 뒤에는 아무것도 넘기지 않는다.
export function createSseParser(onEvent) {
  let buffer = "";
  let lastSeq = 0;
  let ended = false;

  function dispatch(block) {
    let name = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line === "" || line.startsWith(":")) continue;
      const colon = line.indexOf(":");
      const field = colon < 0 ? line : line.slice(0, colon);
      const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "event") name = value;
      else if (field === "data") data.push(value);
    }
    if (data.length === 0) return;
    let payload;
    try {
      payload = JSON.parse(data.join("\n"));
    } catch {
      return;
    }
    if (!payload || !Number.isInteger(payload.seq) || payload.seq <= lastSeq) return;
    lastSeq = payload.seq;
    ended = END_EVENTS.has(name);
    onEvent(name, payload);
  }

  return {
    get ended() {
      return ended;
    },
    push(text, end = false) {
      buffer += text;
      // 조각 끝의 \r은 다음 조각의 \n과 한 줄 끝일 수 있어 남겨 둔다. 몸통 끝(end)이면 그대로 줄 끝이다.
      const held = !end && buffer.endsWith("\r") ? "\r" : "";
      let rest = (held ? buffer.slice(0, -1) : buffer).replace(/\r\n?/g, "\n");
      let index;
      while (!ended && (index = rest.indexOf("\n\n")) >= 0) {
        dispatch(rest.slice(0, index));
        rest = rest.slice(index + 2);
      }
      buffer = ended ? "" : rest + held;
    },
  };
}

function readWithLimit(reader, limitMs) {
  let timer;
  const idle = new Promise((resolve) => {
    timer = setTimeout(() => resolve(null), limitMs);
  });
  return Promise.race([reader.read(), idle]).finally(() => clearTimeout(timer));
}

// 200 응답 몸통을 끝까지 읽는다. status·text는 받는 대로 콜백, 끝은 돌려준다:
// { type: "done", data } | { type: "error", error } | { type: "disconnect" } (5.3-2, 6부터 9까지).
export async function readEvents(response, { onStatus, onText }, limitMs = IDLE_LIMIT_MS) {
  const type = response.headers.get("Content-Type") || "";
  if (!type.startsWith("text/event-stream")) {
    response.body?.cancel().catch(() => {});
    return { type: "error", error: { code: "INTERNAL_ERROR" } };
  }
  let outcome = { type: "disconnect" };
  const parser = createSseParser((name, data) => {
    if (name === "status") onStatus(data.phase);
    else if (name === "text" && typeof data.delta === "string") onText(data.delta);
    else if (name === "done") outcome = { type: "done", data };
    else if (name === "error") outcome = { type: "error", error: data.error || {} };
  });
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  try {
    while (!parser.ended) {
      const chunk = await readWithLimit(reader, limitMs);
      if (chunk === null || chunk.done) break;
      parser.push(decoder.decode(chunk.value, { stream: true }));
    }
    if (!parser.ended) parser.push(decoder.decode(), true);
  } catch {
    // 읽기 실패(네트워크, 끊음)는 끊김이다 (5.3-8).
  }
  reader.cancel().catch(() => {});
  return outcome;
}

// 끊긴 뒤 저장 확인 조건 (5.6-3): 아는 id가 아닌 user 메시지의 글자(앞뒤 공백 뺌)가 보낸 문장과 같고
// 그 뒤에 assistant 메시지가 있다.
export function hasSavedReply(items, knownIds, content) {
  const text = content.trim();
  const at = items.findIndex((m) => m.role === "user" && !knownIds.has(m.id) && String(m.content).trim() === text);
  return at >= 0 && items.slice(at + 1).some((m) => m.role === "assistant");
}

// 2초, 7초, … 62초에 load()를 부르고(앞 읽기가 안 끝났으면 그 회차를 건너뜀) matches가 참이면 그 목록,
// 65초까지 아니거나 isCurrent()가 거짓이 되면 null로 끝난다. load는 실패하면 null을 돌려준다(5.6-2, 6).
export function waitForSavedReply(load, matches, isCurrent) {
  return new Promise((resolve) => {
    const timers = [];
    let busy = false;
    const finish = (value) => {
      timers.forEach(clearTimeout);
      resolve(value);
    };
    const tick = async () => {
      if (busy) return;
      if (!isCurrent()) return finish(null);
      busy = true;
      const items = await load();
      busy = false;
      if (items && matches(items)) finish(items);
    };
    for (let at = CHECK_FIRST_MS; at < CHECK_LIMIT_MS; at += CHECK_EVERY_MS) timers.push(setTimeout(tick, at));
    timers.push(setTimeout(() => finish(null), CHECK_LIMIT_MS));
  });
}

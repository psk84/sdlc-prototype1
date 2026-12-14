// 스트리밍 보내기 읽기 (KAN-48 spec 5.3, 5.6, KAN-46 spec 6장). 화면 요소는 만지지 않는다(spec 2.3).
// 이벤트는 콜백으로 넘기고, 그리기는 view-chat.js가 한다.

export const IDLE_LIMIT_MS = 45000; // 바이트가 이만큼 오지 않으면 끊김 (W-9, 서버 keepalive는 15초)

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
    push(text) {
      buffer += text;
      // 조각 끝의 \r은 다음 조각의 \n과 한 줄 끝일 수 있어 남겨 둔다.
      const held = buffer.endsWith("\r") ? "\r" : "";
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
    if (!parser.ended) parser.push(decoder.decode());
  } catch {
    // 읽기 실패(네트워크, 끊음)는 끊김이다 (5.3-8).
  }
  reader.cancel().catch(() => {});
  return outcome;
}

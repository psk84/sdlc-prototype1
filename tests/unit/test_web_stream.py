"""화면 스트림 읽기 `static/stream.js` 단위 테스트 (KAN-48 spec 5.3, KAN-46 spec 6장).

`stream.js`는 화면 요소를 만지지 않으므로(spec 2.3) Node로 그대로 불러 시험한다. Node가
없으면 건너뛰고, 같은 규칙은 CI `ui`의 `tests/ui/test_ac22_stream_screen.py`가 브라우저에서 본다.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC_DIR = Path(__file__).resolve().parents[2] / "app" / "adapters" / "inbound" / "web" / "static"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node가 없어 stream.js를 직접 부를 수 없음")


def run_js(body: str) -> object:
    """`stream.js`를 `S`로 불러 body를 돌리고, body가 `out(값)`으로 넘긴 값을 JSON으로 돌려준다."""
    script = (
        f"import * as S from {json.dumps((STATIC_DIR / 'stream.js').as_uri())};\n"
        "const out = (v) => process.stdout.write(JSON.stringify(v));\n"
        f"{body}\n"
    )
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def parse_chunks(chunks: list[str]) -> list[list[object]]:
    return run_js(
        "const seen = [];\n"
        "const p = S.createSseParser((name, data) => seen.push([name, data]));\n"
        f"for (const c of {json.dumps(chunks)}) p.push(c);\n"
        "out(seen);"
    )


def test_parser_splits_events_and_reads_json():
    seen = parse_chunks(
        [
            'event: status\ndata: {"seq":1,"phase":"thinking"}\n\n',
            'event: text\ndata: {"seq":2,"delta":"안녕"}\n\n',
        ]
    )
    assert seen == [
        ["status", {"seq": 1, "phase": "thinking"}],
        ["text", {"seq": 2, "delta": "안녕"}],
    ]


def test_parser_ignores_keepalive_comment_lines():
    seen = parse_chunks([": keepalive\n\n", 'event: status\ndata: {"seq":1,"phase":"reading"}\n\n'])
    assert seen == [["status", {"seq": 1, "phase": "reading"}]]


def test_parser_accepts_crlf_and_cr_line_ends_even_split_between_chunks():
    seen = parse_chunks(
        [
            'event: status\r\ndata: {"seq":1,"phase":"thinking"}\r',
            '\n\r\nevent: text\rdata: {"seq":2,"delta":"a"}\r\r',
            ": keepalive\n\n",  # 끝의 \r은 다음 조각을 볼 때까지 줄 끝인지 모른다
        ]
    )
    assert [name for name, _ in seen] == ["status", "text"]


def test_parser_joins_event_split_across_chunks():
    seen = parse_chunks(["event: te", "xt\nda", 'ta: {"seq":1,"delta":"조각"}\n', "\n"])
    assert seen == [["text", {"seq": 1, "delta": "조각"}]]


def test_parser_drops_repeated_and_older_seq():
    seen = parse_chunks(
        [
            'event: text\ndata: {"seq":2,"delta":"a"}\n\n',
            'event: text\ndata: {"seq":2,"delta":"a"}\n\n',
            'event: text\ndata: {"seq":1,"delta":"old"}\n\n',
            'event: text\ndata: {"seq":3,"delta":"b"}\n\n',
        ]
    )
    assert [data["delta"] for _, data in seen] == ["a", "b"]


def test_parser_drops_bad_json_and_events_without_integer_seq():
    seen = parse_chunks(
        [
            "event: text\ndata: {not json}\n\n",
            'event: text\ndata: {"delta":"no seq"}\n\n',
            'event: text\ndata: {"seq":"1","delta":"string seq"}\n\n',
            'event: text\ndata: {"seq":1,"delta":"ok"}\n\n',
        ]
    )
    assert seen == [["text", {"seq": 1, "delta": "ok"}]]


def test_parser_passes_unknown_event_names_through_for_the_caller_to_ignore():
    seen = parse_chunks(['event: future\ndata: {"seq":1}\n\n'])
    assert seen == [["future", {"seq": 1}]]


def test_parser_stops_after_done_or_error():
    seen = parse_chunks(
        [
            'event: error\ndata: {"seq":1,"error":{"code":"LLM_UNAVAILABLE"}}\n\n'
            'event: text\ndata: {"seq":2,"delta":"late"}\n\n'
        ]
    )
    assert [name for name, _ in seen] == ["error"]


# ---- readEvents: fetch 응답 몸통 읽기 (5.3-2, 6부터 9까지) ----

READ = """
const enc = new TextEncoder();
function body(parts, { endless = false } = {}) {
  return new ReadableStream({
    start(c) {
      for (const p of parts) c.enqueue(typeof p === "string" ? enc.encode(p) : Uint8Array.from(p));
      if (!endless) c.close();
    },
  });
}
function response(parts, type = "text/event-stream; charset=utf-8", opts) {
  return new Response(body(parts, opts), { status: 200, headers: { "Content-Type": type } });
}
async function read(res, limit) {
  const calls = [];
  const outcome = await S.readEvents(res, {
    onStatus: (p) => calls.push(["status", p]),
    onText: (d) => calls.push(["text", d]),
  }, limit);
  return { calls, outcome };
}
"""


def test_read_events_reports_status_text_and_done():
    result = run_js(
        READ + "out(await read(response(["
        '\'event: status\\ndata: {"seq":1,"phase":"thinking"}\\n\\n\','
        '\'event: text\\ndata: {"seq":2,"delta":"임시"}\\n\\n\','
        '\'event: done\\ndata: {"seq":3,"assistant_message":{"id":"a"}}\\n\\n\','
        "])));"
    )
    assert result["calls"] == [["status", "thinking"], ["text", "임시"]]
    data = {"seq": 3, "assistant_message": {"id": "a"}}
    assert result["outcome"] == {"type": "done", "data": data}


def test_read_events_keeps_korean_split_inside_a_character():
    whole = 'event: text\ndata: {"seq":1,"delta":"한글"}\n\n'.encode()
    cut = whole.index("한".encode()) + 1  # 한 글자의 바이트 가운데
    result = run_js(
        READ + f"out(await read(response([{list(whole[:cut])}, {list(whole[cut:])}])));"
    )
    assert result["calls"] == [["text", "한글"]]
    assert result["outcome"] == {"type": "disconnect"}  # done 없이 몸통이 끝남 (5.3-7)


def test_read_events_error_event_is_the_outcome():
    result = run_js(
        READ + "out(await read(response(["
        '\'event: error\\ndata: {"seq":1,'
        '"error":{"code":"LLM_UNAVAILABLE","message":"m"}}\\n\\n\''
        "])));"
    )
    assert result["outcome"] == {
        "type": "error",
        "error": {"code": "LLM_UNAVAILABLE", "message": "m"},
    }


def test_read_events_wrong_content_type_is_internal_error():
    result = run_js(READ + "out(await read(response(['{}'], 'application/json')));")
    outcome = {"type": "error", "error": {"code": "INTERNAL_ERROR"}}
    assert result == {"calls": [], "outcome": outcome}


def test_read_events_silence_past_limit_is_disconnect():
    # 감시 시계(W-9): 바이트가 limit 동안 오지 않으면 끊김. 시험에서는 limit를 50ms로 줄인다.
    result = run_js(
        READ + "out(await read(response(["
        '\'event: status\\ndata: {"seq":1,"phase":"thinking"}\\n\\n\''
        "], undefined, { endless: true }), 50));"
    )
    assert result == {"calls": [["status", "thinking"]], "outcome": {"type": "disconnect"}}


def test_read_events_ignores_unknown_events_and_keepalive():
    result = run_js(
        READ + "out(await read(response(["
        "': keepalive\\n\\n',"
        "'event: future\\ndata: {\"seq\":1}\\n\\n',"
        "'event: done\\ndata: {\"seq\":2}\\n\\n',"
        "])));"
    )
    assert result == {"calls": [], "outcome": {"type": "done", "data": {"seq": 2}}}


def test_read_events_cr_at_the_very_end_of_the_body_still_ends_the_event():
    # 5.3-3: \r도 줄 끝이다. 조각 끝 \r은 다음 조각을 기다리지만, 몸통이 끝나면 더 올 것이 없으니
    # 그대로 줄 끝으로 읽는다(Review R-1). 빈 줄로 끝나지 않은 묶음은 여전히 버린다.
    result = run_js(
        READ + "out([await read(response(["
        "'event: done\\rdata: {\"seq\":1}\\r\\r'"
        "])), await read(response(["
        "'event: done\\rdata: {\"seq\":1}\\r'"
        "]))]);"
    )
    assert result[0] == {"calls": [], "outcome": {"type": "done", "data": {"seq": 1}}}
    assert result[1] == {"calls": [], "outcome": {"type": "disconnect"}}


def test_parser_end_flag_reads_a_trailing_cr_as_a_line_end():
    seen = run_js(
        "const seen = [];\n"
        "const p = S.createSseParser((name, data) => seen.push([name, data]));\n"
        'p.push(\'event: text\\rdata: {"seq":1,"delta":"a"}\\r\\r\');\n'
        "const before = seen.length;\n"
        "p.push('', true);\n"
        "out([before, seen]);"
    )
    assert seen == [0, [["text", {"seq": 1, "delta": "a"}]]]


def test_idle_limit_is_45_seconds():
    assert run_js("out(S.IDLE_LIMIT_MS);") == 45000


# ---- 끊긴 뒤 저장 확인 (5.6) ----


def saved(items: list[dict], known: list[str], content: str) -> bool:
    return run_js(
        f"out(S.hasSavedReply({json.dumps(items)}, new Set({json.dumps(known)}), "
        f"{json.dumps(content)}));"
    )


def msg(mid: str, role: str, content: str = "x") -> dict:
    return {"id": mid, "role": role, "content": content}


def test_saved_reply_needs_new_same_user_text_then_assistant():
    items = [msg("1", "user", "앞"), msg("2", "assistant"), msg("3", "user", "  보낸 문장\n"),
             msg("4", "assistant")]  # fmt: skip
    assert saved(items, ["1", "2"], "보낸 문장 ") is True


def test_saved_reply_ignores_known_ids_other_text_and_missing_answer():
    old = [msg("1", "user", "보낸 문장"), msg("2", "assistant")]
    assert saved(old, ["1", "2"], "보낸 문장") is False  # 이미 알던 메시지
    assert saved([msg("3", "user", "다른 문장"), msg("4", "assistant")], [], "보낸 문장") is False
    assert saved([msg("3", "user", "보낸 문장")], [], "보낸 문장") is False  # 답이 아직 없음
    assert saved([msg("4", "assistant"), msg("3", "user", "보낸 문장")], [], "보낸 문장") is False


# setTimeout을 가짜로 바꿔 회차를 순서대로 돌린다. load가 끝나기 전 회차는 건너뛴다(busy).
CHECK = """
const timers = [];
globalThis.setTimeout = (fn, ms) => timers.push({ ms, fn });
globalThis.clearTimeout = (id) => { timers[id - 1].cleared = true; };
const flush = () => new Promise((r) => setImmediate(r));
async function check(load, isCurrent = () => true) {
  const calls = [];
  let now = 0;
  let result = "pending";
  S.waitForSavedReply(async () => { calls.push(now); return load(calls.length); },
    (items) => items.length > 0, isCurrent).then((v) => { result = v; });
  for (const t of [...timers]) {
    if (t.cleared) continue;
    now = t.ms;
    t.fn();
    await flush();
  }
  await flush();
  return { calls, result, at: timers.map((t) => t.ms) };
}
"""


def test_wait_reads_at_2s_then_every_5s_until_found():
    result = run_js(CHECK + "out(await check((n) => (n === 3 ? ['found'] : [])));")
    assert result["at"] == [*range(2000, 65000, 5000), 65000]
    assert result["calls"] == [2000, 7000, 12000]
    assert result["result"] == ["found"]


def test_wait_gives_up_at_65s_and_failed_reads_try_again():
    result = run_js(CHECK + "out(await check(() => null));")  # 읽기 실패는 null
    assert result["calls"] == list(range(2000, 65000, 5000))  # 13번, 62초가 마지막
    assert result["result"] is None


def test_wait_skips_a_round_while_the_previous_read_is_pending():
    result = run_js(CHECK + "out(await check(() => new Promise(() => {})));")
    assert result["calls"] == [2000]
    assert result["result"] is None  # 65초에 끝남


def test_wait_stops_when_user_changes():
    result = run_js(CHECK + "out(await check(() => ['found'], () => false));")
    assert result["calls"] == []
    assert result["result"] is None

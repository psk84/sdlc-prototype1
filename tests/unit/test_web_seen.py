"""본 알림 모음 정리 `static/format.js` `pruneSeen` (KAN-55 spec 6.2, `AC26-8`).

Node가 없으면 함수 테스트는 건너뛴다.

화면 쪽 연결(`view-reminders.js`가 새 알림을 센 뒤 정리를 부름)은 글자로 본다.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC_DIR = Path(__file__).resolve().parents[2] / "app" / "adapters" / "inbound" / "web" / "static"
NODE = shutil.which("node")
KEEP_MS = 120_000  # SEEN_KEEP_MS = SINCE_BACK_MS(60초) + 60초
NOW = "2026-12-12T03:00:00Z"
NOW_MS = 1_797_044_400_000

needs_node = pytest.mark.skipif(NODE is None, reason="node가 없어 format.js를 직접 부를 수 없음")


def prune(entries: list[tuple[str, float]], now: str = NOW, keep_ms: int = KEEP_MS) -> dict:
    """`pruneSeen(new Map(entries), now, keep_ms)`를 부르고 지운 수와 남은 키를 돌려준다."""
    script = (
        f"import {{ pruneSeen }} from {json.dumps((STATIC_DIR / 'format.js').as_uri())};\n"
        f"const seen = new Map({json.dumps(entries)});\n"
        f"const removed = pruneSeen(seen, {json.dumps(now)}, {keep_ms});\n"
        "process.stdout.write(JSON.stringify({ removed, kept: [...seen.keys()] }));"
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


@needs_node
def test_ac26_8_prune_drops_only_older_than_keep():
    assert NOW_MS == 1_797_044_400_000  # 2026-12-12T03:00:00Z
    got = prune(
        [
            ("old", NOW_MS - KEEP_MS - 1),  # 지움
            ("edge", NOW_MS - KEEP_MS),  # 경계는 남김
            ("recent", NOW_MS - 1_000),
            ("future", NOW_MS + 60_000),  # 서버·화면 시계 차이로 미래 시각이어도 남김
        ]
    )
    assert got == {"removed": 1, "kept": ["edge", "recent", "future"]}


@needs_node
def test_ac26_8_prune_empty_and_unparsable_now():
    assert prune([]) == {"removed": 0, "kept": []}
    # now를 읽지 못하면 아무것도 지우지 않는다
    assert prune([("a", 0)], now="not-a-time") == {"removed": 0, "kept": ["a"]}


def test_ac26_8_view_reminders_calls_prune_after_counting():
    js = (STATIC_DIR / "view-reminders.js").read_text(encoding="utf-8")
    assert 'import { formatReminderTime, pruneSeen } from "./format.js";' in js
    assert "const SEEN_KEEP_MS = SINCE_BACK_MS + 60000;" in js
    assert "seen: new Map()" in js
    assert "rem.seen = new Map();" in js  # 사용자를 바꾸면 비움 (6.2-4)
    assert "new Set()" not in js
    load = js[js.index("export async function loadReminders(") :]
    load = load[: load.index("\n}\n")]
    # 차례 검사 뒤, 새 알림을 세고 표시를 계산한 뒤에 정리한다 (6.2-2, 6.4 다)
    order = [
        "seq !== rem.seq) return;",
        "const fresh =",
        "rem.seen.set(seenKey(r), Date.parse(r.fired_at));",
        "rem.unseen += fresh.length;",
        "pruneSeen(rem.seen, data.now, SEEN_KEEP_MS);",
    ]
    positions = [load.index(part) for part in order]
    assert positions == sorted(positions)
    assert len(re.findall(r"pruneSeen\(", js)) == 1


def test_ac26_7_send_reads_baseline_before_stream_when_list_not_loaded():
    # KAN-55 spec 6.1: 목록 응답 전이면 스트림 POST·초안 전에 기준 목록을 읽어 knownIds에 넣는다
    js = (STATIC_DIR / "view-chat.js").read_text(encoding="utf-8")
    send = js[js.index("export async function sendMessage()") :]
    send = send[: send.index("\n}\n")]
    order = [
        "const needsBaseline = conversationId !== null && "
        "state.messagesLoadedFor !== conversationId;",
        "conversationId ??= (await createConversation())",
        "const baseline = await api.listMessages(conversationId);",
        "if (!current() || state.selectedId !== conversationId) return;",
        "for (const m of baseline.items) knownIds.add(m.id);",
        "el.streamList.append(",
        "api.streamMessage(",
    ]
    positions = [send.index(part) for part in order]
    assert positions == sorted(positions)
    assert "state.messages =" not in send  # 기준 읽기는 화면 목록을 바꾸지 않는다 (6.1-4)

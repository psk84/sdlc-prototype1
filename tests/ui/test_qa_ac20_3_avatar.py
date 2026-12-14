"""QA 인수 테스트: KAN-48 PR 6a 아바타 상태 (`AC20-3`, POL-49·POL-54).

기준: 기획서 `AC20-3`, spec `docs/specs/KAN-48/spec.md` 3.7 표(상태, 상태 글자, 움직임,
움직임 줄이기에서의 정지 모양), 5.2 `status`, 5.4(`role=status`, 같은 글자 반복은 다시 넣지 않음,
W-10), 11장 `AVATAR_LABELS`, 12.3 선택자. 애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다.
CI `ui` 작업으로 판정한다.

모양 확인은 `#avatar`의 `data-state`를 상태마다 바꿔 계산된 스타일을 읽는다(spec 3.7은 상태와 모양을
`data-state`로 묶는다). 상태가 화면 흐름에서 정말 바뀌는지는 가짜 SSE로 따로 본다.
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import enter_user_id, start_new_conversation
from tests.ui.qa_kan48_stream_helpers import (
    AVATAR_LABELS,
    AVATAR_STATES,
    FETCH_STUB,
    READ_RAW,
    RECORD_RAW,
    HeldStream,
    avatar,
    avatar_status,
    done,
    fulfill_body,
    input_box,
    send_btn,
    squeeze,
    status,
    stored_messages,
    text,
)

pytestmark = pytest.mark.ui

STREAM_GLOB = "**/v1/conversations/*/messages/stream"
ALL_PHASES_BODY = (
    status(1, "thinking")
    + status(2, "reading")
    + status(3, "writing")
    + status(4, "approval")
    + status(5, "answering")
    + text(6, "다 됐어요")
    + done(7, "차례 확인", "다 됐어요")
)
EXPECTED_STATES = ["idle", "thinking", "reading", "writing", "approval", "answering", "idle"]

# 아바타와 그 안의 모든 요소의 움직임 값
MOTION = """(state) => {
  const a = document.getElementById('avatar');
  if (state) a.setAttribute('data-state', state);
  return [a, ...a.querySelectorAll('*')].map((e) => {
    const cs = getComputedStyle(e);
    return { tag: e.tagName, cls: e.getAttribute('class') || '', anim: cs.animationName,
             tdur: cs.transitionDuration };
  });
}"""

# 문서 전체의 움직임 값(움직임 줄이기 확인)
PAGE_MOTION = """() => [...document.querySelectorAll('*')].map((e) => {
  const cs = getComputedStyle(e);
  return { tag: e.tagName, id: e.id, cls: String(e.getAttribute('class') || ''),
           anim: cs.animationName, tdur: cs.transitionDuration };
})"""

# 상태마다 정지 모양을 이루는 값
SHAPE = """(state) => {
  const a = document.getElementById('avatar');
  a.setAttribute('data-state', state);
  const pick = (e) => {
    if (!e) return null;
    const cs = getComputedStyle(e);
    return { tag: e.tagName.toLowerCase(), display: cs.display, visibility: cs.visibility,
             opacity: cs.opacity, fill: cs.fill, fillOpacity: cs.fillOpacity, stroke: cs.stroke,
             strokeOpacity: cs.strokeOpacity, strokeWidth: cs.strokeWidth, dash: cs.strokeDasharray,
             dashOffset: cs.strokeDashoffset, transform: cs.transform, r: cs.r, filter: cs.filter };
  };
  const q = (s) => a.querySelector(s);
  const dotItems = [...a.querySelectorAll('.orb-dots > *')].map(pick);
  return { orb: pick(q('.orb')), ring: pick(q('.orb-ring')), dots: pick(q('.orb-dots')),
           dotItems, halo: pick(q('.orb-halo')) };
}"""


def _zero_durations(value: str) -> bool:
    return all(float(v.strip().rstrip("ms").rstrip("s") or 0) == 0 for v in value.split(","))


def _transparent(color: str) -> bool:
    return color == "transparent" or color.replace(" ", "").endswith(",0)")


def _gone(p: dict | None) -> bool:
    """요소가 보이지 않음: 없음, 표시 안 함, 숨김, 투명, 크기 0."""
    if p is None:
        return True
    if p["display"] == "none" or p["visibility"] == "hidden" or float(p["opacity"]) == 0:
        return True
    if p["transform"].startswith("matrix(0, 0, 0, 0"):
        return True
    return p["tag"] == "circle" and p["r"] in ("0px", "0")


def _stroke_gone(p: dict | None) -> bool:
    return (
        _gone(p)
        or p["stroke"] == "none"
        or _transparent(p["stroke"])
        or float(p["strokeOpacity"]) == 0
        or p["strokeWidth"] in ("0px", "0")
    )


def _fill_gone(p: dict | None) -> bool:
    return (
        _gone(p) or p["fill"] == "none" or _transparent(p["fill"]) or float(p["fillOpacity"]) == 0
    )


def _dots_gone(shape: dict) -> bool:
    return _gone(shape["dots"]) or all(_fill_gone(d) for d in shape["dotItems"])


def _open(page: Page, live_server) -> None:
    enter_user_id(page, live_server.url)
    start_new_conversation(page)


def _send(page: Page, content: str) -> None:
    input_box(page).fill(content)
    send_btn(page).click()


# ---- 상태가 흐름을 따라감 ----


def test_ac20_3_avatar_state_and_label_follow_every_phase_in_order(page: Page, live_server):
    _open(page, live_server)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    expect(avatar_status(page)).to_have_attribute("role", "status")
    expect(avatar_status(page)).to_have_text(AVATAR_LABELS["idle"])
    page.route(STREAM_GLOB, fulfill_body(ALL_PHASES_BODY))
    page.evaluate(RECORD_RAW)
    _send(page, "차례 확인")
    expect(stored_messages(page)).to_have_count(2)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    rec = page.evaluate(READ_RAW)
    assert squeeze(rec["states"]) == EXPECTED_STATES, rec
    assert squeeze(rec["writes"]) == [AVATAR_LABELS[s] for s in EXPECTED_STATES[1:]], rec


def test_w10_same_label_in_a_row_is_not_written_again(page: Page, live_server):
    # spec 5.4: 같은 글자가 연달아 오면 다시 넣지 않는다(role=status가 같은 말을 거듭 읽지 않게)
    _open(page, live_server)
    body = (
        status(1, "thinking")
        + status(2, "thinking")
        + status(3, "answering")
        + status(4, "answering")
        + text(5, "답")
        + done(6, "반복 확인", "답")
    )
    page.route(STREAM_GLOB, fulfill_body(body))
    page.evaluate(RECORD_RAW)
    _send(page, "반복 확인")
    expect(stored_messages(page)).to_have_count(2)
    expect(avatar_status(page)).to_have_text(AVATAR_LABELS["idle"])
    rec = page.evaluate(READ_RAW)
    writes = [w for w in rec["writes"] if w]
    assert writes == [
        AVATAR_LABELS["thinking"],
        AVATAR_LABELS["answering"],
        AVATAR_LABELS["idle"],
    ], rec


def test_spec_5_4_live_regions(page: Page, live_server):
    _open(page, live_server)
    expect(avatar_status(page)).to_have_attribute("role", "status")
    expect(page.locator("#stream-list")).to_have_attribute("aria-live", "off")
    expect(page.locator("#message-list")).to_have_attribute("aria-live", "polite")


def test_unknown_phase_keeps_avatar_in_a_known_state_and_send_finishes(page: Page, live_server):
    # PR 질문 4: 6.4의 phase 다섯 밖의 값. 아바타는 3.7의 일곱 상태 밖으로 가지 않고
    # 글자도 그 상태와 짝이 맞는다.
    page.add_init_script(FETCH_STUB)
    _open(page, live_server)
    s = HeldStream(page)
    _send(page, "모르는 단계")
    page.wait_for_function("() => window.__sse.calls > 0")
    s.push(status(1, "thinking") + status(2, "answering") + text(3, "버릴 수도 있는 글자"))
    expect(avatar(page)).to_have_attribute("data-state", "answering")
    s.push(status(4, "dreaming"))
    page.wait_for_timeout(300)
    state = avatar(page).get_attribute("data-state")
    assert state in AVATAR_STATES, state
    expect(avatar_status(page)).to_have_text(AVATAR_LABELS[state])
    s.push(status(5, "answering") + text(6, "끝") + done(7, "모르는 단계", "끝"))
    expect(stored_messages(page)).to_have_count(2)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    expect(avatar_status(page)).to_have_text(AVATAR_LABELS["idle"])


# ---- 움직임과 정지 모양 (3.7 표) ----


def test_spec_3_7_every_state_moves_without_reduced_motion(page: Page, live_server):
    page.emulate_media(reduced_motion="no-preference")
    _open(page, live_server)
    for state in AVATAR_STATES:
        items = page.evaluate(MOTION, state)
        moving = [i for i in items if i["anim"] != "none"]
        assert moving, (state, items)


def test_ac20_3_reduced_motion_avatar_never_moves_and_each_state_looks_different(
    page: Page, live_server
):
    page.emulate_media(reduced_motion="reduce")
    _open(page, live_server)
    shapes: dict[str, dict] = {}
    for state in AVATAR_STATES:
        for item in page.evaluate(MOTION, state):
            assert item["anim"] == "none", (state, item)
            assert _zero_durations(item["tdur"]), (state, item)
        shapes[state] = page.evaluate(SHAPE, state)
    # 상태마다 정지 모양이 다르다
    signatures = {state: json.dumps(shape, sort_keys=True) for state, shape in shapes.items()}
    assert len(set(signatures.values())) == len(AVATAR_STATES), signatures
    # 표의 정지 모양
    assert _stroke_gone(shapes["idle"]["ring"]) and _dots_gone(shapes["idle"]), shapes["idle"]
    thinking = shapes["thinking"]
    assert not _gone(thinking["dots"]) and len(thinking["dotItems"]) == 3, thinking
    assert not any(_fill_gone(d) for d in thinking["dotItems"]), thinking
    for state in ("reading", "writing", "checking"):
        assert not _stroke_gone(shapes[state]["ring"]), (state, shapes[state])
    assert shapes["reading"]["ring"]["dash"] != "none", shapes["reading"]
    assert shapes["approval"]["orb"] != shapes["idle"]["orb"], (shapes["approval"], shapes["idle"])
    assert shapes["answering"]["halo"] != shapes["idle"]["halo"], shapes["answering"]


def test_ac20_3_reduced_motion_states_and_labels_still_change(page: Page, live_server):
    page.emulate_media(reduced_motion="reduce")
    _open(page, live_server)
    page.route(STREAM_GLOB, fulfill_body(ALL_PHASES_BODY))
    page.evaluate(RECORD_RAW)
    _send(page, "차례 확인")
    expect(stored_messages(page)).to_have_count(2)
    rec = page.evaluate(READ_RAW)
    assert squeeze(rec["states"]) == EXPECTED_STATES, rec
    assert squeeze(rec["writes"]) == [AVATAR_LABELS[s] for s in EXPECTED_STATES[1:]], rec


def test_spec_3_7_reduced_motion_nothing_on_screen_moves_while_streaming(page: Page, live_server):
    # spec 3.7: 아바타의 모든 animation·transition과 화면의 다른 전환도 같은 쿼리에서 끈다
    page.emulate_media(reduced_motion="reduce")
    page.add_init_script(FETCH_STUB)
    _open(page, live_server)
    s = HeldStream(page)
    _send(page, "움직임 확인")
    page.wait_for_function("() => window.__sse.calls > 0")
    s.push(status(1, "thinking") + status(2, "answering") + text(3, "초안"))
    expect(page.locator("#stream-list li.draft.draft-assistant")).to_have_text("초안")
    moving = [
        i
        for i in page.evaluate(PAGE_MOTION)
        if i["anim"] != "none" or not _zero_durations(i["tdur"])
    ]
    assert moving == [], moving
    s.push(done(4, "움직임 확인", "초안"))
    expect(stored_messages(page)).to_have_count(2)

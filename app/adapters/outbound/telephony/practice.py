"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65). 실제 전화망에 닿지 않고 LLM도 부르지 않는다.

걸기는 각본 이름을 표식에 담고, 사건(`events`)은 표식·통화 내용·연결 시각만으로 정해진다(상태 없음).
그래서 어느 파드가 읽어도, 다시 시작해도 같은 줄이 나온다. 각본은 새 약속을 하지 않는다(POL-58).

테스트(spec 16.2): `queue("long_talk")`로 다음 `place`의 각본을 정하고(비면 용건으로 고름),
`place_should_fail(True)`로 걸기를 실패시키고, `calls`로 포트 호출을 본다
(예: `[("place", call_id), ("hang_up", ref)]`). 호출 기록은 최근 `CALLS_KEPT`개만 둔다(리뷰 9c S-3).
"""

from __future__ import annotations

import threading
from collections import deque
from datetime import datetime, timedelta

from app.application.ports import CallBrief, CallEvent, TelephonyError

# 용건별 기본 각본 (spec 7.2 표). declines_ai·long_talk는 큐로만
DEFAULT_SCRIPTS = {
    "INQUIRY": "answer",
    "RESERVATION": "counter_offer",
    "CONFIRMATION": "asks_private",
}
SCRIPTS = frozenset({*DEFAULT_SCRIPTS.values(), "declines_ai", "long_talk"})
CALLS_KEPT = 100  # 호출 기록 상한: 운영 프로세스에서도 끝없이 늘지 않게
PRIVATE = "생년월일"
ANSWER = "네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요."
DONE, DECLINED = "COMPLETED", "CALLEE_DECLINED_AI"

# 각본 한 걸음: (연결 뒤 초, 말한 이, 문장, 확인 필요). 말한 이가 None이면 끝 사건이고
# 문장 자리에 끝난 까닭이 온다.
Beat = tuple[int, str | None, str, str | None]


def _body(script: str, brief: CallBrief) -> tuple[list[Beat], str | None, tuple[str, ...]]:
    """각본 줄, 끝 사건의 outcome, 9초 AI 줄이 말한 label (spec 7.2 표)."""
    if script == "answer":
        thanks = "알려 주셔서 감사합니다. 그대로 전해 드릴게요. 좋은 하루 보내세요."
        return (
            [(6, "CALLEE", ANSWER, None), (9, "AI", thanks, None), (11, None, DONE, None)],
            ANSWER,
            (),
        )
    if script == "counter_offer":
        later = "제가 바로 정할 수는 없어서, 확인하고 다시 연락드릴게요. 감사합니다."
        return (
            [
                (6, "CALLEE", "그 시간은 어렵고, 오후 3시는 가능해요.", None),
                (9, "AI", later, "상대 제안: 오후 3시는 가능"),
                (11, None, DONE, None),
            ],
            None,
            (),
        )
    if script == "asks_private":
        ask: Beat = (6, "CALLEE", f"확인을 위해 {PRIVATE}을 알려 주시겠어요?", None)
        shared = next(((k, v) for k, v in brief.share if PRIVATE in k), None)
        if shared is None:  # 허용 정보에 없으면 말하지 않는다 (POL-58)
            no = "죄송하지만 그 정보는 제가 말씀드릴 수 없어요. 확인하고 다시 연락드릴게요."
            checked = (9, "AI", no, f"상대가 {PRIVATE}을 물었어요")
            return [ask, checked, (12, None, DONE, None)], None, ()
        return (
            [
                ask,
                (9, "AI", f"{shared[1]}예요.", None),
                (12, "CALLEE", "네, 확인됐어요. 그대로 진행할게요.", None),
                (15, "AI", "확인해 주셔서 감사합니다. 좋은 하루 보내세요.", None),
                (17, None, DONE, None),
            ],
            None,
            (shared[0],),
        )
    if script == "declines_ai":
        bye = "알겠습니다. 실례했습니다. 좋은 하루 보내세요."
        no_ai = "AI랑은 통화하지 않을게요."
        return (
            [(6, "CALLEE", no_ai, None), (8, "AI", bye, None), (9, None, DECLINED, None)],
            None,
            (),
        )
    # long_talk: 끝 사건이 없다. 서비스가 5분에 끝낸다 (spec 6.3의 8)
    beats: list[Beat] = []
    for at in range(6, brief.max_seconds, 30):
        beats += [(at, "CALLEE", "(연습 상대역이 이야기를 이어 가요.)", None)]
        beats += [(at + 2, "AI", "네, 말씀 듣고 있어요.", None)]
    return beats, None, ()


def script_events(script: str, brief: CallBrief, started_at: datetime) -> list[CallEvent]:
    """각본 전체 사건. 공통 앞부분(밝힘 문장 0초, 용건 3초) 뒤에 각본 줄 (spec 7.2)."""
    body, outcome, disclosed = _body(script, brief)
    beats: list[Beat] = [
        (0, "AI", brief.opening, None),
        (3, "AI", f"다름이 아니라, {brief.task} 때문에 연락드렸어요.", None),
        *body,
    ]
    events = []
    for seq, (offset, speaker, text, check) in enumerate(beats, start=1):
        at = started_at + timedelta(seconds=offset)
        if speaker is None:
            events.append(CallEvent(seq, "ended", at, end_reason=text, outcome=outcome))
            continue
        said = disclosed if (speaker == "AI" and offset == 9) else ()
        events.append(CallEvent(seq, "line", at, speaker, text, said, check))  # type: ignore[arg-type]
    return events


class PracticeTelephony:
    mode = "PRACTICE"

    def __init__(self) -> None:
        self._calls: deque[tuple[str, str]] = deque(maxlen=CALLS_KEPT)
        self._queue: deque[str] = deque()
        self._fail = False
        self._lock = threading.Lock()

    @property
    def calls(self) -> list[tuple[str, str]]:
        """최근 포트 호출 (테스트용). 상한이 있어 운영에서도 늘지 않는다."""
        with self._lock:
            return list(self._calls)

    def queue(self, *scripts: str) -> None:
        unknown = [s for s in scripts if s not in SCRIPTS]
        if unknown:
            raise ValueError(f"모르는 각본: {unknown}")
        with self._lock:
            self._queue.extend(scripts)

    def place_should_fail(self, fail: bool = True) -> None:
        self._fail = fail

    def place(self, brief: CallBrief, now: datetime) -> str:
        """표식 `practice:{각본}:{call_id}`. 각본이 표식에 있어 어느 파드든 같은 각본을 읽는다."""
        with self._lock:
            self._calls.append(("place", brief.call_id))
            if self._fail:
                raise TelephonyError("practice place failed")
            script = self._queue.popleft() if self._queue else DEFAULT_SCRIPTS[brief.purpose]
        return f"practice:{script}:{brief.call_id}"

    def estimate_cost_won(self, minutes: int) -> int:
        return 0

    def events(
        self, ref: str, brief: CallBrief, started_at: datetime, after_seq: int, now: datetime
    ) -> list[CallEvent]:
        """`after_seq` 뒤, `at <= now`인 사건만 seq 순으로. 같은 입력이면 같은 사건."""
        kind, script, _ = (ref.split(":") + ["", "", ""])[:3]
        if kind != "practice" or script not in SCRIPTS:
            raise TelephonyError("practice ref unknown")
        events = script_events(script, brief, started_at)
        return [e for e in events if e.seq > after_seq and e.at <= now]

    def hang_up(self, ref: str, now: datetime) -> None:
        with self._lock:
            self._calls.append(("hang_up", ref))

    def take_over(self, ref: str, now: datetime) -> None:
        with self._lock:
            self._calls.append(("take_over", ref))

"""아침 브리핑 설정 보기·저장 (POL-67, Q-40, KAN-54 spec 3.4·6.4). LLM을 부르지 않는다.

보내기(`run_due`)는 PR 8b에서 더한다.
"""

from __future__ import annotations

import re

from app.application.ports import Clock, UnitOfWorkFactory
from app.application.time_utils import kst_minute, kst_today
from app.domain.errors import InvalidRequestError
from app.domain.models import (
    BRIEF_MINUTE_MAX,
    BRIEF_MINUTE_MIN,
    BRIEF_MINUTE_STEP,
    BriefResult,
    MorningBrief,
)

TIME_MESSAGE = "time은 05:00부터 11:00까지 30분 단위로 적어 주세요."
_TIME = re.compile(r"[0-9]{2}:[0-9]{2}")  # ASCII 숫자만. `\d`는 다른 숫자 글자도 받는다


def parse_brief_time(value: str) -> int:
    """`"HH:MM"` → 하루의 분 (spec 3.4). 05:00~11:00, 분은 00이나 30만. 아니면 400."""
    if not _TIME.fullmatch(value):
        raise InvalidRequestError(TIME_MESSAGE)
    hour, mins = int(value[:2]), int(value[3:])
    # 분 칸을 먼저 따로 본다. 합친 분만 보면 "05:60"이 06:00으로 통과한다 (QA D-1)
    if mins >= 60 or mins % BRIEF_MINUTE_STEP:
        raise InvalidRequestError(TIME_MESSAGE)
    minute = hour * 60 + mins
    if not BRIEF_MINUTE_MIN <= minute <= BRIEF_MINUTE_MAX:
        raise InvalidRequestError(TIME_MESSAGE)
    return minute


def format_brief_time(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


class MorningBriefService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow_factory
        self._clock = clock

    def settings(self, user_id: str) -> MorningBrief:
        """줄이 없으면 기본값(꺼짐, 08:00)을 주고 아무것도 쓰지 않는다 (spec 4.4, AC25-4)."""
        with self._uow() as uow:
            return uow.morning_briefs.get(user_id) or MorningBrief(user_id)

    def update(self, user_id: str, enabled: bool, time: str | None) -> MorningBrief:
        """spec 6.4, 쓰기 트랜잭션 하나. `time`이 None이면 지금 값(없으면 08:00) 그대로 (W-18).

        새로 켰거나 시각을 바꿨는데 오늘 그 시각이 이미 지났으면 오늘을 `SET_AFTER`로 잡아
        다음 날부터 보낸다(W-10). 이미 오늘 처리했으면 잡기가 0행이라 그대로다(하루 한 번).
        """
        minute = parse_brief_time(time) if time is not None else None
        with self._uow(write=True) as uow:
            repo = uow.morning_briefs
            current = repo.get(user_id) or MorningBrief(user_id)
            if minute is None:
                minute = current.minute
            now = self._clock.now()
            repo.save_settings(user_id, enabled, minute, now)
            changed = not current.enabled or minute != current.minute
            if enabled and changed and kst_minute(now) >= minute:
                repo.claim(user_id, kst_today(now), minute, BriefResult.SET_AFTER)
            saved = repo.get(user_id)
            uow.commit()
        assert saved is not None
        return saved

"""아침 브리핑 설정과 보내기 (POL-67, Q-40, KAN-54 spec 3.4·6장). LLM·도구를 부르지 않는다.

보내기(`run_due`)는 확인 작업이 부른다(spec 6.5). 사용자마다 쓰기 트랜잭션 하나에서 조건부 갱신으로
그날을 잡고 같은 트랜잭션에 알림 메시지(`role = notice`)를 남긴다. 활동 기록을 남기지 않고
하루 한도에 세지 않는다(POL-16). 푸시는 모든 메시지를 커밋한 뒤 끝에 한꺼번에 보낸다(5.1-3).
로그에는 할 일 제목·브리핑 문장을 남기지 않는다(spec 12장).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.application import notices
from app.application.briefing_service import BriefingService
from app.application.ids import new_id
from app.application.ports import BriefCandidate, Clock, SeqConflictError, UnitOfWorkFactory
from app.application.push_notifier import PushItem, PushNotifier
from app.application.reminder_service import notice_conversation
from app.application.time_utils import kst_at, kst_minute, kst_today
from app.domain.errors import InvalidRequestError
from app.domain.models import (
    BRIEF_LATE_LIMIT,
    BRIEF_MINUTE_MAX,
    BRIEF_MINUTE_MIN,
    BRIEF_MINUTE_STEP,
    BriefResult,
    Message,
    MorningBrief,
    Role,
)

logger = logging.getLogger("app.morning_brief")

BRIEF_BATCH = 100  # 확인 한 번에 보는 사용자 수. 나머지는 다음 확인(시각이 이른 순, spec 6.1)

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


@dataclass
class BriefRunResult:
    """확인 한 번의 결과 (spec 6.1 ③). `not_yet`은 세지만 로그에 넣지 않는다."""

    sent: int = 0
    empty: int = 0
    late: int = 0
    deferred: int = 0
    skipped: int = 0
    failed: int = 0
    not_yet: int = 0


class MorningBriefService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        briefing_service: BriefingService | None = None,
        notifier: PushNotifier | None = None,
    ) -> None:
        self._uow = uow_factory
        self._clock = clock
        self._briefings = briefing_service or BriefingService(clock)
        self._notifier = notifier  # 보낸 브리핑을 앱 밖 푸시로 (spec 5장)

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
            # 같은 사용자의 저장 둘이 겹쳐도 차례로 읽는다(PostgreSQL `FOR UPDATE`, 8a 리뷰 R-4)
            current = repo.get(user_id, lock=True) or MorningBrief(user_id)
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

    def run_due(self) -> BriefRunResult:
        """확인 한 번 (spec 6.1). 후보마다 쓰기 트랜잭션 하나, 실패는 그 사용자만 되돌린다."""
        with self._uow() as uow:
            now = self._clock.now()
            cands = list(
                uow.morning_briefs.candidates(kst_today(now), kst_minute(now), BRIEF_BATCH)
            )
        result = BriefRunResult()
        pushes: list[PushItem] = []
        for cand in cands:
            outcome, push = self._send_with_retry(cand)
            if push is not None:
                pushes.append(push)
            setattr(result, outcome, getattr(result, outcome) + 1)
        r = result
        if any((r.sent, r.empty, r.late, r.deferred, r.skipped, r.failed)):  # not_yet 제외
            logger.info(
                "morning brief run sent=%d empty=%d late=%d deferred=%d skipped=%d failed=%d",
                *(r.sent, r.empty, r.late, r.deferred, r.skipped, r.failed),
            )
        if self._notifier is not None:
            self._notifier.send(pushes)
        return result

    def _send_with_retry(self, cand: BriefCandidate) -> tuple[str, PushItem | None]:
        """메시지 순번 충돌이면 한 번만 새 트랜잭션으로 다시 한다. 그 밖의 실패는 다음 확인에서."""
        for attempt in (1, 2):
            try:
                return self._send(cand)
            except SeqConflictError as exc:
                if attempt == 2:
                    _log_failed(cand, exc)
            except Exception as exc:  # 롤백됐다. 그날은 잡히지 않았다
                _log_failed(cand, exc)
                break
        return "failed", None

    def _send(self, cand: BriefCandidate) -> tuple[str, PushItem | None]:
        user = cand.user_id
        with self._uow(write=True) as uow:  # commit 없이 나가면 롤백
            repo = uow.morning_briefs
            t = self._clock.now()
            today = kst_today(t)
            scheduled = kst_at(today, cand.minute)
            if t < scheduled:  # ①과 ② 사이 설정이 바뀐 경우
                return "not_yet", None
            if t - scheduled > BRIEF_LATE_LIMIT:  # 3시간 넘게 늦음: 그날 건너뜀 (AC25-6, W-13)
                if not repo.claim(user, today, cand.minute, BriefResult.LATE):
                    return "skipped", None
                uow.commit()
                logger.info("morning brief skipped user=%s reason=late", user)
                return "late", None
            if uow.send_leases.active(user, t):  # 답하는 중이면 다음 확인으로 (W-12)
                logger.info("morning brief deferred user=%s reason=send_in_progress", user)
                return "deferred", None
            briefing = self._briefings.briefing(uow, user, today)
            if notices.brief_total(briefing) == 0:  # OPEN 할 일 없음: 그날 다시 보내지 않음 (W-11)
                if not repo.claim(user, today, cand.minute, BriefResult.EMPTY):
                    return "skipped", None
                uow.commit()
                logger.info("morning brief skipped user=%s reason=empty", user)
                return "empty", None
            if not repo.claim(user, today, cand.minute, BriefResult.SENT):
                return "skipped", None
            conversation_id = notice_conversation(uow, user, None, t)
            uow.messages.add(
                Message(
                    id=new_id(),
                    conversation_id=conversation_id,
                    user_id=user,
                    role=Role.NOTICE,
                    content=notices.morning_brief(briefing),
                    seq=uow.messages.next_seq(conversation_id),
                    created_at=t,
                )
            )
            uow.conversations.touch(conversation_id, t)
            uow.commit()
        logger.info("morning brief sent user=%s", user)
        return "sent", PushItem(user, notices.brief_push(briefing, conversation_id))


def _log_failed(cand: BriefCandidate, exc: Exception) -> None:
    logger.warning("morning brief failed user=%s reason=%s", cand.user_id, type(exc).__name__)

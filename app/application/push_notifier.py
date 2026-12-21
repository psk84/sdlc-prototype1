"""푸시 보내기 (POL-66, KAN-54 spec 5장). 대화 안 알림 메시지를 커밋한 뒤에만 부른다.

네트워크 호출 동안 DB 트랜잭션을 쥐지 않는다(5.1-1). 푸시가 어떻게 끝나든 메시지와 알림 상태는
그대로다(`AC24-3`). 실패는 다시 보내지 않고(W-6), 404·410만 등록을 지운다.
주소·키·페이로드·할 일 제목은 로그에 남기지 않는다(spec 12장).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields

from app.application.ports import (
    PushMessage,
    PushOutcome,
    PushPort,
    PushTarget,
    UnitOfWorkFactory,
)
from app.application.push_rules import check_endpoint
from app.domain.errors import InvalidRequestError

logger = logging.getLogger("app.push")

PUSH_RUN_BUDGET_S = 30.0  # 확인 한 번의 푸시 시간 예산. 넘으면 남은 푸시는 버림 (W-8)
# 종류별 (TTL 초, 급함) (W-7)
DELIVERY: dict[str, tuple[int, str]] = {"reminder": (3600, "high"), "brief": (10800, "normal")}


@dataclass(frozen=True)
class PushItem:
    user_id: str
    message: PushMessage


@dataclass
class PushRunResult:
    sent: int = 0
    gone: int = 0
    failed: int = 0
    dropped: int = 0
    skipped: int = 0  # 저장된 주소가 규칙 밖이라 보내지 않음(등록은 그대로, KAN-62 5.1)


class PushNotifier:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        port: PushPort,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._uow = uow_factory
        self._port = port
        self._monotonic = monotonic

    def send(self, items: Sequence[PushItem]) -> PushRunResult:
        """모은 푸시를 차례로 보낸다 (spec 5.2). 꺼져 있거나 보낼 것이 없으면 DB도 읽지 않는다.

        한 사용자의 등록 읽기가 실패해도 로그 한 줄(예외 이름만)을 남기고 다음 사용자로 간다.
        """
        result = PushRunResult()
        if not self._port.available or not items:
            return result
        started = self._monotonic()
        for item in items:
            try:
                with self._uow() as uow:  # 읽기만, 보내기 전에 닫는다
                    subs = list(uow.push_subscriptions.list(item.user_id))
            except Exception as exc:  # 그 사용자만 건너뛰고 다음 사용자로 (7b 리뷰 R-1)
                logger.warning("push subscriptions read failed reason=%s", type(exc).__name__)
                continue
            ttl_s, urgency = DELIVERY[item.message.kind]
            gone_ids: list[str] = []
            for sub in subs:
                if self._monotonic() - started > PUSH_RUN_BUDGET_S:
                    result.dropped += 1
                    continue
                try:  # 저장소에 규칙 밖 주소가 들어가 있어도 보내지 않는다 (7b 리뷰 R-2)
                    check_endpoint(sub.endpoint)
                except InvalidRequestError:
                    logger.warning(
                        "push send skipped subscription=%s reason=invalid_endpoint", sub.id
                    )
                    result.skipped += 1
                    continue
                target = PushTarget(sub.id, sub.endpoint, sub.p256dh, sub.auth)
                outcome = self._send_one(target, item.message, ttl_s, urgency)
                if outcome is PushOutcome.SENT:
                    result.sent += 1
                elif outcome is PushOutcome.GONE:
                    gone_ids.append(sub.id)
                else:
                    result.failed += 1
            result.gone += len(gone_ids)
            self._remove(gone_ids)
        if any(getattr(result, f.name) for f in fields(result)):
            logger.info(
                "push run sent=%d gone=%d failed=%d dropped=%d skipped=%d",
                result.sent,
                result.gone,
                result.failed,
                result.dropped,
                result.skipped,
            )
        return result

    def _send_one(
        self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str
    ) -> PushOutcome:
        try:
            return self._port.send(target, message, ttl_s, urgency)
        except Exception:  # 어댑터 버그. 다음 등록으로 간다
            logger.warning("push send failed subscription=%s reason=error", target.subscription_id)
            return PushOutcome.FAILED

    def _remove(self, ids: list[str]) -> None:
        """만료 등록을 지운다. 실패하면 로그만(다음 푸시 때 다시 GONE이 와서 지운다)."""
        if not ids:
            return
        try:
            with self._uow(write=True) as uow:
                uow.push_subscriptions.delete_ids(ids)
                uow.commit()
        except Exception as exc:
            logger.warning("push subscription remove failed reason=%s", type(exc).__name__)
            return
        for sub_id in ids:
            logger.info("push subscription removed subscription=%s reason=gone", sub_id)

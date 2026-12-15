"""푸시 등록 보기·하기·지우기 (POL-66, KAN-54 spec 4.1~4.3·9.3). LLM을 부르지 않는다."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.application import push_rules
from app.application.ids import new_id
from app.application.ports import (
    Clock,
    PushEndpointTakenError,
    PushPort,
    UnitOfWorkFactory,
)
from app.domain.errors import PushSubscriptionNotFoundError, PushUnavailableError
from app.domain.models import PUSH_MAX_PER_USER, PushSubscription


@dataclass(frozen=True)
class PushStatus:
    """`GET /v1/push` (spec 4.1). 등록은 id·시각만 내보낸다(W-23)."""

    available: bool
    public_key: str | None
    subscriptions: Sequence[PushSubscription]


@dataclass(frozen=True)
class Registered:
    subscription: PushSubscription
    created: bool  # 새 등록이면 True(201), 같은 사용자의 같은 주소면 False(200, W-3)


class PushService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock, push: PushPort) -> None:
        self._uow = uow_factory
        self._clock = clock
        self._push = push

    def status(self, user_id: str) -> PushStatus:
        """키가 없어도 남은 등록을 보여준다 (spec 4.1)."""
        with self._uow() as uow:
            subs = uow.push_subscriptions.list(user_id)
        available = self._push.available
        return PushStatus(available, self._push.public_key if available else None, subs)

    def register(self, user_id: str, endpoint: str, p256dh: str, auth: str) -> Registered:
        """spec 4.2 ②~④. 같은 주소를 동시에 저장해 유일 위반이면 처음부터 한 번 다시 한다(9.3)."""
        if not self._push.available:
            raise PushUnavailableError()
        parsed = push_rules.parse_subscription(endpoint, p256dh, auth)
        try:
            return self._register_once(user_id, parsed)
        except PushEndpointTakenError:
            return self._register_once(user_id, parsed)  # 두 번째 실패는 그대로 올린다(500)

    def _register_once(self, user_id: str, sub: push_rules.SubscriptionInput) -> Registered:
        with self._uow(write=True) as uow:
            repo = uow.push_subscriptions
            existing = repo.by_endpoint(sub.endpoint)
            if existing is not None and existing.user_id == user_id:
                repo.update_keys(existing.id, sub.p256dh, sub.auth)
                uow.commit()
                return Registered(replace(existing, p256dh=sub.p256dh, auth=sub.auth), False)
            if existing is not None:  # 다른 사용자의 브라우저 주소는 옮긴다 (W-2)
                repo.delete(existing.id, existing.user_id)
            repo.lock_user(user_id)
            new = PushSubscription(
                id=new_id(),
                user_id=user_id,
                endpoint=sub.endpoint,
                p256dh=sub.p256dh,
                auth=sub.auth,
                created_at=self._clock.now(),
            )
            repo.add(new)
            # 6번째면 가장 오래된 것을 지운다 (AC24-6). 시각이 같아도 새 등록은 남긴다 (R-1)
            repo.trim(user_id, PUSH_MAX_PER_USER, protect=new.id)
            uow.commit()
        return Registered(new, True)

    def delete(self, user_id: str, subscription_id: str) -> None:
        """없거나 다른 사용자의 것이면 404 (spec 4.3). 키가 없어도 지울 수 있다(W-4)."""
        with self._uow(write=True) as uow:
            if not uow.push_subscriptions.delete(subscription_id, user_id):
                raise PushSubscriptionNotFoundError()
            uow.commit()

"""리마인더 확인 작업 (KAN-47 spec 6.5, DS-4). 앱을 움직이는 쪽이라 inbound 어댑터에 둔다.

시작하면 바로 한 번(서버가 꺼졌던 동안의 늦은 알림, AC21-5), 그 뒤 간격마다 `run_due()`를 부른다.
파드가 여럿이어도 잡기가 조건부 갱신이라 한 번만 간다(SQ-3).
"""

from __future__ import annotations

import logging
import threading
from typing import Protocol

logger = logging.getLogger("app.reminder")

STOP_JOIN_S = 5.0


class _Runs(Protocol):
    def run_due(self) -> object: ...


class ReminderJob:
    def __init__(self, service: _Runs, interval_s: float) -> None:
        self._service = service
        self._interval_s = interval_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="reminder-job", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(STOP_JOIN_S)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._service.run_due()
            except Exception as exc:  # 잡아서 남기고 계속 돈다
                logger.warning("reminder job error reason=%s", type(exc).__name__)
            self._stop.wait(self._interval_s)

"""리마인더 확인 작업 (KAN-47 spec 6.5, DS-4). 앱을 움직이는 쪽이라 inbound 어댑터에 둔다.

시작하면 바로 한 번(서버가 꺼졌던 동안의 늦은 알림, AC21-5), 그 뒤 간격마다 `run_due()`를 부른다.
파드가 여럿이어도 잡기가 조건부 갱신이라 한 번만 간다(SQ-3).
같은 꼴로 다른 서비스(통화 작업, KAN-56 spec 6.3)를 돌릴 때는 `name`·`label`로 스레드 이름과
예외 로그 문구를 따로 준다(sprint6 G2 G-8 리드 결정). 로거도 `logger_name`으로 따로 준다
(통화 작업은 `app.call`, KAN-56 리뷰 10a S-3). 기본값은 리마인더의 것 그대로다.
같은 간격으로 더 돌 확인(아침 브리핑, KAN-54 spec 6.5)은 `*more`로 받아 회차마다 차례로 부른다.
하나의 예외가 다른 것을 막지 않는다. 더 받는 것이 없으면 지금과 같은 동작이다.
"""

from __future__ import annotations

import logging
import threading
from typing import Protocol

STOP_JOIN_S = 5.0


class _Runs(Protocol):
    def run_due(self) -> object: ...


class ReminderJob:
    def __init__(
        self,
        service: _Runs,
        interval_s: float,
        *more: _Runs,
        name: str = "reminder-job",
        label: str = "reminder job",
        logger_name: str = "app.reminder",
    ) -> None:
        self._service = service
        self._more = more
        self._interval_s = interval_s
        self._name = name
        self._label = label
        self._logger = logging.getLogger(logger_name)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name=self._name, daemon=True)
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
                self._logger.warning("%s error reason=%s", self._label, type(exc).__name__)
            for runner in self._more:
                try:
                    runner.run_due()
                except Exception as exc:
                    self._logger.warning(
                        "background job error runner=%s reason=%s",
                        type(runner).__name__,
                        type(exc).__name__,
                    )
            self._stop.wait(self._interval_s)

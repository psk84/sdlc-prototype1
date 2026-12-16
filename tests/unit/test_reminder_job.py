"""확인 작업 스레드 (KAN-47 spec 6.5, 6.6 표 아래). 가짜 서비스로 부른 횟수만 본다."""

from __future__ import annotations

import logging
import os
import threading

from app.adapters.inbound.jobs.reminder_job import ReminderJob
from app.config import Settings


class _Service:
    def __init__(self, fail_first: int = 0) -> None:
        self.calls = 0
        self.fail_first = fail_first
        self.reached = threading.Event()  # 이 횟수에 닿으면 켜진다
        self.target = 1

    def run_due(self) -> None:
        self.calls += 1
        if self.calls >= self.target:
            self.reached.set()
        if self.calls <= self.fail_first:
            raise RuntimeError("boom")


def test_runs_once_right_after_start_then_waits_for_interval():
    service = _Service()
    job = ReminderJob(service, interval_s=3600)
    job.start()
    try:
        assert service.reached.wait(2)
    finally:
        job.stop()
    assert service.calls == 1


def test_stop_ends_thread_and_no_more_calls():
    service = _Service()
    service.target = 3
    job = ReminderJob(service, interval_s=0.01)
    job.start()
    assert service.reached.wait(2)
    job.stop()
    assert job._thread is not None and not job._thread.is_alive()
    after = service.calls
    threading.Event().wait(0.05)
    assert service.calls == after


def test_error_is_logged_and_next_interval_runs_again(caplog):
    service = _Service(fail_first=2)
    service.target = 3
    job = ReminderJob(service, interval_s=0.01)
    with caplog.at_level(logging.WARNING, logger="app.reminder"):
        job.start()
        try:
            assert service.reached.wait(2)
        finally:
            job.stop()
    assert service.calls >= 3
    assert caplog.text.count("reminder job error reason=RuntimeError") == 2
    assert "boom" not in caplog.text


def test_stop_before_start_is_safe():
    ReminderJob(_Service(), interval_s=1).stop()


def test_interval_setting_default_and_tests_turn_it_off():
    assert Settings.model_fields["reminder_check_interval_seconds"].default == 15
    # tests/conftest.py pytest_configure (spec 6.5)
    assert os.environ["REMINDER_CHECK_INTERVAL_SECONDS"] == "0"
    assert Settings(_env_file=None).reminder_check_interval_seconds == 0


def test_named_job_uses_its_own_thread_name_and_error_line(caplog):
    # 통화 작업(KAN-56 spec 6.3)은 같은 꼴로 돌되 스레드 이름·예외 로그가 따로다 (G2 G-8 리드 결정)
    service = _Service(fail_first=1)
    service.target = 2
    job = ReminderJob(service, interval_s=0.01, name="call-job", label="call job")
    with caplog.at_level(logging.WARNING, logger="app.reminder"):
        job.start()
        try:
            assert job._thread is not None and job._thread.name == "call-job"
            assert service.reached.wait(2)
        finally:
            job.stop()
    assert "call job error reason=RuntimeError" in caplog.text
    assert "reminder job error" not in caplog.text
    assert not job._thread.is_alive()


def test_default_name_and_error_line_stay_the_reminders():
    job = ReminderJob(_Service(), interval_s=3600)
    job.start()
    try:
        assert job._thread is not None and job._thread.name == "reminder-job"
    finally:
        job.stop()

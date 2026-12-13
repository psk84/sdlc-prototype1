"""KAN-33 화면 실패 스크린샷 판단 (spec 2.3, AC33-5)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.allure_support import attach_failure_screenshot

PNG = b"\x89PNG\r\n\x1a\nfake"


class FakePage:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict] = []

    def screenshot(self, **kwargs) -> bytes:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return PNG


def _report(when: str, failed: bool) -> SimpleNamespace:
    return SimpleNamespace(when=when, failed=failed)


def test_ac33_5_failed_call_attaches_one_full_page_png():
    page, attached = FakePage(), []
    assert attach_failure_screenshot(page, _report("call", True), attached.append) is True
    assert attached == [PNG]
    assert page.calls == [{"full_page": True}]


@pytest.mark.parametrize(
    "report",
    [_report("call", False), _report("setup", True), _report("teardown", True)],
    ids=["passed", "setup-failed", "teardown-failed"],
)
def test_ac33_5_no_attachment_unless_call_failed(report):
    page, attached = FakePage(), []
    assert attach_failure_screenshot(page, report, attached.append) is False
    assert attached == []
    assert page.calls == []


def test_ac33_5_no_attachment_without_page():
    attached: list[bytes] = []
    assert attach_failure_screenshot(None, _report("call", True), attached.append) is False
    assert attached == []


def test_ac33_5_screenshot_error_is_swallowed():
    page, attached = FakePage(error=RuntimeError("Target page has been closed")), []
    assert attach_failure_screenshot(page, _report("call", True), attached.append) is False
    assert attached == []

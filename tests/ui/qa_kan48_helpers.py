"""KAN-48 화면 PR(5c부터) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS를 읽지 않았다. 선택자는 spec
`docs/specs/KAN-48/spec.md` 12장 표와 PR #41 본문 "QA 넘김"에 적힌 것, 그리고 접근성 이름만 쓴다.
기대 문구는 spec 3.6(탭 이름), 8장(연습 모드), 11장(화면 문구), KAN-42 spec 5.1(고지)에서 옮겼다.
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

# ---- 폭 (spec 3.4: 나누는 폭 720px, 좁은 화면은 390px에서 확인) ----

WIDE = {"width": 1280, "height": 900}
NARROW = {"width": 390, "height": 844}

# ---- 기대 문구 (문서에서 옮김) ----

# spec 3.6 탭 표, 11장 VIEW_LABELS
VIEW_NAMES = ("대화", "할 일", "알림과 기록")
VIEW_IDS = {"대화": "chat", "할 일": "todos", "알림과 기록": "records"}
# spec 8장, 11장 PRACTICE_LABEL / PRACTICE_TITLE
TEXT_PRACTICE = "연습 모드"
TEXT_PRACTICE_TITLE = "실제 모델이 아닌 정해진 답으로 돌아요"
# spec 11장 "그 밖 화면 글자(HTML에 그대로)"
TEXT_SKIP = "입력창으로 건너뛰기"
TEXT_RAIL_TOGGLE = "대화 목록"
# spec 3.2 `--tap-min`, 16장 "좁은 화면 버튼·탭·칩 높이 44px 이상"
TAP_MIN = 44

HEALTH_URL = re.compile(r"/health(\?.*)?$")
GUIDE_CLOSE = "이용 안내 닫기"


# ---- 화면 요소 (spec 12.3) ----


def tab(page: Page, name: str) -> Locator:
    return page.locator(f"#tab-{VIEW_IDS[name]}")


def view(page: Page, name: str) -> Locator:
    return page.locator(f"#view-{VIEW_IDS[name]}")


def rail(page: Page) -> Locator:
    return page.locator("#conversation-rail")


def rail_toggle(page: Page) -> Locator:
    return page.locator("#toggle-conversations")


def practice_badge(page: Page) -> Locator:
    return page.locator("[data-testid=practice-badge]")


def expect_only_view(page: Page, name: str) -> None:
    """고른 탭만 `aria-selected=true`이고 그 보기만 보인다 (spec 3.6)."""
    for other in VIEW_NAMES:
        selected = "true" if other == name else "false"
        expect(tab(page, other)).to_have_attribute("aria-selected", selected)
        if other == name:
            expect(view(page, other)).to_be_visible()
        else:
            expect(view(page, other)).to_be_hidden()


def open_rail_if_narrow(page: Page) -> None:
    """좁은 화면이면 서랍 버튼으로 대화 목록을 연다 (spec 4.1)."""
    toggle = rail_toggle(page)
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
        toggle.click()
        expect(rail(page)).to_be_visible()


def close_rail_if_open(page: Page) -> None:
    toggle = rail_toggle(page)
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") == "true":
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "false")


# ---- 측정 ----


def has_horizontal_scroll(page: Page) -> bool:
    """spec 14 `AC20-5`: 가로 스크롤 없음(`scrollWidth <= clientWidth`)."""
    return page.evaluate(
        """() => {
            const d = document.documentElement;
            return d.scrollWidth > d.clientWidth || document.body.scrollWidth > d.clientWidth;
        }"""
    )


def shown_to_user(page: Page, selector: str) -> bool:
    """요소가 화면 안에 1px보다 큰 크기로 있는지(화면 밖이나 1px 숨김이면 False)."""
    return page.evaluate(
        """(sel) => {
            const el = document.querySelector(sel);
            if (!el) return false;
            const r = el.getBoundingClientRect();
            if (r.width <= 1 || r.height <= 1) return false;
            return r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
        }""",
        selector,
    )


def active_info(page: Page) -> dict:
    """지금 초점 요소의 id, 역할, 계산된 outline-style."""
    return page.evaluate(
        """() => {
            const el = document.activeElement;
            if (!el || el === document.body || el === document.documentElement) {
                return {body: true};
            }
            return {
                body: false,
                id: el.id || '',
                role: el.getAttribute('role') || '',
                choice: el.getAttribute('data-choice') || '',
                inRail: !!el.closest('#conversation-list'),
                outline: getComputedStyle(el).outlineStyle,
                tag: el.tagName,
            };
        }"""
    )


def press_until(page: Page, key: str, done, limit: int = 60, stops: list | None = None) -> dict:
    """`key`를 눌러 초점을 옮기다 `done(info)`가 참이면 멈춘다.

    지나가는 정지점마다 outline-style이 `solid`인지 본다(spec 14 `AC20-5` 키보드만, 3.8 초점 모양).
    """
    for _ in range(limit):
        page.keyboard.press(key)
        info = active_info(page)
        if info["body"]:
            continue
        if stops is not None:
            stops.append(info)
        assert info["outline"] == "solid", f"초점 고리가 실선이 아님: {info}"
        if done(info):
            return info
    raise AssertionError(f"{key}로 {limit}번 옮겨도 목표에 닿지 못함")


# ---- 대비 (WCAG 2.x 상대 휘도, spec 3.3과 같은 계산) ----

_RGB = re.compile(r"rgba?\(([^)]*)\)")


def parse_colors(text: str) -> list[tuple[float, float, float, float]]:
    """계산된 CSS 값에서 `rgb()`·`rgba()` 색을 순서대로 뽑는다."""
    out = []
    for m in _RGB.finditer(text):
        parts = [p.strip() for p in re.split(r"[,\s/]+", m.group(1)) if p.strip()]
        r, g, b = (float(p) for p in parts[:3])
        a = float(parts[3]) if len(parts) > 3 else 1.0
        out.append((r, g, b, a))
    return out


def _channel(c: float) -> float:
    c = c / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb: tuple[float, float, float]) -> float:
    r, g, b = rgb
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def composite(
    fg: tuple[float, float, float, float], bg: tuple[float, float, float]
) -> tuple[float, float, float]:
    r, g, b, a = fg
    return (r * a + bg[0] * (1 - a), g * a + bg[1] * (1 - a), b * a + bg[2] * (1 - a))


def gradient_samples(
    stops: list[tuple[float, float, float, float]], per_segment: int = 50
) -> list[tuple[float, float, float]]:
    """정지점 사이를 sRGB로 고르게 나눈 색들(정지점 포함)."""
    out: list[tuple[float, float, float]] = []
    for (r1, g1, b1, _), (r2, g2, b2, _) in zip(stops, stops[1:], strict=False):
        for i in range(per_segment + 1):
            t = i / per_segment
            out.append((r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t))
    if len(stops) == 1:
        out.append(stops[0][:3])
    return out

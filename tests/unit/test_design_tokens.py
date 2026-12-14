"""디자인 토큰 대비 (KAN-48 spec 3.2, 3.3, 14장 AC20-5, POL-54).

`tokens.css`의 색을 읽어 WCAG 상대 휘도로 대비를 계산한다. 글자는 4.5:1, 글자가 아닌
구성 요소 경계와 초점 고리는 3:1 이상이어야 한다.
"""

from __future__ import annotations

import re

import pytest

from app.adapters.inbound.web.mount import STATIC_DIR

TOKENS = (STATIC_DIR / "tokens.css").read_text(encoding="utf-8")
STYLES = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
WHITE = "#FFFFFF"
TEXT_MIN = 4.5
COMPONENT_MIN = 3.0


def tokens() -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", TOKENS))


def color(name: str) -> str:
    if name.startswith("#"):
        return name
    return tokens()[f"--color-{name}"].strip()


def header_colors() -> list[str]:
    return re.findall(r"#[0-9A-Fa-f]{6}", tokens()["--grad-header"])


def luminance(hex_color: str) -> float:
    def channel(i: int) -> float:
        c = int(hex_color[i : i + 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# spec 3.3 표의 글자 / 바탕 짝
TEXT_PAIRS = [
    ("text", "surface"),
    ("text", "bg"),
    ("text-muted", "surface"),
    ("text-muted", "bg"),
    ("text-muted", "surface-muted"),
    ("text-muted", "accent-soft"),
    ("text", "accent-soft"),
    (WHITE, "accent"),
    (WHITE, "accent-hover"),
    ("accent", "surface"),
    ("accent", "bg"),
    ("accent", "surface-muted"),
    ("accent-strong", "accent-soft"),
    (WHITE, "accent-strong"),
    ("warning-text", "warning-bg"),
    ("text", "warning-bg"),
    ("text-muted", "warning-bg"),
    ("notice-text", "notice-bg"),
    ("danger", "surface"),
    (WHITE, "danger"),
    ("danger-text", "danger-bg"),
    ("success-text", "success-bg"),
    ("text-muted", "success-bg"),
    ("band-text", "band-bg"),
    ("info-text", "info-bg"),
]

# 글자가 아닌 구성 요소 경계와 초점 고리
COMPONENT_PAIRS = [
    ("border-strong", "surface"),
    ("border-strong", "bg"),
    ("focus", "surface"),
]


def test_tokens_have_spec_values():
    t = tokens()
    assert t["--color-text"] == "#1E1B2E"
    assert t["--color-accent"] == "#5B3FD9"
    assert t["--font-sans"] == "system-ui, sans-serif"
    assert t["--tap-min"] == "44px"
    assert header_colors() == ["#EDE7FF", "#E3F1FF", "#FCE9F3"]


@pytest.mark.parametrize(("fg", "bg"), TEXT_PAIRS, ids=lambda v: v)
def test_text_contrast_at_least_4_5(fg, bg):
    ratio = contrast(color(fg), color(bg))
    assert ratio >= TEXT_MIN, f"{fg} / {bg} = {ratio:.2f}"


@pytest.mark.parametrize("fg", ["text", "text-muted"])
def test_header_text_contrast_at_least_4_5(fg):
    for bg in header_colors():
        ratio = contrast(color(fg), bg)
        assert ratio >= TEXT_MIN, f"{fg} / {bg} = {ratio:.2f}"


@pytest.mark.parametrize(("fg", "bg"), COMPONENT_PAIRS, ids=lambda v: v)
def test_component_contrast_at_least_3(fg, bg):
    ratio = contrast(color(fg), color(bg))
    assert ratio >= COMPONENT_MIN, f"{fg} / {bg} = {ratio:.2f}"


def test_contrast_matches_spec_examples():
    # spec 3.3 표의 숫자와 계산이 같은지 (반올림 소수 둘째 자리)
    assert round(contrast(color("text"), color("surface")), 2) == 16.78
    assert round(contrast(WHITE, color("accent")), 2) == 6.65
    assert round(contrast(color("border-strong"), color("surface")), 2) == 3.55


def test_tokens_only_in_root():
    assert TOKENS.count("{") == 1
    assert ":root {" in TOKENS


def test_styles_use_only_system_font_token():
    assert "font-family: var(--font-sans)" in STYLES
    assert "@font-face" not in STYLES


def test_styles_use_tokens_for_every_color():
    # styles.css는 색을 var(--…)로만 쓴다 (spec 3.2 끝, 14장 AC20-5)
    assert re.findall(r"#[0-9A-Fa-f]{3,8}\b", STYLES) == []
    assert re.findall(r"\b(?:rgba?|hsla?)\(", STYLES) == []

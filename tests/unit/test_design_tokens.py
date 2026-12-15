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

# styles.css가 실제로 쓰지만 3.3 표에 없는 짝 (POL-54 4.5:1, spec 16장 3:1, Review R-1)
USED_TEXT_PAIRS = [
    ("text", "surface-muted"),  # 사용자 말풍선, 오늘 요약, 읽기 전용 입력창
    ("danger", "surface-muted"),  # 입력 영역 안 글자 수 넘침
    ("danger-text", "surface"),  # 할 일 지우기 확인 글자
    ("text", "danger-bg"),  # 기한 지난 할 일 제목
    ("text-muted", "danger-bg"),  # 기한 지난 할 일 줄의 알림 표시 (6b)
    ("text", "success-bg"),  # 최근 알림의 새 알림 줄 제목 (6b-2)
]
USED_COMPONENT_PAIRS = [
    ("border-strong", "surface-muted"),  # 입력 영역 안 입력창 테두리
    ("border-strong", "danger-bg"),  # 기한 지난 할 일 줄의 버튼·고치기 입력칸
    ("focus", "bg"),
    ("focus", "surface-muted"),
    ("focus", "danger-bg"),
    ("focus", "warning-bg"),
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


@pytest.mark.parametrize(("fg", "bg"), USED_TEXT_PAIRS, ids=lambda v: v)
def test_used_text_pairs_outside_table_at_least_4_5(fg, bg):
    ratio = contrast(color(fg), color(bg))
    assert ratio >= TEXT_MIN, f"{fg} / {bg} = {ratio:.2f}"


@pytest.mark.parametrize(("fg", "bg"), USED_COMPONENT_PAIRS, ids=lambda v: v)
def test_used_component_pairs_outside_table_at_least_3(fg, bg):
    ratio = contrast(color(fg), color(bg))
    assert ratio >= COMPONENT_MIN, f"{fg} / {bg} = {ratio:.2f}"


def test_focus_ring_on_header_at_least_3():
    # 상단 바 버튼의 초점 고리는 머리 띠 위에 그려진다 (spec 3.8, Review R-1)
    for bg in header_colors():
        ratio = contrast(color("focus"), bg)
        assert ratio >= COMPONENT_MIN, f"focus / {bg} = {ratio:.2f}"


def header_gradient_samples(steps: int = 100) -> list[str]:
    """`--grad-header`의 정지점 사이를 sRGB로 고르게 나눈 색들 (정지점 위치 % 포함)."""
    stops = [
        (float(pos), color)
        for color, pos in re.findall(r"(#[0-9A-Fa-f]{6})\s+(\d+)%", tokens()["--grad-header"])
    ]
    samples = []
    for i in range(steps + 1):
        at = 100 * i / steps
        (p0, c0), (p1, c1) = next(
            (a, b) for a, b in zip(stops, stops[1:], strict=False) if a[0] <= at <= b[0]
        )
        t = 0 if p1 == p0 else (at - p0) / (p1 - p0)
        rgb = [
            round(int(c0[k : k + 2], 16) + t * (int(c1[k : k + 2], 16) - int(c0[k : k + 2], 16)))
            for k in (1, 3, 5)
        ]
        samples.append("#" + "".join(f"{v:02X}" for v in rgb))
    return samples


def test_topbar_button_border_on_header_gradient_at_least_3():
    # 5c: 좁은 화면에서 사용자 버튼이 셋째 줄 왼쪽(머리 띠의 가장 밝은 보라 쪽)으로 온다.
    # 상단 바 버튼 테두리는 머리 띠 어디에서나 3:1 이상이어야 한다 (spec 3.3·16장, 5b Review R-3)
    rule = re.search(r"\.topbar button \{[^}]*border-color: var\(--color-([a-z-]+)\)", STYLES)
    assert rule, ".topbar button 테두리 규칙이 없다"
    border = color(rule.group(1))
    samples = header_gradient_samples()
    assert len(samples) == 101 and samples[0] == "#EDE7FF" and samples[-1] == "#FCE9F3"
    worst = min(contrast(border, bg) for bg in samples)
    assert worst >= COMPONENT_MIN, f"{rule.group(1)} / 머리 띠 최저 {worst:.2f}"
    # 버튼 안쪽(흰 바탕)과의 경계도 3:1 이상
    assert contrast(border, color("surface")) >= COMPONENT_MIN


def test_default_button_border_alone_fails_on_header_left():
    # 왜 상단 바만 따로 정하는지: 기본 테두리(border-strong)는 머리 띠 왼쪽 보라에서 3:1에 못 미친다
    assert contrast(color("border-strong"), "#EDE7FF") < COMPONENT_MIN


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


def test_focus_outline_never_removed():
    # spec 3.8: `outline: none`을 쓰지 않고 :focus-visible 고리를 둔다 (Review R-2)
    ring = ":focus-visible { outline: 3px solid var(--color-focus); outline-offset: 2px; }"
    assert ring in STYLES
    assert re.findall(r"outline\s*:\s*(?:none|0)\b", STYLES) == []


def test_hidden_attribute_wins_over_class_display():
    # spec 3.4: display를 정한 클래스가 hidden 속성을 이기지 않게 전역 규칙을 둔다 (Review R-2)
    assert "[hidden] { display: none !important; }" in STYLES

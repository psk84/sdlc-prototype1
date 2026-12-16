"""QA 인수 테스트: S20 새 디자인 중 PR 5b(토큰과 모양)가 맡은 부분 (KAN-48).

기준: 기획서 `AC20-4`·`AC20-5`(대비), 정책서 POL-54, spec KAN-48 2.1(파일과 들어오는 PR),
2.2-3(토큰 링크 순서), 3.1(자산 세 가지), 3.2(토큰 값), 3.3(대비 표), 3.7(정지 아바타),
12.3(5b 선택자), 14장 매핑의 로컬 행.

기대값은 모두 spec 문장과 표에서 가져왔다. 화면 파일은 공개 HTTP(`GET /`, `GET /static/…`)로
받아 읽고, 2.1 파일 목록 비교에만 정적 폴더의 파일 이름을 본다. QA는 애플리케이션 코드를
읽지 않았다.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "app" / "adapters" / "inbound" / "web" / "static"  # spec 2.1

# spec 3.2 색 토큰 (대비 계산의 입력)
SPEC_COLORS = {
    "--color-bg": "#F7F5FB",
    "--color-surface": "#FFFFFF",
    "--color-surface-muted": "#F1EEF8",
    "--color-text": "#1E1B2E",
    "--color-text-muted": "#5B5670",
    "--color-accent": "#5B3FD9",
    "--color-accent-hover": "#4A2FC4",
    "--color-accent-soft": "#ECE7FD",
    "--color-accent-strong": "#3F2A9E",
    "--color-border": "#DDD8EA",
    "--color-border-strong": "#8A84A3",
    "--color-focus": "#5B3FD9",
    "--color-warning-bg": "#FFF4D6",
    "--color-warning-text": "#6B4500",
    "--color-notice-bg": "#FFF0E6",
    "--color-notice-text": "#8F3A00",
    "--color-danger": "#B42318",
    "--color-danger-bg": "#FDECEA",
    "--color-danger-text": "#8A1C12",
    "--color-success-bg": "#E6F6EE",
    "--color-success-text": "#14532D",
    "--color-band-bg": "#EEEAF6",
    "--color-band-text": "#3D3852",
    "--color-info-bg": "#E3F1FF",
    "--color-info-text": "#0B4A8B",
    "--color-orb-1": "#B9A8FF",
    "--color-orb-2": "#7FC4FF",
    "--color-orb-3": "#FFB3D9",
    "--color-orb-warm-1": "#FFD27A",
    "--color-orb-warm-2": "#FF9F6B",
}
HEADER_STOPS = ("#EDE7FF", "#E3F1FF", "#FCE9F3")  # spec 3.2 `--grad-header`
WHITE = "#FFFFFF"  # spec 3.3 "흰색"

# spec 3.3: (글자, 바탕, 표의 대비, 기준)
TEXT_PAIRS = [
    ("--color-text", "--color-surface", 16.78),
    ("--color-text", "--color-bg", 15.51),
    ("--color-text-muted", "--color-surface", 6.98),
    ("--color-text-muted", "--color-bg", 6.45),
    ("--color-text-muted", "--color-surface-muted", 6.09),
    ("--color-text-muted", "--color-accent-soft", 5.79),
    ("--color-text", "--color-accent-soft", 13.92),
    (WHITE, "--color-accent", 6.65),
    (WHITE, "--color-accent-hover", 8.42),
    ("--color-accent", "--color-surface", 6.65),
    ("--color-accent", "--color-bg", 6.15),
    ("--color-accent", "--color-surface-muted", 5.80),
    ("--color-accent-strong", "--color-accent-soft", 8.55),
    (WHITE, "--color-accent-strong", 10.31),
    ("--color-warning-text", "--color-warning-bg", 7.74),
    ("--color-text", "--color-warning-bg", 15.31),
    ("--color-text-muted", "--color-warning-bg", 6.37),
    ("--color-notice-text", "--color-notice-bg", 6.80),
    ("--color-danger", "--color-surface", 6.57),
    (WHITE, "--color-danger", 6.57),
    ("--color-danger-text", "--color-danger-bg", 8.14),
    ("--color-success-text", "--color-success-bg", 8.15),
    ("--color-text-muted", "--color-success-bg", 6.24),
    ("--color-band-text", "--color-band-bg", 9.40),
    ("--color-info-text", "--color-info-bg", 7.73),
]
COMPONENT_PAIRS = [
    ("--color-border-strong", "--color-surface", 3.55),
    ("--color-border-strong", "--color-bg", 3.28),
    ("--color-focus", "--color-surface", 6.65),
]
HEADER_RANGES = {"--color-text": (13.96, 14.62), "--color-text-muted": (5.81, 6.08)}

# spec 2.1 파일 표의 "들어오는 PR"
SPEC_FILES = {
    "index.html": "기존",
    "tokens.css": "5b",
    "styles.css": "기존",
    "app.js": "기존",
    "api.js": "기존",
    "messages.js": "기존",
    "dom.js": "5a",
    "state.js": "5a",
    "format.js": "5a",
    "view-chat.js": "5a",
    "view-todos.js": "5a",
    "view-approvals.js": "5a",
    "view-activity.js": "5a",
    "view-guide.js": "5a",
    "view-nav.js": "5c",
    "stream.js": "6a",
    "avatar.js": "6a",
    "view-ideas.js": "6b",
    "view-reminders.js": "6b",
}
UP_TO_5B = {"기존", "5a", "5b"}


def _later_spec_new_files() -> set[str]:
    """뒤 스프린트 spec이 `static/` 바로 아래에 더한 새 파일.

    KAN-54 spec 2장 "새:" 줄(PR 11a)과
    KAN-56 spec 2장 `inbound/web/static/` 줄의 `이름(새)`(PR 12a·12b).
    """
    text = (ROOT / "docs" / "specs" / "KAN-54" / "spec.md").read_text(encoding="utf-8")
    kan54 = set(re.findall(r"^\s*adapters/inbound/web/static/([\w.-]+)\s+새:", text, re.M))
    text = (ROOT / "docs" / "specs" / "KAN-56" / "spec.md").read_text(encoding="utf-8")
    line = re.search(r"^\s*inbound/web/static/\s+#(.*)$", text, re.M).group(1)
    return kan54 | set(re.findall(r"([\w.-]+)\(새\)", line))


TEXT_MIN = 4.5  # POL-54, AC20-5
COMPONENT_MIN = 3.0  # spec 3.3 구성 요소 경계, 초점 고리
SPEC_ROUNDING = 0.011  # 3.3 표는 소수 둘째 자리


# ---- 도우미 ----


def _luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: str, b: str) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _root_tokens(css: str) -> dict[str, str]:
    blocks = re.findall(r":root\s*\{([^}]*)\}", _strip_comments(css))
    tokens: dict[str, str] = {}
    for block in blocks:
        for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", block):
            tokens[name] = " ".join(value.split())
    return tokens


def _declarations(css: str) -> list[tuple[str, str]]:
    """가장 안쪽 `{…}` 블록의 선언(속성, 값) 목록."""
    result = []
    for block in re.findall(r"\{([^{}]*)\}", _strip_comments(css)):
        for part in block.split(";"):
            if ":" in part:
                prop, value = part.split(":", 1)
                result.append((prop.strip().lower(), value.strip()))
    return result


class _Tree(HTMLParser):
    """요소마다 (태그, 속성, 조상 태그·속성 목록, 글자)를 모은다."""

    VOID = {"meta", "link", "input", "br", "img", "hr", "source", "area", "base", "col", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.nodes: list[dict] = []

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "ancestors": list(self.stack), "text": ""}
        self.nodes.append(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.nodes.append(
            {"tag": tag, "attrs": dict(attrs), "ancestors": list(self.stack), "text": ""}
        )

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        for node in self.stack:
            node["text"] += data


def _tree(html: str) -> _Tree:
    tree = _Tree()
    tree.feed(html)
    return tree


def _classes(node: dict) -> set[str]:
    return set((node["attrs"].get("class") or "").split())


def _by_id(tree: _Tree, element_id: str) -> dict:
    found = [n for n in tree.nodes if n["attrs"].get("id") == element_id]
    assert len(found) == 1, f"#{element_id} 개수 {len(found)}"
    return found[0]


@pytest.fixture
def tokens(client) -> dict[str, str]:
    response = client.get("/static/tokens.css")
    assert response.status_code == 200
    return _root_tokens(response.text)


def _hex(tokens: dict[str, str], name: str) -> str:
    return name if name.startswith("#") else tokens[name]


# ---- AC20-5: 토큰과 대비 (spec 3.2·3.3) ----


def test_ac20_5_color_tokens_have_spec_values(tokens):
    actual = {name: tokens.get(name, "").upper() for name in SPEC_COLORS}
    assert actual == {name: value.upper() for name, value in SPEC_COLORS.items()}


def test_ac20_5_header_gradient_and_font_tokens(tokens):
    grad = tokens.get("--grad-header", "").upper()
    assert grad.startswith("LINEAR-GRADIENT(")
    for stop in HEADER_STOPS:
        assert stop in grad
    assert tokens.get("--font-sans") == "system-ui, sans-serif"  # spec 3.1 시스템 글꼴만


@pytest.mark.parametrize(("fg", "bg", "spec_ratio"), TEXT_PAIRS)
def test_ac20_5_text_pairs_at_least_4_5(tokens, fg, bg, spec_ratio):
    ratio = _contrast(_hex(tokens, fg), _hex(tokens, bg))
    assert ratio >= TEXT_MIN, (fg, bg, ratio)
    assert abs(ratio - spec_ratio) <= SPEC_ROUNDING, (fg, bg, ratio, spec_ratio)


@pytest.mark.parametrize("fg", sorted(HEADER_RANGES))
def test_ac20_5_text_on_header_band_at_least_4_5(tokens, fg):
    ratios = [_contrast(tokens[fg], stop) for stop in HEADER_STOPS]
    low, high = HEADER_RANGES[fg]
    assert min(ratios) >= TEXT_MIN, ratios
    assert abs(min(ratios) - low) <= SPEC_ROUNDING and abs(max(ratios) - high) <= SPEC_ROUNDING


@pytest.mark.parametrize(("fg", "bg", "spec_ratio"), COMPONENT_PAIRS)
def test_ac20_5_component_pairs_at_least_3_0(tokens, fg, bg, spec_ratio):
    ratio = _contrast(tokens[fg], tokens[bg])
    assert ratio >= COMPONENT_MIN, (fg, bg, ratio)
    assert abs(ratio - spec_ratio) <= SPEC_ROUNDING, (fg, bg, ratio, spec_ratio)


def test_ac20_5_styles_take_colors_only_from_tokens(client):
    """spec 3.2 끝: `styles.css`는 색을 `var(--…)`로만 쓴다(`#` 색 값 없음)."""
    css = client.get("/static/styles.css").text
    raw = [
        (prop, value)
        for prop, value in _declarations(css)
        if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", value)
    ]
    assert raw == []


def test_ac20_5_styles_use_system_font_token_only(client):
    css = client.get("/static/styles.css").text
    fonts = [value for prop, value in _declarations(css) if prop == "font-family"]
    assert all(value in {"var(--font-sans)", "inherit"} for value in fonts), fonts


# ---- AC20-4: 자산 (spec 3.1, 2.1, 2.2-3) ----


def test_ac20_4_page_and_styles_request_nothing_external(client):
    html = client.get("/").text
    css = client.get("/static/tokens.css").text + client.get("/static/styles.css").text
    assert "<img" not in html.lower()
    assert "@font-face" not in css and "@import" not in css
    for text in (html, css):
        refs = re.findall(r"url\(\s*['\"]?([^)'\"]*)", text)
        assert all(ref.startswith("#") for ref in refs), refs  # url(#…)만
    tree = _tree(html)
    for node in tree.nodes:
        for attr in ("src", "href"):
            value = node["attrs"].get(attr)
            if value and node["tag"] in {"link", "script", "img", "source", "iframe"}:
                assert "//" not in value and not value.startswith("/"), value


def test_ac20_4_tokens_linked_before_styles(client):
    links = [
        n["attrs"].get("href", "")
        for n in _tree(client.get("/").text).nodes
        if n["tag"] == "link" and n["attrs"].get("rel") == "stylesheet"
    ]
    assert "static/tokens.css" in links and "static/styles.css" in links, links
    assert links.index("static/tokens.css") < links.index("static/styles.css")


def test_ac20_4_static_files_follow_spec_2_1_table():
    entries = list(STATIC_DIR.iterdir())
    assert [e.name for e in entries if e.is_dir() and e.name != "__pycache__"] == []
    names = {e.name for e in entries if e.is_file()}
    allowed = set(SPEC_FILES) | _later_spec_new_files()
    assert names <= allowed, names - allowed
    assert {n for n, pr in SPEC_FILES.items() if pr in UP_TO_5B} <= names


# ---- AC20-1·AC20-3 중 5b 몫: 정지 아바타와 상태 글자 (spec 3.5·3.7·12.3) ----


def test_ac20_1_still_avatar_in_topbar(client):
    tree = _tree(client.get("/").text)
    avatar = _by_id(tree, "avatar")
    assert avatar["tag"] == "svg"
    assert "avatar" in _classes(avatar)
    assert avatar["attrs"].get("data-state") == "idle"
    assert avatar["attrs"].get("aria-hidden") == "true"
    assert avatar["attrs"].get("focusable") == "false"
    assert any(a["tag"] == "header" and "topbar" in _classes(a) for a in avatar["ancestors"])
    inside = [n for n in tree.nodes if avatar in n["ancestors"]]
    parts = set().union(*(_classes(n) for n in inside))
    assert {"orb", "orb-halo", "orb-ring", "orb-dots"} <= parts, parts
    assert [n["tag"] for n in inside if "style" in n["attrs"]] == []  # spec 2.2-4


def test_ac20_1_avatar_status_text_ready(client):
    tree = _tree(client.get("/").text)
    status = _by_id(tree, "avatar-status")
    assert status["attrs"].get("role") == "status"
    assert status["text"].strip() == "준비됐어요"  # spec 3.7 idle, 12.3 5b
    assert any(a["tag"] == "header" and "topbar" in _classes(a) for a in status["ancestors"])

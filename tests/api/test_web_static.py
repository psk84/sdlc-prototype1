"""웹 화면 서버 테스트 (KAN-10 spec 4장, 7장). 화면 동작은 tests/ui의 몫이다."""

from __future__ import annotations

import logging
import re

import pytest

from app.adapters.inbound.web.mount import SECURITY_HEADERS, STATIC_DIR

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)


def assert_security_headers(r) -> None:
    assert r.headers["content-security-policy"] == CSP
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_index_served_without_user_header(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/html; charset=utf-8"
    assert r.headers["cache-control"] == "no-cache"
    assert "<!doctype html>" in r.text.lower()
    assert_security_headers(r)


def test_index_links_only_local_assets(client):
    html = client.get("/").text
    # 상대 경로: /<서비스>/ 접두사 아래에서도 같은 출처의 자산을 쓴다 (docs/deploy.md)
    assert 'src="static/app.js"' in html
    assert 'href="static/styles.css"' in html
    assert "<style" not in html
    assert "style=" not in html


def test_index_links_tokens_before_styles(client):
    # 토큰은 styles.css 앞에 별도 <link>로 건다. @import는 금지 패턴이다 (KAN-48 spec 2.2-3).
    html = client.get("/").text
    assert 'href="static/tokens.css"' in html
    assert html.index('href="static/tokens.css"') < html.index('href="static/styles.css"')
    r = client.get("/static/tokens.css")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/css")


def test_index_has_still_avatar_and_ready_status(client):
    # 5b: 정지 아바타와 상태 글자 (KAN-48 spec 3.7, 12.3). 상태 바꾸기는 6a.
    html = client.get("/").text
    assert '<svg id="avatar" class="avatar"' in html
    assert 'data-state="idle"' in html
    for part in ("orb-halo", 'class="orb"', "orb-ring", "orb-dots"):
        assert part in html, part
    assert '<span id="avatar-status" class="avatar-status" role="status">준비됐어요</span>' in html
    assert "xmlns" not in html  # 인라인 SVG는 이름공간 주소가 필요 없다 (외부 주소 검사)


def test_index_has_view_tabs_and_panels(client):
    # 5c: 보기 탭 3개와 보기 3개, 활동 기록은 "알림과 기록" 보기 안 (KAN-48 spec 3.6, 3.10, 12장)
    html = client.get("/").text
    assert '<nav id="view-nav" class="view-nav" role="tablist" aria-label="보기">' in html
    for view in ("chat", "todos", "records"):
        tab, panel = f"tab-{view}", f"view-{view}"
        assert f'role="tab" id="{tab}" data-view="{view}" aria-controls="{panel}"' in html
        assert f'id="{panel}"' in html and f'aria-labelledby="{tab}"' in html
    assert html.count('role="tabpanel"') == 3
    assert 'id="records-badge"' in html
    records = html[html.index('id="view-records"') :]
    assert records.index('id="activity-section"') < records.index('id="activity-more"')
    for gone in ('id="open-activity"', 'id="activity-dialog"', 'id="close-activity"'):
        assert gone not in html, gone


def test_view_tab_labels_come_from_messages_js(client):
    # 5c 리뷰 R-1: 탭 글자는 spec 11장대로 messages.js의 VIEW_LABELS에 두고 JS가 넣는다 (SQ-5c-2)
    html = client.get("/").text
    nav = html[html.index('<nav id="view-nav"') : html.index("</nav>")]
    for view in ("chat", "todos"):
        assert f'aria-controls="view-{view}" aria-selected=' in nav
        tab = nav[nav.index(f'id="tab-{view}"') :]
        assert tab[tab.index(">") + 1 :].startswith("</button>"), view  # HTML에 글자 없음
    records = nav[nav.index('id="tab-records"') :]
    assert records[records.index(">") + 1 :].startswith('<span id="records-badge"')  # 배지만
    for label in ("대화", "할 일", "알림과 기록"):
        assert label not in nav, label
    messages = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    labels = (
        "export const VIEW_LABELS = Object.freeze("
        '{ chat: "대화", todos: "할 일", records: "알림과 기록" });'
    )
    assert labels in messages
    nav_js = (STATIC_DIR / "view-nav.js").read_text(encoding="utf-8")
    assert 'import { VIEW_LABELS } from "./messages.js";' in nav_js
    assert "tab.prepend(VIEW_LABELS[tab.dataset.view])" in nav_js  # 배지 앞, 텍스트 노드
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert "\nrenderViewTabs();\n" in app_js


def test_practice_badge_hidden_until_health_says_practice(client):
    # 5c: 상단 바 "연습 모드"는 기본 숨김, /health의 llm_mode로만 보인다 (KAN-48 spec 8장, W-18)
    html = client.get("/").text
    topbar = html[html.index('<header class="topbar">') : html.index("</header>")]
    badge = '<span id="practice-badge" class="practice-badge" data-testid="practice-badge" hidden>'
    assert badge in topbar
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert 'fetch("health")' in js  # 페이지 기준 상대 경로, /v1이 아님, 사용자 헤더 없음
    messages = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    assert 'export const PRACTICE_LABEL = "연습 모드";' in messages
    assert 'export const PRACTICE_TITLE = "실제 모델이 아닌 정해진 답으로 돌아요";' in messages
    assert client.get("/health").json()["llm_mode"] == "practice"  # 테스트 앱은 가짜 LLM


def test_skip_link_is_first_and_rail_toggle_controls_rail(client):
    # 5c: 건너뛰기 링크가 초점 순서 첫째, 서랍 버튼이 대화 목록 칸을 가리킨다 (spec 3.8, 4.1)
    html = client.get("/").text
    body = html[html.index("<body>") :]
    assert body.index('id="skip-to-input"') < body.index('<header class="topbar">')
    assert 'href="#message-input">입력창으로 건너뛰기</a>' in body
    assert 'id="toggle-conversations" class="rail-toggle" aria-expanded="false"' in body
    assert 'aria-controls="conversation-rail"' in body
    rail = '<aside id="conversation-rail" class="panel conversations" aria-label="대화 목록">'
    assert rail in body


def test_static_css_served(client):
    r = client.get("/static/styles.css")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/css")


def test_static_js_served_with_js_type(client):
    r = client.get("/static/app.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert_security_headers(r)


def test_missing_static_file_uses_error_format(client):
    r = client.get("/static/nope.js")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "NOT_FOUND", "message": "경로를 찾을 수 없어요."}}
    assert_security_headers(r)


def test_static_path_traversal_is_not_served(client):
    for path in ("/static/../mount.py", "/static/%2e%2e/mount.py"):
        assert client.get(path).status_code == 404


def test_static_requests_are_logged_with_mount_path_only(client, caplog):
    caplog.set_level(logging.INFO, logger="app")
    client.get("/static/app.js")
    client.get("/static/nope.js")
    client.get("/")
    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    assert lines[0].startswith("method=GET path=/static status=200")
    assert lines[1].startswith("method=GET path=/static status=404")
    assert "error_code=NOT_FOUND" in lines[1]
    assert lines[2].startswith("method=GET path=/ status=200")
    assert not any("app.js" in line or "nope.js" in line for line in lines)


def test_api_paths_do_not_get_web_headers(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers


def test_api_still_requires_user_header(client):
    assert client.get("/v1/conversations").status_code == 401


def test_web_paths_not_in_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/" not in paths
    assert not any(p.startswith("/static") for p in paths)


def test_security_header_constant_matches_spec():
    assert SECURITY_HEADERS["Content-Security-Policy"] == CSP


STATIC_FILES = sorted(p for p in STATIC_DIR.iterdir() if p.is_file())
FORBIDDEN = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "@import")
# 외부 주소: http(s)://, 그리고 프로토콜을 뺀 //host 형태(src, href, url(), import from)
EXTERNAL = re.compile(r"https?://|(?:src|href)\s*=\s*[\"']?//|url\(\s*[\"']?//|from\s+[\"']//")


@pytest.mark.parametrize("path", STATIC_FILES, ids=lambda p: p.name)
def test_static_files_have_no_html_injection_or_external_urls(path):
    text = path.read_text(encoding="utf-8")
    for word in FORBIDDEN:
        assert word not in text, f"{path.name} contains {word}"
    assert not EXTERNAL.search(text), f"{path.name} refers to an external URL"


@pytest.mark.parametrize(
    "text",
    [
        '<script src="https://cdn.example/x.js">',
        '<link href="//fonts.example/a.css">',
        "body { background: url(//cdn.example/a.png); }",
        "import x from '//cdn.example/x.js';",
    ],
)
def test_external_url_pattern_catches_cdn_forms(text):
    assert EXTERNAL.search(text)


POLICY = STATIC_DIR.parents[4] / "docs" / "planning" / "01-policy.md"
ROW = re.compile(r"^\| `(?P<code>[A-Z_]+)` \| \d{3} \|.*\| (?P<text>[^|]+?) \|$")


def policy_screen_texts() -> dict[str, str]:
    texts = {}
    for line in POLICY.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m and not m["text"].startswith("("):
            texts[m["code"]] = m["text"]
    return texts


def test_screen_texts_match_policy_table():
    texts = policy_screen_texts()
    assert set(texts) == {
        "UNAUTHORIZED",
        "INVALID_REQUEST",
        "CONVERSATION_NOT_FOUND",
        "TODO_NOT_FOUND",
        "DAILY_LIMIT_EXCEEDED",
        "SEND_IN_PROGRESS",
        "LLM_UNAVAILABLE",
        "INTERNAL_ERROR",
        "APPROVAL_NOT_FOUND",
        "APPROVAL_ALREADY_DECIDED",
        "CALL_NOT_FOUND",  # KAN-56 spec 5.7·9.8, 화면 PR 12a
        "CALL_ALREADY_ENDED",
        "CALL_CONTROL_FAILED",
    }
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    for code, text in texts.items():
        assert f'{code}: "{text}"' in js, code


def test_api_wrapper_sends_user_header():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert '"X-User-Id": getUserId()' in js


def test_app_keeps_user_id_under_spec_key():
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert 'const USER_ID_KEY = "aibo.userId";' in js
    assert "const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;" in js


def test_api_wrapper_has_todo_update_delete():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert 'request("PATCH", `v1/todos/${encodeURIComponent(todoId)}`, changes)' in js
    assert 'request("DELETE", `v1/todos/${encodeURIComponent(todoId)}`)' in js


# 자산은 이 저장소에서 만든 것뿐이다 (KAN-48 spec 2.1, 3.1, AC20-4).
# 6b 뒤 파일 목록은 spec 2.1 표와 같다 (14장 AC20-4, Review R-4).
SPEC_STATIC_FILES = {
    "index.html", "tokens.css", "styles.css", "app.js", "api.js", "messages.js", "dom.js",
    "state.js", "format.js", "view-chat.js", "view-todos.js", "view-approvals.js",
    "view-activity.js", "view-guide.js", "view-nav.js", "stream.js", "avatar.js",
    "view-ideas.js", "view-reminders.js",
    "sw.js", "view-notify.js",  # KAN-54 spec 2장, 15.1 (11a)
    "view-call.js",  # KAN-56 spec 2장, 9.2 (12a)
    "view-call-records.js",  # KAN-56 spec 2장, 9.3 (12b)
}  # fmt: skip


def test_static_assets_are_listed_own_files():
    names = {p.name for p in STATIC_DIR.iterdir()}
    assert names == SPEC_STATIC_FILES, names ^ SPEC_STATIC_FILES
    assert not any(p.is_dir() for p in STATIC_DIR.iterdir())
    for path in STATIC_FILES:
        text = path.read_text(encoding="utf-8")
        assert "@font-face" not in text, path.name
        assert "<img" not in text, path.name
        assert re.findall(r"url\((?!#)", text) == [], f"{path.name} uses url() other than url(#...)"


def test_index_has_stream_draft_list_below_messages(client):
    # 6a: 초안 목록은 메시지 목록 바로 아래, 조각마다 읽지 않음 (KAN-48 spec 5.2, 5.4, 12.3)
    html = client.get("/").text
    messages = '<ol id="message-list" class="messages" aria-live="polite"></ol>'
    drafts = '<ol id="stream-list" class="drafts" aria-live="off" hidden></ol>'
    assert f"{messages}\n      {drafts}" in html


def test_avatar_labels_match_spec_table():
    # KAN-48 spec 3.7, 11장 AVATAR_LABELS (POL-49 다섯 이름 + idle·checking, SQ-8)
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    labels = {
        "idle": "준비됐어요",
        "thinking": "생각하는 중",
        "reading": "할 일 보는 중",
        "writing": "할 일 바꾸는 중",
        "approval": "승인 요청 만드는 중",
        "answering": "답 쓰는 중",
        "checking": "답을 확인하는 중",
    }
    block = js[js.index("export const AVATAR_LABELS") :]
    block = block[: block.index("});")]
    assert re.findall(r"^  (\w+): \"([^\"]+)\",$", block, re.M) == list(labels.items())


def test_screen_sends_through_stream_route():
    # 6a: 보내기는 스트리밍 경로 (KAN-48 spec 1장, 5.1-5). 화면은 동기 전송을 부르지 않는다.
    api_js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert "`v1/conversations/${encodeURIComponent(conversationId)}/messages/stream`" in api_js
    chat_js = (STATIC_DIR / "view-chat.js").read_text(encoding="utf-8")
    assert "api.streamMessage(" in chat_js
    assert "api.sendMessage(" not in chat_js
    # 쓰지 않는 동기 전송 함수도 두지 않는다(Dev 질문 2, Review R-2). 동기 경로는 서버에만 남는다.
    assert "sendMessage(" not in api_js
    assert "/messages`, { content }" not in api_js
    # 비서 초안 글자는 텍스트 노드에 이어 붙인다(5.2). textContent += 는 쓰지 않는다.
    assert ".appendData(delta)" in chat_js
    assert "textContent +=" not in chat_js


def test_every_avatar_state_has_its_own_still_shape_and_motion():
    # spec 3.7: 상태마다 정지 모양(움직임 줄이기에서도 보임)과 움직임. 정지 모양은 animation이 아닌
    # 속성으로 만든다(전역 움직임 줄이기 규칙이 animation을 끈다, 5b Review 남은 위험).
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    for state in ("idle", "thinking", "reading", "writing", "approval", "answering", "checking"):
        rules = re.findall(rf'\.avatar\[data-state="{state}"\][^{{]*\{{([^}}]*)\}}', css)
        assert any("animation:" in rule for rule in rules), state
    assert ".avatar .orb-ring, .avatar .orb-dots { visibility: hidden; }" in css
    assert "fill: url(#orb-fill-warm)" in css
    reduce = "*, *::before, *::after { animation: none !important; transition: none !important; }"
    assert reduce in css


def test_index_has_empty_chat_with_idea_group(client):
    # 6b: 빈 대화 화면과 해볼 만한 일 묶음 (KAN-48 spec 6.1, 12.3). 글자는 messages.js에서 넣는다.
    html = client.get("/").text
    assert '<div id="chat-empty" class="chat-empty" hidden>' in html
    assert '<div id="idea-chips" class="idea-chips" role="group" hidden></div>' in html
    assert html.index('id="chat-empty"') < html.index('id="message-list"')


def test_idea_and_reminder_texts_match_spec_11():
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    for text in (
        "무엇을 도와드릴까요?", "해볼 만한 일", "알림 보냄", "알림 놓침", "늦은 알림", "놓침",
        "끄기",
        "다가오는 알림", "최근 알림", "다가오는 알림이 없어요", "지난 하루 동안 보낸 알림이 없어요",
        "새 알림", "할 일에 알림 시각을 정하면 그 시각에 대화로 알려 줘요.",
    ):  # fmt: skip
        assert f'"{text}"' in js, text
    assert "`${title} 알림 끄기`" in js
    assert "`새 알림 ${n}개`" in js


def test_reminder_poll_reads_since_encoded_and_waits_for_reply():
    # KAN-48 spec 7.4: since는 늘 encodeURIComponent("+"가 공백이 되면 400),
    # 10초, setInterval이 아니라 응답 뒤 setTimeout
    api_js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert "v1/reminders?since=${encodeURIComponent(since)}" in api_js
    js = (STATIC_DIR / "view-reminders.js").read_text(encoding="utf-8")
    assert "export const REMINDER_POLL_MS = 10000;" in js
    assert "setInterval(" not in js
    assert "toISOString()" in js


def test_index_has_reminder_section_before_activity(client):
    # KAN-48 spec 4.3, 7.3, 12.3: 알림 칸이 활동 기록 칸 위.
    # 배지는 숫자만 보이고 화면 읽기용 글자는 따로 둔다 (3.6).
    html = client.get("/").text
    ids = ["reminder-section", "reminder-notice", "upcoming-reminders", "reminders-empty",
           "recent-reminders", "recent-reminders-empty", "activity-section"]  # fmt: skip
    positions = [html.index(f'id="{i}"') for i in ids]
    assert positions == sorted(positions)
    assert 'data-testid="reminders-empty"' in html
    assert 'data-testid="recent-reminders-empty"' in html
    badge = (
        'id="records-badge" class="records-badge" data-testid="records-badge" aria-hidden="true"'
    )
    assert f"{badge} hidden>" in html
    assert '<span id="records-badge-label" class="sr-only"></span>' in html


def test_service_worker_is_classic_script_without_screen_api(client):
    # KAN-54 spec 8.4: 보통 스크립트(ES 모듈 아님), 화면 API를 부르지 않음,
    # 범위 밖 화면을 다루지 않음(skipWaiting·clients.claim 없음)
    r = client.get("/static/sw.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    js = re.sub(r"//[^\n]*", "", r.text)  # 주석 밖의 코드만 본다
    assert re.search(r"^\s*(import|export)\b", js, re.M) is None
    for word in ("fetch(", "X-User-Id", "v1/", "skipWaiting", "clients.claim", "localStorage"):
        assert word not in js, word
    assert "function aiboNotification(data)" in js
    assert "function aiboOpenUrl(scope, conversationId)" in js
    assert 'self.addEventListener("push"' in js
    assert 'self.addEventListener("notificationclick"' in js
    assert '{ type: "window", includeUncontrolled: true }' in js
    assert 'type: "aibo-open-conversation"' in js
    assert 'const AIBO_DEFAULT_TITLE = "AI 비서 알림";' in js


KAN54_SPEC = STATIC_DIR.parents[4] / "docs" / "specs" / "KAN-54" / "spec.md"


def test_index_has_notify_section_first_in_records_view(client):
    # KAN-54 spec 8.1: "알림과 기록" 보기 맨 위, 알림 칸 앞. 글자는 messages.js에서 넣는다(8.7).
    html = client.get("/").text
    records = html[html.index('id="view-records"') :]
    assert records.index('id="notify-section"') < records.index('id="reminder-section"')
    for part in (
        '<section id="notify-section" class="panel notify" aria-labelledby="notify-title">',
        '<h2 id="notify-title"></h2>',
        '<div class="notify-push" role="group" aria-labelledby="push-title">',
        '<h3 id="push-title"></h3>',
        '<p id="push-state" data-state="loading" role="status"></p>',
        '<button type="button" id="push-toggle" hidden></button>',
        '<p id="push-notice" class="notice" role="alert" hidden></p>',
    ):
        assert part in records, part


def test_notify_texts_match_spec_sentences():
    # KAN-54 spec 8.7: 8.1~8.3의 고정 글자는 NOTIFY_TEXTS 한곳에, spec 문장 그대로
    spec = KAN54_SPEC.read_text(encoding="utf-8")
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    block = js[js.index("export const NOTIFY_TEXTS") :]
    block = block[: block.index("\n});")]
    texts = {
        "title": "알림 받기",
        "pushTitle": "앱 밖 알림",
        "turnOn": "켜기",
        "turnOff": "끄기",
        "unavailable": "이 서버에서는 앱 밖 알림을 쓸 수 없어요. 알림은 대화 안에서만 와요.",
        "unsupported": (
            "이 브라우저에서는 앱 밖 알림을 쓸 수 없어요. "
            "아이폰·아이패드는 홈 화면에 추가한 앱에서만 될 수 있어요."
        ),
        "on": "켜짐: 이 브라우저로 리마인더와 아침 브리핑을 보내요.",
        "off": "꺼짐",
        "pushBlocked": (
            "브라우저에서 이 사이트의 알림이 막혀 있어요. "
            "브라우저 설정에서 허용한 뒤 다시 켜 주세요."
        ),
        "pushNotAllowed": (
            "알림 권한을 허용하지 않아 켜지 않았어요. 브라우저 설정에서 허용한 뒤 다시 눌러 주세요."
        ),
        "pushFailed": "이 브라우저에서 앱 밖 알림을 켜지 못했어요. 잠시 뒤 다시 시도해 주세요.",
    }
    for key, text in texts.items():
        assert f"`{text}`" in spec, key  # spec 8.1~8.3에 백틱으로 적힌 문장
        assert re.search(rf'\b{key}:\s+"{re.escape(text)}",', block), key
    assert 'loading: "",' in block
    assert set(re.findall(r'^ {4}(\w+):', block, re.M)) == {
        "loading", "unavailable", "unsupported", "on", "off",
    }  # fmt: skip


def test_api_wrapper_has_push_paths():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert 'request("GET", "v1/push")' in js
    assert 'request("POST", "v1/push/subscriptions", subscription)' in js
    assert 'request("DELETE", `v1/push/subscriptions/${encodeURIComponent(subscriptionId)}`)' in js


def test_notify_view_asks_permission_only_in_turn_on():
    # KAN-54 spec 8.3-2: 권한을 묻는 곳은 켜기 하나뿐. 8.3-4: serviceWorker.ready는 쓰지 않는다.
    js = (STATIC_DIR / "view-notify.js").read_text(encoding="utf-8")
    assert js.count("Notification.requestPermission(") == 1
    turn_on = js[js.index("async function turnOn()") :]
    assert "Notification.requestPermission(" in turn_on[: turn_on.index("\n}\n")]
    assert "serviceWorker.ready" not in js
    assert 'const WORKER_URL = "static/sw.js";' in js
    assert 'const PUSH_KEY = "aibo.push";' in js
    assert "userVisibleOnly: true" in js
    for name in ("view-notify.js", "app.js", "state.js", "messages.js"):
        other = (STATIC_DIR / name).read_text(encoding="utf-8")
        if name != "view-notify.js":
            assert "requestPermission" not in other, name


def test_app_opens_conversation_from_query_and_worker_message():
    # KAN-54 spec 8.5: ?conversation=<id>를 읽고 질의를 지운 뒤, 서비스 워커 메시지로도 대화를 연다
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert 'new URLSearchParams(location.search).get("conversation")' in js
    assert 'history.replaceState(null, "", location.pathname)' in js
    assert 'navigator.serviceWorker.addEventListener("message"' in js
    assert 'data?.type !== "aibo-open-conversation"' in js
    assert "if (state.userId === null) return;" in js
    sw = (STATIC_DIR / "sw.js").read_text(encoding="utf-8")
    assert "?conversation=${encodeURIComponent(conversationId)}" in sw


# ---- KAN-54 11b: 아침 브리핑 칸 (spec 8.1·8.6·8.7) ----


def test_index_has_brief_group_after_push_group(client):
    # spec 8.1: 알림 받기 칸 안, 앱 밖 알림 다음. 글자는 messages.js에서 넣는다(8.7)
    html = client.get("/").text
    section = html[html.index('id="notify-section"') : html.index('id="reminder-section"')]
    assert section.index('class="notify-push"') < section.index('class="notify-brief"')
    for part in (
        '<div class="notify-brief" role="group" aria-labelledby="brief-title">',
        '<h3 id="brief-title"></h3>',
        '<label><input type="checkbox" id="brief-enabled"> '
        '<span id="brief-enabled-text"></span></label>',
        '<label for="brief-time" id="brief-time-label"></label> <select id="brief-time"></select>',
        '<button type="button" id="brief-save"></button>',
        '<p id="brief-state" role="status"></p>',
        '<p id="brief-notice" class="notice" role="alert" hidden></p>',
    ):
        assert part in section, part


def test_brief_texts_match_spec_sentences():
    # spec 8.6·8.7: 아침 브리핑 칸의 고정 글자와 상태 글자는 NOTIFY_TEXTS에, spec 문장 그대로
    spec = KAN54_SPEC.read_text(encoding="utf-8")
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    block = js[js.index("export const NOTIFY_TEXTS") :]
    block = block[: block.index("\n});")]
    texts = {
        "briefTitle": "아침 브리핑",
        "briefEnabled": "아침 브리핑 받기",
        "briefTime": "시각",
        "save": "저장",
        "briefOff": "꺼져 있어요.",
        "briefPushHint": "앱 밖 알림을 켜면 브라우저 알림으로도 받아요.",
    }
    for key, text in texts.items():
        assert f"`{text}`" in spec, key
        assert re.search(rf'^  {key}: "{re.escape(text)}",$', block, re.M), key
    on = "매일 {time}에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요."
    assert f"`{on}`" in spec
    assert f"  briefOn: (time) => `{on.replace('{time}', '${time}')}`," in block


def test_brief_time_options_match_domain_constants():
    # spec 3.3·8.1: 05:00부터 11:00까지 30분마다 13개. 서버 상수와 같아야 한다
    from app.domain import models

    js = (STATIC_DIR / "view-notify.js").read_text(encoding="utf-8")
    assert f"const BRIEF_MINUTE_MIN = {models.BRIEF_MINUTE_MIN};" in js
    assert f"const BRIEF_MINUTE_MAX = {models.BRIEF_MINUTE_MAX};" in js
    assert f"const BRIEF_MINUTE_STEP = {models.BRIEF_MINUTE_STEP};" in js
    default = models.BRIEF_MINUTE_DEFAULT
    assert f'const BRIEF_TIME_DEFAULT = "{default // 60:02d}:{default % 60:02d}";' in js


def test_api_wrapper_has_morning_brief_paths():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert 'request("GET", "v1/morning-brief")' in js
    assert 'request("PUT", "v1/morning-brief", { enabled, time })' in js


def test_start_reads_brief_and_drops_query_conversation_after_user_change():
    # spec 8.9: 시작·사용자 바꾸기 때 GET v1/morning-brief.
    # 11a 리뷰 R-3: 첫 목록을 읽는 동안 사용자가 바뀌면 알림 주소의 대화를 새 사용자로 열지 않는다
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    start = js[js.index("async function start()") :]
    start = start[: start.index("\n}\n")]
    assert "loadBrief();" in start
    assert start.index("const wanted = pendingConversationId;") < start.index("await Promise.all(")
    after = start[start.index("await Promise.all(") :]
    assert after.index("if (generation !== state.generation) return;") < after.index(
        "selectConversation(wanted)"
    )
    clear = js[js.index("function clearScreen()") :]
    assert "resetBrief();" in clear[: clear.index("\n}\n")]


def test_index_has_call_section_after_reminders_and_call_dialog(client):
    # KAN-56 spec 9.3 (12b): 통화 기록 칸은 리마인더 칸 다음, 활동 기록 칸 앞.
    # 한 건 창은 이용 안내와 같은 side-dialog 꼴.
    html = client.get("/").text
    records = html[html.index('id="view-records"') :]
    ids = ["reminder-section", "call-section", "call-records-title", "call-records-notice",
           "call-list", "call-empty", "call-more", "activity-section"]  # fmt: skip
    positions = [records.index(f'id="{i}"') for i in ids]
    assert positions == sorted(positions)
    assert '<p id="call-records-notice" class="notice" role="alert" hidden></p>' in records
    assert (
        '<dialog id="call-dialog" class="side-dialog" aria-labelledby="call-dialog-title">' in html
    )
    dialog = html[html.index('<dialog id="call-dialog"') :]
    dialog = dialog[: dialog.index("</dialog>")]
    for part in ('id="call-dialog-title"', 'id="close-call-dialog"', 'id="call-dialog-lines"',
                 'id="call-dialog-summary"', 'data-testid="call-content-deleted"'):  # fmt: skip
        assert part in dialog, part


def test_api_wrapper_lists_calls_with_cursor():
    # KAN-56 spec 5.3: 더 보기는 앞 응답의 next_cursor를 그대로 보낸다
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert "listCalls(limit, cursor)" in js
    assert 'const query = cursor ? `&cursor=${encodeURIComponent(cursor)}` : "";' in js
    assert 'request("GET", `v1/calls?limit=${limit}${query}`)' in js

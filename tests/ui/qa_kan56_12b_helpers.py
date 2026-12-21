"""KAN-56 PR 12b(통화 기록 화면, 공용 화면 바뀜, 12a 리뷰 S-1) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS·CSS, Dev의 화면 테스트
(`tests/ui/test_ac27_call_records_ui.py`, `tests/ui/test_ac27_call_ui.py`)를 읽지 않았다.
선택자는 spec `docs/specs/KAN-56/spec.md` 9.3·9.7 표와 PR #72 "QA에 넘길 것"의 선택자 표만
쓰고, 기대 문구는 spec 9.3·9.4·9.8·9.9와 정책서 8장에서 옮겼다. 준비 데이터는 공개 API,
FakeLlm 각본, 연습 통화 어댑터와 `container.calls.run_due()`·`purge()`(CLAUDE.md
"가짜 어댑터 사용법" 10b·12a·12b 줄)로 만든다. 서버 쪽 값(받아쓰기 줄, 요약, 열람 기록 수)은
열람 기록을 더 남기지 않도록 API 대신 저장소에서 읽는다(CLAUDE.md 10a·10b 줄).
실제 통화나 외부 서비스 호출은 없다(연습 어댑터만).
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page
from sqlalchemy import func, select

from app.adapters.outbound.persistence.orm import CallAccessLogRow
from tests.ui.ac6_helpers import USER_ID
from tests.ui.qa_kan56_12a_helpers import PURPOSES, STATUS_TEXTS, ended_text

# ---- 기대 문구 (문서에서 옮김) ----

# spec 9.3
TEXT_RECORDS_TITLE = "통화 기록"
TEXT_RECORDS_DESC = (
    "연습 통화 기록이에요. 받아쓰기와 요약은 통화가 끝나고 30일 뒤 지워져요. 녹음은 하지 않아요."
)
TEXT_RECORDS_EMPTY = "아직 건 통화가 없어요."
TEXT_MORE = "더 보기"
TEXT_CONTENT_DELETED = "받아쓰기와 요약은 30일이 지나 지웠어요."
LABEL_CLOSE_DIALOG = "통화 기록 닫기"

# spec 9.3 "9.1과 같은 칸" 중 5.4 상세 응답에 있는 다섯 칸(리드 결정 D-12 ①)
# 기대 바뀜 (KAN-62 D2, spec 6장·SQ-D3): 한 건 응답에 `opening`·`estimated_cost_won`이 들어가
# 공용 `callCard`(dom.js)가 응답의 칸을 모두 그려 기록 창이 일곱 칸이 된다. 화면 파일은 그대로.
DIALOG_FIELDS = ["phone", "callee", "purpose", "share", "caller", "opening", "estimate"]
DIALOG_NAMES = [
    "상대 번호",
    "상대 이름",
    "용건",
    "말해도 되는 정보",
    "상대에게 말할 내 이름",
    "첫 문장",
    "예상 시간·비용",
]

# spec 9.9
TOOL_LABEL_CALL = "전화 걸기"
GUIDE_CALL_LINE = (
    "전화 걸기(연습): 문의·예약·확인 전화를 부탁하면 승인 카드가 떠요. 한 번 허용해야 걸어요. "
    "하루 5통, 한 통 5분, 오전 9시부터 오후 8시 전까지예요. 승인 요청은 30분 뒤 사라져요. "
    "받아쓰기와 요약은 30일 뒤 지워지고 녹음은 하지 않아요. "
    "지금은 연습 통화라 실제로 전화가 걸리지 않아요."
)

# 정책서 8장 화면 문구
TEXT_CALL_NOT_FOUND = "통화 기록을 찾을 수 없어요."
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."

# KAN-42 spec 3.x 활동 기록 결과 말("승인 대기")
TEXT_APPROVAL_PENDING = "승인 대기"

# 번호 꼴(정리 전·후·표시 형식)
PHONE_RE = re.compile(r"0\d{1,2}[- ]?\d{3,4}[- ]?\d{4}")


def status_text(status: str, end_reason: str | None = None) -> str:
    """spec 9.4 상태 문구(줄의 "{상태 문구}")."""
    return ended_text(end_reason) if status == "ENDED" else STATUS_TEXTS[status]


def row_text(callee: str, purpose: str, status: str, end_reason: str | None = None) -> str:
    """spec 9.3 "{상대 이름} · {용건 이름} · {상태 문구}"."""
    return f"{callee} · {PURPOSES[purpose]} · {status_text(status, end_reason)}"


def dialog_title(callee: str) -> str:
    return f"{callee} 통화"


# ---- 요청 경로 ----


def is_records_list(url: str) -> bool:
    """기록 목록 GET `/v1/calls?…`(진행 중 찾기 `limit=1` 제외)."""
    parts = urlsplit(url)
    if not parts.path.endswith("/v1/calls"):
        return False
    return parse_qs(parts.query).get("limit") != ["1"]


DETAIL_URL = re.compile(r"/v1/calls/[0-9A-Za-z-]+(\?.*)?$")


def query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(url).query)


# ---- 화면 요소 (spec 9.3·9.7, PR #72 선택자 표) ----


def call_section(page: Page) -> Locator:
    return page.locator("#call-section")


def rows(page: Page) -> Locator:
    return page.locator("#call-list li.call-row")


def row(page: Page, call_id: str) -> Locator:
    return page.locator(f'#call-list li.call-row[data-call-id="{call_id}"]')


def row_ids(page: Page) -> list[str]:
    return rows(page).evaluate_all("els => els.map(e => e.dataset.callId)")


def open_button(page: Page, call_id: str) -> Locator:
    return row(page, call_id).locator("button.call-open")


def empty(page: Page) -> Locator:
    return page.locator("#call-empty")


def more(page: Page) -> Locator:
    return page.locator("#call-more")


def records_notice(page: Page) -> Locator:
    return page.locator("#call-records-notice")


def dialog(page: Page) -> Locator:
    return page.locator("dialog#call-dialog")


def dialog_field(page: Page, field: str) -> Locator:
    return page.locator(f'#call-dialog dl.call-card dd[data-field="{field}"]')


def dialog_lines(page: Page) -> Locator:
    return page.locator("#call-dialog-lines li.call-line")


def dialog_summary(page: Page) -> Locator:
    return page.locator("#call-dialog-summary")


def content_deleted(page: Page) -> Locator:
    return page.locator('[data-testid="call-content-deleted"]')


def close_dialog(page: Page) -> Locator:
    return page.locator("#close-call-dialog")


def dialog_line_items(page: Page) -> list[tuple[str | None, str]]:
    """창 받아쓰기 줄: (data-speaker, 줄 글자 전체)."""
    items = dialog_lines(page).evaluate_all(
        "els => els.map(e => [e.dataset.speaker || null, (e.textContent || '').trim()])"
    )
    return [tuple(x) for x in items]


def blank_or_hidden(loc: Locator) -> bool:
    """요소가 없거나, 숨었거나, 글자가 비었다."""
    if loc.count() == 0:
        return True
    return loc.evaluate(
        """e => {
            const s = getComputedStyle(e);
            const hidden = e.hidden || s.display === 'none' || s.visibility === 'hidden'
                || e.getClientRects().length === 0;
            return hidden || (e.textContent || '').trim() === '';
        }"""
    )


def numbers_outside_phone_field(page: Page) -> list[str]:
    """기록 보기와 기록 창에서 `dd[data-field=phone]`을 뺀 글자 속 번호 꼴."""
    text = page.evaluate(
        """() => {
            const parts = [];
            for (const sel of ['#view-records', '#call-dialog']) {
                const el = document.querySelector(sel);
                if (!el) continue;
                const copy = el.cloneNode(true);
                copy.querySelectorAll('dd[data-field="phone"]').forEach(d => d.remove());
                parts.push(copy.textContent || '');
            }
            return parts.join('\\n');
        }"""
    )
    return PHONE_RE.findall(text)


def phone_field_count(page: Page, phone: str) -> int:
    """기록 보기·기록 창 안에서 그 번호가 든 `dd[data-field=phone]` 수."""
    return page.evaluate(
        """(phone) => Array.from(document.querySelectorAll(
                '#view-records dd[data-field="phone"], #call-dialog dd[data-field="phone"]'))
            .filter(d => (d.textContent || '').includes(phone)).length""",
        phone,
    )


# ---- 서버 값 (열람 기록을 남기지 않게 저장소에서) ----


def repo_call(live_server, call_id: str, user: str = USER_ID):
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        call = uow.calls.get(user, call_id)
        lines = uow.calls.lines(call_id, 0)
    out = [(ln.seq, getattr(ln.speaker, "value", ln.speaker), ln.text) for ln in lines]
    return call, out


def access_logs(live_server, call_id: str) -> int:
    """`call_access_logs`의 그 통화 줄 수(CLAUDE.md 10b·12b 줄)."""
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        return uow.session.scalar(
            select(func.count())
            .select_from(CallAccessLogRow)
            .where(CallAccessLogRow.call_id == call_id)
        )

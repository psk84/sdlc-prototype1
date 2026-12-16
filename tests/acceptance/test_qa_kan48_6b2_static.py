"""QA 인수 테스트: KAN-48 PR 6b-2(마지막 화면 PR)의 정적 파일 목록 (`AC20-4` 로컬 행).

기준: spec `docs/specs/KAN-48/spec.md` 2.1 파일 표("모두 `app/adapters/inbound/web/static/` 바로
아래"), 2.2-1(하위 폴더 없음), 14장 `AC20-4` 로컬 행("6b 뒤에는 2.1 표와 같음", Review 정리 R-4).
6b-2는 6b의 마지막 조각(18.2, D-10)이라 이 PR 뒤에는 파일 목록이 2.1 표와 같아야 한다.

표는 spec 파일에서 직접 읽는다(표가 바뀌면 이 테스트도 따라감). 정적 폴더는 파일 이름만 보고,
내용은 공개 HTTP(`GET /static/…`)로 받는다. QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs" / "specs" / "KAN-48" / "spec.md"
STATIC_DIR = ROOT / "app" / "adapters" / "inbound" / "web" / "static"


def _spec_2_1_files() -> dict[str, str]:
    """2.1 표의 (파일, 들어오는 PR) 칸."""
    text = SPEC.read_text(encoding="utf-8")
    start = text.index("### 2.1 ")
    end = text.index("### 2.2 ", start)
    files: dict[str, str] = {}
    for line in text[start:end].splitlines():
        m = re.match(r"^\| `([^`]+)` \|[^|]*\| ([^|]+) \|", line)
        if m:
            files[m.group(1)] = m.group(2).strip()
    return files


SPEC_FILES = _spec_2_1_files()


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


def test_later_spec_new_files_are_read():
    assert _later_spec_new_files() == {
        "sw.js",
        "view-notify.js",
        "view-call.js",
        "view-call-records.js",
    }


def test_spec_2_1_table_is_read():
    assert len(SPEC_FILES) >= 19, SPEC_FILES
    assert SPEC_FILES["view-reminders.js"] == "6b"
    assert SPEC_FILES["view-ideas.js"] == "6b"


def test_ac20_4_static_files_equal_spec_2_1_table_after_6b():
    """14장 `AC20-4`: 6b 뒤에는 정적 파일 목록이 2.1 표와 같다. 2.2-1 하위 폴더 없음."""
    entries = list(STATIC_DIR.iterdir())
    dirs = [e.name for e in entries if e.is_dir() and e.name != "__pycache__"]
    assert dirs == []
    names = {e.name for e in entries if e.is_file()}
    # 2.1 표 파일은 모두 있고, 그 밖의 파일은 뒤 spec이 새로 더한 것뿐이다(KAN-54 11a부터).
    extra = _later_spec_new_files()
    assert set(SPEC_FILES) <= names <= set(SPEC_FILES) | extra, {
        "표에 없는 파일": sorted(names - set(SPEC_FILES) - extra),
        "없는 표 파일": sorted(set(SPEC_FILES) - names),
    }


@pytest.mark.parametrize("name", sorted(n for n in SPEC_FILES if n != "index.html"))
def test_ac20_4_every_spec_2_1_asset_is_served(client, name):
    """2.1 표의 자산은 같은 출처 `static/`에서 받을 수 있다(2.2-9 상대 경로)."""
    response = client.get(f"/static/{name}")
    assert response.status_code == 200, (name, response.status_code)
    assert response.text.strip(), name

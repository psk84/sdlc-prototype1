"""웹 화면 ES 모듈 연결 검사 (KAN-48 spec 2.3, Review R-1).

`static/*.js`는 빌드 없이 브라우저가 `import`로 잇는다. 이름 하나가 어긋나면 화면 전체가 멈추지만
그것을 잡는 테스트는 CI `ui`(브라우저)뿐이다. 여기서는 글자만 읽어 로컬에서 먼저 잡는다.
- `import { a, b } from "./x.js"`의 이름이 모두 `x.js`에서 `export` 됐다.
- 보기 파일(`view-*.js`)끼리는 서로 가져오지 않는다.
- `hooks.이름`으로 부르는 것은 모두 `state.js`의 `hooks` 표에 있고 `app.js`가 넣는다.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "app" / "adapters" / "inbound" / "web" / "static"

IMPORT_RE = re.compile(r'^import\s*\{([^}]*)\}\s*from\s*"\./([\w.-]+\.js)";', re.M)
EXPORT_RE = re.compile(
    r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", re.M
)
HOOK_CALL_RE = re.compile(r"\bhooks\.([A-Za-z_$][\w$]*)")


def _sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(STATIC_DIR.glob("*.js"))}


def _names(block: str) -> set[str]:
    names = set()
    for part in block.split(","):
        part = part.strip()
        if part:
            names.add(part.split(" as ")[0].strip())
    return names


def _object_keys(source: str, opening: str) -> set[str]:
    """`opening` 바로 뒤 `{ ... }` 안의 최상위 키(`이름:` 또는 줄임 `이름,`)."""
    start = source.index(opening) + len(opening)
    depth, end = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(source[end], 0)
        end += 1
    body = re.sub(r"//[^\n]*", "", source[start : end - 1])
    keys = set()
    for line in body.splitlines():
        # 최상위 키만: 들여쓰기 두 칸 줄의 `이름:` 또는 `이름,`
        match = re.match(r"  ([A-Za-z_$][\w$]*)\s*[:,]", line)
        if match:
            keys.add(match.group(1))
    return keys


def test_every_imported_name_is_exported() -> None:
    sources = _sources()
    exports = {name: set(EXPORT_RE.findall(src)) for name, src in sources.items()}
    missing = []
    for name, src in sources.items():
        for block, target in IMPORT_RE.findall(src):
            assert target in sources, f"{name}가 없는 파일 {target}을 가져온다"
            for imported in _names(block) - exports[target]:
                missing.append(f"{name}: {imported} ← {target}")
    assert missing == []


def test_views_do_not_import_each_other() -> None:
    for name, src in _sources().items():
        if name.startswith("view-"):
            targets = [target for _, target in IMPORT_RE.findall(src)]
            assert [t for t in targets if t.startswith("view-")] == [], name


def test_every_hook_called_is_declared_and_assigned() -> None:
    sources = _sources()
    declared = _object_keys(sources["state.js"], "export const hooks = {")
    assigned = _object_keys(sources["app.js"], "Object.assign(hooks, {")
    called = {hook for src in sources.values() for hook in HOOK_CALL_RE.findall(src)}
    assert called, "hooks.… 부르는 곳을 찾지 못했다"
    assert called <= declared, f"state.js hooks 표에 없음: {sorted(called - declared)}"
    assert declared - assigned == set(), "state.js hooks 표에 있지만 app.js가 넣지 않음"
    assert assigned - declared == set(), "app.js가 넣지만 state.js hooks 표에 없음"

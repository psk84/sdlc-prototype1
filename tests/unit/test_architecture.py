"""의존 방향 검사 (spec 2장): application, domain은 프레임워크를 import하지 않는다."""

import ast
from pathlib import Path

import pytest

FORBIDDEN = ("fastapi", "starlette", "sqlalchemy", "anthropic", "pydantic", "app.adapters")
ROOT = Path(__file__).resolve().parents[2] / "app"


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_inner_layers_stay_pure(layer):
    for path in (ROOT / layer).rglob("*.py"):
        bad = [n for n in _imports(path) if n.split(".")[0] in FORBIDDEN or n.startswith(FORBIDDEN)]
        assert not bad, f"{path.name} imports {bad}"

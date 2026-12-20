"""CI 샤드 배정 (KAN-61 spec 3.2, `AC30-3`).

`--root` 아래 `test_*.py`를 경로순으로 모으고, 파일의 `def test_` 수를 무게로 삼아 무거운 파일부터
지금 가장 가벼운 샤드에 넣는다(같으면 번호가 작은 샤드). 같은 입력이면 늘 같은 결과다.
`--index`(1부터)번 샤드의 파일을 공백으로 나눠 한 줄로 찍는다. 빈 샤드면 실패한다:
빈 목록으로 pytest를 부르면 모든 테스트가 돌기 때문이다.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_TEST_DEF = re.compile(r"^\s*(?:async\s+)?def test_", re.M)


def collect(roots: list[str]) -> list[Path]:
    files: set[Path] = set()
    for root in roots:
        base = Path(root)
        if not base.is_dir():
            raise SystemExit(f"폴더가 없다: {root}")
        files.update(p for p in base.rglob("test_*.py") if p.is_file())
    return sorted(files, key=lambda p: p.as_posix())


def weight(path: Path) -> int:
    return max(1, len(_TEST_DEF.findall(path.read_text(encoding="utf-8"))))


def assign(files: list[Path], total: int) -> list[list[Path]]:
    if total < 1:
        raise SystemExit("--total은 1 이상")
    weighted = sorted(((weight(f), f.as_posix(), f) for f in files), key=lambda t: (-t[0], t[1]))
    loads = [0] * total
    shards: list[list[Path]] = [[] for _ in range(total)]
    for w, _, f in weighted:
        i = min(range(total), key=lambda k: (loads[k], k))
        loads[i] += w
        shards[i].append(f)
    return [sorted(s, key=lambda p: p.as_posix()) for s in shards]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", nargs="+", required=True)
    parser.add_argument("--index", type=int, required=True, help="1부터")
    parser.add_argument("--total", type=int, required=True)
    args = parser.parse_args(argv)
    if not 1 <= args.index <= args.total:
        raise SystemExit("--index는 1부터 --total까지")
    shard = assign(collect(args.root), args.total)[args.index - 1]
    if not shard:
        raise SystemExit(f"샤드 {args.index}/{args.total}가 비었다")
    sys.stdout.write(" ".join(p.as_posix() for p in shard) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

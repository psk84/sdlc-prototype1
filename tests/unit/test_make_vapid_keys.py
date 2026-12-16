"""VAPID 키 만들기 스크립트 (KAN-54 spec 7.6, Q-39). 키는 출력만 하고 파일을 쓰지 않는다."""

from __future__ import annotations

import importlib.util
import io
import subprocess
import sys
from pathlib import Path

from app.adapters.outbound.push.webpush import WebPushSender

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_vapid_keys.py"


def _load():
    spec = importlib.util.spec_from_file_location("make_vapid_keys", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _parse(text: str) -> dict[str, str]:
    lines = text.splitlines()
    assert len(lines) == 2
    return dict(line.split("=", 1) for line in lines)


def test_prints_two_lines_with_a_matching_pair():
    out = io.StringIO()
    assert _load().main(out) == 0
    keys = _parse(out.getvalue())
    assert list(keys) == ["WEB_PUSH_VAPID_PUBLIC_KEY", "WEB_PUSH_VAPID_PRIVATE_KEY"]
    public, private = keys["WEB_PUSH_VAPID_PUBLIC_KEY"], keys["WEB_PUSH_VAPID_PRIVATE_KEY"]
    assert (len(public), len(private)) == (87, 43)  # 65바이트·32바이트 base64url, 끝 = 없음
    assert "=" not in public + private
    # 짝이 맞으면 실제 어댑터가 키 검사를 통과한다
    assert WebPushSender(private, public, "mailto:ops@example.com").public_key == public


def test_each_run_makes_a_new_pair():
    first, second = io.StringIO(), io.StringIO()
    module = _load()
    module.main(first)
    module.main(second)
    assert first.getvalue() != second.getvalue()


def test_cli_writes_no_file(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True, check=True
    )
    assert set(_parse(result.stdout)) == {"WEB_PUSH_VAPID_PUBLIC_KEY", "WEB_PUSH_VAPID_PRIVATE_KEY"}
    assert result.stderr == ""
    assert list(tmp_path.iterdir()) == []

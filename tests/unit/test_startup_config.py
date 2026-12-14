"""서버 시작 검사 (KAN-46 spec 11.2, AC18-2). 실제 import 경로로 앱을 만들 때 멈추는지 본다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SECRET = "sk-test-secret"


def test_server_import_fails_without_model_and_hides_key(tmp_path):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("LLM_", "ASSISTANT_", "ANTHROPIC_"))
    }
    env.update({"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": SECRET, "PYTHONPATH": str(REPO)})
    proc = subprocess.run(
        [sys.executable, "-c", "from app.main import app"],
        cwd=tmp_path,  # 빈 폴더: .env가 없다
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode != 0
    assert "ASSISTANT_LLM_MODEL" in proc.stderr
    assert SECRET not in proc.stderr
    assert SECRET not in proc.stdout

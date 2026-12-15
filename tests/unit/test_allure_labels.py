"""KAN-33 Allure 분류 규칙 (spec 2.1·2.2, AC33-2·3·4)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.allure_support import labels_for

ROOT = Path(__file__).resolve().parents[2]


def _story_labels(test_name: str) -> dict[str, str]:
    return {k: v for k, v in labels_for("tests/x.py", test_name) if k != "layer"}


@pytest.mark.parametrize(
    ("test_name", "expected"),
    [
        ("test_ac25_3_x", {"feature": "AC25", "story": "AC25-3", "issue": "KAN-25"}),
        ("test_h2_x", {"feature": "H", "story": "H-2", "issue": "KAN-23"}),
        ("test_ac1_5_x", {"feature": "AC1", "story": "AC1-5", "issue": "KAN-11"}),
        ("test_ac1_4_x", {"feature": "AC1", "story": "AC1-4", "issue": "KAN-5"}),
        ("test_ac7_2_x", {"feature": "AC7", "story": "AC7-2", "issue": "KAN-18"}),
        ("test_ac10_1_x", {"feature": "AC10", "story": "AC10-1", "issue": "KAN-29"}),
        ("test_ac33_1_x", {"feature": "AC33", "story": "AC33-1", "issue": "KAN-33"}),
        ("test_ac6_1_x[chromium]", {"feature": "AC6", "story": "AC6-1", "issue": "KAN-10"}),
        ("test_ac99_1_x", {"feature": "AC99", "story": "AC99-1", "issue": "KAN-99"}),
        ("test_ac24_5", {"feature": "AC24", "story": "AC24-5", "issue": "KAN-24"}),
        ("test_ac16_2_x", {"feature": "AC16", "story": "AC16-2", "issue": "KAN-36"}),
        ("test_ac17_1", {"feature": "AC17", "story": "AC17-1", "issue": "KAN-36"}),
        # KAN-46 spec 11.1: 표가 없으면 규칙 ②가 KAN-18로 잘못 잇는다
        ("test_ac18_4_retry", {"feature": "AC18", "story": "AC18-4", "issue": "KAN-46"}),
        # 같은 이유로 AC22는 KAN-22가 아니라 KAN-50 (KAN-50, spec 11.1)
        ("test_ac22_1_stream", {"feature": "AC22", "story": "AC22-1", "issue": "KAN-50"}),
        # AC23은 KAN-23(하네스)이 아니라 KAN-53 쓸 수 있는 상태 준비 (KAN-53 spec 2장)
        ("test_ac23_1_local_server", {"feature": "AC23", "story": "AC23-1", "issue": "KAN-53"}),
        # AC19는 KAN-19가 아니라 KAN-47 해볼 만한 일 (KAN-47 spec 2장)
        ("test_ac19_1_overdue_first", {"feature": "AC19", "story": "AC19-1", "issue": "KAN-47"}),
        # AC21은 KAN-21(하네스 에픽)이 아니라 KAN-49 리마인더 (KAN-47 spec 2장)
        ("test_ac21_3_past_time", {"feature": "AC21", "story": "AC21-3", "issue": "KAN-49"}),
        ("test_ac23_3_login_design", {"feature": "AC23", "story": "AC23-3", "issue": "KAN-53"}),
        # AC26은 KAN-26이 아니라 KAN-55 품질 보강 (KAN-55 spec 11장). 매개변수 표시는 뗀다
        (
            "test_ac26_1_concurrent_run_migrations",
            {"feature": "AC26", "story": "AC26-1", "issue": "KAN-55"},
        ),
        ("test_ac26_2_other_user[pg]", {"feature": "AC26", "story": "AC26-2", "issue": "KAN-55"}),
        # AC27은 KAN-27이 아니라 KAN-56 AI 통화 (KAN-56 spec 16장)
        ("test_ac27_3_emergency", {"feature": "AC27", "story": "AC27-3", "issue": "KAN-56"}),
        ("test_ac14_5", {"feature": "AC14", "story": "AC14-5", "issue": "KAN-43"}),
        ("test_h11", {"feature": "H", "story": "H-11", "issue": "KAN-23"}),
        ("test_r5_x", {"feature": "R", "story": "R-5", "issue": "KAN-38"}),
        ("test_r6", {"feature": "R", "story": "R-6", "issue": "KAN-38"}),
        ("test_r14_x", {"feature": "R", "story": "R-14", "issue": "KAN-39"}),
        ("test_r99_x", {"feature": "R", "story": "R-99"}),  # 표에 없으면 링크 없음
        ("test_eval[E-01]", {"feature": "E", "story": "E-01", "issue": "KAN-37"}),
        ("test_eval_set_has_at_least_16_unique_scenarios", {}),
        ("test_update_title", {}),
        ("test_ac6_x", {}),  # M이 없으면 "그 밖"
        ("test_hello", {}),
        ("test_ac12x_1", {}),
    ],
)
def test_ac33_2_name_to_story_and_issue(test_name, expected):
    assert _story_labels(test_name) == expected


def test_ac33_2_leading_zero_is_kept():
    assert _story_labels("test_ac06_1_x") == {"feature": "AC06", "story": "AC06-1"}


@pytest.mark.parametrize(
    ("rel_path", "expected"),
    [
        ("tests/unit/test_x.py", [("parentSuite", "Dev 단위"), ("layer", "unit")]),
        ("tests/api/test_x.py", [("parentSuite", "Dev API"), ("layer", "api")]),
        ("tests/acceptance/test_x.py", [("parentSuite", "QA 인수"), ("layer", "acceptance")]),
        ("tests/ui/test_x.py", [("parentSuite", "화면"), ("layer", "ui")]),
        ("tests/perf/test_x.py", [("parentSuite", "성능"), ("layer", "perf")]),
        (
            "tests/harness_eval/test_eval.py",
            [("parentSuite", "하네스 평가"), ("layer", "harness_eval")],
        ),
        ("tests/test_x.py", []),
        ("tests/other/test_x.py", []),
        ("elsewhere/unit/test_x.py", []),
    ],
)
def test_ac33_3_folder_to_layer(rel_path, expected):
    assert labels_for(rel_path, "test_plain") == expected


def test_ac33_3_layer_comes_before_story_labels():
    assert labels_for("tests/ui/test_ac6_1.py", "test_ac6_1_first[chromium]") == [
        ("parentSuite", "화면"),
        ("layer", "ui"),
        ("feature", "AC6"),
        ("story", "AC6-1"),
        ("issue", "KAN-10"),
    ]


def test_ac33_4_hook_writes_labels_and_issue_link_to_result_file(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    node = (
        "tests/acceptance/test_ac24_perf_measurement.py"
        "::test_ac24_5_baseline_table_has_all_routes_under_limit"
    )
    out = tmp_path / "results"
    cmd = [sys.executable, "-m", "pytest", node, f"--alluredir={out}", "-p", "no:cacheprovider"]
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    results = [json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*-result.json")]
    assert len(results) == 1
    labels = [(label["name"], label["value"]) for label in results[0]["labels"]]
    assert ("parentSuite", "QA 인수") in labels
    assert ("layer", "acceptance") in labels
    assert ("feature", "AC24") in labels
    assert ("story", "AC24-5") in labels
    # SQ-10: hook의 parentSuite가 기본값(패키지 이름)을 대신한다
    assert [v for k, v in labels if k == "parentSuite"] == ["QA 인수"]
    issues = [link for link in results[0]["links"] if link["type"] == "issue"]
    assert [link["name"] for link in issues] == ["KAN-24"]

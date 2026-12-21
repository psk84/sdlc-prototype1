"""Allure 리포트 분류 규칙 (KAN-33 spec 2.1~2.3).

순수 함수와 매핑 표만 둔다. hook(`tests/conftest.py`, `tests/ui/conftest.py`)은 결과를
Allure 마커와 첨부로 옮기기만 한다. `app/`은 import하지 않는다.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

# 2.1 폴더 → (parentSuite, layer)
LAYERS: dict[str, tuple[str, str]] = {
    "unit": ("Dev 단위", "unit"),
    "api": ("Dev API", "api"),
    "acceptance": ("QA 인수", "acceptance"),
    "ui": ("화면", "ui"),
    "perf": ("성능", "perf"),
    "harness_eval": ("하네스 평가", "harness_eval"),
}

# 2.2 id → Jira 키. AC1~AC17은 기획서 "스토리 매핑" 표(S1~S17). AC14~AC17은 규칙 ②보다 먼저
# 이 표에서 찾는다 (스프린트 4, I-25).
# 기획서에 스토리가 더해지면 이 표에 한 줄을 더한다 (spec SQ-6).
JIRA_KEYS: dict[str, str] = {
    "AC1": "KAN-5",
    "AC2": "KAN-6",
    "AC3": "KAN-7",
    "AC4": "KAN-8",
    "AC5": "KAN-9",
    "AC6": "KAN-10",
    "AC7": "KAN-18",
    "AC8": "KAN-19",
    "AC9": "KAN-20",
    "AC10": "KAN-29",
    "AC11": "KAN-30",
    "AC12": "KAN-31",
    "AC13": "KAN-32",
    "AC14": "KAN-43",
    "AC15": "KAN-44",
    "AC16": "KAN-36",
    "AC17": "KAN-36",
    "AC18": "KAN-46",  # 실제 모델 연동 다듬기 (KAN-46 spec 11.1)
    "AC19": "KAN-47",  # 해볼 만한 일 (KAN-47 spec 2장). 없으면 규칙 ②가 KAN-19로 잇는다
    "AC21": "KAN-49",  # 리마인더 (KAN-47 spec 2장). 없으면 규칙 ②가 KAN-21로 잇는다
    "AC22": "KAN-50",  # 진행 상태 실시간 표시 (KAN-46 spec 11.1). 없으면 규칙 ②가 KAN-22로 잇는다
    "AC23": "KAN-53",  # 쓸 수 있는 상태 (KAN-53 spec 2장). 없으면 규칙 ②가 KAN-23(하네스)로 잇는다
    # 웹 푸시·아침 브리핑 (KAN-54 spec 15.1). 없으면 규칙 ②가 KAN-24·KAN-25로 잇는다.
    # 같은 이름을 쓰는 예전 KAN-24·KAN-25 테스트는 아래 PATH_JIRA_KEYS가 먼저 가른다
    "AC24": "KAN-54",
    "AC25": "KAN-54",
    "AC26": "KAN-55",  # 품질 보강 (KAN-55 spec 11장)
    "AC27": "KAN-56",  # AI 통화 (KAN-56 spec 16장). 없으면 규칙 ②가 KAN-27로 잇는다
    # 품질: CI 수동 실행·샤드 (KAN-61 spec 4장). 없으면 규칙 ②가 KAN-30으로 잇는다
    "AC30": "KAN-61",
    "AC31": "KAN-62",  # 실제 통화 전 점검 (KAN-62 spec 2장). 없으면 규칙 ②가 KAN-31로 잇는다
    "H": "KAN-23",
    "E": "KAN-37",
}
# story 단위 예외: 기획서 매핑 표 "KAN-5 (AC1-5: KAN-11)"
STORY_JIRA_KEYS: dict[str, str] = {
    "AC1-5": "KAN-11",
    # 리뷰 지적 후속 (`test_rN_` → story R-N). KAN-36 spec 6장, KAN-42 spec 6장
    "R-5": "KAN-38",
    "R-6": "KAN-38",
    "R-14": "KAN-39",
}
# 파일 단위 예외 (KAN-54 spec 15.1, G2 검토 G-3): story가 새 테스트와 같아 STORY_JIRA_KEYS로는
# 가를 수 없는 예전 테스트 파일. labels_for가 jira_key보다 먼저 본다
PATH_JIRA_KEYS: dict[str, str] = {
    "tests/acceptance/test_ac24_perf_measurement.py": "KAN-24",
    "tests/ui/test_kan25_polish.py": "KAN-25",
}
# 규칙 ②: 이 숫자 이상의 ACn은 spec이 직접 정한 AC라 KAN-{n}
SPEC_AC_FROM = 14

_AC_RE = re.compile(r"^test_ac(\d+)_(\d+)(_|$)")
_H_RE = re.compile(r"^test_h(\d+)(_|$)")
_R_RE = re.compile(r"^test_r(\d+)(_|$)")
# 평가 세트: `test_eval[E-01]` → story E-01 (KAN-36 spec 7.1)
_EVAL_RE = re.compile(r"^test_eval\[(E-\d+)\]$")


def suite_labels(rel_path: str) -> list[tuple[str, str]]:
    """`tests/<폴더>/...` → parentSuite·layer 라벨. 표에 없는 폴더는 빈 목록."""
    parts = rel_path.replace("\\", "/").split("/")
    if len(parts) < 3 or parts[0] != "tests" or parts[1] not in LAYERS:
        return []
    parent_suite, layer = LAYERS[parts[1]]
    return [("parentSuite", parent_suite), ("layer", layer)]


def story_of(test_name: str) -> tuple[str, str] | None:
    """테스트 이름 → (feature, story). 매개변수 표시(`[...]`)는 뗀다."""
    if m := _EVAL_RE.match(test_name):
        return "E", m.group(1)
    name = test_name.split("[", 1)[0]
    if m := _AC_RE.match(name):
        return f"AC{m.group(1)}", f"AC{m.group(1)}-{m.group(2)}"
    if m := _H_RE.match(name):
        return "H", f"H-{m.group(1)}"
    if m := _R_RE.match(name):
        return "R", f"R-{m.group(1)}"
    return None


def jira_key(feature: str, story: str) -> str | None:
    """2.2 규칙 ①~④. 표에 없으면 None(링크를 붙이지 않음)."""
    if story in STORY_JIRA_KEYS:
        return STORY_JIRA_KEYS[story]
    if feature in JIRA_KEYS:
        return JIRA_KEYS[feature]
    if feature.startswith("AC") and int(feature[2:]) >= SPEC_AC_FROM:
        return f"KAN-{feature[2:]}"
    return None


def labels_for(rel_path: str, test_name: str) -> list[tuple[str, str]]:
    """테스트 하나의 라벨 목록. `("issue", 키)`는 라벨이 아니라 issue 링크로 옮긴다."""
    labels = suite_labels(rel_path)
    found = story_of(test_name)
    if found:
        feature, story = found
        labels += [("feature", feature), ("story", story)]
        key = PATH_JIRA_KEYS.get(rel_path.replace("\\", "/")) or jira_key(feature, story)
        if key:
            labels.append(("issue", key))
    return labels


def attach_failure_screenshot(page: Any, report: Any, attach: Callable[[bytes], None]) -> bool:
    """2.3: `call` 단계 실패이고 `page`가 있으면 전체 화면 PNG를 `attach`로 넘긴다.

    스크린샷이 실패하면(페이지가 닫힘 등) 예외를 삼키고 False (W-3).
    """
    if page is None or report.when != "call" or not report.failed:
        return False
    try:
        png = page.screenshot(full_page=True)
    except Exception:
        return False
    attach(png)
    return True

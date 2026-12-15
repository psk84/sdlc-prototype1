"""KAN-53 인수 테스트, PR 6 (설계·초안 문서): `AC23-3`~`AC23-6`의 문서 구조 검사.

기준: spec `docs/specs/KAN-53/spec.md` 11장(공통 규칙, 11.1~11.4 필수 절), 14장 매핑 표,
14.3 비밀값 모양 패턴, 기획서 `docs/planning/01-requirements.md` S23 `AC23-3`~`AC23-6`.

자동으로 보는 것은 구조(절 제목과 순서, 표 열, 행 수, 고정 문장, 표시, 비밀값 모양)뿐이다.
내용의 타당성(후보 비교, 계산, 대조 표 값의 정책서 일치)과 모델 이름 `rg -i`, `app/` diff 없음은
리뷰 몫이다(spec 14장, 17장 QA 메모). 모델 이름 목록은 repo에 두지 않는다(KAN-46 선례).
QA는 애플리케이션 코드를 읽지 않았다(`AC23-4` 연결 검사는 `app/` 파일의 문자열만 찾는다).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

LOGIN = ROOT / "docs" / "design" / "login-r2.md"
LEDGER = ROOT / "docs" / "design" / "usage-ledger-r12.md"
PRIVACY = ROOT / "docs" / "legal" / "privacy-policy-draft.md"
TERMS = ROOT / "docs" / "legal" / "terms-draft.md"
PR6_DOCS = (LOGIN, LEDGER, PRIVACY, TERMS)

# PR 5(`agent/dev-KAN-53-1`)의 스토리 파일. PR 6 브랜치에는 스크립트가 아직 없을 수 있다.
# 있으면 같이 검사한다(두 PR이 merge되면 여섯 파일 모두).
PR5_FILES = (ROOT / "scripts" / "check_deploy.py", ROOT / "docs" / "deploy.md")

DRAFT_MARK = "> 초안, 게시하지 않음, 사람 검토 필요. 법률 자문이 아니다."  # spec 11.3

END_SECTIONS = ["## 열린 질문", "## 변경 이력"]  # spec 11장 공통 규칙

LOGIN_SECTIONS = [  # spec 11.1, 제목 그대로, 이 순서
    "## 1. 지금",
    "## 2. 요구",
    "## 3. 후보 비교",
    "## 4. 추천과 이유",
    "## 5. 옮기는 순서",
    "## 6. 기존 데이터 이어받기",
    "## 7. 공개 인터넷에 여는 조건",
    "## 8. 개인정보와 문서 영향",
]
LOGIN_CRITERIA = ["사용자 경험", "보안", "비용", "구현 크기", "개인정보"]  # spec 11.1 3장

LEDGER_SECTIONS = [  # spec 11.2
    "## 1. 지금 저장되는 것",
    "## 2. 하루·월 합계 만드는 법",
    "## 3. 하루 한도(POL-16)와의 관계",
    "## 4. 통화·푸시 비용 칸",
    "## 5. 1인 월 원가 계산 예",
    "## 6. 보관·개인정보·화면",
    "## 7. 구현 크기 어림",
]

PRIVACY_SECTIONS = [  # spec 11.3
    "## 1. 처리 목적",
    "## 2. 처리 항목과 보관 기간",
    "## 3. 파기",
    "## 4. 처리 위탁과 국외 이전",
    "## 5. 이용자 권리",
    "## 6. 안전성 확보 조치",
    "## 7. 자동 저장 장치",
    "## 8. AI 사용",
    "## 9. 보호책임자와 연락처",
    "## 10. 시행일과 변경",
]
PRIVACY_TABLE_HEADER = ["항목", "목적", "보관 기간(초안)", "정책서 값", "근거", "같음"]
# 기획서 AC23-4의 아홉 항목, 이 순서 (spec 11.3 "행은 아홉 항목 순서 그대로")
PRIVACY_ITEMS = [
    "사용자 ID",
    "대화",
    "할 일",
    "활동 기록",
    "알림",
    "사용량",
    "푸시 등록",
    "아침 브리핑 설정",
    "통화 기록",
]
NOT_SET = "정책서에 정하지 않음"
SAME_NO_VALUE = "같음(값 없음, 열린 질문)"

TERMS_SECTIONS = [  # spec 11.4
    "## 1. 서비스",
    "## 2. AI가 하는 일과 하지 않는 일",
    "## 3. 이용 한도",
    "## 4. 통화 기능",
    "## 5. 이용자의 의무",
    "## 6. 데이터",
    "## 7. 서비스 변경·중단",
    "## 8. 책임의 한계",
    "## 9. 준거법과 분쟁",
]

# spec 14.3 비밀값 모양 패턴
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"ASIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_"),
    re.compile(r"xox[abprs]-"),
    re.compile(r"\.elb\.amazonaws\.com"),
    re.compile(r"arn:aws:[a-z0-9-]+:[a-z0-9-]*:\d{12}:"),
    re.compile(
        r"(ANTHROPIC_API_KEY|ASSISTANT_LLM_MODEL|VAPID_PRIVATE_KEY|DATABASE_URL)\s*=\s*[^\s`<]+"
    ),
]
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
ALLOWED_IPS = {"127.0.0.1", "0.0.0.0"}


def _read(path: Path) -> str:
    assert path.is_file(), f"{path.relative_to(ROOT)} 없음"
    return path.read_text(encoding="utf-8")


def _h2(text: str) -> list[str]:
    """코드 블록 밖의 `## ` 제목 줄, 나온 순서대로."""
    heads: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith("## "):
            heads.append(line.rstrip())
    return heads


def _section(text: str, heading: str) -> str:
    """`heading` 줄부터 다음 `## ` 제목 전까지."""
    start = text.index(heading + "\n")
    nxt = text.find("\n## ", start + len(heading))
    return text[start : nxt if nxt != -1 else len(text)]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _tables(section: str) -> list[tuple[list[str], list[list[str]]]]:
    """마크다운 표 (머리 칸, 본문 행 칸) 목록. 구분 줄(`| --- |`)은 뺀다."""
    tables: list[tuple[list[str], list[list[str]]]] = []
    lines = section.splitlines()
    i = 0
    while i < len(lines):
        if (
            lines[i].startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|\s*:?-{3,}", lines[i + 1])
        ):
            header = _cells(lines[i])
            rows: list[list[str]] = []
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            tables.append((header, rows))
        else:
            i += 1
    return tables


def _assert_common_rules(path: Path, text: str, body_sections: list[str]) -> None:
    """spec 11장 공통 규칙 + 필수 절: 작성 줄(KAN-53), 절 제목 순서, 끝 두 절."""
    lines = text.splitlines()
    meta = next(line for line in lines if line.strip())
    if meta == DRAFT_MARK:  # 초안은 고정 문장이 첫 줄이고 작성 줄이 그 다음
        meta = next(line for line in lines[1:] if line.strip())
    name = path.relative_to(ROOT)
    assert meta.startswith("작성: "), f"{name}: 맨 위 작성 줄 없음"
    assert "KAN-53" in meta and "입력:" in meta, f"{name}: 작성 줄에 작업 키·입력 문서 없음"
    heads = _h2(text)
    assert heads == body_sections + END_SECTIONS, f"{name}: 절 제목·순서가 spec 11장과 다름"


# --- AC23-3 로그인 설계 ---------------------------------------------------------------


def test_ac23_3_login_design_sections():
    text = _read(LOGIN)
    _assert_common_rules(LOGIN, text, LOGIN_SECTIONS)

    compare = _section(text, "## 3. 후보 비교")
    tables = _tables(compare)
    crit = [(h, rows) for h, rows in tables if all(c in h for c in LOGIN_CRITERIA)]
    assert crit, "3장에 다섯 기준을 열로 가진 비교 표가 없음"
    header, rows = crit[0]
    assert len(rows) >= 3, f"후보 행이 셋 미만: {len(rows)}"
    assert all(len(r) == len(header) and all(r) for r in rows), "비교 표에 빈 칸이 있음"


def test_ac23_3_login_design_has_recommendation_and_migration():
    text = _read(LOGIN)
    rec = _section(text, "## 4. 추천과 이유")
    assert "추천" in rec.split("\n", 1)[1], "4장에 추천 문장이 없음"
    # 추천의 이유가 3장의 다섯 기준별로 있다 (spec 11.1 4장)
    for c in LOGIN_CRITERIA:
        assert f"| {c} |" in rec, f"4장에 기준별 이유 없음: {c}"
    # 지금의 사용자 ID 헤더(POL-1)에서 옮기는 순서, 공개 인터넷 조건(POL-21) (AC23-3 문장)
    assert "X-User-Id" in _section(text, "## 1. 지금") and "POL-1" in text
    assert "POL-21" in _section(text, "## 7. 공개 인터넷에 여는 조건")
    steps = _section(text, "## 5. 옮기는 순서")
    for step in ("(가)", "(나)", "(다)", "(라)", "(마)", "(바)"):
        assert step in steps, f"5장 단계 없음: {step}"
    # 기존 데이터 이어받기: 방법 셋 이상 비교 (spec 11.1 6장)
    _, ways = _tables(_section(text, "## 6. 기존 데이터 이어받기"))[0]
    assert len(ways) >= 3, f"6장 이어받기 방법이 셋 미만: {len(ways)}"


# --- AC23-4 처리방침·약관 초안 ----------------------------------------------------------


def test_ac23_4_drafts_marked_and_table_complete():
    privacy = _read(PRIVACY)
    terms = _read(TERMS)
    for path, text in ((PRIVACY, privacy), (TERMS, terms)):
        assert text.splitlines()[0] == DRAFT_MARK, f"{path.relative_to(ROOT)}: 첫 줄 고정 문장"

    _assert_common_rules(PRIVACY, privacy, PRIVACY_SECTIONS)

    sec2 = _section(privacy, "## 2. 처리 항목과 보관 기간")
    matches = [rows for h, rows in _tables(sec2) if h == PRIVACY_TABLE_HEADER]
    assert len(matches) == 1, "2장에 대조 표(열 이름 그대로)가 하나 있어야 함"
    rows = matches[0]
    assert len(rows) == len(PRIVACY_ITEMS), f"대조 표 행 수 {len(rows)} != 9"
    for item, row in zip(PRIVACY_ITEMS, rows, strict=True):
        assert len(row) == len(PRIVACY_TABLE_HEADER), f"{item}: 칸 수"
        name, purpose, draft, policy, basis, same = row
        assert name.startswith(item), f"행 순서·항목: 기대 {item}, 실제 {name}"
        assert purpose and basis, f"{item}: 목적·근거 칸이 비었음"
        assert draft == policy, f"{item}: 보관 기간(초안)이 정책서 값과 다른 말"
        assert same.startswith("같음"), f"{item}: 같음 칸이 `같음`으로 시작하지 않음"
        if policy == NOT_SET:
            assert same == SAME_NO_VALUE, f"{item}: 값 없음인데 같음 칸이 `{SAME_NO_VALUE}` 아님"


def test_ac23_4_terms_sections():
    _assert_common_rules(TERMS, _read(TERMS), TERMS_SECTIONS)


def test_ac23_4_not_linked_from_app():
    needles = ("privacy-policy-draft", "terms-draft", "docs/legal")
    hits = []
    for path in sorted((ROOT / "app").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        text = path.read_bytes().decode("utf-8", errors="ignore")
        hits += [f"{path.relative_to(ROOT)}: {n}" for n in needles if n in text]
    assert not hits, f"app/ 파일이 초안을 가리킴: {hits}"


# --- AC23-5 사용량 원장 설계 ------------------------------------------------------------


def test_ac23_5_ledger_design_sections():
    text = _read(LEDGER)
    _assert_common_rules(LEDGER, text, LEDGER_SECTIONS)
    assert "POL-48" in _section(text, "## 1. 지금 저장되는 것")
    assert "POL-16" in _section(text, "## 3. 하루 한도(POL-16)와의 관계").split("\n", 1)[1]
    kinds = _section(text, "## 4. 통화·푸시 비용 칸")
    for kind in ("`call`", "`push`"):
        assert kind in kinds, f"4장 `kind` 값 없음: {kind}"
    cost = _section(text, "## 5. 1인 월 원가 계산 예")
    assert "[추정]" in cost, "5장에 `[추정]` 표시가 없음"
    assert "월 원가" in cost, "5장에 월 원가 식이 없음"


# --- AC23-6 비밀값 모양 ---------------------------------------------------------------


def test_ac23_6_no_secret_shapes():
    files = list(PR6_DOCS) + [p for p in PR5_FILES if p.is_file()]
    for p in PR6_DOCS:
        assert p.is_file(), f"{p.relative_to(ROOT)} 없음"
    found: list[str] = []
    for path in files:
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            bad = any(p.search(line) for p in SECRET_PATTERNS) or any(
                ip not in ALLOWED_IPS for ip in IPV4.findall(line)
            )
            if bad:  # 맞은 값은 넣지 않는다 (spec 14.3)
                found.append(f"{path.relative_to(ROOT)}:{no}")
    assert not found, f"비밀값·주소 모양이 있는 줄: {found}"

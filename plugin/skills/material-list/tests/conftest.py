"""시험용 가상 회사 자료. 과제 자료 값은 쓰지 않고 기준 B 테스트 케이스의 「모양」만 따른다."""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

TODAY = date(2026, 12, 2)
OWNERS = [
    {"owner_dept": "사업운영팀", "owner_name": "가상하늘", "chat_email": "sky@example.com"},
    {"owner_dept": "경영지원팀", "owner_name": "가상은재", "chat_email": "ej@example.com"},
    {"owner_dept": "교육기획팀", "owner_name": "가상가람", "chat_email": "gr@example.com"},
]
FILES = [
    {"path": "회사자료/커리큘럼/커리큘럼_최종.xlsx", "modified": "2026-11-13"},
    {"path": "회사자료/커리큘럼/커리큘럼_최종_수정.xlsx", "modified": "2026-11-13"},
    {"path": "회사자료/커리큘럼/커리큘럼(교육기획팀 전달).hwpx", "modified": "2026-11-13"},
    {"path": "회사자료/인증_수상/ISO9001_인증서.pdf", "modified": "2026-11-13"},
    {"path": "회사자료/인증_수상/벤처기업확인서.pdf", "modified": "2026-11-13"},
    {"path": "회사자료/인력/이력서_가상인물.docx", "modified": "2026-11-13"},
    {"path": "회사자료/인력/4대보험_가입자_요약_2512.xlsx", "modified": "2026-11-13"},
    {"path": "회사자료/재무/신용평가등급확인서_2025.pdf", "modified": "2026-11-13"},
    {"path": "회사자료/실적증명/가상기업B_실적증명서.pdf", "modified": "2026-11-13"},
    {"path": "회사자료/기타/투자계약_주요조건_요약.pdf", "modified": "2026-11-13"},
    {"path": "지난제안서/대학C_역량강화_제안서_최종.hwpx", "modified": "2026-11-13"},
    {"path": "예시공고/입찰공고문.hwp", "modified": "2026-11-13"},
    {"path": "예시공고/제안요청서.hwpx", "modified": "2026-11-13"},
]
FACTS = {"assets": {
    "회사자료/커리큘럼/커리큘럼(교육기획팀 전달).hwpx": {"ref_date": "2026-11-28"},
    "회사자료/인증_수상/ISO9001_인증서.pdf": {"ref_date": "2023-05-15", "valid_until": "2026-05-14"},
    "회사자료/인증_수상/벤처기업확인서.pdf": {"ref_date": "2025-09-22", "valid_until": "2028-09-21"},
    "예시공고/입찰공고문.hwp": {"ref_date": "2026-10-12"}, "예시공고/제안요청서.hwpx": {"ref_date": "2026-10-12"},
}}


def write(path: Path, obj) -> Path:
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


def perf_book(path: Path) -> Path:
    """시트 모양이 다른 실적 엑셀: 기간 한 칸 · 시작/종료 · 연도만(천 원), 머리줄이 1행이 아닌 시트, 꼬리말."""
    from openpyxl import Workbook
    wb = Workbook()
    a = wb.active
    a.title = "기업"
    a.append(["No", "고객사", "사업명", "기간", "금액(원)", "인원", "비고"])
    a.append([1, "가상기업 B", "임직원 AI 과정", "2023-11 ~ 2024-08", 65_000_000, 210, "실적증명 있음"])
    a.append([2, "가상협회 F", "재직자 데이터 교육", "2025-11", 24_000_000, 30, None])
    a.append(["교육용 가상 자료", None, None, None, None, None, None])
    b = wb.create_sheet("공공")
    b.append(["공공 실적 목록(2025)"])
    b.append([])
    b.append(["번호", "발주기관", "과업명", "시작", "종료", "계약금액(원)", "담당"])
    b.append([1, "가상기관 E", "데이터 실무 과정", "2022-05", "2022-12", 185_000, "사업운영"])
    b.append([2, "가상협회 F", "재직자 데이터 교육 위탁", "2025-11", "2025-11", 26_400_000, "사업운영"])
    c = wb.create_sheet("대학")
    c.append(["대학", "프로그램", "연도", "금액(천원)", "비고"])
    c.append(["가상대학교", "SW 해커톤", "2025", 14_500, None])
    d = wb.create_sheet("메모")
    d.append(["여기는 표가 아님"])
    wb.save(path)
    return path


@pytest.fixture
def today():
    return TODAY


@pytest.fixture
def work(tmp_path):
    write(tmp_path / "files.json", FILES)
    write(tmp_path / "facts.json", FACTS)
    write(tmp_path / "owners.json", OWNERS)
    perf_book(tmp_path / "실적.xlsx")
    write(tmp_path / "certs.json", [{"asset_id": "PERF-001", "client": "가상기업 B", "start_ym": "2022-11", "end_ym": "2023-08",
                                     "amount_krw": 65_000_000, "headcount": 210}])
    return tmp_path


def run(work: Path, out: str = "out", existing: Path | None = None, extra=()):
    import build_list
    args = ["--files", str(work / "files.json"), "--out", str(work / out), "--owners", str(work / "owners.json"),
            "--facts", str(work / "facts.json"), "--perf-xlsx", str(work / "실적.xlsx"), "--certs", str(work / "certs.json"),
            "--today", TODAY.isoformat(), *extra]
    if existing:
        args += ["--existing", str(existing)]
    assert build_list.main(args) == 0
    from material_list import sheet
    from material_list.common import load_settings
    tabs = load_settings()["sheet"]["tabs"]
    book = work / out / "01_자료정리문서.xlsx"
    data = sheet.read(book, tabs)
    summary = json.loads((work / out / "요약.json").read_text(encoding="utf-8"))
    return book, data, summary

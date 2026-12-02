"""가상 회사 「해솔러닝랩」 실적 엑셀에서 찾은 것(12/2): 「계약기간」 열, 소계 줄, 「~ 08월」, 글자 금액."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from material_list.common import krw_words  # noqa: E402
from material_list.perf import read_sheets  # noqa: E402
from material_list.common import load_settings  # noqa: E402

S = load_settings()


def _read(rows, title="공공"):
    return [r for r in read_sheets({title: rows}, S, "실적.xlsx") if "_skip_sheet" not in r]


def test_계약기간_열과_글자_금액():
    rows = [("2026 수행실적 총괄표",), ("기준일 2026.11.20",),
            ("No", "발주기관", "사업명", "계약기간", "계약금액(원)"),
            (1, "가상 인재개발원", "공무원 AI 교육", "2025.04~2025.10", "1.24억"),
            (2, "가상시", "디지털 교육", "2024.05~2024.09", 68000000),
            (None, "소계", None, None, 192000000)]
    out = _read(rows)
    assert [(r["start_ym"], r["end_ym"], r["amount_krw"]) for r in out] == [
        ("2025-04", "2025-10", 124_000_000), ("2024-05", "2024-09", 68_000_000)]   # 소계 줄은 빠짐


def test_사업명_칸의_소계도_뺌():
    rows = [("발주기관", "사업명", "금액(원)"), ("가상시", "교육", 10_000_000), (None, "합계", 10_000_000)]
    assert len(_read(rows)) == 1


def test_끝이_월만_있는_기간():
    rows = [("기관", "사업명", "기간", "금액(만원)"), ("가상대학", "진단", "2025-03 ~ 08월", 4200),
            ("가상교육청", "캠프", "2025-11 ~ 2월", 3600)]
    out = _read(rows, "대학·교육청")
    assert [(r["start_ym"], r["end_ym"], r["amount_krw"]) for r in out] == [
        ("2025-03", "2025-08", 42_000_000), ("2025-11", "2026-02", 36_000_000)]


def test_글자_금액_읽기():
    assert krw_words("1.24억") == 124_000_000
    assert krw_words("1억 2천만") == 120_000_000
    assert krw_words("약 8억원(부가세 포함)") == 800_000_000
    assert krw_words("4,720만") == 47_200_000
    assert krw_words("68000000") is None and krw_words("소계") is None

"""04_회고 · 홍보 폴더의 실제 이름들(12/2 가상 회사 「해솔러닝랩」 시험)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from material_list.assets import classify  # noqa: E402
from material_list.common import load_settings  # noqa: E402

S = load_settings()


@pytest.mark.parametrize("name, sub", [
    ("충남부트캠프 선정 안내 메일.txt", "결과통보"), ("광주정보문화산업진흥원_평가결과알림.pdf", "결과통보"),
    ("국립대전대 결과 안내.txt", "결과통보"), ("나라장터_개찰결과_대전시AI교육.jpg", "결과통보"),
    ("대전시_기술평가결과표.pdf", "평가의견"), ("충남_기술평가_점수표.pdf", "평가의견"),
    ("회고_대전시공무원AI.docx", "회고"), ("부산시_디지털전환교육_참여검토_NoGo.docx", "회고"),
    ("수정비교_대전시AI교육_초안vs제출본.docx", "작성참고"), ("전북부트캠프_초안-제출본_비교.docx", "작성참고"),
])
def test_회고_폴더_이름(name, sub):
    rule, _, _ = classify(name, "04_회고/2025", S)
    assert rule and rule["sub_type"] == sub


def test_사진은_폴더_이름으로_분류하지_않음():
    rule, _, _ = classify("20250415_대전시공무원AI교육_1기.jpg", "02_자료/T4_회사소개·홍보/사진", S)
    assert rule is None
    rule, _, by_folder = classify("회사 연혁.pdf", "02_자료/T4_회사소개·홍보", S)
    assert rule and by_folder           # 문서는 예전처럼 폴더 이름으로 찾음


from material_list.assets import base_name  # noqa: E402


def test_기관이_다른_실적증명서는_한_문서가_아님():
    """시험(12/2): 괄호를 다 지워 「실적증명서(충남…)」 「실적증명서(대전…)」이 한 문서의 판으로 묶이고 「최신본은 다른 기관 증명서」라고 나오던 것."""
    a = base_name("실적증명서(충남일자리경제진흥원).pdf", S, "실적증명서")
    assert a != base_name("실적증명서(대전광역시 인재개발원).pdf", S, "실적증명서")
    assert a == base_name("실적증명서(충남일자리경제진흥원)_재발급_202611.pdf", S, "실적증명서")   # 재발급은 같은 문서의 새 판
    assert base_name("실적증명서(대덕구청) - 복사본.pdf", S, "실적증명서") == base_name("실적증명서(대덕구청).pdf", S, "실적증명서")


def test_다시_발급받은_서류는_판으로_묶음():
    assert base_name("국세완납증명서_20261120.pdf", S, "완납증명") == base_name("국세완납증명서_20260915.pdf", S, "완납증명")
    assert base_name("신용평가등급확인서(2025).pdf", S, "확인서") == base_name("신용평가등급확인서_2026.pdf", S, "확인서")
    assert base_name("커리큘럼(교육기획팀 전달).hwpx", S, "커리큘럼") == base_name("커리큘럼_최종.xlsx", S, "커리큘럼")  # 고쳐 쓰는 문서는 예전대로


@pytest.mark.parametrize("name, sub", [("등기사항전부증명서_2026.11.18.pdf", "등기부"), ("인원현황_2026-10.xlsx", "인원현황")])
def test_공식_이름(name, sub):
    rule, _, _ = classify(name, "02_자료", S)
    assert rule and rule["sub_type"] == sub


@pytest.mark.parametrize("name, sub, grade", [("강사풀_2026.xlsx", "연락처명단", "T2"), ("강사_연락처_명단.xlsx", "연락처명단", "T2"),
                                               ("보도자료_대전시공무원AI교육_수료식.docx", "보도자료", "T4")])
def test_연락처_명단은_T2_보도자료는_T4(name, sub, grade):
    """시험(12/2): 연락처가 든 강사 명단이 T3 폴더에서 파일명과 함께 보이던 것."""
    rule, _, _ = classify(name, "02_자료/T3_커리큘럼·교육자료", S)
    assert rule["sub_type"] == sub and rule["grade"] == grade


def test_4대보험_완납증명서는_완납증명():
    """시험(12/2 E2E): 「4대보험」(4글자)이 「완납」(2글자)보다 길어 인원현황으로 분류되던 것."""
    rule, _, _ = classify("4대보험 완납증명서_2026.11.pdf", "02_자료/T1_재무·증빙", S)
    assert rule and rule["sub_type"] == "완납증명"
    rule, _, _ = classify("인원현황(4대보험)_2026-06.xlsx", "02_자료/T2_인사/인원현황", S)
    assert rule and rule["sub_type"] == "인원현황"


def test_같은_종류_T1_서류는_구분_말로_이름이_다름():
    """Desktop E2E(12/3): 완납증명 5건이 모두 「완납증명(완납증명서)」로 같아 국세 · 지방세 · 4대보험이 구분되지 않던 것."""
    from material_list.assets import general_name
    names = {}
    for n in ("국세 완납증명서_2026.11.pdf", "지방세완납증명_2026.pdf", "4대보험 완납증명서_2026.11.pdf"):
        rule, word, _ = classify(n, "02_자료/T1_재무·증빙/", S)
        names[n] = general_name(rule, word, n, "T1", S["name_qualifiers"])
    assert names["국세 완납증명서_2026.11.pdf"] == "완납증명(국세)"
    assert names["4대보험 완납증명서_2026.11.pdf"] == "완납증명(4대보험)"
    assert len(set(names.values())) == 3

"""다른 회사 드라이브에서 찾은 것(정답 먼저 가상 시험, 12/2). 부서 이름 · 파일 이름이 샘플 회사와 달라도."""
import json

from conftest import run, write

OTHER = [
    {"path": "02_자료/T1_증빙/스캔_20250301.pdf"},
    {"path": "02_자료/T2_인사자료/Resume_Daniel Lee.pdf"},
    {"path": "02_자료/T3_제안서/견적서_서울시_2025.xlsx"},
    {"path": "02_자료/T3_실적·인증/직접생산확인증명서_교육서비스.pdf"},
    {"path": "02_자료/T3_실적·인증/ISO 27001 certificate (EN).pdf"},
    {"path": "02_자료/T3_커리큘럼/~$커리큘럼_최종.xlsx"},
    {"path": "02_자료/T3_커리큘럼/개인 메모_김팀장.txt"},
    {"path": "04_회고/평가위원 의견 정리_한전.xlsx"},
    {"path": "02_자료/T3_커리큘럼/커리큘럼_25년.xlsx", "modified": "2025-01-10"},
    {"path": "02_자료/T3_커리큘럼/커리큘럼_2026개정.xlsx", "modified": "2026-02-01"},
]
OWNERS = [{"owner_dept": "경영관리본부", "owner_name": "박정은", "chat_email": "pj@example.com", "asset_scope": ""},
          {"owner_dept": "교육운영실", "owner_name": "이수아", "chat_email": "sa@example.com", "asset_scope": "커리큘럼, 강사프로필"},
          {"owner_dept": "영업팀", "owner_name": "최민호", "chat_email": "mh@example.com", "asset_scope": "제안서, 평가의견, 가격 서류"}]


def _go(work, extra_facts=None):
    write(work / "files.json", OTHER)
    write(work / "owners.json", OWNERS)
    write(work / "facts.json", {"assets": extra_facts or {}, "company": {"founded_year": {"value": "2017", "status": "확인"}}})
    return run(work)


def by(rows, word):
    return next(r for r in rows if word in json.dumps(r, ensure_ascii=False))


def test_분류_못_한_파일은_숨기고_폴더_등급을_따른다(work):
    _, d, s = _go(work)
    scan = next(r for r in d["assets"] if r["location"].startswith("02_자료/T1_증빙"))
    assert scan["grade"] == "T1" and scan["file_name"] == "" and scan["llm_input"] == "불가"
    assert "스캔_20250301" not in json.dumps(d, ensure_ascii=False)
    memo = [r for r in d["assets"] if "메모" in r["asset_name"]]
    assert all(r["file_name"] == "" or "폴더 이름으로 분류" in r["note"] for r in memo)


def test_T3_폴더의_분류_못_한_파일도_숨긴다(work):
    """흐름 페이지 작성 중 발견(12/2): T3_ · T4_ 폴더에서는 폴더 등급을 따라 파일명 · 링크가 나가고 LLM 입력도 허용이던 것."""
    write(work / "files.json", [{"path": "02_자료/T3_기타/알수없는자료_박과장.zip", "link": "https://example.com/f1"}])
    write(work / "owners.json", OWNERS)
    write(work / "facts.json", {"assets": {}, "company": {}})
    _, d, _ = run(work)
    r = next(x for x in d["assets"] if x["asset_id"].startswith("ETC"))
    assert r["grade"] == "T3"
    assert r["file_name"] == "" and r["llm_input"] == "불가" and r["list_visible"] == "N"
    assert "example.com/f1" not in json.dumps(d, ensure_ascii=False)


def test_영문_이름과_변형_이름도_분류(work):
    _, d, s = _go(work)
    names = {r["sub_type"] for r in d["assets"]}
    assert {"이력서", "인증서", "직접생산확인서", "평가의견", "가격 서류"} <= names
    resume = next(r for r in d["assets"] if r["sub_type"] == "이력서")
    assert resume["grade"] == "T2" and resume["file_name"] == "" and "Daniel" not in resume["location"]
    quote = next(r for r in d["assets"] if r["sub_type"] == "가격 서류")
    assert quote["grade"] == "T1" and quote["file_name"] == ""


def test_엑셀_잠금_파일은_뺀다(work):
    _, d, s = _go(work)
    assert any("~$" in x for x in s["목록에서 뺀 파일"])
    assert "~$" not in json.dumps(d["assets"], ensure_ascii=False)


def test_부서_이름이_달라도_담당자를_붙인다(work):
    _, d, s = _go(work)
    cur = [r for r in d["assets"] if r["sub_type"] == "커리큘럼"]
    assert cur and all(r["owner_name"] == "이수아" for r in cur)            # 담당 자료로
    cert = next(r for r in d["assets"] if r["sub_type"] == "인증서")
    assert cert["owner_name"] == "박정은"                                    # 부서 별칭(경영관리)으로


def test_연도로_판을_적은_커리큘럼은_한_묶음(work):
    _, d, s = _go(work)
    cur = {r["file_name"]: r for r in d["assets"] if r["sub_type"] == "커리큘럼" and r["file_name"]}
    assert cur["커리큘럼_2026개정.xlsx"]["is_latest"] == "Y" and cur["커리큘럼_25년.xlsx"]["is_latest"] == "N"


def test_월까지만_적은_날짜는_월로_두고_설정에_없는_회사_값도_남긴다(work):
    _, d, s = _go(work, {"02_자료/T3_실적·인증/직접생산확인증명서_교육서비스.pdf": {"ref_date": "2025-03"}})
    assert next(r for r in d["assets"] if r["sub_type"] == "직접생산확인서")["ref_date"] == "2025-03"
    assert any(c["key"] == "founded_year" and c["value"] == "2017" for c in d["company"])


def test_이름에_여러_말이_있으면_구체적인_말로(work):
    """실제 공공기관 파일 이름 시험(12/2): 「…교육과정개발_제안요청서」가 커리큘럼으로 분류되던 것."""
    write(work / "files.json", [{"path": "외부/공공_10_교원양성기관AI교육과정개발_제안요청서.pdf"}, {"path": "외부/NIPA_사업계획서양식.hwp"},
                                {"path": "외부/신용평가등급확인서.pdf"}, {"path": "외부/커리큘럼(교육기획팀 전달).hwpx"}])
    _, d, _ = run(work)
    got = {r["file_name"] or r["asset_name"]: r["sub_type"] for r in d["assets"] if r.get("row_key")}
    assert got["공공_10_교원양성기관AI교육과정개발_제안요청서.pdf"] == "공고원문"
    assert got["NIPA_사업계획서양식.hwp"] == "공고원문"
    assert any(v == "확인서" for k, v in got.items() if "신용평가" in k)
    assert got["커리큘럼(교육기획팀 전달).hwpx"] == "커리큘럼"

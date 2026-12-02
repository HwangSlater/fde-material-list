"""기준 B 테스트 케이스(TC-B1~B5)와 다시 만들기."""
import json

from conftest import FILES, run, write


def by_name(rows, word):
    return next(r for r in rows if word in str(r.get("asset_name")) + str(r.get("file_name")))


def test_tcb1_커리큘럼_세_판(work):
    _, data, s = run(work)
    rows = [r for r in data["assets"] if r["sub_type"] == "커리큘럼"]
    latest = [r for r in rows if r["is_latest"] == "Y"]
    assert len(rows) == 3 and len(latest) == 1 and "전달" in latest[0]["file_name"]
    assert latest[0]["asset_id"] == "CUR-003"                     # 오래된 판이 앞 번호(기준 B 초기 등록과 같음)
    assert {r["supersedes"] for r in rows} == {"", "CUR-001", "CUR-002"}
    assert s["중복 묶음"] == [["CUR-003", "CUR-001", "CUR-002"]] or sorted(s["중복 묶음"][0]) == ["CUR-001", "CUR-002", "CUR-003"]


def test_tcb1_날짜가_없으면_정하지_않고_묻는다(work):
    facts = json.loads((work / "facts.json").read_text(encoding="utf-8"))
    facts["assets"].pop("회사자료/커리큘럼/커리큘럼(교육기획팀 전달).hwpx")
    write(work / "facts.json", facts)
    _, data, s = run(work)
    rows = [r for r in data["assets"] if r["sub_type"] == "커리큘럼"]
    assert all(r["is_latest"] == "" for r in rows) and len(s["최신본 미정"]) == 3
    assert "파일명" not in rows[0]["note"] and "최신본을 정할 수 없어" in rows[0]["note"]   # 「최종」으로 정하지 않음


def test_tcb2_증명서_값_우선_불일치_표시(work):
    _, data, s = run(work)
    b = next(p for p in data["perfs"] if p["client"] == "가상기업 B")
    assert (b["start_ym"], b["end_ym"], b["value_source"], b["conflict_flag"]) == ("2022-11", "2023-08", "증명서", "Y")
    assert "엑셀 2023-11" in b["conflict_note"] and "담당자 확인" in b["conflict_note"]


def test_tcb3_투자계약은_빼고_T1은_값만(work):
    book, data, s = run(work)
    assert any("투자계약" in x for x in s["목록에서 뺀 파일"])
    assert not any("투자계약" in str(v) for r in data["assets"] for v in r.values())
    t1 = [r for r in data["assets"] if r["grade"] == "T1"]
    assert t1 and all(r["llm_input"] == "값만" and r["file_name"] == "" for r in t1)


def test_tcb4_T1_T2는_파일명_없이_폴더만(work):
    book, data, _ = run(work)
    from openpyxl import load_workbook
    text = " ".join(str(c) for row in load_workbook(book)["자료 목록"].iter_rows(values_only=True) for c in row)
    assert "신용평가등급확인서_2025.pdf" not in text and "이력서_가상인물.docx" not in text
    hr = by_name(data["assets"], "가상인물")
    assert hr["asset_name"] == "이력서(가상인물)" and hr["location"].endswith("/") and hr["file_name"] == ""


def test_tcb5_이력서_값이_제안서보다_우선(work):
    from material_list.precedence import choose
    assets = [{"asset_id": "HR-001", "doc_type": "D1", "sub_type": "이력서"}, {"asset_id": "PROP-001", "doc_type": "D3", "sub_type": "제안서"}]
    pick = choose([{"value": "경력 7년", "source_asset_id": "PROP-001"}, {"value": "경력 5년", "source_asset_id": "HR-001"}], assets)
    assert pick["value"] == "경력 5년" and pick["conflict"] and "HR-001 값을 씀" in pick["note"]
    same = choose([{"value": "A", "source_asset_id": "HR-001"}, {"value": "B", "source_asset_id": "HR-001"}], assets)
    assert same["value"] == "" and "담당자 확인" in same["note"]


def test_다시_만들어도_사람이_적은_값은_그대로(work):
    book, data, _ = run(work, "out1")
    from openpyxl import load_workbook
    wb = load_workbook(book)
    ws = wb["자료 목록"]
    head = [c.value for c in ws[1]]
    col = {h: i + 1 for i, h in enumerate(head)}
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, col["asset_id"]).value == "PERF-001":
            ws.cell(r, col["ref_date"]).value = "2026-11-20"
            ws.cell(r, col["note"]).value = "재발급 신청함 [확인] 지난 확인 문구"
            ws.cell(r, col["owner_name"]).value = "대신담당"
    cs = wb["회사 현황"]
    for r in range(2, cs.max_row + 1):
        if cs.cell(r, 1).value == "hq_region":
            cs.cell(r, 3).value, cs.cell(r, 4).value = "서울특별시", "확인"
    wb.save(book)
    files = [f for f in FILES if "벤처" not in f["path"]] + [{"path": "회사자료/커리큘럼/커리큘럼_v4.xlsx", "modified": "2026-12-01"}]
    write(work / "files.json", files)
    facts = json.loads((work / "facts.json").read_text(encoding="utf-8"))
    facts["assets"]["회사자료/커리큘럼/커리큘럼_v4.xlsx"] = {"ref_date": "2026-12-01"}
    write(work / "facts.json", facts)
    _, again, s = run(work, "out2", existing=book)
    perf = next(r for r in again["assets"] if r["asset_id"] == "PERF-001")
    assert (perf["ref_date"], perf["owner_name"]) == ("2026-11-20", "대신담당")
    assert perf["note"].startswith("재발급 신청함") and "지난 확인 문구" not in perf["note"]
    assert next(c for c in again["company"] if c["key"] == "hq_region")["value"] == "서울특별시"
    gone = by_name(again["assets"], "벤처")
    assert "파일을 찾지 못함" in gone["note"] and gone["asset_id"] in s["파일 사라짐"]
    cur = [r for r in again["assets"] if r["sub_type"] == "커리큘럼"]
    v4 = by_name(cur, "v4")
    assert v4["asset_id"] == "CUR-004" and v4["is_latest"] == "Y" and sum(r["is_latest"] == "Y" for r in cur) == 1
    assert {r["asset_id"] for r in again["assets"]} >= {r["asset_id"] for r in data["assets"]}   # 지운 행 없음


def test_공고에_같이_오는_문서는_같은_날짜여도_중복이_아님(work):
    _, data, s = run(work)
    rfp = [r for r in data["assets"] if r["sub_type"] == "공고원문"]
    assert len(rfp) == 2 and all(r["is_latest"] != "N" for r in rfp)
    assert all("공고원문" not in str(g) for g in s["중복 묶음"])


def test_만료된_인증은_회사_현황에_만료(work):
    _, data, s = run(work)
    iso = next(c for c in data["company"] if c["key"] == "iso9001")
    assert iso["status"] == "만료" and iso["source_asset_id"].startswith("CERT")
    assert next(c for c in data["company"] if c["key"] == "venture")["status"] == "확인"


def test_공고_추천이_읽는_파일(work):
    run(work)
    sa = work / "out" / "skill-a"
    docs = json.loads((sa / "docs.json").read_text(encoding="utf-8"))
    company = json.loads((sa / "company.json").read_text(encoding="utf-8"))
    perfs = json.loads((sa / "perfs.json").read_text(encoding="utf-8"))
    assert not any(d["asset_id"] in ("CUR-001", "CUR-002") for d in docs)        # 지난 판은 넘기지 않음
    assert company["iso9001"]["status"] == "만료" and company["sanction"]["value"] == "미확인"
    assert all({"perf_id", "amount_krw", "end_ym"} <= set(p) for p in perfs)


def test_날짜_없는_새_판이_더_늦게_고쳐졌으면_후보로(work):
    """실제 드라이브 시험(12/2)에서 찾음: 날짜 없는 v4를 「이전 판」으로 단정하던 것."""
    write(work / "files.json", FILES + [{"path": "회사자료/커리큘럼/커리큘럼_v4.xlsx", "modified": "2026-12-01"}])
    _, data, s = run(work)
    cur = {r["file_name"]: r for r in data["assets"] if r["sub_type"] == "커리큘럼"}
    assert cur["커리큘럼_v4.xlsx"]["is_latest"] == "" and cur["커리큘럼(교육기획팀 전달).hwpx"]["is_latest"] == ""
    assert "최신본 후보" in cur["커리큘럼_v4.xlsx"]["note"]
    assert cur["커리큘럼_최종.xlsx"]["is_latest"] == "N" and "수정일로 봄" in cur["커리큘럼_최종.xlsx"]["note"]


def test_사람_메모가_없을_때_확인_문구가_겹치지_않음(work):
    """실제 드라이브 시험(12/2)에서 찾음: 메모가 「[확인]」으로 시작하면 지난 문구가 사람 메모로 남아 겹침."""
    book, _, _ = run(work, "out1")
    _, again, _ = run(work, "out2", existing=book)
    _, third, _ = run(work, "out3", existing=work / "out2" / "01_자료정리문서.xlsx")
    for r in third["assets"]:
        assert str(r["note"]).count("[확인]") <= 1, r["note"]


def _edit(book, asset_id, **cells):
    from openpyxl import load_workbook
    wb = load_workbook(book)
    ws = wb["자료 목록"]
    col = {c.value: i + 1 for i, c in enumerate(ws[1])}
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, 1).value == asset_id:
            for k, v in cells.items():
                ws.cell(r, col[k]).value = v
    wb.save(book)


def test_프로그램이_정한_최신본은_새_판이_오면_다시_정함(work):
    """실제 드라이브 시험(12/2)에서 찾음: 지난번 프로그램 판정(Y · 대체한 판)이 사람 값처럼 남던 것."""
    book, _, _ = run(work, "out1")
    write(work / "files.json", FILES + [{"path": "회사자료/커리큘럼/커리큘럼_v4.xlsx", "modified": "2026-12-01"}])
    _, again, _ = run(work, "out2", existing=book)
    cur = {r["file_name"]: r for r in again["assets"] if r["sub_type"] == "커리큘럼"}
    assert cur["커리큘럼(교육기획팀 전달).hwpx"]["is_latest"] == "" and cur["커리큘럼_v4.xlsx"]["is_latest"] == ""


def test_사람이_정한_최신본은_그대로(work):
    book, data, _ = run(work, "out1")
    v1 = next(r for r in data["assets"] if r["file_name"] == "커리큘럼_최종.xlsx")["asset_id"]
    cur3 = next(r for r in data["assets"] if r["is_latest"] == "Y" and r["sub_type"] == "커리큘럼")["asset_id"]
    _edit(book, v1, is_latest="Y")
    _edit(book, cur3, is_latest="N")
    _, again, _ = run(work, "out2", existing=book)
    got = {r["asset_id"]: r["is_latest"] for r in again["assets"] if r["sub_type"] == "커리큘럼"}
    assert got[v1] == "Y" and got[cur3] == "N"


def test_담당자가_바뀌면_프로그램이_채운_칸은_따라감(work):
    book, data, _ = run(work, "out1")
    owners = json.loads((work / "owners.json").read_text(encoding="utf-8"))
    for o in owners:
        if o["owner_dept"] == "교육기획팀":
            o.update(owner_name="새담당", chat_email="new@example.com")
    write(work / "owners.json", owners)
    cid = next(r for r in data["assets"] if r["sub_type"] == "커리큘럼")["asset_id"]
    _edit(book, next(r for r in data["assets"] if r["sub_type"] == "인증서")["asset_id"], owner_name="사람이지정")
    _, again, _ = run(work, "out2", existing=book)
    assert next(r for r in again["assets"] if r["asset_id"] == cid)["owner_name"] == "새담당"
    assert any(r["owner_name"] == "사람이지정" for r in again["assets"])


def test_신용평가_소요일은_모름(work):
    _, data, _ = run(work)
    credit = [r for r in data["assets"] if "신용평가" in r["asset_name"]]
    assert credit and all(r["lead_time_days"] in ("", None) for r in credit)


def test_기본_서류_행도_설정을_따라감(work):
    book, _, _ = run(work, "out1")
    _edit(book, next(r["asset_id"] for r in run(work, "out0")[1]["assets"] if r["asset_name"] == "인감증명서 · 사용인감계"),
          lead_time_days=5)                      # 사람이 고친 소요일은 그대로
    owners = json.loads((work / "owners.json").read_text(encoding="utf-8"))
    for o in owners:
        if o["owner_dept"] == "경영지원팀":
            o["owner_name"] = "새경영"
    write(work / "owners.json", owners)
    _, again, _ = run(work, "out2", existing=book)
    std = {r["asset_name"]: r for r in again["assets"] if r["reg_method"] == "직접 기입"}
    assert std["인감증명서 · 사용인감계"]["lead_time_days"] == 5 and std["법인등기부등본"]["owner_name"] == "새경영"

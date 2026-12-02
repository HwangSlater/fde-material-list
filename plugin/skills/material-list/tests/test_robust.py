"""이상한 입력에도 멈추지 않는다. 고칠 수 없는 입력은 알기 쉬운 말로 멈춘다."""
import json
import random

import pytest

from conftest import FILES, run, write

ODD_NAMES = ["", " ", "=HYPERLINK(\"x\").xlsx", "+cmd.pdf", "@sum.docx", "이력서.pdf", "이력서_.hwpx", "커리큘럼",
             "a" * 300 + ".pdf", "제안서_최종_최종_진짜최종(1).hwpx", "실적증명서 (2).pdf", "ISO 9001 인증서 사본 v3.PDF",
             "폴더만/", "../../etc/passwd", "회사소개서.pdf", "회사소개서.pdf", "모르는파일.zip", "사진.jpg", "평가의견.pdf"]
ODD = [None, "", "미확인", 3, -1, [], {}, ["x"], {"a": 1}, "2026-13-45", "어제", True]


def test_이상한_파일명과_값(work):
    rnd = random.Random(7)
    for i in range(30):
        files = [{"path": f"{rnd.choice(['', '폴더/', 'a/b/c/'])}{rnd.choice(ODD_NAMES)}", "modified": rnd.choice(ODD), "link": rnd.choice(ODD)}
                 for _ in range(rnd.randint(0, 12))] + [rnd.choice(ODD)]
        write(work / "files.json", files)
        facts = {"assets": {str(f.get("path")): {"ref_date": rnd.choice(ODD), "valid_until": rnd.choice(ODD), "is_latest": rnd.choice(["Y", "N", "", 1]),
                                         "asset_name": rnd.choice(ODD), "grade": rnd.choice(["T1", "T2", "T3", "T4"])}
                            for f in files if isinstance(f, dict)},
                 "company": {"employees": rnd.choice(ODD), "credit_grade": [{"value": rnd.choice(ODD), "source_asset_id": "X"}]}}
        write(work / "facts.json", rnd.choice([facts, [], "글", {"assets": "글"}]))
        write(work / "certs.json", rnd.choice([[], [{"client": rnd.choice(ODD), "amount_krw": rnd.choice(ODD)}], "x", [1, None]]))
        run(work, f"o{i}")


def test_같은_파일명이_다른_폴더에(work):
    write(work / "files.json", [{"path": "a/회사소개서.pdf"}, {"path": "b/회사소개서.pdf"}])
    _, data, s = run(work)
    assert len(s["중복 묶음"]) == 1 and len([r for r in data["assets"] if r["sub_type"] == "회사소개"]) == 2


def test_수식처럼_보이는_이름은_글자로(work):
    write(work / "files.json", FILES + [{"path": "제안서/=HYPERLINK(\"x\") 제안서.hwpx"}])
    book, _, _ = run(work)
    from openpyxl import load_workbook
    cells = [c for row in load_workbook(book)["자료 목록"].iter_rows() for c in row]
    assert not any(c.data_type == "f" for c in cells)


def test_분류_못_한_파일은_Claude가_채울_목록으로(work):
    write(work / "files.json", [{"path": "기타/알수없는자료.zip"}])
    _, data, s = run(work)
    assert s["분류 못 한 파일(Claude가 채울 것)"] == ["기타/알수없는자료.zip"]
    assert any(r["asset_id"].startswith("ETC") and r["asset_name"] == "알수없는자료" for r in data["assets"])


@pytest.mark.parametrize("bad", ["{깨진", "[1,", ""])
def test_깨진_JSON은_알기_쉽게_멈춘다(work, bad):
    (work / "files.json").write_text(bad, encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        run(work)
    assert "files.json" in str(e.value)


def test_files가_배열이_아니면_멈춘다(work):
    write(work / "files.json", {"path": "x"})
    with pytest.raises(SystemExit) as e:
        run(work)
    assert "배열" in str(e.value)


def test_실적_엑셀이_깨져도(work):
    (work / "실적.xlsx").write_bytes(b"not a zip")
    with pytest.raises(SystemExit) as e:
        run(work)
    assert "실적" in str(e.value)


def test_CSV로_내보낸_지난_문서도_읽음(work):
    book, data, _ = run(work, "out1")
    import csv
    d = work / "csv"
    d.mkdir()
    with open(d / "자료 목록.csv", "w", encoding="cp949", newline="", errors="replace") as f:
        w = csv.DictWriter(f, fieldnames=list(data["assets"][0]))
        w.writeheader()
        for r in data["assets"]:
            w.writerow({**r, "note": "사람 메모" if r["asset_id"] == "CUR-001" else r["note"]})
    _, again, _ = run(work, "out2", existing=d)
    assert next(r for r in again["assets"] if r["asset_id"] == "CUR-001")["note"].startswith("사람 메모")


def test_해마다_따로인_자료는_연도가_달라도_중복이_아님(work):
    """처음부터 끝까지 시험(12/2)에서 찾음: 「커리큘럼_2026개정」은 같은 자료의 새 판, 「상장_2024 · 상장_2025」는 다른 자료."""
    write(work / "files.json", FILES + [{"path": "회사자료/커리큘럼/커리큘럼_2026개정.xlsx", "modified": "2026-12-01"},
                                        {"path": "회사자료/인증_수상/상장_경진대회_2024.pdf"}, {"path": "회사자료/인증_수상/상장_경진대회_2025.pdf"}])
    _, data, s = run(work)
    groups = [set(g) for g in s["중복 묶음"]]
    cur = {r["asset_id"] for r in data["assets"] if r["sub_type"] == "커리큘럼"}
    awards = {r["asset_id"] for r in data["assets"] if r["sub_type"] == "상장"}
    assert cur in groups and not any(awards & g for g in groups)


def test_파일_순서가_달라도_같은_결과(work):
    import random
    _, a, _ = run(work, "o1")
    files = json.loads((work / "files.json").read_text(encoding="utf-8"))
    random.Random(5).shuffle(files)
    write(work / "files.json", files)
    _, b, _ = run(work, "o2")
    drop = lambda d: [{k: v for k, v in r.items() if k != "updated_at"} for r in d["assets"]]
    assert drop(a) == drop(b)

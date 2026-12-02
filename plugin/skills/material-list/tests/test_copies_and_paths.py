"""12/2 가상 회사 E2E(드라이브 파일 388개)에서 찾은 것: 사본이 최신본으로 잡힘 · 자료 ID가 두 실행 사이에 바뀜."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from material_list.assets import decide_latest  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_list.py"


def row(aid, name, modified, ref=""):
    return {"asset_id": aid, "_name": name, "_modified": modified, "ref_date": ref, "is_latest": "", "supersedes": "",
            "_auto": [], "_human": ()}


def test_수정일이_늦은_사본은_최신본이_아님():
    for copy in ("교안_엑셀자동화 (1).pptx", "사본 - 교안_엑셀자동화.pptx", "교안_엑셀자동화 - 복사본.pptx"):
        a, b = row("EDU-001", "교안_엑셀자동화.pptx", "2025-05-01"), row("EDU-002", copy, "2026-07-21")
        decide_latest([a, b])
        assert a["is_latest"] == "Y" and b["is_latest"] == "N", copy
        assert "사본" in b["_auto"][-1]


def test_원본이_없으면_사본도_보통_판처럼():
    a, b = row("EDU-001", "교안 (1).pptx", "2025-05-01"), row("EDU-002", "교안 (2).pptx", "2026-07-21")
    decide_latest([a, b])
    assert b["is_latest"] == "Y"


def test_사람이_정한_최신본은_그대로():
    a, b = row("EDU-001", "교안.pptx", "2025-05-01"), row("EDU-002", "교안 (1).pptx", "2026-07-21")
    b.update(is_latest="Y", _human=("is_latest",))
    decide_latest([a, b])
    assert b["is_latest"] == "Y" and a["is_latest"] == "N"


def test_증명서_값은_경로로_적어도_이번_ID에_붙음(tmp_path):
    files = [{"path": "02_자료/T3_실적·인증/실적증명서(한결제조).pdf", "modified": "2026-03-02", "link": "https://drive.example/a"},  # lint:allow url 시험용 가짜 링크
             {"path": "02_자료/T3_실적·인증/실적증명서(누리통신).pdf", "modified": "2026-01-05", "link": "https://drive.example/b"}]  # lint:allow url 시험용 가짜 링크
    (tmp_path / "files.json").write_text(json.dumps(files, ensure_ascii=False), encoding="utf-8")
    # 문서 안 날짜를 주면 번호 순서가 바뀐다 → 첫 실행 ID로 적으면 틀린 행을 가리킴. 경로로 적으면 늘 맞음
    facts = {"assets": {files[0]["path"]: {"ref_date": "2025-01-01"}, files[1]["path"]: {"ref_date": "2026-05-01"}},
             "company": {"employees": {"value": "68", "source_path": files[1]["path"]}}}
    (tmp_path / "facts.json").write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    certs = [{"path": files[1]["path"], "client": "누리통신", "start_ym": "2025-01", "end_ym": "2025-06", "amount_krw": 50000000}]
    (tmp_path / "certs.json").write_text(json.dumps(certs, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(SCRIPT), "--files", str(tmp_path / "files.json"), "--facts", str(tmp_path / "facts.json"),
                    "--certs", str(tmp_path / "certs.json"), "--out", str(out), "--today", "2026-12-02"], check=True, capture_output=True)
    docs = json.loads((out / "skill-a" / "docs.json").read_text(encoding="utf-8"))
    nuri = next(d["asset_id"] for d in docs if "누리통신" in str(d.get("asset_name")))
    summary = json.loads((out / "요약.json").read_text(encoding="utf-8"))
    assert nuri not in json.dumps(summary.get("증명서를 못 붙인 값", []), ensure_ascii=False)
    import openpyxl
    wb = openpyxl.load_workbook(out / "01_자료정리문서.xlsx")
    comp = [dict(zip([c.value for c in wb["회사 현황"][1]], [c.value for c in r])) for r in wb["회사 현황"].iter_rows(min_row=2)]
    emp = [c for c in comp if c.get("key") == "employees"]
    assert not emp or emp[0]["source_asset_id"] in (nuri, None, "")

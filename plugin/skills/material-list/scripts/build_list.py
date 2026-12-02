"""자료정리문서 만들기 · 다시 만들기.

python build_list.py --files files.json --out <작업 폴더> [--existing 01_자료정리문서.xlsx]
    [--facts facts.json] [--owners owners.json] [--perf-xlsx 수행실적.xlsx ...] [--certs certs.json]
    [--perf-fill perf_fill.json] [--settings settings.json] [--today YYYY-MM-DD]

- files.json: 드라이브(또는 담당자가 정한 폴더)의 파일 목록 [{path, modified, link}]. 본문은 읽지 않는다.
- facts.json: Claude가 T3 · T4 문서에서 옮긴 값 {"assets": {path: {ref_date, valid_until, asset_name, is_latest, note}},
  "company": {key: {value, status, source_asset_id, note}}}. T1 문서 값은 넣지 않는다(담당자가 시트에 직접).
- --existing: 지난번 문서. 사람이 고친 칸은 그대로 두고, 새 파일만 행을 더하고, 사라진 파일은 알린다.
- 결과: <out>/01_자료정리문서.xlsx, <out>/skill-a/(company · docs · perfs.json), <out>/요약.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from material_list import assets, company, perf, sheet  # noqa: E402
from material_list.common import read_json, load_settings, row_key, squash  # noqa: E402


def _refresh_standard(rows, owners, settings):
    """이미 있는 기본 서류 행(파일 없음)도 프로그램이 채운 칸은 설정 · 담당자 목록을 따라 새로 채운다(사람이 고친 칸은 그대로)."""
    specs = {squash(s["asset_name"]): s for s in settings["standard_assets"]["rows"]}
    for r in rows:
        s = None if r.get("row_key") else specs.get(squash(r.get("asset_name")))
        if not s:
            continue
        owner = assets.pick_owner(owners, s["sub_type"], s["owner_dept"], settings)
        want = {**{k: v for k, v in s.items() if k not in ("prefix", "lead", "asset_name")},
                "lead_time_days": s["lead"] if "lead" in s else assets.lead_days(s["sub_type"], s["supply_route"], settings),
                "owner_name": owner.get("owner_name", ""), "owner_chat_email": owner.get("chat_email", "")}
        for k, v in want.items():
            if k not in r.get("_human", ()):
                r[k] = v


def _standard_rows(rows, owners, settings, today):
    have = {squash(r.get("asset_name")) for r in rows} | {r.get("sub_type") for r in rows if not r.get("row_key")}
    out = []
    for s in settings["standard_assets"]["rows"]:
        if squash(s["asset_name"]) in have or any(squash(s["asset_name"])[:4] in squash(r.get("asset_name")) and
                                                   r.get("sub_type") == s["sub_type"] for r in rows):
            continue
        policy = settings["grade_policy"][s["grade"]]
        owner = assets.pick_owner(owners, s["sub_type"], s["owner_dept"], settings)
        out.append({**{f: "" for f in assets.FIELDS}, **{k: v for k, v in s.items() if k not in ("prefix", "lead")},
                    "_prefix": s["prefix"], "_sort": ("0000", s["asset_name"]), "_auto": [], "_new": True,
                    "owner_name": owner.get("owner_name", ""), "owner_chat_email": owner.get("chat_email", ""),
                    "lead_time_days": s["lead"] if "lead" in s else assets.lead_days(s["sub_type"], s["supply_route"], settings),
                    "is_latest": "Y",
                    "list_visible": policy["list_visible"], "llm_input": policy["llm_input"], "reg_method": "직접 기입",
                    "updated_at": today.isoformat(), "note": "드라이브에 파일 없음. 확보하면 위치를 적어 주세요"})
    return out


def _perf_sheets(path: Path) -> dict:
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as e:  # noqa: BLE001 — 엑셀이 아니거나 깨진 파일
        raise SystemExit(f"실적 엑셀을 열 수 없습니다: {path.name} ({type(e).__name__}). xlsx로 다시 저장해 올려 주세요") from None
    return {ws.title: list(ws.iter_rows(values_only=True)) for ws in wb}


def _by_path(obj, ids: dict):
    """facts · certs에 자료 ID 대신 파일 경로(path · source_path)를 주면 이번 실행의 자료 ID로 바꾼다.
    자료 ID는 문서 안 날짜에 따라 첫 실행과 마지막 실행에서 달라질 수 있어, 경로로 적는 것이 안전하다(12/2 가상 회사 E2E)."""
    if isinstance(obj, list):
        return [_by_path(x, ids) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {k: _by_path(v, ids) for k, v in obj.items()}
    for key, target in (("path", "asset_id"), ("source_path", "source_asset_id")):
        if isinstance(out.get(key), str) and out[key].strip():
            aid = ids.get(row_key(out[key]))
            if aid:
                out[target] = aid
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="자료정리문서 만들기")
    ap.add_argument("--files", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--existing", type=Path)
    ap.add_argument("--facts", type=Path)
    ap.add_argument("--owners", type=Path)
    ap.add_argument("--perf-xlsx", type=Path, nargs="*", default=[])
    ap.add_argument("--certs", type=Path)
    ap.add_argument("--perf-fill", type=Path)
    ap.add_argument("--settings", type=Path)
    ap.add_argument("--today", default=None)
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    settings = load_settings(a.settings)
    today = date.fromisoformat(a.today) if a.today else date.today()
    tabs = settings["sheet"]["tabs"]

    files = read_json(a.files)
    if not isinstance(files, list):
        raise SystemExit("files.json은 파일 목록(배열)이어야 합니다")
    facts = read_json(a.facts, {}) if a.facts else {}
    facts = facts if isinstance(facts, dict) else {}
    facts = {k: (v if isinstance(v, dict) else {}) for k, v in facts.items()}
    old = sheet.read(a.existing, tabs)
    owners = read_json(a.owners, []) if a.owners else old["owners"]
    owners = [o for o in owners if isinstance(o, dict)]

    # 1) 자료 목록
    rows, todo, skipped = assets.draft_rows([f for f in files if isinstance(f, dict)], facts.get("assets", {}), owners, settings, today)
    assets.assign_ids(rows, old["assets"])
    merged = assets.merge(rows, old["assets"], today)
    _refresh_standard(merged, owners, settings)
    std = _standard_rows(merged, owners, settings, today)
    assets.assign_ids(std, old["assets"] + merged)
    merged += std
    groups = assets.mark_duplicates(merged, settings)
    for g in groups:
        assets.decide_latest(g)
    asset_rows = assets.finish(merged, today)
    ids = {r.get("row_key"): r.get("asset_id") for r in asset_rows}

    # 2) 회사 현황
    company_rows = company.build(settings, asset_rows, _by_path(facts.get("company", {}), ids), old["company"], today)

    # 3) 실적 Master
    perfs = []
    for p in a.perf_xlsx:
        perfs += perf.read_sheets(_perf_sheets(p), settings, p.name)
    skipped_sheets = [p.pop("_skip_sheet") for p in perfs if "_skip_sheet" in p]
    perfs = [p for p in perfs if p]
    certs = _by_path(read_json(a.certs, []) if a.certs else [], ids)
    unmatched = perf.apply_certs(perfs, [c for c in certs if isinstance(c, dict)] if isinstance(certs, list) else [], settings)
    perf.mark_duplicates_and_outliers(perfs, settings)
    fill = read_json(a.perf_fill, {}) if a.perf_fill else {}
    perf.apply_fill(perfs, fill if isinstance(fill, dict) else {})
    if not perfs and old["perfs"]:
        perfs = old["perfs"]          # 이번에 실적 엑셀을 안 줬으면 지난 표를 그대로
    perf_todo = [p["perf_id"] for p in perfs if not p.get("project_type")]

    # 4) 쓰기
    guide = _guide(asset_rows, company_rows, perfs, todo, skipped, today)
    xlsx = sheet.write(a.out / f"{settings['sheet']['file_name']}.xlsx", tabs, asset_rows, owners, company_rows, perfs, guide)
    sa = a.out / "skill-a"
    sa.mkdir(parents=True, exist_ok=True)
    docs = [{k: (r[k] if r[k] != "" else None) for k in ("asset_id", "asset_name", "sub_type", "supply_route", "ref_date",
                                                         "valid_until", "lead_time_days")}
            for r in asset_rows if r.get("is_latest") != "N"]
    (sa / "docs.json").write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
    (sa / "company.json").write_text(json.dumps(company.to_skill_a(company_rows), ensure_ascii=False, indent=1), encoding="utf-8")
    (sa / "perfs.json").write_text(json.dumps(perf.to_skill_a(perfs), ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {
        "기준일": today.isoformat(), "자료": len(asset_rows), "파일": xlsx.name,
        "분류 못 한 파일(Claude가 채울 것)": todo, "목록에서 뺀 파일": skipped,
        "중복 묶음": [[r["asset_id"] for r in g] for g in groups],
        "최신본 미정": [r["asset_id"] for r in asset_rows if "최신본을 정할 수 없어" in str(r["note"]) or "최신본 후보(" in str(r["note"])],
        "유효기간 지남": [r["asset_id"] for r in asset_rows if "유효기간 지남" in str(r["note"])],
        "파일 사라짐": [r["asset_id"] for r in asset_rows if "파일을 찾지 못함" in str(r["note"])],
        "실적": len(perfs), "실적 불일치 · 이상치": [p["perf_id"] for p in perfs if p.get("conflict_flag") == "Y"],
        "사업 유형 채울 실적": perf_todo, "짝 없는 실적증명서": unmatched, "머리줄을 못 찾은 시트": skipped_sheets,
        "회사 현황 미확인": [c["key"] for c in company_rows if c.get("status") in ("미확인", "")],
        "담당자를 못 붙인 자료": [r["asset_id"] for r in asset_rows if not r.get("owner_name")],
    }
    (a.out / "요약.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def _guide(asset_rows, company_rows, perfs, todo, skipped, today) -> list[str]:
    lines = [f"자료정리문서 (갱신 {today.isoformat()})",
             "노란 칸은 담당자가 확인 · 기입합니다. 다시 만들어도 노란 칸에 적은 값은 지워지지 않습니다. 1행(필드 이름)은 프로그램이 읽으니 바꾸지 마세요.",
             "메모의 [확인] 뒤는 프로그램이 붙인 확인 사항입니다(다시 만들면 새로 씀).", "",
             "탭:", "자료 목록 — 1행 = 1자료. 필요 자료 요청과 공고 추천이 읽습니다.",
             "담당자 — 자료 행에 이메일이 없을 때 · 목록에 없는 자료의 담당자 후보.",
             "회사 현황 — 참가 자격 판정에 쓰는 회사 값. 「미확인」은 공고 추천에서 탈락이 아니라 「확인 필요」가 됩니다.",
             "실적 Master — 실적 엑셀을 원 단위로 맞추고 실적증명서 값을 우선한 표.", "", "먼저 확인할 것:"]
    lines += [f"{r['asset_id']} {r['asset_name']}: {str(r['note']).split('[확인]')[-1].strip()}" for r in asset_rows if "[확인]" in str(r["note"])]
    lines += [f"회사 현황 {c['label']}: {c['value']} ({c['status']})" for c in company_rows if c.get("status") in ("만료",)]
    lines += [f"실적 {p['perf_id']} {p['client']}: {p.get('conflict_note') or p.get('note')}" for p in perfs if p.get("conflict_flag") == "Y"]
    if todo:
        lines += ["", "분류하지 못한 파일(세부 유형 · 등급을 채워 주세요):"] + todo
    if skipped:
        lines += ["", "목록에 올리지 않은 파일(대외비 · 제안 무관):"] + [f"{len(skipped)}건"]
    return lines


if __name__ == "__main__":
    sys.exit(main())

"""실적 Master(기준 B-4 시트 4, B-7).

실적 엑셀은 시트마다 모양이 다르다(기간 한 칸 / 시작 · 종료 따로 / 연도만, 원 / 천 원). 머리줄을 찾아 열 이름 후보로 맞추고,
금액은 원 단위로, 기간은 YYYY-MM으로 맞춘다. 실적증명서 값(Claude가 증명서에서 옮긴 값)이 있으면 그 값을 쓰고 다르면 표시한다.
사업 유형 · 스코프 태그처럼 판단이 필요한 칸은 Claude가 채운다(fill).
"""
from __future__ import annotations

import re

from .common import krw_words, squash, to_num, ym

FIELDS = ["perf_id", "client", "client_type", "project_name", "project_type", "scope_tags", "start_ym", "end_ym",
          "amount_krw", "vat_included", "headcount", "hours", "outcome", "cert_asset_id", "value_source",
          "conflict_flag", "conflict_note", "note", "source"]
CODES = {"기업": "C", "공공": "G", "대학": "U"}
FILL = ("project_type", "scope_tags")


def _find_header(rows: list[tuple], cols: dict) -> tuple[int, dict]:
    """처음 10줄 중 열 이름이 둘 이상 맞는 줄을 머리줄로. {필드: (열 번호, 머리 글자)}."""
    for i, row in enumerate(rows[:10]):
        found = {}
        for j, cell in enumerate(row):
            text = squash(cell)
            if not text:
                continue
            for field, names in cols.items():
                if field in found:
                    continue
                if any(text == squash(n) for n in names) or any(text.startswith(squash(n)) for n in names if len(n) >= 2):
                    found[field] = (j, str(cell))
                    break
        if len(found) >= 2 and ("amount" in found or "project_name" in found):
            return i, found
    return -1, {}


def _unit(header: str, units: dict) -> tuple[float, bool]:
    for word, mult in sorted(units.items(), key=lambda kv: -len(kv[0])):
        if word in header:
            return mult, True
    return 1, False


def _period(row, found) -> tuple[str, str, str]:
    """(시작, 종료, 메모)."""
    get = lambda f: row[found[f][0]] if f in found and found[f][0] < len(row) else None
    if "period" in found and get("period"):
        pieces = re.split(r"~|–|-(?=\s*\d{4})|부터|까지", str(get("period")))
        parts = [ym(p) for p in pieces if ym(p)]
        if parts:
            end = parts[-1]
            # 「2025-03 ~ 08월」처럼 끝이 월만이면 시작 연도를 붙인다(월이 작으면 다음 해)
            tail = re.fullmatch(r"\s*(\d{1,2})\s*월?\s*", pieces[-1]) if len(pieces) > 1 else None
            if tail and len(parts) == 1 and len(parts[0]) == 7 and 1 <= int(tail.group(1)) <= 12:
                y, m0, m1 = int(parts[0][:4]), int(parts[0][5:]), int(tail.group(1))
                end = f"{y + (1 if m1 < m0 else 0)}-{m1:02d}"
            return parts[0], end, ""
    start, end = ym(get("start")), ym(get("end"))
    if start or end:
        return start or end, end or start, ""
    year = ym(get("year"))
    if len(year) == 4:
        return f"{year}-01", f"{year}-12", "기간이 연도만 있어 1~12월로 둠"
    return "", "", "기간 없음"


def read_sheets(sheets: dict[str, list[tuple]], settings: dict, source: str) -> list[dict]:
    """{시트 이름: 줄 목록} → 실적 행. 머리줄을 못 찾은 시트는 빈 결과와 함께 메모를 남긴다."""
    cfg = settings["perf"]
    out, seq = [], {}
    for si, (title, rows) in enumerate(sheets.items()):
        hi, found = _find_header(rows, cfg["columns"])
        if hi < 0:
            out.append({"_skip_sheet": title})
            continue
        ctype = next((v for k, v in cfg["sheet_client_type"].items() if k in title), "")
        code = CODES.get(ctype, f"S{si + 1}")
        mult, known = _unit(found["amount"][1], cfg["unit_words"]) if "amount" in found else (1, False)
        for row in rows[hi + 1:]:
            get = lambda f: row[found[f][0]] if f in found and found[f][0] < len(row) else None
            name, client, amount = get("project_name"), get("client"), to_num(get("amount"))
            if not name or (amount is None and not client):
                continue      # 빈 줄 · 꼬리말
            if any(squash(c).startswith(w) for c in row if c is not None for w in ("소계", "합계", "총계", "누계")):
                continue      # 소계 · 합계 줄은 실적이 아님(12/2 가상 회사 시험)
            words = krw_words(get("amount")) if amount is None else None
            if words is not None:
                amount = words / mult   # 「1.24억」처럼 단위가 글자에 있으면 머리줄 단위와 상관없이 원
            start, end, pnote = _period(row, found)
            seq[code] = seq.get(code, 0) + 1
            notes = [n for n in (pnote, str(get("note") or "").strip()) if n]
            if "amount" in found and mult != 1:
                notes.append(f"금액 단위 {found['amount'][1]} → 원으로 바꿈")
            if "amount" in found and not known and amount is not None and amount < 100000:
                notes.append("금액 단위가 머리줄에 없음 — 원으로 봄, 확인 필요")
            out.append({
                "perf_id": f"{code}{seq[code]:02d}", "client": str(client or "").strip(), "client_type": ctype,
                "project_name": str(name).strip(), "project_type": "", "scope_tags": "",
                "start_ym": start, "end_ym": end, "amount_krw": int(amount * mult) if amount is not None else None,
                "vat_included": "", "headcount": to_num(get("headcount")), "hours": to_num(get("hours")), "outcome": "",
                "cert_asset_id": "", "value_source": "엑셀", "conflict_flag": "N", "conflict_note": "",
                "note": "; ".join(notes), "source": f"{source} · {title}",
            })
    return out


def _same_client(a: str, b: str) -> bool:
    return bool(a) and squash(a) == squash(b)


def apply_certs(perfs: list[dict], certs: list[dict], settings: dict) -> list[str]:
    """실적증명서 값 우선(B-7). 다르면 conflict_flag = Y와 무엇이 다른지. 짝을 못 찾은 증명서 ID를 돌려준다."""
    unmatched = []
    for raw in certs:
        c = _clean_cert(raw)
        cands = [p for p in perfs if _same_client(p.get("client"), c.get("client"))]
        if len(cands) > 1 and c.get("amount_krw"):
            cands.sort(key=lambda p: abs((p.get("amount_krw") or 0) - c["amount_krw"]))
        if not cands:
            unmatched.append(str(c.get("asset_id")))
            continue
        p, diffs = cands[0], []
        for f, label in (("start_ym", "시작"), ("end_ym", "종료"), ("amount_krw", "금액"), ("headcount", "인원")):
            cv = c.get(f)
            if cv in (None, ""):
                continue
            if p.get(f) not in (None, "") and p[f] != cv:
                diffs.append(f"{label} 엑셀 {p[f]} · 증명서 {cv}")
            p[f] = cv
        for f in ("vat_included", "hours"):
            if c.get(f) not in (None, ""):
                p[f] = c[f]
        p.update(cert_asset_id=c.get("asset_id", ""), value_source="증명서")
        if diffs:
            p.update(conflict_flag="Y", conflict_note="; ".join(diffs) + " → 증명서 값을 씀. 담당자 확인")
    return unmatched


def _clean_cert(raw) -> dict:
    """Claude가 증명서에서 옮긴 값의 모양을 맞춘다. 금액 · 인원 · 시간은 숫자로, 기간은 YYYY-MM으로. 못 읽으면 모르는 것으로."""
    if not isinstance(raw, dict):
        return {}
    c = {"asset_id": str(raw.get("asset_id") or ""), "client": raw.get("client") if isinstance(raw.get("client"), str) else ""}
    for f in ("amount_krw", "headcount", "hours"):
        n = to_num(raw.get(f)) if not isinstance(raw.get(f), (list, dict)) else None
        c[f] = int(n) if n is not None and n == int(n) else n
    for f in ("start_ym", "end_ym"):
        c[f] = ym(raw.get(f)) if isinstance(raw.get(f), (str, int)) else ""
    if raw.get("vat_included") in ("Y", "N"):
        c["vat_included"] = raw["vat_included"]
    return c


def _close(a, b, gap) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= gap * max(abs(a), abs(b))


def mark_duplicates_and_outliers(perfs: list[dict], settings: dict):
    """같은 발주처 · 같은 종료월 · 금액 차이 10% 이내면 같은 실적 후보. 너무 작은 금액은 이상치."""
    cfg = settings["perf"]
    for i, a in enumerate(perfs):
        for b in perfs[i + 1:]:
            if _same_client(a["client"], b["client"]) and a["end_ym"] == b["end_ym"] and _close(a["amount_krw"], b["amount_krw"], cfg["dup_amount_gap"]):
                keep, drop = (a, b) if a["value_source"] == "증명서" or b["value_source"] != "증명서" else (b, a)
                drop["note"] = "; ".join(x for x in (drop["note"], f"{keep['perf_id']}와 같은 실적 후보(1건으로 셈)") if x)
                drop["conflict_flag"] = "Y"
        if a["amount_krw"] is not None and a["amount_krw"] < cfg["outlier_below_krw"]:
            a["note"] = "; ".join(x for x in (a["note"], f"금액 {a['amount_krw']:,}원이 너무 작음(단위 실수?) — 담당자 확인") if x)
            a["conflict_flag"] = "Y"


def apply_fill(perfs: list[dict], fill: dict):
    """Claude가 정한 판단 칸(사업 유형 · 스코프 태그 · 고객 유형)을 perf_id로 넣는다."""
    for p in perfs:
        for f, v in (fill.get(p["perf_id"]) or {}).items():
            if f in ("project_type", "scope_tags", "client_type", "outcome"):
                p[f] = ", ".join(v) if isinstance(v, list) else v


def to_skill_a(perfs: list[dict]) -> list[dict]:
    """공고 추천(Skill A)이 읽는 perfs.json 모양."""
    keep = ("perf_id", "client", "client_type", "project_name", "project_type", "start_ym", "end_ym", "amount_krw",
            "note", "cert_asset_id", "value_source", "conflict_note")
    return [{k: p.get(k) for k in keep} for p in perfs]

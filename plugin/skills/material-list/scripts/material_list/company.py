"""회사 현황(기준 B-4 시트 3): key · value · status(확인/미확인/만료) · source_asset_id · checked_at · checked_by."""
from __future__ import annotations

from datetime import date

from . import precedence
from .common import UNKNOWN, parse_date, squash

FIELDS = ["key", "label", "value", "status", "source_asset_id", "checked_at", "checked_by", "note"]


def build(settings: dict, assets: list[dict], facts: dict, existing: list[dict], today: date) -> list[dict]:
    """사람이 시트에 적은 값 → Claude가 문서에서 옮긴 값(facts) → 미확인 순. 인증류는 자료 목록의 유효기간으로 정함."""
    old = {r.get("key"): r for r in existing if r.get("key")}
    out = []
    for spec in settings["company"]["keys"]:
        key = spec["key"]
        row = {"key": key, "label": spec["label"], "value": UNKNOWN, "status": UNKNOWN, "source_asset_id": "",
               "checked_at": "", "checked_by": "", "note": ""}
        fact = facts.get(key) if isinstance(facts, dict) else None
        if isinstance(fact, list):          # 자료마다 값이 다를 수 있으면 [{value, source_asset_id}, …] → B-7 순서로 고름
            pick = precedence.choose(fact, assets)
            row.update(value=pick["value"] or UNKNOWN, source_asset_id=pick["source_asset_id"], note=pick["note"],
                       status="미확인" if pick["conflict"] or not pick["value"] else "확인")
        elif isinstance(fact, dict):
            row.update({k: v for k, v in fact.items() if k in FIELDS and v not in (None, "")})
        prev = old.get(key, {})
        if prev.get("value") not in (None, "", UNKNOWN):
            row.update({k: prev.get(k, "") for k in FIELDS if k not in ("key", "label")})
        if spec.get("cert"):
            _from_cert(row, spec["cert"], assets, today)
        out.append(row)
    known = {s["key"] for s in settings["company"]["keys"]}
    out += [r for k, r in old.items() if k not in known]     # 사람이 더한 줄은 그대로
    for key, fact in (facts.items() if isinstance(facts, dict) else []):
        if key in known or key in old or not isinstance(key, str):
            continue                                       # 설정에 없는 회사 값도 버리지 않고 줄로 남김
        row = {"key": key, "label": key, "value": UNKNOWN, "status": UNKNOWN, "source_asset_id": "", "checked_at": "", "checked_by": "", "note": ""}
        if isinstance(fact, list):
            pick = precedence.choose(fact, assets)
            row.update(value=pick["value"] or UNKNOWN, source_asset_id=pick["source_asset_id"], note=pick["note"],
                       status="미확인" if pick["conflict"] or not pick["value"] else "확인")
        elif isinstance(fact, dict):
            row.update({k: v for k, v in fact.items() if k in FIELDS and v not in (None, "")})
        out.append(row)
    return out


def _from_cert(row: dict, word: str, assets: list[dict], today: date):
    hits = [a for a in assets if squash(word) in squash(a.get("asset_name")) and a.get("doc_type") == "D1"
            and a.get("is_latest") != "N"]
    if not hits:
        return
    a = max(hits, key=lambda x: x.get("valid_until") or x.get("ref_date") or "")
    until, since = parse_date(a.get("valid_until")), parse_date(a.get("ref_date"))
    row["source_asset_id"] = a.get("asset_id", "")
    if until and until < today:
        row.update(value=f"만료({until.isoformat()})", status="만료", note="갱신했으면 새 인증서를 올리고 유효기간을 고칠 것")
    elif until:
        row.update(value=f"유효(~{until.isoformat()})", status="확인")
    elif since:
        row.update(value=f"보유({since.isoformat()})", status="확인")
    else:
        row.update(value="보유(날짜 미확인)", status=UNKNOWN)
    row["checked_at"] = today.isoformat()
    row["checked_by"] = "자료 목록"


def to_skill_a(rows: list[dict]) -> dict:
    """공고 추천이 읽는 company.json: {key: {value, status}}."""
    out = {}
    for r in rows:
        value = r.get("value")
        if r.get("key") == "biz_codes" and value not in (None, "", UNKNOWN):
            value = [v.strip() for v in str(value).split(",") if v.strip()]
        out[r["key"]] = {"value": value, "status": r.get("status") or UNKNOWN}
    return out

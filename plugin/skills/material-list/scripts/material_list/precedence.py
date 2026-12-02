"""값이 자료마다 다를 때 고르는 순서(기준 B-7): 발급기관 원본(D1) → 담당 부서 정리본(D2) → 회사소개서 → 지난 제안서."""
from __future__ import annotations

from .common import squash

RANK_SUB = {"회사소개": 3, "제안서": 4, "작성참고": 4}
RANK_DOC = {"D1": 1, "D2": 2}


def rank(asset: dict | None) -> int:
    if not asset:
        return 9
    if asset.get("sub_type") in RANK_SUB:
        return RANK_SUB[asset["sub_type"]]
    return RANK_DOC.get(asset.get("doc_type"), 5)


def choose(candidates: list[dict], assets: list[dict]) -> dict:
    """candidates: [{value, source_asset_id}]. → {value, source_asset_id, conflict, note}.
    순위가 같은데 값이 다르면 고르지 않고 담당자 확인으로 남긴다."""
    by_id = {a.get("asset_id"): a for a in assets}
    cands = [c for c in candidates if isinstance(c, dict) and c.get("value") not in (None, "")]
    if not cands:
        return {"value": "", "source_asset_id": "", "conflict": False, "note": ""}
    cands.sort(key=lambda c: rank(by_id.get(c.get("source_asset_id"))))
    best = cands[0]
    values = {squash(c["value"]) for c in cands}
    if len(values) == 1:
        return {"value": best["value"], "source_asset_id": best.get("source_asset_id", ""), "conflict": False, "note": ""}
    top = [c for c in cands if rank(by_id.get(c.get("source_asset_id"))) == rank(by_id.get(best.get("source_asset_id")))]
    others = " · ".join(f"{c.get('source_asset_id') or '출처 없음'} {c['value']}" for c in cands)
    if len({squash(c["value"]) for c in top}) > 1:
        return {"value": "", "source_asset_id": "", "conflict": True, "note": f"같은 순위 자료끼리 값이 다름({others}) — 담당자 확인"}
    return {"value": best["value"], "source_asset_id": best.get("source_asset_id", ""), "conflict": True,
            "note": f"자료마다 값이 다름({others}) → {best.get('source_asset_id')} 값을 씀(기준 B-7). 담당자 확인"}

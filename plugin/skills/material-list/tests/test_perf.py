"""실적 Master: 시트마다 모양이 달라도 같은 표로."""
from conftest import run


def test_단위_기간_머리줄(work):
    _, data, s = run(work)
    p = {x["client"] + "|" + x["source"].split(" · ")[-1]: x for x in data["perfs"]}
    uni = p["가상대학교|대학"]
    assert (uni["amount_krw"], uni["start_ym"], uni["end_ym"]) == (14_500_000, "2025-01", "2025-12")
    assert "천원" in uni["note"] and "연도만" in uni["note"]
    assert p["가상기관 E|공공"]["start_ym"] == "2022-05"                    # 머리줄이 3행이어도 찾음
    assert "메모" in s["머리줄을 못 찾은 시트"]
    assert not any("교육용 가상 자료" in x["client"] for x in data["perfs"])   # 꼬리말은 실적이 아님


def test_중복과_이상치(work):
    _, data, s = run(work)
    pub_f = next(x for x in data["perfs"] if x["client"] == "가상협회 F" and x["source"].endswith("공공"))
    assert pub_f["conflict_flag"] == "Y" and "같은 실적 후보" in pub_f["note"]
    tiny = next(x for x in data["perfs"] if x["client"] == "가상기관 E")
    assert tiny["conflict_flag"] == "Y" and "너무 작음" in tiny["note"]
    assert set(s["실적 불일치 · 이상치"]) >= {tiny["perf_id"], pub_f["perf_id"]}


def test_사업_유형은_Claude가_채움(work):
    from conftest import write
    _, data, s = run(work)
    assert s["사업 유형 채울 실적"]
    first = data["perfs"][0]["perf_id"]
    write(work / "fill.json", {first: {"project_type": "교육 용역", "scope_tags": ["역량진단(사전·사후)"]}})
    _, again, s2 = run(work, "out2", extra=["--perf-fill", str(work / "fill.json")])
    row = next(x for x in again["perfs"] if x["perf_id"] == first)
    assert row["project_type"] == "교육 용역" and row["scope_tags"] == "역량진단(사전·사후)"
    assert first not in s2["사업 유형 채울 실적"]

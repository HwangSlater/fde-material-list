"""자료 목록 행 만들기(기준 B-4 · B-5 · B-7).

파일 위치 · 이름 · 수정일로 행 초안을 만든다. 본문은 읽지 않는다. 문서 안 날짜 같은 값은 Claude가 T3 · T4 문서에서
읽어 facts로 넘기고(T1은 넘기지 않음), 담당자가 시트에 적은 값은 다시 돌려도 덮어쓰지 않는다.
"""
from __future__ import annotations

import json
import re
from datetime import date

from .common import iso, parse_date, row_key, squash, stem

FIELDS = ["asset_id", "asset_name", "file_name", "sub_type", "doc_type", "grade", "owner_dept", "owner_name",
          "owner_chat_email", "ref_date", "valid_until", "is_latest", "supersedes", "update_cycle", "supply_route",
          "lead_time_days", "location", "list_visible", "llm_input", "reg_method", "updated_at", "note", "row_key", "auto_values"]
# 사람이 고치는 칸. 프로그램이 지난번에 쓴 값(auto_values에 적어 둠)과 다르면 사람이 고친 것으로 보고 다시 만들어도 그대로 둔다
HUMAN = {"asset_name", "sub_type", "doc_type", "grade", "owner_dept", "owner_name", "owner_chat_email", "ref_date",
         "valid_until", "is_latest", "supersedes", "update_cycle", "supply_route", "lead_time_days", "location"}
AUTO_MARK = " [확인] "          # 메모에서 프로그램이 붙이는 부분의 시작. 그 앞은 사람이 쓴 메모
HANGUL_NAME = re.compile(r"^[가-힣]{2,4}$")
PERSONAL = {"이력서", "재직증명서"}    # 일반명 뒤에 사람 이름을 붙이는 세부 유형(B-5)
NOT_NAME = {"이력서", "최종", "수정", "수정본", "강사", "프로필", "강사프로필", "투입후보", "후보", "경력", "자기소개", "사본"}


def _clean_fact(fact) -> dict:
    """Claude가 넘긴 값의 모양을 맞춘다. 모양이 틀린 값은 버린다(모르는 것으로)."""
    if not isinstance(fact, dict):
        return {}
    out = {k: fact[k] for k in ("ref_date", "valid_until") if fact.get(k) not in (None, "")}
    for k in ("asset_name", "note"):
        if isinstance(fact.get(k), str) and fact[k].strip():
            out[k] = fact[k].strip()
    if fact.get("is_latest") in ("Y", "N"):
        out["is_latest"] = fact["is_latest"]
    if fact.get("grade") in ("T1", "T2", "T3", "T4"):
        out["grade"] = fact["grade"]
    return out


IMAGE_EXT = (".jpg", ".jpeg", ".png", ".gif", ".heic", ".bmp", ".webp")


def classify(name: str, folder: str, settings: dict):
    """(규칙, 맞은 말, 폴더로 찾았는지). 파일 이름으로 먼저 찾고, 없을 때만 폴더 이름으로."""
    passes = ((False, squash(name)),) if name.lower().endswith(IMAGE_EXT) else ((False, squash(name)), (True, squash(folder)))
    for by_folder, hay in passes:   # 사진은 폴더 이름으로 문서 종류를 붙이지 않음(12/2 가상 회사 시험: 홍보 폴더 행사 사진)
        hits = [(len(squash(word)), -i, rule, word) for i, rule in enumerate(settings["classify"]["rules"])
                for word in rule["match"] if squash(word) and squash(word) in hay]
        if hits:   # 「교육과정개발_제안요청서」처럼 말이 여럿이면 가장 구체적인(긴) 말. 같으면 위에 있는 규칙
            _, _, rule, word = max(hits, key=lambda h: (h[0], h[1]))
            return rule, word, by_folder
    return None, "", False


GRADES = ("T1", "T2", "T3", "T4")                       # 앞일수록 엄격
FOLDER_GRADE = re.compile(r"(?:^|/)(T[1-4])[_\s-]")


def folder_grade(folder: str) -> str:
    """폴더 이름의 등급(02_자료/T1_증빙 → T1). 가장 엄격한 것."""
    found = FOLDER_GRADE.findall("/" + folder)
    return min(found, key=GRADES.index) if found else ""


def stricter(a: str, b: str) -> str:
    cand = [g for g in (a, b) if g in GRADES]
    return min(cand, key=GRADES.index) if cand else ""


def excluded(name: str, settings: dict) -> bool:
    ex = settings["exclude"]
    return (any(w in name for w in ex["name_contains"]) or any(name.startswith(p) for p in ex.get("prefixes", []))
            or name in ex.get("names", []))


def pick_owner(owners: list[dict], sub_type: str, dept: str, settings: dict) -> dict:
    """담당 자료(asset_scope)에 세부 유형이 있는 사람 → 부서 이름이 같은 사람 → 부서 별칭이 맞는 사람."""
    fam = settings.get("owners", {}).get("scope_family", {})
    for kind in ([sub_type] + fam.get(sub_type, [])) if sub_type else []:
        hit = [o for o in owners if kind in str(o.get("asset_scope") or "")]
        if hit:
            return hit[0]
    same = [o for o in owners if o.get("owner_dept") == dept]
    if same:
        return same[0]
    for alias in settings.get("owners", {}).get("dept_aliases", {}).get(dept, []):
        hit = [o for o in owners if squash(alias) in squash(o.get("owner_dept"))]
        if hit:
            return hit[0]
    return {}


def person_name(name: str) -> str:
    for token in re.split(r"[_\s()\[\].\-]+", stem(name)):
        if HANGUL_NAME.match(token) and token not in NOT_NAME:
            return token
    return ""


def base_name(name: str, settings: dict, sub_type: str = "") -> str:
    """중복 판정용 이름: 괄호 안 · 판 표시(최종 · 수정 · v2 …)를 지운 이름. 고쳐 쓰는 문서는 연도 · 날짜도 판 표시로 본다."""
    dup = settings["duplicate"]
    pats = list(dup["version_patterns"])
    if sub_type in dup.get("date_as_version", []):
        pats += dup.get("date_patterns", [])
    words = sorted(dup["version_words"], key=len, reverse=True)

    def strip(text: str) -> str:
        for pat in pats:
            text = re.sub(pat, "", text)
        for w in words:
            text = text.replace(w, "")
        return re.sub(r"[_\-\s.~·,]+", "", text)

    # 괄호는 판 표시일 때만 지운다(「(1)」 「(최종)」 「(2025)」). 「실적증명서(충남일자리경제진흥원)」처럼
    # 발주처 · 사람 이름이 든 괄호는 남긴다 — 다 지우면 다른 기관의 증명서가 한 문서의 판으로 묶임(12/2 가상 회사 시험)
    s = re.sub(r"\(\d{1,2}\)", "", stem(name))           # 「(1)」 「(2)」는 늘 복사본 번호
    keep = sub_type in dup.get("paren_is_identity", [])
    s = re.sub(r"\(([^)]*)\)|\[([^\]]*)\]",
               lambda m: f"_{m.group(1) or m.group(2)}_" if keep and strip(m.group(1) or m.group(2) or "") else "", s)
    return squash(strip(s))


def general_name(rule, word: str, name: str, grade: str, qualifiers=()) -> str:
    """T1은 일반명, T2는 일반명(이름), T3 · T4는 파일 이름을 읽기 쉽게.
    T1 일반명에는 파일명 대신 구분 말(국세 · 지방세 · 4대보험 …, 설정 name_qualifiers)만 붙인다 — 같은 종류 서류가
    여럿이면 이름이 똑같아 구분되지 않던 것(12/3 Desktop E2E: 완납증명 5건이 모두 「완납증명(완납증명서)」)."""
    sub = rule["sub_type"]
    if grade == "T1" or (grade == "T2" and sub not in PERSONAL):
        tag = next((q for q in qualifiers if q in name), "")
        if not tag and word and word not in sub and word != sub + "서":   # 「완납증명서」는 「완납증명」과 같은 말
            tag = word
        return f"{sub}({tag})" if tag else sub
    if grade == "T2":
        who = person_name(name)
        return f"{rule['sub_type']}({who})" if who else f"{rule['sub_type']}(이름 확인)"
    return re.sub(r"[_]+", " ", stem(name)).strip()


def lead_days(sub_type: str, route: str, settings: dict):
    table = settings["lead_time_days"]
    if sub_type in table.get("by_sub_type", {}):
        return table["by_sub_type"][sub_type]
    return table.get(route)


def draft_rows(files: list[dict], facts: dict, owners: list[dict], settings: dict, today: date):
    """(행 목록, Claude가 채울 파일, 뺀 파일)."""
    rows, todo, skipped = [], [], []
    for f in files:
        path = str(f.get("path") or f.get("name") or "").strip().replace("\\", "/")
        if not path:
            continue
        name = path.rsplit("/", 1)[-1]
        folder = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
        if excluded(name, settings):
            skipped.append(path)
            continue
        fact = facts.get(path) if isinstance(facts, dict) else None
        fact = _clean_fact(fact)
        rule, word, by_folder = classify(name, folder, settings)
        auto = ["파일 이름이 아니라 폴더 이름으로 분류함 — 세부 유형이 맞는지 확인"] if by_folder else []
        if rule is None:
            todo.append(path)
            # 분류 못 한 파일은 사람이 등급을 정할 때까지 숨긴다(파일명 · 링크를 내보내지 않고 LLM 입력 불가)
            rule, word = {"prefix": "ETC", "sub_type": "", "doc_type": "", "grade": "", "owner_dept": "",
                          "route": "보유", "cycle": "수시"}, ""
            auto.append("분류하지 못함 — 세부 유형 · 등급을 정해 주세요. 그때까지 파일명 · 링크를 숨김")
        grade = fact.get("grade") or stricter(rule["grade"], folder_grade(folder))
        if grade and grade != rule["grade"] and grade == folder_grade(folder):
            auto.append(f"폴더({grade}) 등급이 문서 종류 등급보다 엄격해 폴더 등급을 씀")
        hidden = {"list_visible": "N", "llm_input": "불가", "location": "folder"}
        # 분류 못 한 파일은 T3_ · T4_ 폴더에 있어도 사람이 등급을 정할 때까지 숨긴다(폴더 등급은 참고로만 남김)
        policy = hidden if rule["prefix"] == "ETC" and not fact.get("grade") else (settings["grade_policy"].get(grade) or hidden)
        owner = pick_owner(owners, rule["sub_type"], rule["owner_dept"], settings)
        link = f.get("link") if isinstance(f.get("link"), str) else ""
        rows.append({
            "asset_id": "", "_prefix": rule["prefix"], "_base": base_name(name, settings, rule["sub_type"]),
            "_modified": iso(f.get("modified")), "_sort": (iso(fact.get("ref_date")) or iso(f.get("modified")) or "0000", name),
            "_name": name,
            "asset_name": fact.get("asset_name") or general_name(rule, word, name, grade, settings.get("name_qualifiers", ())),
            "file_name": name if policy["list_visible"] == "Y" else "",
            "sub_type": rule["sub_type"], "doc_type": rule["doc_type"], "grade": grade,
            "owner_dept": rule["owner_dept"], "owner_name": owner.get("owner_name", ""),
            "owner_chat_email": owner.get("chat_email", ""),
            "ref_date": iso(fact.get("ref_date")), "valid_until": iso(fact.get("valid_until")),
            "is_latest": fact.get("is_latest", ""), "supersedes": "", "update_cycle": rule["cycle"],
            "supply_route": rule["route"],
            "lead_time_days": rule["lead"] if "lead" in rule else lead_days(rule["sub_type"], rule["route"], settings),
            "location": (link or path) if policy["location"] == "link" else folder,
            "list_visible": policy["list_visible"], "llm_input": policy["llm_input"],
            "reg_method": "Agent", "updated_at": today.isoformat(), "note": fact.get("note", ""), "row_key": row_key(path),
            "_auto": auto, "_new": True,
        })
    return rows, todo, skipped


def mark_duplicates(rows: list[dict], settings: dict):
    """같은 세부 유형에서 ① 파일명이 같거나 ② 담당자 · 기준일이 같거나 ③ 판 표시만 다른 이름 → 한 묶음.
    공고원문처럼 여러 문서가 한 번에 오는 세부 유형(set_sub_types)은 ②로 묶지 않는다."""
    sets = set(settings["duplicate"].get("set_sub_types", []))
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("_base"):
            groups.setdefault((r["sub_type"], r["_base"]), []).append(r)
    by_date: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("ref_date") and r.get("owner_name") and r.get("_base") is not None and r["sub_type"] not in sets:
            by_date.setdefault((r["sub_type"], r["owner_name"], r["ref_date"]), []).append(r)
    out = [g for g in groups.values() if len(g) > 1]
    seen = {id(r) for g in out for r in g}
    out += [g for g in by_date.values() if len(g) > 1 and not all(id(r) in seen for r in g)]
    return out


def decide_latest(group: list[dict]):
    """최신 판정(기준 B-7): 사람이 정한 값 → 문서 기준일(담당자 전달일 포함) → 파일 수정일. 판정할 수 없으면 비우고 묻는다.

    기준일이 없는 판은 수정일이 가장 늦은 기준일보다 앞이면 이전 판으로 보고, 더 늦으면 최신일 수 있어 후보로 남긴다.
    """
    for r in group:                                     # 프로그램이 정한 값은 매번 다시 정함. 사람이 정한 값만 남김
        for f in ("is_latest", "supersedes"):
            if f not in r.get("_human", ()):
                r[f] = ""
    ids = ", ".join(r["asset_id"] for r in group)
    marked = [r for r in group if r.get("is_latest") == "Y" and "is_latest" in r.get("_human", ())]
    copies = _copies(group) if not marked else {}
    latest, unsure = (marked[0], []) if len(marked) == 1 else _pick([r for r in group if id(r) not in copies])
    if latest is None:
        for r in group:
            _set(r, "is_latest", "")
            r["_auto"].append(f"중복 후보({ids}). 최신본을 정할 수 없어 담당자 확인 필요")
        return
    if unsure:
        cands = ", ".join(r["asset_id"] for r in [latest] + unsure)
        for r in [latest] + unsure:
            _set(r, "is_latest", "")
            r["_auto"].append(f"최신본 후보({cands}). 기준일 없는 판이 더 늦게 고쳐져 비교하지 못함 — 담당자 확인")
    else:
        _set(latest, "is_latest", "Y")
    older = [r for r in group if r is not latest and r not in unsure]
    for r in older:
        _set(r, "is_latest", "N")
        if id(r) in copies:
            r["_auto"].append(f"「{copies[id(r)]}」의 사본(복사본 · (1) 이름)이라 이전 판으로 둠. 사본에서 고친 내용이 있으면 담당자가 최신본을 바꿔 주세요")
            continue
        r["_auto"].append(f"이전 판. {'최신본 후보는' if unsure else '최신본은'} {latest['asset_id']}"
                          + ("(기준일이 없어 수정일로 봄)" if not r.get("ref_date") else ""))
    chain = sorted(older, key=lambda r: (_when(r), r["asset_id"])) + ([] if unsure else [latest])   # 같은 날이면 번호 순(입력 순서와 무관하게)
    for prev, cur in zip(chain, chain[1:]):
        if not cur.get("supersedes"):
            _set(cur, "supersedes", prev["asset_id"])


def _set(r: dict, field: str, value):
    """사람이 정한 칸은 건드리지 않는다."""
    if field not in r.get("_human", ()):
        r[field] = value


def _when(r) -> str:
    return r.get("ref_date") or r.get("_modified") or ""


COPY_MARKS = (r"\s*\(\d{1,2}\)(?=\.[^.]+$|$)", r"\s*-\s*복사본(?=\.[^.]+$|$)", r"^사본\s*-\s*", r"^Copy of\s+", r"\s*-\s*Copy(?=\.[^.]+$|$)")


def _copies(group) -> dict:
    """{id(사본 행): 원본 파일명}. 같은 묶음에 「복사본 · (1) · 사본 - 」를 뗀 이름의 원본이 있을 때만 사본으로 본다.
    사본은 내려받기 · 복사로 수정일만 늦어진 경우가 많아, 수정일로 고르면 사본이 최신본이 됨(12/2 가상 회사 E2E)."""
    names = {r.get("_name"): r for r in group if r.get("_name")}
    out = {}
    for r in group:
        n = r.get("_name") or ""
        clean = n
        for pat in COPY_MARKS:
            clean = re.sub(pat, "", clean)
        if clean != n and clean in names and names[clean] is not r:
            out[id(r)] = clean
    return out if len(out) < len(group) else {}


def _pick(group):
    """(최신본, 최신일 수도 있는 판들). 정할 수 없으면 (None, [])."""
    dated = [r for r in group if r.get("ref_date")]
    if dated:
        newest = max(r["ref_date"] for r in dated)
        tops = [r for r in dated if r["ref_date"] == newest]
        if len(tops) != 1:
            return None, []
        unsure = [r for r in group if not r.get("ref_date") and (not r.get("_modified") or r["_modified"] > newest)]
        return tops[0], unsure
    mods = [r.get("_modified") or "" for r in group]
    if all(mods) and mods.count(max(mods)) == 1:
        return max(group, key=lambda r: r["_modified"]), []
    return None, []


def assign_ids(rows: list[dict], existing: list[dict]):
    """다시 돌려도 같은 파일은 같은 ID. 새 파일은 접두마다 다음 번호(오래된 판이 앞 번호)."""
    known = {r.get("row_key"): r.get("asset_id") for r in existing if r.get("row_key")}
    used = {str(r.get("asset_id")) for r in existing if r.get("asset_id")}
    for r in rows:
        if r["row_key"] in known:
            r["asset_id"] = known[r["row_key"]]
    for r in sorted((r for r in rows if not r["asset_id"]), key=lambda r: (r["_prefix"], r["_sort"])):
        n = 1
        while f"{r['_prefix']}-{n:03d}" in used:
            n += 1
        r["asset_id"] = f"{r['_prefix']}-{n:03d}"
        used.add(r["asset_id"])


def merge(new_rows: list[dict], existing: list[dict], today: date) -> list[dict]:
    """시트에 있던 행과 합친다. 사람이 쓴 칸은 지키고, 사라진 파일 행은 지우지 않고 알린다."""
    by_key = {r["row_key"]: r for r in new_rows}
    out = []
    for old in existing:
        key = old.get("row_key")
        if key and key in by_key:
            new = by_key.pop(key)
            new["_new"] = False
            new["_human"] = set()
            wrote = _load(old.get("auto_values"))
            legacy = "auto_values" not in old          # 예전 모양 시트: 누가 쓴 값인지 몰라 모두 지킴
            for f in HUMAN:
                v = old.get(f)
                if v in (None, ""):
                    continue
                if not legacy and f in wrote and str(wrote[f]) == str(v):
                    continue                           # 프로그램이 지난번에 쓴 값 그대로 → 이번에 다시 정함
                new[f] = v
                new["_human"].add(f)
            new["note"] = _human_note(old.get("note")) or new["note"]
            new["reg_method"] = old.get("reg_method") or new["reg_method"]
            out.append(new)
        elif key:   # 프로그램이 만든 행인데 파일이 없어짐
            old = dict(old)
            old["_auto"] = ["파일을 찾지 못함(지웠거나 옮겼는지 확인)"]
            out.append(old)
        else:       # 프로그램 기본 행(파일 없는 서류) 또는 사람이 직접 적은 행
            wrote = _load(old.get("auto_values"))
            out.append({**old, "_auto": [], "_human": {f for f in HUMAN if old.get(f) not in (None, "")
                                                       and not (f in wrote and str(wrote[f]) == str(old.get(f)))}})
    out += [r for r in new_rows if r["row_key"] in by_key]
    return out


def _load(text) -> dict:
    try:
        v = json.loads(text) if text else {}
    except (TypeError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _human_note(note) -> str:
    """메모에서 사람이 쓴 앞부분. 「[확인]」으로 시작하면(사람 메모 없음) 빈 글."""
    return re.split(r"\s*\[확인\]", str(note or ""), maxsplit=1)[0].strip()


def finish(rows: list[dict], today: date):
    """자동 확인 문구를 메모 뒤에 붙이고, 유효기간이 지난 자료를 알린다."""
    for r in rows:
        auto = list(r.get("_auto", []))
        until = parse_date(r.get("valid_until"))
        if until and until < today:
            auto.append(f"유효기간 지남({until.isoformat()})")
        human = _human_note(r.get("note"))
        r["note"] = human + (AUTO_MARK + " · ".join(auto) if auto else "")
        r["note"] = r["note"].strip()
        human_fields = r.get("_human", set())
        r["auto_values"] = json.dumps({f: r[f] for f in sorted(HUMAN) if f not in human_fields and r.get(f) not in (None, "")},
                                      ensure_ascii=False)
    rows.sort(key=lambda r: (str(r.get("asset_id", "")).split("-")[0], str(r.get("asset_id", ""))))
    return [{f: r.get(f, "") for f in FIELDS} for r in rows]

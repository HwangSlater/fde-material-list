"""자료정리문서 쓰기 · 읽기. 1행은 프로그램이 읽는 필드 이름(필요 자료 요청 · 공고 추천이 이 이름으로 읽음)."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from . import assets, company, perf

HEAD = PatternFill("solid", fgColor="27364B")
HEAD_FONT = Font(bold=True, color="FFFFFF")
HUMAN_FILL = PatternFill("solid", fgColor="FFF6D6")      # 담당자가 확인 · 기입하는 칸
WARN = Font(color="B42318")
WRAP = Alignment(wrap_text=True, vertical="top")
LABELS = {  # 칸 설명 탭: 필드 → (한국어, 넣는 값)
    "asset_id": ("자료 ID", "접두-3자리. CERT 인증 · 확인서 / PERF 실적증명 / HR 인력 / CUR 커리큘럼 / PROP 제안서 / CO 회사 일반 / RES 결과 / RFP 공고"),
    "asset_name": ("자료명", "T1은 일반명, T2는 일반명(이름)"), "file_name": ("파일명", "T1 · T2는 비움"),
    "sub_type": ("세부 유형", ""), "doc_type": ("유형", "D1 증빙 원본 / D2 값 · 마스킹 메타 / D3 지식 소재 / D4 건별 입력"),
    "grade": ("등급", "T1 제한 / T2 개인정보 / T3 사내 / T4 공개"), "owner_dept": ("담당 부서", ""), "owner_name": ("담당자", ""),
    "owner_chat_email": ("연락처(구글챗)", "@멘션 대상"), "ref_date": ("기준일", "문서 안의 발급일 · 작성일, 없으면 담당자 전달일"),
    "valid_until": ("유효기간", "인증서 · 확인서"), "is_latest": ("최신본", "Y / N. 파일명의 「최종」으로 정하지 않음"),
    "supersedes": ("대체한 판", "이전 판의 자료 ID"), "update_cycle": ("갱신 주기", "수시 / 주 1회 / 월 1회 / 입사 시 / 건별 / 연 1회"),
    "supply_route": ("수급 경로", "보유 / 내부 발급 / 외부 발급 / 신규 작성"), "lead_time_days": ("소요일", "확보에 걸리는 날"),
    "location": ("위치", "T3 · T4는 링크, T1 · T2는 폴더명만"), "list_visible": ("파일명 노출", "Y / N"),
    "llm_input": ("LLM 입력", "허용 / 값만 / 불가"), "reg_method": ("등록 방식", "Agent / 직접 기입"),
    "updated_at": ("갱신일", ""), "note": ("메모", "[확인] 뒤는 프로그램이 붙인 확인 사항(다시 돌리면 새로 씀)"),
    "row_key": ("행 열쇠", "프로그램이 같은 파일을 찾는 값. 고치지 않음(숨긴 칸)"),
    "auto_values": ("프로그램이 쓴 값", "다시 만들 때 사람이 고친 칸을 가려내는 기록. 고치지 않음(숨긴 칸)"),
}
CHOICES = {"grade": "T1,T2,T3,T4", "doc_type": "D1,D2,D3,D4", "is_latest": "Y,N", "list_visible": "Y,N",
           "supply_route": "보유,내부 발급,외부 발급,신규 작성", "llm_input": "허용,값만,불가", "reg_method": "Agent,직접 기입",
           "update_cycle": "수시,주 1회,월 1회,입사 시,건별,연 1회"}
WIDTH_MAX = {"asset_name": 40, "file_name": 40, "location": 36, "note": 70, "conflict_note": 50, "asset_scope": 40}
WIDTH_CAP = 30          # 위에 없는 칸의 최대 너비(그보다 긴 값은 줄바꿈)


def _disp(v) -> int:
    """화면 폭: 한글 · 전각은 2칸, 나머지 1칸. 여러 줄이면 가장 긴 줄."""
    import unicodedata
    return max((sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in line)
                for line in str(v).splitlines() or [""]), default=0)


def _width(field: str, values) -> float:
    """값 길이로 너비를 정한다(머리글 영어 이름 길이로만 정해 한글 값이 잘리던 것, 12/3 Desktop E2E)."""
    longest = max([_disp(field)] + [_disp(v) for v in values if v not in (None, "")])
    return min(max(8, longest + 2), WIDTH_MAX.get(field, WIDTH_CAP))
OWNER_FIELDS = ["owner_dept", "owner_name", "role", "chat_email", "asset_scope", "backup_name", "backup_email"]


def _safe(v):
    """=, +, -, @로 시작하는 글은 수식으로 실행되지 않게 글자로."""
    if isinstance(v, (list, dict, tuple, set)):
        v = ", ".join(map(str, v)) if isinstance(v, (list, tuple, set)) else str(v)
    if isinstance(v, str) and v and v[0] in "=+-@":
        return "'" + v
    return "" if v is None else v


def _tab(wb, title, fields, rows, human=(), choices=None):
    ws = wb.create_sheet(title)
    ws.append(fields)
    for c in ws[1]:
        c.fill, c.font, c.alignment = HEAD, HEAD_FONT, Alignment(vertical="center")
    for r in rows:
        ws.append([_safe(r.get(f)) for f in fields])
    for i, f in enumerate(fields, 1):
        letter = ws.cell(1, i).column_letter
        ws.column_dimensions[letter].width = _width(f, [r.get(f) for r in rows[:500]])
        if f in ("row_key", "auto_values"):
            ws.column_dimensions[letter].hidden = True
        if choices and f in choices:
            dv = DataValidation(type="list", formula1=f'"{choices[f]}"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{letter}2:{letter}1000")
        for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            row[0].alignment = WRAP
            if f in human:
                row[0].fill = HUMAN_FILL
            v = row[0].value
            if (f == "note" and "[확인]" in str(v)) or (f == "conflict_note" and v) or (f == "conflict_flag" and v == "Y"):
                row[0].font = WARN
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def write(path: Path, tabs: dict, asset_rows, owners, company_rows, perf_rows, guide_lines: list[str]):
    wb = Workbook()
    g = wb.active
    g.title = tabs["guide"]
    for i, line in enumerate(guide_lines):
        g.append([line])
        g.cell(i + 1, 1).font = Font(bold=(i == 0 or line.endswith(":")), size=13 if i == 0 else 11)
    g.column_dimensions["A"].width = 130
    _tab(wb, tabs["assets"], assets.FIELDS, asset_rows, human=assets.HUMAN | {"note"}, choices=CHOICES)
    _tab(wb, tabs["owners"], OWNER_FIELDS, owners, human=set(OWNER_FIELDS))
    _tab(wb, tabs["company"], company.FIELDS, company_rows, human={"value", "status", "note"})
    ws = _tab(wb, tabs["perfs"], perf.FIELDS, perf_rows, human={"project_type", "scope_tags", "outcome", "note"})
    col = perf.FIELDS.index("amount_krw") + 1
    for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
        row[0].number_format = "#,##0"
    _tab(wb, tabs["fields"], ["field", "한국어", "넣는 값"],
         [{"field": f, "한국어": LABELS.get(f, ("", ""))[0], "넣는 값": LABELS.get(f, ("", ""))[1]} for f in assets.FIELDS])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def read(path: Path | None, tabs: dict) -> dict[str, list[dict]]:
    """이미 있는 자료정리문서. .xlsx 파일 또는 탭 이름으로 저장한 CSV가 든 폴더. 없으면 빈 탭."""
    empty = {k: [] for k in ("assets", "owners", "company", "perfs")}
    if not path or not Path(path).exists():
        return empty
    path = Path(path)
    out = dict(empty)
    if path.is_dir():
        for key in empty:
            f = path / f"{tabs[key]}.csv"
            if f.exists():
                raw = f.read_bytes()
                text = raw.decode("utf-8-sig") if _utf8(raw) else raw.decode("cp949", errors="replace")
                out[key] = [_clean(r) for r in csv.DictReader(io.StringIO(text))]
        return out
    wb = load_workbook(path, data_only=True)
    for key in empty:
        if tabs[key] in wb.sheetnames:
            rows = list(wb[tabs[key]].iter_rows(values_only=True))
            if rows:
                head = [str(h or "").strip() for h in rows[0]]
                out[key] = [_clean(dict(zip(head, r))) for r in rows[1:] if any(v not in (None, "") for v in r)]
    return out


def _utf8(raw: bytes) -> bool:
    try:
        raw.decode("utf-8-sig")
        return True
    except UnicodeDecodeError:
        return False


def _clean(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if not k:
            continue
        if isinstance(v, str):
            v = v[1:] if v.startswith("'") else v.strip()
        if hasattr(v, "isoformat"):
            v = v.isoformat()[:10]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        out[k] = "" if v is None else v
    return out

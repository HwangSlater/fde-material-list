"""자료정리문서 공통: 설정 읽기, 날짜 · 금액 · 이름 다루기."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UNKNOWN = "미확인"


def read_json(path: Path, default=None):
    """깨진 JSON은 어느 줄인지 알리고 멈춘다(오류 기록을 쏟지 않음)."""
    if not path.exists():
        if default is not None:
            return default
        raise SystemExit(f"파일이 없습니다: {path.name}")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path.name} 파일 {e.lineno}줄 {e.colno}칸이 깨졌습니다: {e.msg}") from None


def load_settings(path: Path | None = None) -> dict:
    base = read_json(ROOT / "config" / "settings.default.json")
    if path:
        over = read_json(path)
        for k, v in over.items():
            base[k] = {**base[k], **v} if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def row_key(path: str) -> str:
    """파일 위치로 만든 행 열쇠. 파일명을 숨기는 T1 · T2도 다시 돌릴 때 같은 행을 찾게 한다(이름은 드러나지 않음)."""
    return "k" + hashlib.sha1(path.strip().lower().encode("utf-8")).hexdigest()[:10]


def parse_date(value) -> date | None:
    """「2026-05-14」 「2026.5.14」 「2026년 5월 14일」 「2026-11」(1일로) 「20260514」. 못 읽으면 None."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    m = re.match(r"(\d{4})\D+(\d{1,2})(?:\D+(\d{1,2}))?", text) or re.fullmatch(r"(\d{4})(\d{2})(\d{2})?", text)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
    except ValueError:
        return None


def iso(value) -> str:
    """YYYY-MM-DD. 월까지만 적힌 값(「2025-03」 「2025.3」)은 없는 날을 지어내지 않고 YYYY-MM으로 둔다(기준 B-4 예 「2026-11」)."""
    d = parse_date(value)
    if not d:
        return ""
    text = str(value or "").strip()
    if isinstance(value, str) and re.fullmatch(r"\d{4}\D+\d{1,2}\D*(월)?", text):
        return f"{d.year}-{d.month:02d}"
    return d.isoformat()


def ym(value) -> str:
    """「2023-11」 「2023.11」 「2023년 11월」 → 「2023-11」. 연도만이면 그대로 4자리."""
    text = str(value or "").strip()
    m = re.match(r"(\d{4})\D+(\d{1,2})", text)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{4})(?:\.0)?", text)
    return m.group(1) if m else ""


def to_num(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[,\s원]", "", str(value or ""))
    try:
        return float(text) if text else None
    except ValueError:
        return None


_KRW_UNITS = (("억", 100_000_000), ("천만", 10_000_000), ("백만", 1_000_000), ("만", 10_000), ("천", 1_000))


def krw_words(value) -> float | None:
    """글자 금액을 원으로: 「1.24억」 「1억 2천만」 「4,720만」 「약 8억원(부가세 포함)」. 단위 글자가 없으면 None."""
    text = re.sub(r"\(.*?\)|[,\s원약]", "", str(value or ""))
    if not re.search(r"[억만천]", text):
        return None
    total, rest = 0.0, text
    for word, mult in _KRW_UNITS:
        m = re.match(rf"(\d+(?:\.\d+)?){word}", rest)
        if m:
            total += float(m.group(1)) * mult
            rest = rest[m.end():]
    if rest and re.fullmatch(r"\d+", rest):
        total += float(rest)
        rest = ""
    return total if total and not rest else None


def squash(text) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def stem(name: str) -> str:
    return re.sub(r"\.[A-Za-z0-9]{2,5}$", "", str(name or "").strip())

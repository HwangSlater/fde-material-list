"""폴더의 파일 목록을 files.json 모양으로(파일 이름 · 수정일만, 본문은 열지 않음).

python scan_folder.py <폴더> --out files.json
- 담당자가 「내 폴더를 읽어 줘」라고 지정했을 때, 또는 채팅에 올린 파일 묶음을 정리할 때 쓴다.
- 드라이브는 Claude가 드라이브 연결로 같은 모양({path, modified, link})의 목록을 만든다.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

SKIP = {".DS_Store", "Thumbs.db", "desktop.ini"}


def scan(root: Path) -> list[dict]:
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in SKIP and not p.name.startswith("~$"):
            out.append({"path": p.relative_to(root).as_posix(),
                        "modified": datetime.fromtimestamp(p.stat().st_mtime).date().isoformat()})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if not a.folder.is_dir():
        print(f"폴더가 없습니다: {a.folder}")
        return 2
    files = scan(a.folder)
    a.out.write_text(json.dumps(files, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(files)}개 파일")
    return 0


if __name__ == "__main__":
    sys.exit(main())

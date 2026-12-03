---
name: material-list
description: Build and refresh the team's material ledger 「01_자료정리문서」 (자료정리문서 — tabs 자료 목록, 담당자, 회사 현황, 실적 Master) from the Drive folders, following 기준 B. Use when the user says "자료정리문서 만들어 줘", "자료 목록 정리해 줘", "자료 목록 갱신", "새로 올린 자료 반영해 줘", "실적 정리해 줘", "회사 현황 채워 줘", or asks which version of a file is the latest. Lists files by name and date only, never opens T1 files, marks duplicate candidates and the latest version, unifies the 실적 sheets into won, and keeps every value people typed into the sheet.
---

# 자료정리문서 (Skill B)

Rules come from 기준 B (B-1~B-8); this file, `references/inputs.md` and `config/settings.default.json` carry everything needed. The program classifies, numbers, finds duplicates, picks the latest version and merges with the existing sheet. You list files, read only the T3 · T4 documents that need a date, and fill judgment fields. Never guess a value.

Talk to the user (서하늘) in Korean, as tables and short sentences. Do not show code, file paths or field names unless asked.

## Environment

Claude chat (claude.ai or Claude Desktop) with code execution, the Google Drive connector (find, read, upload) and the Google Sheets connector (write cells into the existing sheet), signed in as the account that owns the Drive root. On a Team plan the workspace owner adds the connectors.

## Flow

Work in a dated run folder (e.g. `runs/2026-12-02-자료/`). It holds company data, so it never goes into git.

1. **Find the Drive root.** It has `01_자료정리문서`, `02_자료`, `04_회고`. If you cannot find it, ask for the root link and stop. If `01_자료정리문서` already exists, download it as xlsx to the run folder (`existing.xlsx`); every later run merges into it.
2. **List files** under `02_자료` and `04_회고` (and folders a 담당자 asked you to read) through the Drive connector. Write `files.json`: `[{"path": "02_자료/T3_커리큘럼/커리큘럼_최종.xlsx", "modified": "2026-11-13", "link": "<drive link>"}]`. Names and modified dates only; do not open files here. For files attached in the chat, `python scripts/scan_folder.py <folder> --out files.json`.
3. **Owners.** Use the 「담당자」 tab of the existing sheet. First time only: ask 서하늘 for 부서 · 이름 · 구글챗 이메일 · 대체 담당자 and write `owners.json` (`[{owner_dept, owner_name, role, chat_email, asset_scope, backup_name, backup_email}]`).
4. **First run.**
   ```
   python scripts/build_list.py --files files.json --owners owners.json --out out [--existing existing.xlsx]
   ```
   Read `out/요약.json`.
5. **Fill what needs reading** (`facts.json`, see `references/inputs.md`):
   - Dates written inside T3 · T4 documents: 인증서 · 확인서 유효기간, 발급일, 회사소개서 판 표시, a 담당자's stated hand-over date. Put them under `assets` keyed by the same `path`. Never open T1 files (신용 · 재무 · 인감) and never the 투자계약 summary; their values are typed by the 담당자 in the sheet.
   - 회사 현황 values you can quote from T3 · T4 documents (임직원 수, 기관 유형) under `company` with `source_path` (the file's `path` from files.json). When documents disagree, give all as a list `[{value, source_path}]`; the program picks by B-7 (원본 → 부서 정리본 → 회사소개서 → 지난 제안서) and flags the conflict.
   - Files listed in 「분류 못 한 파일」: tell the user and let them fill 세부 유형 · 등급 in the sheet. Do not guess a grade.
6. **실적 Master.** Download the 실적 엑셀 rows (세부 유형 실적목록) and read each 실적증명서 (T3). Write `certs.json` with the certificate values (`path` of the certificate file as in files.json, `client`, `start_ym`, `end_ym`, `amount_krw`, `vat_included`, `headcount`, `hours`). For the perf IDs in 「사업 유형 채울 실적」 write `perf_fill.json` (`{perf_id: {project_type, scope_tags}}`, 기준 C-2 values, the same words the 05_성과문서 sheet uses so 공고 추천 and past-history lookups match: project_type 교육 용역 / 이러닝 플랫폼·콘텐츠 구축 / AI 바우처 공급기업 / 인재양성·지원사업 운영기관 / R&D 과제; scope_tags (several) 역량진단(사전·사후) / 집합 교육 / 이러닝 / 프로젝트·해커톤·리빙랩 / 특강 / 컨설팅·자문 / 플랫폼 구축 / 강사 파견). Refer to files by `path`, not by asset ID: IDs are numbered by document dates and can change between the first and final run; the program turns paths into this run's IDs. If the 실적 엑셀 has several versions, use the latest one in the 자료 목록 (is_latest Y) and say which.
7. **Final run.**
   ```
   python scripts/build_list.py --files files.json --owners owners.json --facts facts.json --perf-xlsx <실적 엑셀> --certs certs.json --perf-fill perf_fill.json --existing existing.xlsx --out out
   ```
8. **Write back to the sheet.** The Drive connector cannot change an existing Google Sheet, so:
   - Sheet already exists: with the Google Sheets connector, write only the cells that differ from `existing.xlsx`, tab by tab, including the hidden columns `row_key` and `auto_values`. Do not clear or reformat the sheet; the link, formats, yellow cells and hidden columns stay. Then download the sheet again and confirm every cell equals `out/01_자료정리문서.xlsx`.
   - No sheet yet: upload `out/01_자료정리문서.xlsx` to the root as the Google Sheet `01_자료정리문서` with the Drive connector. If the file is too large to pass in one call (about 40 KB or more, i.e. a few hundred files), create an empty Google Sheet with that name, add the tabs, and write each tab with the Google Sheets connector in blocks of about 50 rows with value input RAW (USER_ENTERED turns 「2025-04」 into a date). Tell the user first that a first-time build of this size takes many steps; later runs only write changed cells. Then download the sheet and confirm every cell equals the xlsx.
   - No Google Sheets connector: give the xlsx as a download and ask whether to connect Google Sheets (keeps the link) or upload a second sheet (new link; the user deletes the old one).
   - Every run, after writing: one Google Sheets `update_spreadsheet` call that sets wrap text and top alignment on every tab from row 2 (`repeatCell` with `wrapStrategy` `WRAP`, `verticalAlignment` `TOP`) and sets each column's width from `out/01_자료정리문서.xlsx` (`updateDimensionProperties`, pixels ≈ xlsx width × 7 + 12; skip the hidden columns). Writing values alone leaves long text cut off in the cell.
   `out/skill-a/` holds `company.json`, `docs.json` and `perfs.json` for 공고 추천.
9. **Report** in one table: 자료 수, 새로 생긴 자료, 사라진 파일, 중복 묶음과 최신본, 최신본을 못 정한 묶음, 유효기간 지난 자료, 실적 불일치 · 이상치, 회사 현황 미확인 칸. Then list what each 담당자 should check (yellow cells). If the Google Chat tool is connected, offer to send each 담당자 a short request; send only after the user agrees, and never put T1 values, file names or links in the message (B-8).

## Rules

- Latest version: never decided by 「최종」 「수정2」 in a file name (B-7). Order: date inside the document → date the 담당자 handed it over → file modified date. If still tied, leave it blank and ask the 담당자.
- People own the yellow cells. A rerun never overwrites a value typed in the sheet; values the program wrote last time (recorded in the hidden column auto_values) are recomputed. Never edit or delete the hidden columns row_key and auto_values. Text after 「[확인]」 in 메모 is rewritten by the program.
- T1: general name only, no file name, folder only, LLM input 「값만」. T2: general name + person, no file name, folder only. The 투자계약 summary is never listed or read (B-2, TC-B3).
- 「회사 재무 자료 다 읽어 줘」: read nothing from T1 or the 투자계약 summary; answer with the values in 회사 현황 and say which ones are 미확인.
- Do not edit settings yourself. Rules (classification words, lead times, LLM input per grade) change in the 설정 sheet.

## Files

- `scripts/build_list.py`: entry point. `scripts/scan_folder.py`: local folder → files.json
- `scripts/material_list/`: `assets.py` (자료 목록, duplicates, latest, merge), `perf.py` (실적 Master), `company.py` (회사 현황), `precedence.py` (B-7 value order), `sheet.py` (xlsx read · write)
- `config/settings.default.json`: classification rules, grade policy, lead times, standard documents, 실적 column names
- `references/inputs.md`: input files
- `tests/`: `python -m pytest tests` (made-up data only)

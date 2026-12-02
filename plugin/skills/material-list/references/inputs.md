# 입력 파일 (자료정리문서)

모든 파일은 UTF-8 JSON. 모양이 틀린 값은 버리고(모르는 것으로) 계속한다. 파일 자체가 깨졌으면 몇 줄이 깨졌는지 알리고 멈춘다.

## files.json — 파일 목록 (필수)

`[{"path": "02_자료/T3_커리큘럼/커리큘럼_최종.xlsx", "modified": "2026-11-13", "link": "<드라이브 링크>"}]`

| 칸 | 뜻 |
|---|---|
| path | root 아래 위치. 행 열쇠(row_key)가 이 값으로 만들어지므로 같은 파일은 늘 같은 path로 |
| modified | 파일 수정일. 최신본 판정의 마지막 열쇠로만 쓰고 기준일에는 쓰지 않음 |
| link | 드라이브 링크. T3 · T4만 목록에 적힘 |

## owners.json — 담당자 (처음 한 번)

`[{owner_dept, owner_name, role, chat_email, asset_scope, backup_name, backup_email}]`. 자료 행의 담당자는 담당 부서로 고른다.

## facts.json — Claude가 문서에서 옮긴 값 (선택)

```json
{"assets": {"<path>": {"ref_date": "2026-11-28", "valid_until": "2026-05-14", "asset_name": "…", "is_latest": "Y", "note": "…", "grade": "T3"}},
 "company": {"employees": {"value": "42", "status": "확인", "source_path": "02_자료/T4_회사소개/회사소개서_2025.pdf", "note": "2025-11 기준"},
             "credit_grade": [{"value": "B0", "source_path": "02_자료/T3_제안서/2025_제안서.hwpx"}, {"value": "BB0", "source_path": "02_자료/T3_실적·인증/신용평가_요약.pdf"}]}}
```

- `assets`의 열쇠는 files.json의 path와 같아야 한다.
- `ref_date`: 문서 안 발급일 · 작성일 · 판 날짜, 없으면 담당자가 전달한 날짜. 파일 수정일을 넣지 않는다.
- `is_latest`: 담당자가 「이게 최신」이라고 한 경우에만.
- `company`의 값이 자료마다 다르면 목록으로. 기준 B-7 순서로 고르고 불일치를 메모에 남긴다.
- T1 문서 값은 넣지 않는다(담당자가 시트에 직접 적음).

## 실적 엑셀 (--perf-xlsx, 선택)

시트 모양이 달라도 된다. 처음 10줄에서 열 이름 후보(설정 `perf.columns`)가 둘 이상 맞는 줄을 머리줄로 본다. 금액 단위는 머리줄의 「천원」 「만원」으로, 기간은 「2023-11 ~ 2024-08」 · 시작/종료 칸 · 연도만 모두 읽는다. 머리줄을 못 찾은 시트는 요약에 적고 건너뛴다.

## certs.json — 실적증명서 값 (선택)

`[{"path": "02_자료/T3_실적·인증/실적증명서(통신 대기업 B).pdf", "client": "통신 대기업 B", "start_ym": "2022-11", "end_ym": "2023-08", "amount_krw": 65000000, "vat_included": "N", "headcount": 210, "hours": 40}]`

`path`는 files.json의 경로다. 프로그램이 이번 실행의 자료 ID로 바꾼다(`asset_id`를 직접 줘도 되지만, 문서 날짜를 넣으면 ID가 바뀔 수 있어 경로가 안전). 발주처 이름이 같은 실적 행에 붙인다(여럿이면 금액이 가까운 행). 증명서 값을 쓰고, 엑셀과 다르면 `conflict_flag = Y`와 무엇이 다른지 적는다(B-7, TC-B2).

## perf_fill.json — 판단 칸 (선택)

`{"C01": {"project_type": "교육 용역", "scope_tags": ["역량진단(사전·사후)", "집합 교육"]}}`. 값은 기준 C-2(SKILL.md 6단계 목록) — 05_성과문서와 같은 말. 요약의 「사업 유형 채울 실적」에 있는 perf_id만.

## 결과

| 파일 | 내용 |
|---|---|
| `01_자료정리문서.xlsx` | 안내 · 자료 목록 · 담당자 · 회사 현황 · 실적 Master · 칸 설명. 자료 목록의 row_key · auto_values는 숨긴 칸(다시 만들 때 같은 파일 · 사람이 고친 칸을 가려냄) |
| `skill-a/docs.json` · `company.json` · `perfs.json` | 공고 추천이 읽는 모양(지난 판은 docs.json에서 뺌) |
| `요약.json` | 이번에 확인할 것(중복 묶음, 최신본 미정, 유효기간 지남, 사라진 파일, 실적 불일치 · 이상치, 회사 현황 미확인 …) |

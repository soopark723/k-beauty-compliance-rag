# Sources

One row per file in `data/raw/`. Raw files are never edited; all fixes happen in code or in `data/manual/overrides.csv`.

| File | What it is | URL | Downloaded | Version |
| --- | --- | --- | --- | --- |
| kr/kr_annex1.hwp | 화장품 안전기준 등에 관한 규정 별표 1 (사용할 수 없는 원료) | https://www.law.go.kr/행정규칙/화장품안전기준등에관한규정 | 2026-12-10 | v2-current · 시행 [시행일] · 식약처 고시 [고시 번호] |
| kr/kr_annex1.pdf | Same as above, PDF version | same | 2026-12-10 | same |
| kr/kr_annex2.hwp | 화장품 안전기준 등에 관한 규정 별표 2 (사용상의 제한이 필요한 원료) | same | 2026-12-10 | same |
| kr/kr_annex2.pdf | Same as above, PDF version | same | 2026-12-10 | same |
| kr/kr_v1_2016_banned.hwp | MFDS 화장품에 사용할 수 없는 원료 목록 (2016-03-22) | https://www.mfds.go.kr/brd/m_641/view.do?seq=22533 | 2026-12-10 | v1-2016 (outdated, used only for versioning) |
| kr/kr_v1_2016_restricted.hwp | MFDS 화장품에 사용상의 제한이 필요한 원료 목록 (2016-03-22) | https://www.mfds.go.kr/brd/m_641/view.do?seq=22534 | 2026-12-10 | v1-2016 (outdated, used only for versioning) |
| eu/annex_II.csv | EU CosIng export, Annex II (prohibited substances), Regulation (EC) No 1223/2009 | https://api.tech.ec.europa.eu/cosing20/1.0/api/annexes/II/export-csv | 2026-12-10 | v2-current · per-entry dates in the "Update Date" column |
| eu/annex_III.csv | EU CosIng export, Annex III (restricted substances), Regulation (EC) No 1223/2009 | https://api.tech.ec.europa.eu/cosing20/1.0/api/annexes/III/export-csv | 2026-12-10 | v2-current · per-entry dates in the "Update Date" column |

## Notes

- Korean files are downloaded from law.go.kr (행정규칙), not from MFDS amendment notices, because amendment notices only show what changed.
- File names are in English on purpose: Korean file names break when the repo is unzipped or cloned on Windows.
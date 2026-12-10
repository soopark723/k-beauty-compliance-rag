# K-Beauty Compliance Assistant (Korea vs EU)

Answers "Can ingredient X at concentration Y be sold in Korea and the EU?" and cites the exact regulation entry behind the answer.

Week 1 (this starter covers it) turns Korean and EU cosmetic-ingredient regulations into one clean, cross-matched database. Week 2 adds RAG on top.

```
data/raw/ (HWP, PDF, CosIng export)
   │  src/parse_kr.py, src/parse_eu.py      Days 2-4
   ▼
data/interim/parsed_*.csv  (one schema for both countries)
   │  src/normalize.py                       Day 5: CAS check, INCI cleanup, KR↔EU matching
   ▼
data/interim/entries.csv + ingredients.csv
   │  src/load.py                            Day 5
   ▼
PostgreSQL ──► sql/queries.sql               Day 5: five cross-country questions
   │
   └─► Qdrant + agent                        Week 2
```

> **The files in `data/sample/` are synthetic.** The ingredients (Examplium Acid, Demonol, …) and limits are invented so the pipeline can be tested before you have real data. Never cite them.

---

## Day 1: Setup (≈1–2 hours)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

pytest -q                     # 17 tests should pass on the sample data
```

**Database.** With Docker: `docker compose up -d`, then `python -m src.db init`.
No Docker yet? Set `DATABASE_URL=sqlite:///data/compliance.db` in `.env`. Everything in Week 1 works on SQLite too.

**Try the whole pipeline on the sample data** so you know what "working" looks like:

```bash
python -m src.parse_kr --input "data/sample/kr/sample_annex2.html" --annex 2 --version v2-current
python -m src.parse_kr --input "data/sample/kr/sample_annex1.txt"  --annex 1 --version v2-current
python -m src.parse_eu --input data/sample/eu/sample_annex_III.csv --annex III
python -m src.parse_eu --input data/sample/eu/sample_annex_II.csv  --annex II
python -m src.normalize
python -m src.load
```

Then delete `data/interim/parsed_*.csv` and the `테스티움` line in `data/manual/overrides.csv` before switching to real data.

**Collect the real data** into `data/raw/kr/` and `data/raw/eu/`, and fill in `data/raw/SOURCES.md` as you go:

| What | Where |
| --- | --- |
| 별표 1 and 별표 2 of 「화장품 안전기준 등에 관한 규정」 (current) | [law.go.kr](https://www.law.go.kr): search the regulation name → 행정규칙 → 별표. Download HWP, and PDF too if offered. Note the 시행일. |
| 2016 lists (for the versioning feature, Week 2) | MFDS: [사용금지](https://www.mfds.go.kr/brd/m_641/view.do?seq=22533), [사용제한](https://www.mfds.go.kr/brd/m_641/view.do?seq=22534) |
| EU Annex II and III | [CosIng](https://ec.europa.eu/growth/tools-databases/cosing/) (look for an export/download option per annex; [user guide](https://ec.europa.eu/growth/tools-databases/cosing/assets/images/CosIng_FO.pdf)). Fallback: the annex tables in [Regulation 1223/2009 on EUR-Lex](https://eur-lex.europa.eu/eli/reg/2009/1223/oj). |
| Korean name → INCI → CAS lookup | [KCIA 성분사전](http://kcia.or.kr/cid/main) (you'll use this on Day 5) |

---

## Days 2–3: Parse Korea

**Step 1: get the HWP into something Python can read.** Try in this order:

```bash
# A. .hwp (HWP v5) → one HTML file. Works for 별표 2 (a table).
hwp5html --html --output data/raw/kr/별표2.html data/raw/kr/별표2.hwp

# B. .hwp → plain text. Good for 별표 1 (mostly a list of names).
hwp5txt --output data/raw/kr/별표1.txt data/raw/kr/별표1.hwp
```

If you got a `.hwpx`, or pyhwp errors: open it in 한컴오피스 / the free 한컴 뷰어 and **Save as PDF**, then use the PDF. The parser reads `.html`, `.pdf`, `.txt`, `.csv`, `.xlsx`.

**Step 2: run the parser.**

```bash
python -m src.parse_kr --input data/raw/kr/별표2.html --annex 2 --version v2-current --effective-date YYYY-MM-DD
python -m src.parse_kr --input data/raw/kr/별표1.txt  --annex 1 --version v2-current --effective-date YYYY-MM-DD
```

**Step 3: the real work.** Open `data/interim/parsed_KR_v2-current_A2.csv` in Excel next to the source and check the first 30 rows. Things to look for, and where to fix them in `src/parse_kr.py`:

| Symptom | Likely cause | Fix in |
| --- | --- | --- |
| 0 rows | Header row not recognized | Add the real header words to `NAME_KEYS` / `LIMIT_KEYS` |
| Section titles appear as ingredients | Title format differs from `1. 보존제 성분` | `SECTION_RE` |
| One ingredient split over two rows | Continuation row has text in the name column | Continuation logic in `parse_annex2` |
| `max_conc_pct` empty but cell has a % | New phrasing in the limit cell | Add the cell to `tests/test_pipeline.py::test_parse_limits`, then fix `src/limits.py` |
| Headers/page numbers in 별표 1 output | Extra lines from hwp5txt | Skip list in `parse_annex1` |

Good habit: every time a real cell breaks the parser, **add it as a test case first**, then fix. By Day 3 your tests document every quirk of the real data, which is great interview material.

---

## Day 4: Parse the EU

```bash
python -m src.parse_eu --input data/raw/eu/annex_III.csv --annex III --effective-date YYYY-MM-DD
python -m src.parse_eu --input data/raw/eu/annex_II.csv  --annex II
```

Columns are found by keyword (`COLUMN_KEYS` in `src/parse_eu.py`). If it stops with "Missing columns", it prints the headers it found: add a keyword and re-run. Annex III cells like `(a) Rinse-off products (b) Other products` / `(a) 2 % (b) 0,5 %` are paired automatically into two rows.

---

## Day 5: Normalize, match, load, query

```bash
python -m src.normalize
```

This prints a summary. Then:

1. Open `data/interim/unmatched.csv`: Korean names with no CAS and no English name. Look the top 20 up in the KCIA 성분사전 and add them to `data/manual/overrides.csv` (`name_original,inci_name,cas_no,note`). Re-run `normalize`.
2. Open `data/interim/review_fuzzy.csv`: name matches that weren't exact. Wrong ones → add a correct override.
3. Load and query:

```bash
python -m src.load
# Postgres:
docker compose exec -T postgres psql -U kbeauty -d compliance < sql/queries.sql
# SQLite:
sqlite3 data/compliance.db < sql/queries.sql
```

4. Write down for this README: total entries per country, % of Korean names identified, number of substances regulated in both, and one interesting result from query 2 or 3.

### Results (fill in)

| Metric | Value |
| --- | --- |
| KR entries (별표 1 / 별표 2) | |
| EU entries (Annex II / III) | |
| KR names identified (CAS or INCI) | % |
| Substances regulated in both KR and EU | |
| Restricted entries with a parsed numeric limit | % |

---

## Repo map

| Path | What |
| --- | --- |
| `src/schema.py` | The one row shape both parsers produce; deterministic `entry_id` |
| `src/tables.py` | Reads HTML / PDF / TXT / CSV / XLSX into plain cell lists |
| `src/limits.py` | Limit cell → (scope, %) pairs |
| `src/cas.py` | CAS checksum validation and extraction |
| `src/parse_kr.py`, `src/parse_eu.py` | Country parsers |
| `src/normalize.py` | Overrides, INCI cleanup, KR↔EU matching |
| `src/db.py`, `src/load.py` | Tables and idempotent loading |
| `sql/queries.sql` | Five cross-country queries |
| `data/manual/overrides.csv` | Your hand fixes (commit this) |

## Disclaimer

For learning and portfolio purposes. Not legal or regulatory advice; always check the official source.

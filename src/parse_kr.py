"""Days 2-3: parse Korea's 「화장품 안전기준 등에 관한 규정」 별표 1 (banned) and 별표 2 (restricted).

Usage:
    python -m src.parse_kr --input data/raw/kr/별표2.html --annex 2 --version v2-current
    python -m src.parse_kr --input data/raw/kr/별표1.txt  --annex 1 --version v2-current

Output: data/interim/parsed_KR_<version>_A<annex>.csv

Expect to edit this file. Every real document has quirks (split rows, footnotes,
section headings inside the table). Run it, read the first 30 rows of output
next to the source, and fix what's wrong. That loop IS the Day 2-3 work.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from .cas import extract_cas, join_cas
from .limits import parse_limits
from .schema import make_entry_id, to_frame
from .tables import read_tables

SOURCE_DOC = "화장품 안전기준 등에 관한 규정"

NAME_KEYS = ("원료명", "성분명", "원료", "성분")
LIMIT_KEYS = ("사용한도", "한도", "배합한도", "최대")
NOTE_KEYS = ("비고", "단서", "제한", "조건")
NO_KEYS = ("연번", "번호", "순번")

SECTION_RE = re.compile(r"^\s*(\d+|[가-하])[.)]\s*\S")        # "1. 보존제 성분", "가) ..."
LEADING_NO_RE = re.compile(r"^\s*\d+[.)]\s*")
FOOTNOTE_RE = re.compile(r"[*※†‡]+\s*$")
CAS_IN_TEXT_RE = re.compile(r"\s*\b\d{2,7}-\d{2}-\d\b")
ENGLISH_IN_PARENS_RE = re.compile(r"\(([A-Za-z][A-Za-z0-9 ,\-'/]+)\)")


def _find_col(header: list[str], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        for i, h in enumerate(header):
            if key in h.replace(" ", ""):
                return i
    return None


def _clean_name(raw: str) -> tuple[str, str | None]:
    """Returns (korean_name, english_name_if_present)."""
    name = CAS_IN_TEXT_RE.sub("", raw)  # CAS numbers are captured separately
    name = FOOTNOTE_RE.sub("", LEADING_NO_RE.sub("", name)).strip()
    eng = ENGLISH_IN_PARENS_RE.search(name)
    return name, (eng.group(1).strip().upper() if eng else None)


def parse_annex2(tables: list[list[list[str]]], version: str, effective_date: str | None) -> list[dict]:
    rows: list[dict] = []
    category = None
    row_no = 0
    cols = None  # (name, limit, note, no) once we've seen a header

    for table in tables:
        for cells in table:
            if not any(cells):
                continue
            joined = "".join(cells).replace(" ", "")

            # Header row? (repeats on every PDF page, so check each time)
            if any(k in joined for k in NAME_KEYS) and any(k in joined for k in LIMIT_KEYS):
                cols = (
                    _find_col(cells, NAME_KEYS),
                    _find_col(cells, LIMIT_KEYS),
                    _find_col(cells, NOTE_KEYS),
                    _find_col(cells, NO_KEYS),
                )
                continue
            if cols is None or cols[0] is None:
                continue

            name_i, limit_i, note_i, no_i = cols
            get = lambda i: cells[i] if i is not None and i < len(cells) else ""
            name, limit, note = get(name_i), get(limit_i), get(note_i)

            # Section heading: one distinct non-empty value, e.g. "1. 보존제 성분"
            distinct = {c for c in cells if c}
            if len(distinct) == 1 and SECTION_RE.match(next(iter(distinct))) and "%" not in joined:
                category = LEADING_NO_RE.sub("", next(iter(distinct)))
                continue

            # Continuation row: no name, but more limit/condition text for the previous entry
            if not name and rows and (limit or note):
                prev = rows[-1]
                prev["limit_text"] = " ".join(filter(None, [prev["limit_text"], limit]))
                prev["conditions"] = " ".join(filter(None, [prev["conditions"], note]))
                continue
            if not name:
                continue

            row_no += 1
            source_no = get(no_i) or str(row_no)
            ko, en = _clean_name(name)
            rows.append({
                "_row_no": row_no,
                "name_original": ko,
                "inci_name": en,
                "cas_no": join_cas(extract_cas(" ".join(cells))),
                "limit_text": limit,
                "conditions": note,
                "category": category,
                "source_ref": f"별표 2, 연번 {source_no}" + (f" ({category})" if category else ""),
            })

    # Split multi-limit cells into one row per (scope, pct) AFTER continuation merging
    out: list[dict] = []
    for r in rows:
        for sub, lim in enumerate(parse_limits(r["limit_text"]), start=1):
            out.append({
                **{k: v for k, v in r.items() if k != "_row_no"},
                "entry_id": make_entry_id("KR", version, "KR-별표2", r["_row_no"], sub),
                "country": "KR",
                "version": version,
                "annex": "KR-별표2",
                "status": "restricted",
                "max_conc_pct": lim.pct,
                "product_scope": lim.scope,
                "source_doc": SOURCE_DOC,
                "effective_date": effective_date,
                "is_active": True,
            })
    return out


def parse_annex1(tables: list[list[list[str]]], version: str, effective_date: str | None) -> list[dict]:
    """별표 1 is mostly a long list of names, sometimes laid out in several columns."""
    out: list[dict] = []
    row_no = 0
    for table in tables:
        for cells in table:
            for cell in cells:
                if not cell or any(k in cell.replace(" ", "") for k in ("원료명", "별표", "사용할수없는")):
                    continue
                if SECTION_RE.match(cell) and len(cell) < 4:
                    continue
                row_no += 1
                ko, en = _clean_name(cell)
                out.append({
                    "entry_id": make_entry_id("KR", version, "KR-별표1", row_no),
                    "country": "KR",
                    "version": version,
                    "annex": "KR-별표1",
                    "status": "banned",
                    "category": None,
                    "name_original": ko,
                    "inci_name": en,
                    "cas_no": join_cas(extract_cas(cell)),
                    "max_conc_pct": None,
                    "product_scope": None,
                    "conditions": None,
                    "limit_text": None,
                    "source_doc": SOURCE_DOC,
                    "source_ref": f"별표 1, {row_no}번째 항목",
                    "effective_date": effective_date,
                    "is_active": True,
                })
    return out


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True)
    ap.add_argument("--annex", required=True, choices=["1", "2"])
    ap.add_argument("--version", required=True, help="e.g. v2-current or v1-2016")
    ap.add_argument("--effective-date", default=None, help="시행일, YYYY-MM-DD")
    ap.add_argument("--out-dir", default="data/interim")
    args = ap.parse_args(argv)

    tables = read_tables(args.input)
    parse = parse_annex2 if args.annex == "2" else parse_annex1
    df = to_frame(parse(tables, args.version, args.effective_date))

    out = Path(args.out_dir) / f"parsed_KR_{args.version}_A{args.annex}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")  # utf-8-sig so Excel shows Korean correctly

    print(f"{len(df)} rows -> {out}")
    if args.annex == "2":
        unparsed = df[df["max_conc_pct"].isna() & df["limit_text"].fillna("").str.contains("%")]
        print(f"  limits with % that didn't parse: {len(unparsed)} (check these by hand)")
    print(f"  rows with an English name: {df['inci_name'].notna().sum()}")
    print(df.head(10).to_string(max_colwidth=30))
    return out


if __name__ == "__main__":
    main()

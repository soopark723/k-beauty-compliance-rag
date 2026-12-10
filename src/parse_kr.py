"""Days 2-3: parse Korea's 「화장품 안전기준 등에 관한 규정」 별표 1 (banned) and 별표 2 (restricted).

Usage:
    python -m src.parse_kr --input data/raw/kr/kr_annex2.hwp --annex 2 --version v2-current --effective-date 2026-03-18
    python -m src.parse_kr --input data/raw/kr/kr_annex1.hwp --annex 1 --version v2-current --effective-date 2026-03-18

Output: data/interim/parsed_KR_<version>_A<annex>.csv

How the real tables are laid out (law.go.kr, 2026 version):

    별표 1:  원료명 | CAS No. | 화학물질명
    별표 2:  원료명 | 사용한도 | 비고 | CAS No. | 화학물질명

One 원료명 (the regulated entry, often a group like "… 및 그 염류") can cover
several specific chemicals. Each extra chemical sits on its own row with the
원료명 cell EMPTY, e.g.

    구아네티딘 및 그 염류 | 55-65-2    | 구아네티딘
                          | 76487-49-5 | 구아네티딘 하이드로클로라이드

So: a row with a 원료명 starts a new entry; a row without one adds its CAS and
화학물질명 (and any extra limit/비고 text) to the entry above. Section headings
in 별표 2 are paragraphs between tables, like "* 보존제 성분".

Use `python -m src.inspect_file <file>` to see how a new file is laid out.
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

NAME_KEYS = ("원료명", "성분명")            # the regulated entry
CHEM_KEYS = ("화학물질명", "물질명")        # specific chemical covered by the entry
LIMIT_KEYS = ("사용한도", "배합한도", "한도")
NOTE_KEYS = ("비고", "단서", "조건")
NO_KEYS = ("연번", "번호", "순번")

# Section headings: "* 보존제 성분", "1. 보존제 성분", "가) …". Short, and never a colon
# (colon lines are footnotes such as "2. 염류의 예 : 소듐, …").
SECTION_RE = re.compile(r"^\s*(?:\*|\d+[.)]|[가나다라마바사아자차카타파하][.)])\s*([^:：]{2,30})$")
LEADING_NO_RE = re.compile(r"^\s*\d+[.)]\s*")
FOOTNOTE_RE = re.compile(r"[*※†‡]+\s*$")
CAS_IN_TEXT_RE = re.compile(r"\s*\b\d{2,7}-\d{2}-\d\b")
ENGLISH_IN_PARENS_RE = re.compile(r"\(([A-Za-z][A-Za-z0-9 ,\-'/]+)\)")


def _norm(h: str) -> str:
    return h.replace(" ", "").upper()


def _find_col(header: list[str], keys: tuple[str, ...]) -> int | None:
    for key in keys:
        for i, h in enumerate(header):
            if key.upper() in _norm(h):
                return i
    return None


def _clean_name(raw: str) -> tuple[str, str | None]:
    """Returns (korean_name, english_name_if_present)."""
    name = CAS_IN_TEXT_RE.sub("", raw)  # CAS numbers are captured separately
    name = FOOTNOTE_RE.sub("", LEADING_NO_RE.sub("", name)).strip()
    eng = ENGLISH_IN_PARENS_RE.search(name)
    return name, (eng.group(1).strip().upper() if eng else None)


def _section(cells: list[str]) -> str | None:
    distinct = {c for c in cells if c}
    if len(distinct) != 1:
        return None
    text = next(iter(distinct))
    m = SECTION_RE.match(text)
    if not m or "%" in text:
        return None
    heading = m.group(1).strip()
    if all(len(t) == 1 for t in heading.split()):  # "기 타" -> "기타": spaced-out letters, not words
        heading = heading.replace(" ", "")
    return heading


def _header(cells: list[str], annex: str) -> dict[str, int | None] | None:
    """Column positions if this row is a table header, else None."""
    cols = {
        "name": _find_col(cells, NAME_KEYS),
        "cas": _find_col(cells, ("CAS",)),
        "chem": _find_col(cells, CHEM_KEYS),
        "limit": _find_col(cells, LIMIT_KEYS),
        "note": _find_col(cells, NOTE_KEYS),
        "no": _find_col(cells, NO_KEYS),
    }
    if cols["chem"] == cols["name"]:
        cols["chem"] = None
    if annex == "2":
        return cols if cols["name"] is not None and cols["limit"] is not None else None
    if cols["name"] is None and cols["chem"] is not None:  # list of chemicals only
        cols["name"], cols["chem"] = cols["chem"], None
    return cols if cols["name"] is not None and (cols["cas"] is not None or cols["chem"] is not None) else None


def _walk(tables: list[list[list[str]]], annex: str) -> list[dict]:
    """Group table rows into entries. Shared by 별표 1 and 별표 2."""
    entries: list[dict] = []
    category = None
    cols = None

    for table in tables:
        for cells in table:
            if not any(cells):
                continue
            heading = _section(cells)  # a paragraph, or a merged row spanning the table
            if heading:
                category = heading
                continue
            header = _header(cells, annex)
            if header:
                cols = header
                continue
            if cols is None or len(cells) == 1:
                continue  # before the first table, or a paragraph (title, footnote)

            get = lambda k: cells[cols[k]] if cols[k] is not None and cols[k] < len(cells) else ""
            name, limit, note, cas_text, chem = get("name"), get("limit"), get("note"), get("cas"), get("chem")

            if not name:
                if not entries or not any([limit, note, cas_text, chem]):
                    continue
                prev = entries[-1]  # continuation of the entry above
                prev["cas"] += extract_cas(cas_text)
                if chem:
                    prev["chems"].append(chem)
                if limit:
                    prev["limit_text"] = "\n".join(filter(None, [prev["limit_text"], limit]))  # newline = separator
                if note:
                    prev["conditions"] = " ".join(filter(None, [prev["conditions"], note]))
                continue

            entries.append({
                "row_no": len(entries) + 1,
                "source_no": get("no"),
                "name": name,
                "cas": extract_cas(f"{name} {cas_text}"),
                "chems": [chem] if chem else [],
                "limit_text": limit,
                "conditions": note,
                "category": category,
            })
    return entries


def _base_row(e: dict, annex: str, version: str, effective_date: str | None) -> dict:
    ko, en = _clean_name(e["name"])
    number = f"연번 {e['source_no']}" if e["source_no"] else f"{e['row_no']}번째 원료"
    where = f"별표 {annex}" + (f" ({e['category']})" if e["category"] else "")
    seen: list[str] = []
    for c in e["cas"]:
        if c not in seen:
            seen.append(c)
    return {
        "country": "KR",
        "version": version,
        "annex": f"KR-별표{annex}",
        "status": "banned" if annex == "1" else "restricted",
        "category": e["category"],
        "name_original": ko,
        "inci_name": en,
        "cas_no": join_cas(seen),
        "substances": "; ".join(e["chems"]) or None,
        "conditions": e["conditions"] or None,
        "limit_text": e["limit_text"] or None,
        "source_doc": SOURCE_DOC,
        "source_ref": f"{where}, {number}",
        "effective_date": effective_date,
        "is_active": True,
    }


def parse_annex2(tables, version, effective_date) -> list[dict]:
    out = []
    for e in _walk(tables, "2"):
        base = _base_row(e, "2", version, effective_date)
        # one row per (scope, %) after continuation rows are merged
        for sub, lim in enumerate(parse_limits(e["limit_text"]), start=1):
            out.append({**base,
                        "entry_id": make_entry_id("KR", version, "KR-별표2", e["row_no"], sub),
                        "max_conc_pct": lim.pct,
                        "product_scope": lim.scope})
    return out


def parse_annex1(tables, version, effective_date) -> list[dict]:
    entries = _walk(tables, "1")
    if not entries:
        # No 원료명/CAS header anywhere: a plain list (e.g. hwp5txt output), one name per line.
        skip = ("원료명", "별표", "사용할수없는")
        names = [c for t in tables for r in t for c in r
                 if c and not any(k in c.replace(" ", "") for k in skip) and not _section([c])]
        entries = [{"row_no": i, "source_no": "", "name": n, "cas": extract_cas(n), "chems": [],
                    "limit_text": "", "conditions": "", "category": None} for i, n in enumerate(names, 1)]
    return [{**_base_row(e, "1", version, effective_date),
             "entry_id": make_entry_id("KR", version, "KR-별표1", e["row_no"]),
             "max_conc_pct": None, "product_scope": None}
            for e in entries]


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

    entries = df["entry_id"].str.rsplit("-", n=1).str[0].nunique() if len(df) else 0
    print(f"{len(df)} rows ({entries} regulated entries) -> {out}")
    if args.annex == "2":
        unparsed = df[df["max_conc_pct"].isna() & df["limit_text"].fillna("").str.contains("%")]
        review = out.parent / f"review_limits_KR_{args.version}.csv"
        unparsed[["entry_id", "source_ref", "name_original", "limit_text", "conditions"]].to_csv(
            review, index=False, encoding="utf-8-sig")
        print(f"  limits with % that didn't parse: {len(unparsed)} -> {review}")
        print(f"  rows per category: {df['category'].fillna('(none)').value_counts().to_dict()}")
    print(f"  rows with a CAS number: {(df['cas_no'].fillna('') != '').sum()} of {len(df)}")
    print(f"  rows listing specific chemicals (화학물질명): {df['substances'].notna().sum()}")
    print(f"  rows with an English name: {df['inci_name'].notna().sum()}")
    print(df[["entry_id", "category", "name_original", "cas_no", "max_conc_pct", "substances"]]
          .head(8).to_string(max_colwidth=28))
    return out


if __name__ == "__main__":
    main()

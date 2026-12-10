"""Day 4: parse EU Annex II (prohibited) and Annex III (restricted) from a CosIng export.

Usage:
    python -m src.parse_eu --input data/raw/eu/annex_III.csv --annex III --version v2-current

Output: data/interim/parsed_EU_<version>_<annex>.csv

CosIng exports have used slightly different column names over time, and you may
end up parsing the EUR-Lex annex tables instead. So columns are found by keyword
(COLUMN_KEYS below). If a column isn't found, the script stops and prints the
headers it did find: add the right keyword and re-run.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from .cas import extract_cas, join_cas
from .limits import Limit, parse_limits
from .schema import make_entry_id, to_frame
from .tables import read_tables

SOURCE_DOC = "Regulation (EC) No 1223/2009"

COLUMN_KEYS = {
    "ref":       ["reference number", "ref. no", "reference"],
    "chem_name": ["chemical name", "inn"],
    "glossary":  ["common ingredients glossary", "glossary", "inci"],
    "cas":       ["cas number", "cas no", "cas"],
    "scope":     ["product type", "body parts"],
    "max_conc":  ["maximum concentration", "max conc"],
    "other":     ["other"],
    "warnings":  ["conditions of use and warnings", "warnings"],
}
REQUIRED = {"II": ["ref", "chem_name"], "III": ["ref", "chem_name", "max_conc"]}
MARKER_RE = re.compile(r"\(([a-z])\)")


def _find_header(table: list[list[str]]) -> int:
    for i, row in enumerate(table[:30]):
        low = " | ".join(row).lower()
        if "cas" in low and ("reference" in low or "chemical name" in low):
            return i
    raise ValueError("Couldn't find a header row with 'CAS' and 'Reference'/'Chemical name' in the first 30 rows.")


def _map_columns(header: list[str], annex: str) -> dict[str, int]:
    low = [h.lower() for h in header]
    found: dict[str, int] = {}
    for field, keys in COLUMN_KEYS.items():
        for key in keys:
            hits = [i for i, h in enumerate(low) if key in h and i not in found.values()]
            if hits:
                found[field] = hits[0]
                break
    missing = [f for f in REQUIRED[annex] if f not in found]
    if missing:
        raise ValueError(f"Missing columns {missing}. Headers found: {header}")
    return found


def _split_marked(text: str) -> dict[str, str]:
    """'(a) Rinse-off (b) Other' -> {'a': 'Rinse-off', 'b': 'Other'}"""
    parts = MARKER_RE.split(text or "")
    return {parts[i]: parts[i + 1].strip(" ;,") for i in range(1, len(parts) - 1, 2)}


def _pair_limits(scope_text: str, conc_text: str) -> list[Limit]:
    scopes, concs = _split_marked(scope_text), _split_marked(conc_text)
    if scopes and concs and scopes.keys() == concs.keys():
        out = []
        for k in scopes:
            pct = parse_limits(concs[k])[0].pct
            out.append(Limit(scopes[k] or None, pct))
        return out
    limits = parse_limits(conc_text)
    if len(limits) == 1 and limits[0].scope is None and scope_text:
        return [Limit(scope_text, limits[0].pct)]
    return limits


def parse(tables: list[list[list[str]]], annex: str, version: str, effective_date: str | None) -> list[dict]:
    table = max(tables, key=len)  # an export has one big table
    h = _find_header(table)
    cols = _map_columns(table[h], annex)
    get = lambda cells, f: cells[cols[f]] if f in cols and cols[f] < len(cells) else ""

    out: list[dict] = []
    for row_no, cells in enumerate((r for r in table[h + 1:] if any(r)), start=1):
        ref = get(cells, "ref") or str(row_no)
        name = get(cells, "glossary") or get(cells, "chem_name")
        conditions = " | ".join(filter(None, [get(cells, "other"), get(cells, "warnings")]))
        base = {
            "country": "EU",
            "version": version,
            "annex": f"EU-{annex}",
            "status": "banned" if annex == "II" else "restricted",
            "category": None,
            "name_original": get(cells, "chem_name"),
            "inci_name": name.upper() if name else None,
            "cas_no": join_cas(extract_cas(get(cells, "cas"))),
            "conditions": conditions or None,
            "limit_text": get(cells, "max_conc") or None,
            "source_doc": SOURCE_DOC,
            "source_ref": f"Annex {annex}, entry {ref}",
            "effective_date": effective_date,
            "is_active": True,
        }
        limits = [Limit(None, None)] if annex == "II" else _pair_limits(get(cells, "scope"), get(cells, "max_conc"))
        for sub, lim in enumerate(limits, start=1):
            out.append({**base,
                        "entry_id": make_entry_id("EU", version, f"EU-{annex}", row_no, sub),
                        "max_conc_pct": lim.pct,
                        "product_scope": lim.scope})
    return out


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True)
    ap.add_argument("--annex", required=True, choices=["II", "III"])
    ap.add_argument("--version", default="v2-current")
    ap.add_argument("--effective-date", default=None)
    ap.add_argument("--out-dir", default="data/interim")
    args = ap.parse_args(argv)

    df = to_frame(parse(read_tables(args.input), args.annex, args.version, args.effective_date))
    out = Path(args.out_dir) / f"parsed_EU_{args.version}_{args.annex}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")

    print(f"{len(df)} rows -> {out}")
    print(f"  rows with a valid CAS: {(df['cas_no'].fillna('') != '').sum()}")
    if args.annex == "III":
        print(f"  rows with a parsed limit: {df['max_conc_pct'].notna().sum()}")
    print(df.head(10).to_string(max_colwidth=30))
    return out


if __name__ == "__main__":
    main()

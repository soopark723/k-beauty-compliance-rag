"""Read every table in a file into plain lists of cell strings.

Supported inputs:
  .html / .htm  -> output of `hwp5html` (or a saved law.go.kr page)
  .pdf          -> digital PDF (scans need OCR first; see README)
  .csv / .xlsx  -> a table you converted by hand
  .txt          -> output of `hwp5txt` (one item per line; good for 별표 1)
  .hwp / .hwpx  -> read directly if the file is really HWPX or HWPML (law.go.kr
                   usually serves these); classic binary HWP must go through hwp5html
"""
from __future__ import annotations

from io import StringIO
from pathlib import Path

import pandas as pd


def _clean(cell) -> str:
    if cell is None or (isinstance(cell, float) and pd.isna(cell)):
        return ""
    return " ".join(str(cell).split())  # collapse newlines and double spaces


def read_tables(path: str | Path) -> list[list[list[str]]]:
    path = Path(path)
    ext = path.suffix.lower()

    if ext in {".html", ".htm", ".xhtml"}:
        html = path.read_text(encoding="utf-8", errors="replace")
        frames = pd.read_html(StringIO(html), header=None)
        return [[[_clean(c) for c in row] for row in f.itertuples(index=False)] for f in frames]

    if ext == ".pdf":
        import pdfplumber

        tables: list[list[list[str]]] = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                for t in page.extract_tables():
                    tables.append([[_clean(c) for c in row] for row in t])
        if not tables:
            raise ValueError(
                f"No tables found in {path.name}. If it is a scan, run OCR first; "
                "if it is a text list (별표 1), save it as .txt instead."
            )
        return tables

    if ext == ".csv":
        # csv module, not pandas: exports often start with title lines of a different width
        import csv

        raw = path.read_bytes()
        for enc in ("utf-8-sig", "cp949"):  # cp949 = Korean Excel's default
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", errors="replace")
        return [[[_clean(c) for c in row] for row in csv.reader(StringIO(text))]]

    if ext in {".xlsx", ".xls"}:
        sheets = pd.read_excel(path, header=None, dtype=str, sheet_name=None)
        return [[[_clean(c) for c in row] for row in f.itertuples(index=False)] for f in sheets.values()]

    if ext == ".txt":
        lines = [_clean(l) for l in path.read_text(encoding="utf-8", errors="replace").splitlines()]
        return [[[l] for l in lines if l]]

    if ext in {".hwp", ".hwpx"}:
        return _read_hangul(path)

    raise ValueError(f"Unsupported file type: {ext}")


# ---------- Hangul (한글) files ----------
# law.go.kr often serves the newer HWPX format even when the file is named .hwp,
# so look at the file's first bytes instead of trusting the extension.

def _read_hangul(path: Path) -> list[list[list[str]]]:
    head = path.read_bytes()[:8]
    if head.startswith(b"PK"):                       # HWPX = a zip of XML files
        return _read_hwpx(path)
    if head.startswith(b"\xd0\xcf\x11\xe0"):         # classic HWP v5 (binary)
        raise ValueError(
            f"{path.name} is a classic HWP file. Convert it first:\n"
            f"  hwp5html --html --output {path.with_suffix('.html')} {path}\n"
            f"then run the parser on the .html file."
        )
    if head.lstrip().startswith(b"<"):               # HWPML = one XML file
        return _read_hwpml(path)
    raise ValueError(f"{path.name}: unrecognized Hangul format (first bytes: {head.hex(' ')})")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]  # '{namespace}tbl' -> 'tbl'


def _text_of(el, text_tag: str, skip_tag: str) -> str:
    """All text under el, without descending into nested tables."""
    parts: list[str] = []

    def walk(node):
        for child in node:
            name = _local(child.tag)
            if name == skip_tag:
                continue
            if name == text_tag:
                parts.append("".join(child.itertext()))  # includes text after <tab/> etc.
                continue
            walk(child)
            if name in {"p", "P"}:
                parts.append(" ")  # paragraph break inside a cell

    walk(el)
    return _clean("".join(parts))


def _read_hwpx(path: Path) -> list[list[list[str]]]:
    """Returns blocks in document order: each table as-is, and each run of paragraphs
    outside tables as a one-column block. Keeping the order matters: section headings
    like "1. 보존제 성분" often sit between tables, not inside them."""
    import xml.etree.ElementTree as ET
    import zipfile

    blocks: list[list[list[str]]] = []
    loose: list[list[str]] = []

    def flush():
        if loose:
            blocks.append(loose.copy())
            loose.clear()

    def table_rows(tbl) -> list[list[str]]:
        rows: list[list[str]] = []
        for tr in (c for c in tbl if _local(c.tag) == "tr"):
            cells: dict[int, str] = {}
            for i, tc in enumerate(c for c in tr if _local(c.tag) == "tc"):
                addr = next((e for e in tc if _local(e.tag) == "cellAddr"), None)
                col = int(addr.get("colAddr", i)) if addr is not None else i
                cells[col] = _text_of(tc, "t", "tbl")
            if cells:
                rows.append([cells.get(c, "") for c in range(max(cells) + 1)])
        return rows

    def walk(node):
        for child in node:
            name = _local(child.tag)
            if name == "tbl":
                flush()
                rows = table_rows(child)
                if rows:
                    blocks.append(rows)
                for nested in child.iter():  # tables inside table cells
                    if nested is not child and _local(nested.tag) == "tbl":
                        nested_rows = table_rows(nested)
                        if nested_rows:
                            blocks.append(nested_rows)
            elif name == "p":
                line = _text_of(child, "t", "tbl")
                if line:
                    loose.append([line])
                walk(child)  # tables live inside paragraphs in HWPX
            else:
                walk(child)

    with zipfile.ZipFile(path) as z:
        sections = sorted(n for n in z.namelist() if n.startswith("Contents/section") and n.endswith(".xml"))
        if not sections:
            raise ValueError(f"{path.name}: zip file but no Contents/section*.xml, so not an HWPX document")
        for name in sections:
            walk(ET.fromstring(z.read(name)))
    flush()
    return blocks


def _read_hwpml(path: Path) -> list[list[list[str]]]:
    import xml.etree.ElementTree as ET

    root = ET.fromstring(path.read_bytes())
    tables = []
    for tbl in root.iter():
        if _local(tbl.tag) != "TABLE":
            continue
        rows = [[_text_of(cell, "CHAR", "TABLE") for cell in row if _local(cell.tag) == "CELL"]
                for row in tbl if _local(row.tag) == "ROW"]
        if rows:
            tables.append(rows)
    if not tables:
        raise ValueError(f"{path.name}: XML file but no tables found")
    return tables

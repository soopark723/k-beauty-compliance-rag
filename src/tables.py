"""Read every table in a file into plain lists of cell strings.

Supported inputs:
  .html / .htm  -> output of `hwp5html` (or a saved law.go.kr page)
  .pdf          -> digital PDF (scans need OCR first; see README)
  .csv / .xlsx  -> a table you converted by hand
  .txt          -> output of `hwp5txt` (one item per line; good for 별표 1)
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

    raise ValueError(f"Unsupported file type: {ext}")

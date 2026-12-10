"""The one row shape every parser must produce (see the plan doc's Schema section)."""
from __future__ import annotations

import pandas as pd

COLUMNS = [
    "entry_id",        # deterministic, e.g. KR-v2-current-A2-0153-1
    "country",         # KR | EU
    "version",         # v1-2016 | v2-current | ...
    "annex",           # KR-별표1 | KR-별표2 | EU-II | EU-III
    "status",          # banned | restricted
    "category",        # section heading, e.g. 보존제 성분 / Preservatives (may be empty)
    "name_original",   # exactly as written in the source
    "inci_name",       # English INCI name, upper case
    "cas_no",          # one or more, ';'-separated, checksum-valid
    "substances",      # specific chemicals the entry covers (KR 화학물질명), ';'-separated
    "max_conc_pct",    # float or empty
    "product_scope",   # rinse-off, leave-on, ... (free text)
    "conditions",      # everything else, kept whole
    "limit_text",      # the original limit cell, never thrown away
    "source_doc",
    "source_ref",      # what a citation points at, e.g. "별표 2, 연번 153"
    "effective_date",  # YYYY-MM-DD or empty
    "is_active",       # True for the current version
]


def make_entry_id(country: str, version: str, annex: str, row_no: int, sub: int = 1) -> str:
    """Same inputs -> same ID, so re-running a parser never creates duplicates."""
    annex_code = annex.split("-", 1)[-1].replace("별표", "A")
    return f"{country}-{version}-{annex_code}-{row_no:04d}-{sub}"


def to_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    df = df[COLUMNS]
    dupes = df["entry_id"][df["entry_id"].duplicated()]
    if not dupes.empty:
        raise ValueError(f"Duplicate entry_ids: {sorted(set(dupes))[:5]}")
    return df

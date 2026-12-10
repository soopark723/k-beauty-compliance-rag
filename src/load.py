"""Day 5 (part 2): load data/interim/entries.csv + ingredients.csv into the database.

    python -m src.load

Idempotent: it replaces both tables' contents in one transaction, so you can
re-run it every time you fix a parser or an override.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, insert

from .db import get_engine, ingredients, metadata, regulation_entries


def _records(df: pd.DataFrame, table) -> list[dict]:
    cols = [c.name for c in table.columns]
    df = df[[c for c in cols if c in df.columns]].copy()
    df = df.astype(object).where(df.notna(), None)  # NaN / pd.NA -> SQL NULL
    return df.to_dict("records")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--interim", default="data/interim")
    ap.add_argument("--db", default=None, help="override DATABASE_URL")
    args = ap.parse_args(argv)
    interim = Path(args.interim)

    entries = pd.read_csv(interim / "entries.csv", dtype=str, keep_default_na=False).replace({"": None})
    ings = pd.read_csv(interim / "ingredients.csv", dtype=str, keep_default_na=False).replace({"": None})

    # Types the CSV round-trip turned into strings
    entries["max_conc_pct"] = pd.to_numeric(entries["max_conc_pct"], errors="coerce")
    entries["ingredient_id"] = pd.to_numeric(entries["ingredient_id"], errors="coerce").astype("Int64")
    entries["is_active"] = entries["is_active"].map(lambda v: str(v).lower() == "true")
    ings["ingredient_id"] = ings["ingredient_id"].astype(int)
    for c in ("in_kr", "in_eu"):
        ings[c] = ings[c].map(lambda v: str(v).lower() == "true")

    engine = get_engine(args.db)
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(delete(regulation_entries))
        conn.execute(delete(ingredients))
        if len(ings):
            conn.execute(insert(ingredients), _records(ings, ingredients))
        if len(entries):
            conn.execute(insert(regulation_entries), _records(entries, regulation_entries))
    print(f"loaded {len(ings)} ingredients, {len(entries)} regulation entries "
          f"into {engine.url.render_as_string(hide_password=True)}")


if __name__ == "__main__":
    main()

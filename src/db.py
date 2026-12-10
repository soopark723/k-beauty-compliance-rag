"""Database tables. Works with PostgreSQL (docker compose) or SQLite (no Docker).

    python -m src.db init     # create tables
    python -m src.db reset    # drop and recreate (careful)
"""
from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from sqlalchemy import (Boolean, Column, Float, ForeignKey, Integer, MetaData, String, Table, Text,
                        create_engine)

load_dotenv()
metadata = MetaData()

ingredients = Table(
    "ingredients", metadata,
    Column("ingredient_id", Integer, primary_key=True),
    Column("inci_name", Text),
    Column("cas_no", Text),
    Column("name_ko", Text),
    Column("in_kr", Boolean),
    Column("in_eu", Boolean),
)

regulation_entries = Table(
    "regulation_entries", metadata,
    Column("entry_id", String(64), primary_key=True),
    Column("country", String(2), nullable=False, index=True),
    Column("version", String(32), nullable=False),
    Column("annex", String(16), nullable=False),
    Column("status", String(16), nullable=False),
    Column("category", Text),
    Column("name_original", Text, nullable=False),
    Column("inci_name", Text, index=True),
    Column("cas_no", Text, index=True),
    Column("substances", Text),
    Column("max_conc_pct", Float),
    Column("product_scope", Text),
    Column("conditions", Text),
    Column("limit_text", Text),
    Column("source_doc", Text),
    Column("source_ref", Text, nullable=False),
    Column("effective_date", String(10)),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("ingredient_id", Integer, ForeignKey("ingredients.ingredient_id"), index=True),
    Column("match_method", String(16)),
)


def get_engine(url: str | None = None):
    url = url or os.getenv("DATABASE_URL", "sqlite:///data/compliance.db")
    return create_engine(url)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "init"
    engine = get_engine()
    if cmd == "reset":
        metadata.drop_all(engine)
    metadata.create_all(engine)
    print(f"tables ready on {engine.url.render_as_string(hide_password=True)}")

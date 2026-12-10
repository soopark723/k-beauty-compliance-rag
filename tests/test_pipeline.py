"""Run with:  pytest -q
These use the synthetic files in data/sample/, so they pass before you have real data.
When you hit a weird real-world cell, add it to test_limits as a new case first, then fix the parser."""
import shutil
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from src import load, normalize, parse_eu, parse_kr
from src.cas import extract_cas, is_valid_cas
from src.db import get_engine
from src.limits import parse_limits

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"


# ---------- CAS ----------
@pytest.mark.parametrize("cas,ok", [
    ("7732-18-5", True),     # water
    ("50-00-0", True),       # formaldehyde
    ("7732-18-4", False),    # wrong check digit
    ("7732185", False),      # no dashes
])
def test_cas_checksum(cas, ok):
    assert is_valid_cas(cas) is ok


def test_extract_cas_ignores_invalid_and_dupes():
    assert extract_cas("7732-18-5 / 7732-18-4 ; 7732-18-5, 50-00-0") == ["7732-18-5", "50-00-0"]


# ---------- limits ----------
@pytest.mark.parametrize("cell,expected", [
    ("0.5%", [(None, 0.5)]),
    ("살리실릭애씨드로서 0.5%", [(None, 0.5)]),
    ("사용 후 씻어내는 제품에 2%, 기타 제품에 0.5%", [("사용 후 씻어내는 제품", 2.0), ("기타 제품", 0.5)]),
    ("0,5 %", [(None, 0.5)]),                       # EU decimal comma
    ("(a) Rinse-off: 2 % (b) Other: 0,3 %", [("Rinse-off", 2.0), ("Other", 0.3)]),
    ("", [(None, None)]),
    ("-", [(None, None)]),
    ("사용금지", [(None, None)]),
])
def test_parse_limits(cell, expected):
    assert [(l.scope, l.pct) for l in parse_limits(cell)] == expected


# ---------- end to end on the sample data ----------
@pytest.fixture()
def pipeline(tmp_path):
    interim = tmp_path / "interim"
    parse_kr.main(["--input", str(SAMPLE / "kr" / "sample_annex2.html"), "--annex", "2",
                   "--version", "v2-current", "--out-dir", str(interim)])
    parse_kr.main(["--input", str(SAMPLE / "kr" / "sample_annex1.txt"), "--annex", "1",
                   "--version", "v2-current", "--out-dir", str(interim)])
    parse_eu.main(["--input", str(SAMPLE / "eu" / "sample_annex_III.csv"), "--annex", "III", "--out-dir", str(interim)])
    parse_eu.main(["--input", str(SAMPLE / "eu" / "sample_annex_II.csv"), "--annex", "II", "--out-dir", str(interim)])
    overrides = tmp_path / "overrides.csv"
    shutil.copy(ROOT / "data" / "manual" / "overrides.csv", overrides)
    normalize.main(["--interim", str(interim), "--overrides", str(overrides)])
    db = f"sqlite:///{tmp_path / 'test.db'}"
    load.main(["--interim", str(interim), "--db", db])
    return interim, db


def test_kr_continuation_row_is_merged(pipeline):
    interim, _ = pipeline
    df = pd.read_csv(interim / "parsed_KR_v2-current_A2.csv")
    row = df[df["inci_name"] == "SAMPLEX GLYCOL"].iloc[0]
    assert row["conditions"] == "분무형 제품에는 사용금지"
    assert row["category"] == "기타 성분"


def test_multi_limit_cell_becomes_two_rows(pipeline):
    interim, _ = pipeline
    df = pd.read_csv(interim / "parsed_KR_v2-current_A2.csv")
    assert sorted(df[df["inci_name"] == "DEMONOL"]["max_conc_pct"]) == [0.2, 1.0]


def test_matching(pipeline):
    interim, _ = pipeline
    e = pd.read_csv(interim / "entries.csv")
    kr = e[e["country"] == "KR"].set_index("name_original")
    assert kr.loc["테스티움", "match_method"] == "cas"           # via overrides.csv
    assert kr.loc["노아이디움", "match_method"] == "unidentified"  # lands in unmatched.csv
    assert "fuzzy" in set(e["match_method"])                       # MOCK-SALT ~ MOCK SALT


def test_load_is_idempotent(pipeline):
    interim, db = pipeline
    load.main(["--interim", str(interim), "--db", db])  # second run must not duplicate
    with get_engine(db).connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM regulation_entries")).scalar()
    assert n == len(pd.read_csv(interim / "entries.csv"))


# ---------- HWPX (what law.go.kr actually serves, even when named .hwp) ----------
def _parse_sample(tmp_path, name, annex):
    parse_kr.main(["--input", str(SAMPLE / "kr" / name), "--annex", annex,
                   "--version", "t", "--out-dir", str(tmp_path)])
    return pd.read_csv(tmp_path / f"parsed_KR_t_A{annex}.csv", keep_default_na=False)


def test_hwpx_annex2_real_layout(tmp_path):
    df = _parse_sample(tmp_path, "sample_annex2_hwpx.hwp", "2")
    by = df.set_index("inci_name")
    ex = by.loc["EXAMPLIUM ACID"]
    assert ex["category"] == "보존제 성분"
    assert ex["cas_no"] == "9100-01-0;9100-06-5"            # continuation row's CAS joined
    assert ex["substances"] == "엑삼플리움애씨드; 소듐엑삼플리움"
    assert ex["conditions"] == "영유아용 제품류에는 사용금지"
    assert ex["max_conc_pct"] == 0.5
    demonol = df[df["inci_name"] == "DEMONOL"].sort_values("max_conc_pct")
    assert list(demonol["max_conc_pct"]) == [0.2, 1.0]        # second limit came from a continuation row
    assert by.loc["SAMPLEX GLYCOL", "category"] == "기타 성분"  # heading after a footnote block
    assert len(df) == 4                                        # footnotes are not ingredients


def test_hwpx_annex1_real_layout(tmp_path):
    df = _parse_sample(tmp_path, "sample_annex1_hwpx.hwp", "1")
    assert list(df["name_original"]) == ["픽티본 (Fictivone)", "엑삼플리움 및 그 염류", "노아이디움"]
    assert list(df["cas_no"]) == ["9100-04-3", "9100-01-0;9100-06-5", ""]
    assert list(df["substances"]) == ["", "엑삼플리움; 소듐엑삼플리움", ""]

def test_spaced_out_heading():
    assert parse_kr._section(["* 기 타"]) == "기타"
    assert parse_kr._section(["* 보존제 성분"]) == "보존제 성분"  # real spaces stay
"""Day 5 (part 1): clean names, apply your manual fixes, and link Korea and EU
rows that describe the same substance.

Usage:
    python -m src.normalize

Reads  data/interim/parsed_*.csv  and  data/manual/overrides.csv
Writes data/interim/entries.csv        every row + ingredient_id + match_method
       data/interim/ingredients.csv    one row per substance
       data/interim/unmatched.csv      KR names with no CAS/INCI: fix these in overrides.csv
       data/interim/review_fuzzy.csv   fuzzy name matches to check by eye

Matching order (most to least reliable):
    1. same CAS number            -> match_method = cas
    2. same cleaned INCI name     -> match_method = inci
    3. INCI similarity >= 95      -> match_method = fuzzy (always review these)
    4. otherwise a new substance  -> match_method = new
    5. no CAS and no INCI at all  -> match_method = unidentified (goes to unmatched.csv)
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process, utils

from .cas import extract_cas, join_cas

FUZZY_THRESHOLD = 95


def clean_inci(name) -> str | None:
    if not isinstance(name, str) or not name.strip():
        return None
    name = name.upper().replace("–", "-")
    name = re.sub(r"\s+", " ", name).strip(" .;,*")
    return name or None


def apply_overrides(df: pd.DataFrame, overrides_path: Path) -> pd.DataFrame:
    if not overrides_path.exists():
        return df
    ov = pd.read_csv(overrides_path, dtype=str, keep_default_na=False, comment="#")
    ov = ov[ov["name_original"].str.strip() != ""]
    by_name = {r.name_original.strip(): r for r in ov.itertuples()}
    hits = 0
    for i, name in df["name_original"].fillna("").str.strip().items():
        r = by_name.get(name)
        if r is None:
            continue
        hits += 1
        if r.inci_name:
            df.at[i, "inci_name"] = r.inci_name
        if r.cas_no:
            df.at[i, "cas_no"] = join_cas(extract_cas(r.cas_no.replace(";", " ")))
    print(f"overrides applied to {hits} rows")
    return df


def link(df: pd.DataFrame) -> pd.DataFrame:
    key_to_id: dict[str, int] = {}
    inci_to_id: dict[str, int] = {}
    next_id = 1
    fuzzy_rows = []

    # EU first: its rows almost always carry CAS + INCI, so they seed the keys.
    order = df.sort_values("country", key=lambda s: s.map({"EU": 0}).fillna(1)).index
    result_id = pd.Series(index=df.index, dtype="Int64")
    result_method = pd.Series(index=df.index, dtype="object")

    for i in order:
        row = df.loc[i]
        cas_list = [c for c in str(row["cas_no"] or "").split(";") if c]
        inci = row["inci_name"] if isinstance(row["inci_name"], str) else None  # NaN is truthy
        cas_keys = [f"cas:{c}" for c in cas_list]

        found = next((key_to_id[k] for k in cas_keys if k in key_to_id), None)
        method = "cas" if found else None
        if found is None and inci and inci in inci_to_id:
            found, method = inci_to_id[inci], "inci"
        if found is None and inci and inci_to_id:
            best = process.extractOne(inci, list(inci_to_id), scorer=fuzz.token_sort_ratio,
                                      processor=utils.default_process)  # ignores case + punctuation
            if best and best[1] >= FUZZY_THRESHOLD:
                found, method = inci_to_id[best[0]], "fuzzy"
                fuzzy_rows.append({"entry_id": row["entry_id"], "inci_name": inci,
                                   "matched_to": best[0], "score": round(best[1], 1)})
        if found is None and (cas_keys or inci):
            found, method = next_id, "new"
            next_id += 1
        if found is None:
            method = "unidentified"
        else:
            for k in cas_keys:
                key_to_id.setdefault(k, found)
            if inci:
                inci_to_id.setdefault(inci, found)

        result_id[i] = found
        result_method[i] = method

    df["ingredient_id"] = result_id
    df["match_method"] = result_method
    df.attrs["fuzzy"] = pd.DataFrame(fuzzy_rows)
    return df


def build_ingredients(df: pd.DataFrame) -> pd.DataFrame:
    linked = df[df["ingredient_id"].notna()]
    rows = []
    for ing_id, g in linked.groupby("ingredient_id"):
        cas = sorted({c for v in g["cas_no"].fillna("") for c in v.split(";") if c})
        kr = g[g["country"] == "KR"]
        rows.append({
            "ingredient_id": int(ing_id),
            "inci_name": g["inci_name"].dropna().iloc[0] if g["inci_name"].notna().any() else None,
            "cas_no": ";".join(cas),
            "name_ko": kr["name_original"].iloc[0] if len(kr) else None,
            "in_kr": bool(len(kr)),
            "in_eu": bool((g["country"] == "EU").any()),
        })
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--interim", default="data/interim")
    ap.add_argument("--overrides", default="data/manual/overrides.csv")
    args = ap.parse_args(argv)
    interim = Path(args.interim)

    files = sorted(interim.glob("parsed_*.csv"))
    if not files:
        raise SystemExit(f"No parsed_*.csv in {interim}. Run parse_kr / parse_eu first.")
    df = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in files], ignore_index=True)
    df = df.replace({"": None})
    print(f"read {len(df)} rows from {len(files)} files")

    df = apply_overrides(df, Path(args.overrides))
    df["inci_name"] = df["inci_name"].map(clean_inci)
    df["cas_no"] = df["cas_no"].fillna("")
    df = link(df)
    ingredients = build_ingredients(df)

    df.to_csv(interim / "entries.csv", index=False, encoding="utf-8-sig")
    ingredients.to_csv(interim / "ingredients.csv", index=False, encoding="utf-8-sig")
    unmatched = (df[df["match_method"] == "unidentified"]
                 .drop_duplicates("name_original")[["name_original", "annex", "source_ref"]])
    unmatched.to_csv(interim / "unmatched.csv", index=False, encoding="utf-8-sig")
    df.attrs["fuzzy"].to_csv(interim / "review_fuzzy.csv", index=False, encoding="utf-8-sig")

    # The numbers for your README
    active_kr = df[(df["country"] == "KR") & (df["is_active"].astype(str) == "True")]
    kr_names = active_kr.drop_duplicates("name_original")
    identified = (kr_names["match_method"] != "unidentified").mean() if len(kr_names) else 0
    both = int((ingredients["in_kr"] & ingredients["in_eu"]).sum()) if len(ingredients) else 0
    print("\n--- summary ---")
    print(df["match_method"].value_counts().to_string())
    print(f"KR names identified (have CAS or INCI): {identified:.1%} of {len(kr_names)}")
    print(f"substances regulated in both KR and EU: {both}")
    print(f"unmatched -> {interim / 'unmatched.csv'} ({len(unmatched)} names)")
    print(f"fuzzy matches to review -> {interim / 'review_fuzzy.csv'} ({len(df.attrs['fuzzy'])})")


if __name__ == "__main__":
    main()

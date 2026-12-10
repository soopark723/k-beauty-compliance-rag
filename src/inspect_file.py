"""Show how the parser sees a file: every block (table or paragraph run), its size,
and its first rows with each cell in [brackets]. Use it when a parser gives 0 rows
or odd output.

    python -m src.inspect_file data\\raw\\kr\\kr_annex1.hwp
    python -m src.inspect_file data\\raw\\kr\\kr_annex1.hwp --rows 15 --blocks 3
"""
import argparse
import sys

from .tables import read_tables

ap = argparse.ArgumentParser()
ap.add_argument("path")
ap.add_argument("--rows", type=int, default=8, help="rows to show per block")
ap.add_argument("--blocks", type=int, default=6, help="blocks to show")
args = ap.parse_args()

sys.stdout.reconfigure(encoding="utf-8")  # Korean in the Windows terminal
blocks = read_tables(args.path)
widths = [max((len(r) for r in b), default=0) for b in blocks]
print(f"{len(blocks)} blocks · rows per block: {[len(b) for b in blocks][:30]} · max cells per row: {widths[:30]}")
for bi, block in enumerate(blocks[: args.blocks]):
    print(f"\n=== block {bi}: {len(block)} rows ===")
    for ri, row in enumerate(block[: args.rows]):
        print(f"  row {ri} ({len(row)} cells): " + " ".join(f"[{c[:40]}]" for c in row))

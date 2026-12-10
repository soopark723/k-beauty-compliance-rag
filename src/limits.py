"""Turn a limit cell into one or more (scope, percent) pairs.

Real cells look like:
    "0.5%"
    "살리실릭애씨드로서 0.5%"
    "사용 후 씻어내는 제품에 2%, 기타 제품에 0.5%"
    "(a) rinse-off products: 2 %  (b) other products: 0.5 %"
    "사용금지" / "-" / ""

Anything we can't parse stays in limit_text, so nothing is lost. When the
parser is unsure it returns pct=None rather than guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
# Split on commas/semicolons, Korean list markers, or EU-style (a) (b) markers.
# A comma between two digits ("0,5 %", EU style) is a decimal point, not a separator.
SPLIT_RE = re.compile(r"\s*(?:,(?!\d)|(?<!\d),|[;，]|\n|(?=\([a-z]\))|(?=[①-⑳]))\s*")


@dataclass
class Limit:
    scope: str | None
    pct: float | None


def _to_float(s: str) -> float:
    return float(s.replace(",", "."))


def parse_limits(text: str | None) -> list[Limit]:
    if not text or not isinstance(text, str) or not text.strip() or text.strip() in {"-", "–"}:
        return [Limit(None, None)]

    parts = [p for p in SPLIT_RE.split(text.strip()) if p and p.strip()]
    limits: list[Limit] = []
    for part in parts:
        pcts = PCT_RE.findall(part)
        if len(pcts) != 1:
            continue  # zero or ambiguous: leave it to limit_text
        before = PCT_RE.split(part, maxsplit=1)[0]
        scope = re.sub(r"^\([a-z]\)\s*|[①-⑳]\s*", "", before)
        scope = re.sub(r"(에서는|에는|에|:)\s*$", "", scope.strip()).strip(" :")
        limits.append(Limit(scope or None, _to_float(pcts[0])))

    # One part, one number: scope words like "살리실릭애씨드로서" are a basis, not a scope.
    if len(limits) == 1 and len(parts) == 1:
        basis = limits[0].scope
        if basis and (basis.endswith("로서") or basis.lower().startswith("as ")):
            return [Limit(None, limits[0].pct)]
    return limits or [Limit(None, None)]

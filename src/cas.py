"""CAS Registry Number helpers. CAS numbers are the most reliable key for
matching an ingredient across Korean and EU lists, so validate them strictly."""
from __future__ import annotations

import re

CAS_RE = re.compile(r"\b(\d{2,7})-(\d{2})-(\d)\b")


def is_valid_cas(cas: str) -> bool:
    """Check digit = sum of (digit x position from the right) mod 10."""
    m = CAS_RE.fullmatch(cas.strip())
    if not m:
        return False
    body = m.group(1) + m.group(2)
    total = sum(int(d) * i for i, d in enumerate(reversed(body), start=1))
    return total % 10 == int(m.group(3))


def extract_cas(text: str | None) -> list[str]:
    """All checksum-valid CAS numbers found in a cell, in order, no repeats."""
    if not text or not isinstance(text, str):
        return []
    seen: list[str] = []
    for m in CAS_RE.finditer(text):
        cas = m.group(0)
        if is_valid_cas(cas) and cas not in seen:
            seen.append(cas)
    return seen


def join_cas(cas_list: list[str]) -> str:
    return ";".join(cas_list)

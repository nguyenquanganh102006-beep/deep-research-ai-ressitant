"""Conservative literal checks. A flag requests inspection, never automatic rejection."""

import re
import unicodedata
from decimal import Decimal

NUMBER = re.compile(
    r"(?<![\w.,+\-])([+\-]?\d+(?:[.,]\d+)?)(?:[ \t]*(percentage points?|điểm phần trăm|%|ms|kg|km|GB|MB|GiB|MiB|(?-i:K|M|B|m)|s|h))?(?!\w|[.,]\d)",
    re.IGNORECASE,
)
UNCERTAIN = re.compile(
    r"\b(?:not (?:specified|provided|reported|given|available|stated)|no (?:data|information|evidence)|missing|không (?:có|nêu|đề cập|xác định)|chưa (?:rõ|nêu|xác định)|thiếu)\b",
    re.IGNORECASE,
)


def quantities(text):
    text = unicodedata.normalize("NFC", text).replace("−", "-")
    values = set()
    for match in NUMBER.finditer(text):
        unit = match[2] if match[2] in ("m", "M") else (match[2] or "").casefold()
        if unit.startswith("percentage point") or unit == "điểm phần trăm":
            unit = "pp"
        raw = match[1]
        if "," in raw and len(raw.split(",")[1]) == 3:
            values.add((raw, unit))
        else:
            values.add((Decimal(raw.replace(",", ".")), unit))
    return values


def flags(claim, verified_quotes):
    answer = claim["answer"].strip()
    out = []
    if not verified_quotes:
        out.append("no_pdf_quote")
    if answer.casefold() in ("missing", "unknown", "n/a", "not available"):
        out.append("placeholder")
    if claim["status"] == "missing" and not UNCERTAIN.search(answer):
        out.append("check_missing_status")
    source = set().union(*(quantities(q) for q in verified_quotes))
    for number, unit in quantities(answer) - source:
        if any(n == number for n, _ in source):
            out.append("check_unit")
        else:
            out.append("check_value_or_derivation")
    return sorted(set(out))

"""Compute summed log loss when the query and source identify the same definition."""

import math
import re
import unicodedata
from pathlib import Path

import pymupdf


_SUMMED_NLL = re.compile(
    r"\b(?:combined|sum(?:med)?|total)\s+(?:NLL|negative log[- ]likelihood)\b|"
    r"\b(?:tổng NLL|NLL cộng dồn)\b", re.I,
)
_CALCULATE = re.compile(r"\b(?:what is|calculate|compute|find|tính|bao nhiêu)\b", re.I)
_OUT_OF_SCOPE = re.compile(
    r"\b(?:weighted|mean|average|perplexity|bits|base\s*[- ]?2|log2|log10|compare|why|explain|derive|"
    r"exclude|excluding|omit|trung bình|trọng số|so sánh|vì sao|giải thích|chứng minh|bỏ qua|loại bỏ)\b", re.I,
)
_PROBABILITY = r"(?:\d{1,6}(?:\.\d{1,12})?|\.\d{1,12})%?"
_TRUE_CLASS_PAIR = re.compile(
    rf"\bprobability\s+({_PROBABILITY})\s+to the true class of (?:one|the first) sample\s+"
    rf"and\s+(?:probability\s+)?({_PROBABILITY})\s+to the true class of (?:another|the second)(?: sample)?\b",
    re.I,
)
_TRUE_CLASS_LIST = re.compile(
    rf"\b(?:true[- ]class probabilities|xác suất (?:của )?lớp đúng)\s*(?:are\s+|là\s+|[:=]\s*)?"
    rf"\[\s*({_PROBABILITY}(?:\s*,\s*{_PROBABILITY}){{1,49}})\s*\]", re.I,
)
_DEFINITION = re.compile(
    r"\b(?:NLL|negative log[- ]likelihood)\s+is\s+defined\s+as\s*:", re.I,
)
_DISPLAYED_SUM = re.compile(
    r"^\s*[\wℒ]+\s*=\s*[-−]\s*(?:[nN]\s*)?(?:∑|Σ|X)\s*(?:i\s*=\s*1\s*)?(?:[nN]\s*)?"
    r"(?:ln|log)\s*\(\s*[\wˆ^()\s]*\(\s*y\s*i\s*\|\s*x\s*i\s*\)\s*\)"
    r"(?:\s*\(\d+\))?\s*\.?\s*(?:i\s*=\s*1)?\s*$", re.I,
)


def calculate_summed_nll(question: str, pdf_path: Path) -> tuple[str, dict] | None:
    if (not _CALCULATE.search(question) or not _SUMMED_NLL.search(question) or _OUT_OF_SCOPE.search(question)
            or question.count("?") > 1):
        return None
    pairs = list(_TRUE_CLASS_PAIR.finditer(question))
    lists = list(_TRUE_CLASS_LIST.finditer(question))
    if len(pairs) + len(lists) != 1:
        return None
    match = (pairs or lists)[0]
    if re.search(r"\d", question[:match.start()] + question[match.end():]):
        return None
    values = pairs[0].groups() if pairs else re.findall(_PROBABILITY, lists[0][1])
    p = [float(value.rstrip("%")) / (100 if value.endswith("%") else 1) for value in values]
    if not all(0 < value <= 1 for value in p):
        return None
    source = _summed_definition(pdf_path)
    if source is None:
        return None
    value = -math.fsum(math.log(item) for item in p) or 0.0
    terms = " + ".join(f"ln({item:.12g})" for item in p) if len(p) <= 6 else "∑ ln(pᵢ)"
    return f"NLL = −({terms}) ≈ {value:.6g} nats [Trang {source['page']}].", source


def _summed_definition(pdf_path):
    sources = []
    flags = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page in document:
            blocks = page.get_text("blocks", flags=flags)
            for x0, y0, x1, y1, text, *_ in blocks:
                if not _DEFINITION.search(unicodedata.normalize("NFKC", text)):
                    continue
                nearby = [block for block in blocks if x0 - 3 <= block[0] < block[2] <= x1 + 75
                          and y1 - 1 <= block[1] < block[3] <= y1 + 42]
                if not nearby:
                    continue
                bbox = pymupdf.Rect(x0, y0, x1, y1)
                for block in nearby:
                    bbox.include_rect(pymupdf.Rect(block[:4]))
                formula = unicodedata.normalize("NFKC", "\n".join(block[4] for block in sorted(nearby)))
                if re.search(r"\bi\s*=\s*1\b", formula) and _DISPLAYED_SUM.fullmatch(formula):
                    sources.append({"page": page.number + 1, "bbox": list(bbox)})
    return sources[0] if len(sources) == 1 else None

"""Rank short PDF passages across pages, retaining nearby qualifiers."""

import math
import re
import unicodedata
from collections import Counter

import pymupdf

from .evidence import Region

STOP = {
    "the",
    "and",
    "are",
    "this",
    "that",
    "under",
    "with",
    "from",
    "which",
    "what",
    "for",
    "its",
    "have",
    "how",
    "does",
    "during",
    "into",
    "when",
    "was",
    "than",
    "their",
    "paper",
    "table",
    "method",
    "figure",
    "section",
    "reported",
    "results",
    "model",
    "using",
    "these",
    "our",
    "has",
    "each",
    "all",
    "not",
    "given",
    "data",
    "set",
    "between",
}


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
    text = re.sub(r"(?<=\d)[,.](?=\d{3}\b)", "", text)
    return {w for w in re.findall(r"[^\W_]+", text) if len(w) > 2 and w not in STOP}


def passages(page):
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        if block["type"] != 0:
            continue
        lines = block["lines"]
        for i in range(0, len(lines), 5):
            window = lines[max(0, i - 1) : i + 7]
            text = "\n".join(
                "".join(s["text"] for s in line["spans"]) for line in window
            ).strip()
            if len(text) < 35:
                continue
            box = pymupdf.Rect(window[0]["bbox"])
            for line in window[1:]:
                box |= pymupdf.Rect(line["bbox"])
            box &= page.rect
            if not box.is_empty:
                yield Region(page.number + 1, tuple(box), text, "passage")


def search(path, question, extra, limit=5):
    query = tokens(question)
    terms = query | tokens(extra)
    if not terms:
        return []
    candidates = []
    counts = Counter()
    with pymupdf.open(path) as doc:
        for page in doc:
            for region in passages(page):
                hits = tokens(region.text) & terms
                if not hits:
                    continue
                counts.update(hits)
                candidates.append((region, hits))
    n = len(candidates)
    weights = {
        t: math.log1p((n + 1) / c) * (1.25 if t in query else 1)
        for t, c in counts.items()
    }
    result = []
    covered = Counter()
    while candidates and len(result) < limit:

        def score(item):
            region, hits = item
            return (
                math.sqrt(len(hits))
                * sum(weights[t] / (1 + covered[t]) for t in sorted(hits))
                / (1 + len(region.text) / 1700)
            )

        best = max(candidates, key=score)
        candidates.remove(best)
        region, hits = best
        if any(
            r.page == region.page
            and (pymupdf.Rect(r.box) & pymupdf.Rect(region.box)).get_area()
            > 0.6 * pymupdf.Rect(region.box).get_area()
            for r in result
        ):
            continue
        result.append(region)
        covered.update(hits)
    return result
